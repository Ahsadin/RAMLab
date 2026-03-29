from __future__ import annotations

from dataclasses import dataclass

from .base import CompressionStats, PageFormat, PromotablePage, WordUpdateOutcome, replace_range
from .fixed_size_line import (
    HEADER_BYTES,
    LINE_MODE_BYTES,
    LINE_SIZE,
    LINE_WORD_SIZE,
    WORDS_PER_LINE,
    _encode_line,
)


DEFAULT_SPILL_SLACK_BYTES = 24
RAW_LINE_MODE = 255
DEFAULT_MAX_SPILL_LINES = 3
DEFAULT_MAX_INLINE_RAW_LINES = 0
WRITE_LOCAL_TAIL_MODE = 250
WRITE_LOCAL_TAIL_DELTA_SIZE = 4
PARTIAL_TAIL_COMMIT_FORMATS = {
    "IRREGULAR_LINE_V10_OPERATOR_TAIL_PARTIAL_COMMIT_SPILL14",
}
PARTIAL_COMMIT_COVERAGE_FORMATS = {
    "IRREGULAR_LINE_V11_OPERATOR_PARTIAL_COMMIT_COVERAGE_SPILL14",
}


@dataclass
class IrregularLineV3Encoding:
    slot_size: int
    line_modes: list[int]
    line_payloads: list[bytes]
    tail: bytes
    spill_line_indices: tuple[int, ...]
    inline_raw_line_indices: tuple[int, ...]
    spill_slack_bytes: int
    max_spill_lines: int
    max_inline_raw_lines: int
    allow_write_local_tail_mode: bool
    allow_write_local_tail_update_mode: bool
    format_name: str
    stored_size: int
    metadata_bytes: int


@dataclass(frozen=True)
class IrregularLineV3DirectUpdate:
    encoding: IrregularLineV3Encoding
    bytes_touched: int
    write_amplification: int


def _line_payload(line: bytes) -> tuple[int, bytes]:
    encoded = _encode_line(line)
    if encoded is None:
        return RAW_LINE_MODE, line
    return encoded


def _signed_bounds(byte_width: int) -> tuple[int, int]:
    bits = byte_width * 8
    return -(1 << (bits - 1)), (1 << (bits - 1)) - 1


def _encode_write_local_tail_line(line: bytes) -> tuple[int, bytes] | None:
    words = [
        int.from_bytes(line[idx: idx + LINE_WORD_SIZE], byteorder="little", signed=False)
        for idx in range(0, len(line), LINE_WORD_SIZE)
    ]
    if len(words) != WORDS_PER_LINE:
        return None
    base = words[0]
    lo, hi = _signed_bounds(WRITE_LOCAL_TAIL_DELTA_SIZE)
    deltas: list[int] = []
    for word in words[1:-1]:
        delta = word - base
        if not (lo <= delta <= hi):
            return None
        deltas.append(delta)
    payload = bytearray(int(base).to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False))
    for delta in deltas:
        payload.extend(int(delta).to_bytes(WRITE_LOCAL_TAIL_DELTA_SIZE, byteorder="little", signed=True))
    payload.extend(int(words[-1]).to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False))
    return WRITE_LOCAL_TAIL_MODE, bytes(payload)


def _line_payload_with_options(line: bytes, *, allow_write_local_tail_mode: bool) -> tuple[int, bytes]:
    encoded = _line_payload(line)
    if encoded[0] != RAW_LINE_MODE:
        return encoded
    if allow_write_local_tail_mode:
        write_local = _encode_write_local_tail_line(line)
        if write_local is not None:
            return write_local
    return encoded


def _metadata_bytes(line_count: int, inline_raw_line_indices: tuple[int, ...]) -> int:
    return HEADER_BYTES + (line_count * LINE_MODE_BYTES) + len(inline_raw_line_indices)


def _line_metadata_touch_bytes(inline_raw_line_indices: tuple[int, ...]) -> int:
    return HEADER_BYTES + LINE_MODE_BYTES + len(inline_raw_line_indices)


def _stored_line_bytes(
    slot_size: int,
    line_payloads: list[bytes],
    spill_line_indices: tuple[int, ...],
    inline_raw_line_indices: tuple[int, ...],
    line_index: int,
) -> int:
    spill_set = set(spill_line_indices)
    if line_index in spill_set:
        return len(line_payloads[line_index])
    if line_index in set(inline_raw_line_indices):
        return LINE_SIZE
    return slot_size


def _stored_size(
    slot_size: int,
    line_payloads: list[bytes],
    spill_line_indices: tuple[int, ...],
    inline_raw_line_indices: tuple[int, ...],
    tail_size: int,
) -> int:
    slot_bytes = 0
    for line_index in range(len(line_payloads)):
        slot_bytes += _stored_line_bytes(
            slot_size,
            line_payloads,
            spill_line_indices,
            inline_raw_line_indices,
            line_index,
        )
    return _metadata_bytes(len(line_payloads), inline_raw_line_indices) + slot_bytes + tail_size


def _supports_partial_commit(
    current_encoding: IrregularLineV3Encoding,
    next_encoding: IrregularLineV3Encoding,
    *,
    line_index: int,
) -> bool:
    stable_layout = (
        current_encoding.spill_line_indices == next_encoding.spill_line_indices
        and current_encoding.inline_raw_line_indices == next_encoding.inline_raw_line_indices
        and len(current_encoding.line_payloads[line_index]) == len(next_encoding.line_payloads[line_index])
        and current_encoding.line_modes[line_index] == next_encoding.line_modes[line_index]
    )
    if not stable_layout:
        return False
    if current_encoding.format_name in PARTIAL_TAIL_COMMIT_FORMATS:
        return current_encoding.line_modes[line_index] == WRITE_LOCAL_TAIL_MODE
    if current_encoding.format_name in PARTIAL_COMMIT_COVERAGE_FORMATS:
        return (
            current_encoding.line_modes[line_index] == WRITE_LOCAL_TAIL_MODE
            or current_encoding.line_modes[line_index] == WRITE_LOCAL_TAIL_DELTA_SIZE
            or line_index in set(current_encoding.spill_line_indices)
        )
    return False


def _changed_payload_bytes(current_payload: bytes, next_payload: bytes) -> int:
    return sum(1 for current_byte, next_byte in zip(current_payload, next_payload) if current_byte != next_byte)


def _classify_line_storage(
    slot_size: int,
    line_modes: list[int],
    line_payloads: list[bytes],
    *,
    spill_slack_bytes: int,
    max_spill_lines: int,
    max_inline_raw_lines: int,
) -> tuple[tuple[int, ...], tuple[int, ...]] | None:
    spill_line_indices: list[int] = []
    raw_candidate_indices: list[int] = []
    for line_index, (mode, payload) in enumerate(zip(line_modes, line_payloads)):
        payload_length = len(payload)
        if payload_length <= slot_size and mode != RAW_LINE_MODE:
            continue
        extra_needed = payload_length - slot_size
        if extra_needed > spill_slack_bytes:
            return None
        if mode == RAW_LINE_MODE and payload_length == LINE_SIZE:
            raw_candidate_indices.append(line_index)
            continue
        spill_line_indices.append(line_index)
        if len(spill_line_indices) > max_spill_lines:
            return None
    remaining_spill_lines = max_spill_lines - len(spill_line_indices)
    spill_line_indices.extend(raw_candidate_indices[:remaining_spill_lines])
    inline_raw_line_indices = raw_candidate_indices[remaining_spill_lines:]
    if len(inline_raw_line_indices) > max_inline_raw_lines:
        return None
    return tuple(spill_line_indices), tuple(inline_raw_line_indices)


def encode_irregular_lines_v3(
    page_bytes: bytes,
    *,
    spill_slack_bytes: int = DEFAULT_SPILL_SLACK_BYTES,
    max_spill_lines: int = DEFAULT_MAX_SPILL_LINES,
    max_inline_raw_lines: int = DEFAULT_MAX_INLINE_RAW_LINES,
    allow_write_local_tail_mode: bool = False,
    allow_write_local_tail_update_mode: bool = False,
    format_name: str = "IRREGULAR_LINE_V3",
) -> IrregularLineV3Encoding | None:
    line_region = len(page_bytes) - (len(page_bytes) % LINE_SIZE)
    if line_region == 0:
        return None
    tail = page_bytes[line_region:]
    encoded_lines = [
        _line_payload_with_options(
            page_bytes[offset: offset + LINE_SIZE],
            allow_write_local_tail_mode=allow_write_local_tail_mode,
        )
        for offset in range(0, line_region, LINE_SIZE)
    ]
    candidate_slot_sizes = {LINE_SIZE - spill_slack_bytes}
    candidate_slot_sizes.update(
        len(payload)
        for mode, payload in encoded_lines
        if mode != RAW_LINE_MODE
    )

    best: IrregularLineV3Encoding | None = None
    for slot_size in sorted(candidate_slot_sizes):
        line_modes = [mode for mode, _payload in encoded_lines]
        line_payloads = [payload for _mode, payload in encoded_lines]
        storage_plan = _classify_line_storage(
            slot_size,
            line_modes,
            line_payloads,
            spill_slack_bytes=spill_slack_bytes,
            max_spill_lines=max_spill_lines,
            max_inline_raw_lines=max_inline_raw_lines,
        )
        if storage_plan is None:
            continue
        spill_line_indices, inline_raw_line_indices = storage_plan
        stored_size = _stored_size(
            slot_size,
            line_payloads,
            spill_line_indices,
            inline_raw_line_indices,
            len(tail),
        )
        if stored_size >= len(page_bytes):
            continue
        candidate = IrregularLineV3Encoding(
            slot_size=slot_size,
            line_modes=line_modes,
            line_payloads=line_payloads,
            tail=tail,
            spill_line_indices=spill_line_indices,
            inline_raw_line_indices=inline_raw_line_indices,
            spill_slack_bytes=spill_slack_bytes,
            max_spill_lines=max_spill_lines,
            max_inline_raw_lines=max_inline_raw_lines,
            allow_write_local_tail_mode=allow_write_local_tail_mode,
            allow_write_local_tail_update_mode=allow_write_local_tail_update_mode,
            format_name=format_name,
            stored_size=stored_size,
            metadata_bytes=_metadata_bytes(len(line_payloads), inline_raw_line_indices),
        )
        if best is None or (
            candidate.stored_size,
            candidate.slot_size,
            len(candidate.spill_line_indices),
            len(candidate.inline_raw_line_indices),
        ) < (
            best.stored_size,
            best.slot_size,
            len(best.spill_line_indices),
            len(best.inline_raw_line_indices),
        ):
            best = candidate
    return best


def try_direct_line_update(
    encoding: IrregularLineV3Encoding,
    *,
    original_size: int,
    line_index: int,
    updated_line: bytes,
) -> IrregularLineV3DirectUpdate | None:
    if line_index < 0 or line_index >= len(encoding.line_payloads):
        raise IndexError(f"line index {line_index} is out of range for {len(encoding.line_payloads)} lines")

    mode, payload = _line_payload_with_options(
        updated_line,
        allow_write_local_tail_mode=(
            encoding.allow_write_local_tail_mode or encoding.allow_write_local_tail_update_mode
        ),
    )
    current_slot_bytes = _stored_line_bytes(
        encoding.slot_size,
        encoding.line_payloads,
        encoding.spill_line_indices,
        encoding.inline_raw_line_indices,
        line_index,
    )
    if mode == encoding.line_modes[line_index] and payload == encoding.line_payloads[line_index]:
        return IrregularLineV3DirectUpdate(
            encoding=encoding,
            bytes_touched=_line_metadata_touch_bytes(encoding.inline_raw_line_indices) + current_slot_bytes,
            write_amplification=0,
        )

    line_modes = list(encoding.line_modes)
    line_payloads = list(encoding.line_payloads)
    line_modes[line_index] = mode
    line_payloads[line_index] = payload

    storage_plan = _classify_line_storage(
        encoding.slot_size,
        line_modes,
        line_payloads,
        spill_slack_bytes=encoding.spill_slack_bytes,
        max_spill_lines=encoding.max_spill_lines,
        max_inline_raw_lines=encoding.max_inline_raw_lines,
    )
    if storage_plan is None:
        return None
    spill_line_indices, inline_raw_line_indices = storage_plan
    stored_size = _stored_size(
        encoding.slot_size,
        line_payloads,
        spill_line_indices,
        inline_raw_line_indices,
        len(encoding.tail),
    )
    if stored_size >= original_size:
        return None

    next_slot_bytes = _stored_line_bytes(
        encoding.slot_size,
        line_payloads,
        spill_line_indices,
        inline_raw_line_indices,
        line_index,
    )
    touched_slot_bytes = max(current_slot_bytes, next_slot_bytes)
    next_metadata_bytes = _metadata_bytes(len(line_payloads), inline_raw_line_indices)
    current_touch_metadata = _line_metadata_touch_bytes(encoding.inline_raw_line_indices)
    next_touch_metadata = _line_metadata_touch_bytes(inline_raw_line_indices)
    next_encoding = IrregularLineV3Encoding(
        slot_size=encoding.slot_size,
        line_modes=line_modes,
        line_payloads=line_payloads,
        tail=encoding.tail,
        spill_line_indices=spill_line_indices,
        inline_raw_line_indices=inline_raw_line_indices,
        spill_slack_bytes=encoding.spill_slack_bytes,
        max_spill_lines=encoding.max_spill_lines,
        max_inline_raw_lines=encoding.max_inline_raw_lines,
        allow_write_local_tail_mode=encoding.allow_write_local_tail_mode,
        allow_write_local_tail_update_mode=encoding.allow_write_local_tail_update_mode,
        format_name=encoding.format_name,
        stored_size=stored_size,
        metadata_bytes=next_metadata_bytes,
    )
    if _supports_partial_commit(encoding, next_encoding, line_index=line_index):
        changed_payload_bytes = _changed_payload_bytes(
            encoding.line_payloads[line_index],
            next_encoding.line_payloads[line_index],
        )
        touched_slot_bytes = changed_payload_bytes
        write_amplification = changed_payload_bytes
    else:
        write_amplification = touched_slot_bytes + max(
            len(encoding.inline_raw_line_indices),
            len(inline_raw_line_indices),
        )
    return IrregularLineV3DirectUpdate(
        encoding=next_encoding,
        bytes_touched=max(current_touch_metadata, next_touch_metadata) + touched_slot_bytes,
        write_amplification=write_amplification,
    )


class IrregularLineV3Page(PromotablePage):
    def __init__(
        self,
        original: bytes,
        encoding: IrregularLineV3Encoding | None,
        *,
        spill_slack_bytes: int = DEFAULT_SPILL_SLACK_BYTES,
        max_spill_lines: int = DEFAULT_MAX_SPILL_LINES,
        max_inline_raw_lines: int = DEFAULT_MAX_INLINE_RAW_LINES,
        allow_write_local_tail_mode: bool = False,
        allow_write_local_tail_update_mode: bool = False,
        format_name: str = "IRREGULAR_LINE_V3",
    ):
        super().__init__(original, format_name)
        self._encoding = encoding
        self._spill_slack_bytes = spill_slack_bytes
        self._max_spill_lines = max_spill_lines
        self._max_inline_raw_lines = max_inline_raw_lines
        self._allow_write_local_tail_mode = allow_write_local_tail_mode
        self._allow_write_local_tail_update_mode = allow_write_local_tail_update_mode
        self._format_name = format_name
        if encoding is None:
            self._promote_to_raw(original)

    def _line_count(self) -> int:
        return len(self._encoding.line_payloads)

    def _word_count(self) -> int:
        return self._line_count() * WORDS_PER_LINE

    def _decode_line(self, line_index: int) -> bytes:
        mode = self._encoding.line_modes[line_index]
        payload = self._encoding.line_payloads[line_index]
        if mode == RAW_LINE_MODE:
            return payload
        if mode == WRITE_LOCAL_TAIL_MODE:
            base = int.from_bytes(payload[:LINE_WORD_SIZE], byteorder="little", signed=False)
            out = bytearray(int(base).to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False))
            delta_offset = LINE_WORD_SIZE
            for _word_index in range(1, WORDS_PER_LINE - 1):
                delta = int.from_bytes(
                    payload[delta_offset: delta_offset + WRITE_LOCAL_TAIL_DELTA_SIZE],
                    byteorder="little",
                    signed=True,
                )
                out.extend(int(base + delta).to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False))
                delta_offset += WRITE_LOCAL_TAIL_DELTA_SIZE
            out.extend(payload[delta_offset: delta_offset + LINE_WORD_SIZE])
            return bytes(out)
        base = int.from_bytes(payload[:LINE_WORD_SIZE], byteorder="little", signed=False)
        if mode == 0:
            word = int(base).to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False)
            return word * WORDS_PER_LINE
        out = bytearray()
        delta_data = payload[LINE_WORD_SIZE: LINE_WORD_SIZE + mode * WORDS_PER_LINE]
        for offset in range(0, len(delta_data), mode):
            delta = int.from_bytes(delta_data[offset: offset + mode], byteorder="little", signed=True)
            out.extend(int(base + delta).to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False))
        return bytes(out)

    def _read_word_value(self, logical_index: int) -> int:
        if logical_index < 0 or logical_index >= self._word_count():
            raise IndexError(f"logical word index {logical_index} is out of range for {self._word_count()} words")
        line_index = logical_index // WORDS_PER_LINE
        word_index = logical_index % WORDS_PER_LINE
        line_bytes = self._decode_line(line_index)
        start = word_index * LINE_WORD_SIZE
        return int.from_bytes(line_bytes[start: start + LINE_WORD_SIZE], byteorder="little", signed=False)

    def _rewrite_page(self, updated_page: bytes) -> WordUpdateOutcome:
        initial_stats = self._stats_compressed()
        encoding = encode_irregular_lines_v3(
            updated_page,
            spill_slack_bytes=self._spill_slack_bytes,
            max_spill_lines=self._max_spill_lines,
            max_inline_raw_lines=self._max_inline_raw_lines,
            allow_write_local_tail_mode=(
                self._allow_write_local_tail_mode or self._allow_write_local_tail_update_mode
            ),
            allow_write_local_tail_update_mode=self._allow_write_local_tail_update_mode,
            format_name=self._format_name,
        )
        if encoding is None:
            self._promote_to_raw(updated_page)
            self._record_write_amplification(self._original_size)
            return WordUpdateOutcome(
                path="PROMOTE_RAW",
                changed=True,
                read_back_word=0,
                bytes_touched=initial_stats.stored_size + self._original_size,
                metadata_bytes=initial_stats.metadata_bytes,
                decode_work=self._original_size // 8,
                write_amplification=self._original_size,
            )
        self._encoding = encoding
        self._record_write_amplification(encoding.stored_size)
        return WordUpdateOutcome(
            path="FULL_RECOMPRESS",
            changed=True,
            read_back_word=0,
            bytes_touched=initial_stats.stored_size + encoding.stored_size,
            metadata_bytes=initial_stats.metadata_bytes + encoding.metadata_bytes,
            decode_work=self._original_size // 8,
            write_amplification=encoding.stored_size,
        )

    def _raw_update_word(self, logical_index: int, value: int) -> WordUpdateOutcome:
        offset = logical_index * 8
        current = int.from_bytes(self._promoted_data[offset: offset + 8], byteorder="little", signed=False)
        next_value = value & ((1 << 64) - 1)
        changed = next_value != current
        if changed:
            self._promoted_data[offset: offset + 8] = next_value.to_bytes(8, byteorder="little", signed=False)
            self._record_write_amplification(8)
        return WordUpdateOutcome(
            path="RAW_FALLBACK",
            changed=changed,
            read_back_word=next_value if changed else current,
            bytes_touched=8,
            metadata_bytes=0,
            decode_work=1,
            write_amplification=0 if not changed else 8,
        )

    def point_write_word(self, logical_index: int, value: int) -> WordUpdateOutcome:
        if self.is_promoted:
            return self._raw_update_word(logical_index, value)
        current = self._read_word_value(logical_index)
        next_value = value & ((1 << 64) - 1)
        line_index = logical_index // WORDS_PER_LINE
        word_index = logical_index % WORDS_PER_LINE
        current_slot_bytes = _stored_line_bytes(
            self._encoding.slot_size,
            self._encoding.line_payloads,
            self._encoding.spill_line_indices,
            self._encoding.inline_raw_line_indices,
            line_index,
        )
        if next_value == current:
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=_line_metadata_touch_bytes(self._encoding.inline_raw_line_indices) + current_slot_bytes,
                metadata_bytes=_line_metadata_touch_bytes(self._encoding.inline_raw_line_indices),
                decode_work=WORDS_PER_LINE,
                write_amplification=0,
            )

        line_words = [
            int.from_bytes(line_bytes, byteorder="little", signed=False)
            for line_bytes in (
                self._decode_line(line_index)[offset: offset + LINE_WORD_SIZE]
                for offset in range(0, LINE_SIZE, LINE_WORD_SIZE)
            )
        ]
        line_words[word_index] = next_value
        updated_line = b"".join(
            int(word & ((1 << 64) - 1)).to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False)
            for word in line_words
        )
        direct_update = try_direct_line_update(
            self._encoding,
            original_size=self._original_size,
            line_index=line_index,
            updated_line=updated_line,
        )
        if direct_update is not None:
            self._encoding = direct_update.encoding
            self._record_write_amplification(direct_update.write_amplification)
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=True,
                read_back_word=next_value,
                bytes_touched=direct_update.bytes_touched,
                metadata_bytes=max(
                    _line_metadata_touch_bytes(self._encoding.inline_raw_line_indices),
                    _line_metadata_touch_bytes(direct_update.encoding.inline_raw_line_indices),
                ),
                decode_work=WORDS_PER_LINE,
                write_amplification=direct_update.write_amplification,
            )

        updated_page = replace_range(
            self._decompress_compressed(),
            logical_index * LINE_WORD_SIZE,
            next_value.to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False),
        )
        outcome = self._rewrite_page(updated_page)
        outcome.read_back_word = next_value
        return outcome

    def point_increment_word(self, logical_index: int, delta: int) -> WordUpdateOutcome:
        current = (
            int.from_bytes(
                self._promoted_data[logical_index * 8: logical_index * 8 + 8],
                byteorder="little",
                signed=False,
            )
            if self.is_promoted
            else self._read_word_value(logical_index)
        )
        next_value = (current + (delta & ((1 << 64) - 1))) & ((1 << 64) - 1)
        return self.point_write_word(logical_index, next_value)

    def compare_and_swap_word(self, logical_index: int, expected: int, new_value: int) -> WordUpdateOutcome:
        current = (
            int.from_bytes(
                self._promoted_data[logical_index * 8: logical_index * 8 + 8],
                byteorder="little",
                signed=False,
            )
            if self.is_promoted
            else self._read_word_value(logical_index)
        )
        line_index = logical_index // WORDS_PER_LINE
        current_slot_bytes = (
            8
            if self.is_promoted
            else _stored_line_bytes(
                self._encoding.slot_size,
                self._encoding.line_payloads,
                self._encoding.spill_line_indices,
                self._encoding.inline_raw_line_indices,
                line_index,
            )
        )
        if current != (expected & ((1 << 64) - 1)):
            return WordUpdateOutcome(
                path="RAW_FALLBACK" if self.is_promoted else "DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=(
                    8
                    if self.is_promoted
                    else _line_metadata_touch_bytes(self._encoding.inline_raw_line_indices) + current_slot_bytes
                ),
                metadata_bytes=0 if self.is_promoted else _line_metadata_touch_bytes(self._encoding.inline_raw_line_indices),
                decode_work=1 if self.is_promoted else WORDS_PER_LINE,
                write_amplification=0,
                compare_and_swap_success=False,
            )
        outcome = self.point_write_word(logical_index, new_value)
        return WordUpdateOutcome(
            path=outcome.path,
            changed=outcome.changed,
            read_back_word=outcome.read_back_word,
            bytes_touched=outcome.bytes_touched,
            metadata_bytes=outcome.metadata_bytes,
            decode_work=outcome.decode_work,
            write_amplification=outcome.write_amplification,
            compare_and_swap_success=True,
        )

    def _read_compressed(self, offset: int, length: int) -> bytes:
        target_end = offset + length
        out = bytearray()
        line_region = len(self._encoding.line_payloads) * LINE_SIZE
        cursor = offset
        while cursor < target_end:
            if cursor < line_region:
                line_index = cursor // LINE_SIZE
                line_offset = cursor % LINE_SIZE
                line_bytes = self._decode_line(line_index)
                take = min(target_end - cursor, LINE_SIZE - line_offset)
                out.extend(line_bytes[line_offset: line_offset + take])
                cursor += take
                continue
            tail_offset = cursor - line_region
            take = min(target_end - cursor, len(self._encoding.tail) - tail_offset)
            out.extend(self._encoding.tail[tail_offset: tail_offset + take])
            cursor += take
        return bytes(out)

    def _write_compressed(self, offset: int, data: bytes) -> None:
        line_region = len(self._encoding.line_payloads) * LINE_SIZE
        if (
            len(data) == 8
            and offset % 8 == 0
            and offset < line_region
            and offset + len(data) <= line_region
        ):
            self.point_write_word(
                logical_index=offset // 8,
                value=int.from_bytes(data, byteorder="little", signed=False),
            )
            return
        updated_page = replace_range(self._decompress_compressed(), offset, data)
        encoding = encode_irregular_lines_v3(
            updated_page,
            spill_slack_bytes=self._spill_slack_bytes,
            max_spill_lines=self._max_spill_lines,
            max_inline_raw_lines=self._max_inline_raw_lines,
            allow_write_local_tail_mode=(
                self._allow_write_local_tail_mode or self._allow_write_local_tail_update_mode
            ),
            allow_write_local_tail_update_mode=self._allow_write_local_tail_update_mode,
            format_name=self._format_name,
        )
        if encoding is None:
            self._promote_to_raw(updated_page)
            self._record_write_amplification(self._original_size)
            return
        self._encoding = encoding
        self._record_write_amplification(encoding.stored_size)

    def _stats_compressed(self) -> CompressionStats:
        return CompressionStats(
            format_name=self._format_name,
            original_size=self._original_size,
            stored_size=self._encoding.stored_size,
            metadata_bytes=self._encoding.metadata_bytes,
            random_access_cost=2,
            write_amplification=self._write_amplification,
            promoted_to_raw=False,
            notes={
                "slot_size": self._encoding.slot_size,
                "line_count": len(self._encoding.line_payloads),
                "spill_line_used_count": len(self._encoding.spill_line_indices),
                "inline_raw_line_used_count": len(self._encoding.inline_raw_line_indices),
                "tail_bytes": len(self._encoding.tail),
                "spill_slack_bytes": self._encoding.spill_slack_bytes,
                "max_spill_lines": self._encoding.max_spill_lines,
                "max_inline_raw_lines": self._encoding.max_inline_raw_lines,
                "write_local_tail_mode": int(self._encoding.allow_write_local_tail_mode),
                "write_local_tail_update_mode": int(self._encoding.allow_write_local_tail_update_mode),
            },
        )

    def _decompress_compressed(self) -> bytes:
        out = bytearray()
        for line_index in range(len(self._encoding.line_payloads)):
            out.extend(self._decode_line(line_index))
        out.extend(self._encoding.tail)
        return bytes(out)


class IrregularLineV3Format(PageFormat):
    name = "IRREGULAR_LINE_V3"

    def __init__(
        self,
        *,
        spill_slack_bytes: int = DEFAULT_SPILL_SLACK_BYTES,
        max_spill_lines: int = DEFAULT_MAX_SPILL_LINES,
        max_inline_raw_lines: int = DEFAULT_MAX_INLINE_RAW_LINES,
        allow_write_local_tail_mode: bool = False,
        allow_write_local_tail_update_mode: bool = False,
        format_name: str = "IRREGULAR_LINE_V3",
    ):
        self._spill_slack_bytes = spill_slack_bytes
        self._max_spill_lines = max_spill_lines
        self._max_inline_raw_lines = max_inline_raw_lines
        self._allow_write_local_tail_mode = allow_write_local_tail_mode
        self._allow_write_local_tail_update_mode = allow_write_local_tail_update_mode
        self._format_name = format_name

    def compress(self, page_bytes: bytes) -> IrregularLineV3Page:
        return IrregularLineV3Page(
            page_bytes,
            encode_irregular_lines_v3(
                page_bytes,
                spill_slack_bytes=self._spill_slack_bytes,
                max_spill_lines=self._max_spill_lines,
                max_inline_raw_lines=self._max_inline_raw_lines,
                allow_write_local_tail_mode=self._allow_write_local_tail_mode,
                allow_write_local_tail_update_mode=self._allow_write_local_tail_update_mode,
                format_name=self._format_name,
            ),
            spill_slack_bytes=self._spill_slack_bytes,
            max_spill_lines=self._max_spill_lines,
            max_inline_raw_lines=self._max_inline_raw_lines,
            allow_write_local_tail_mode=self._allow_write_local_tail_mode,
            allow_write_local_tail_update_mode=self._allow_write_local_tail_update_mode,
            format_name=self._format_name,
        )
