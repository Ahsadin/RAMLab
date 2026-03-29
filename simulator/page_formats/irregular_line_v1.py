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


SPILL_SLACK_BYTES = 24
RAW_LINE_MODE = 255


@dataclass
class IrregularLineEncoding:
    slot_size: int
    line_modes: list[int]
    line_payloads: list[bytes]
    tail: bytes
    spill_line_index: int | None
    stored_size: int
    metadata_bytes: int


@dataclass(frozen=True)
class IrregularLineDirectUpdate:
    encoding: IrregularLineEncoding
    bytes_touched: int
    write_amplification: int


def _line_payload(line: bytes) -> tuple[int, bytes]:
    encoded = _encode_line(line)
    if encoded is None:
        return RAW_LINE_MODE, line
    return encoded


def _stored_size(slot_size: int, line_payloads: list[bytes], spill_line_index: int | None, tail_size: int) -> int:
    slot_bytes = 0
    for line_index, payload in enumerate(line_payloads):
        slot_bytes += len(payload) if spill_line_index == line_index else slot_size
    metadata_bytes = HEADER_BYTES + (len(line_payloads) * LINE_MODE_BYTES)
    return metadata_bytes + slot_bytes + tail_size


def encode_irregular_lines(page_bytes: bytes) -> IrregularLineEncoding | None:
    line_region = len(page_bytes) - (len(page_bytes) % LINE_SIZE)
    if line_region == 0:
        return None
    tail = page_bytes[line_region:]
    encoded_lines = [_line_payload(page_bytes[offset: offset + LINE_SIZE]) for offset in range(0, line_region, LINE_SIZE)]
    candidate_slot_sizes = {LINE_SIZE - SPILL_SLACK_BYTES}
    candidate_slot_sizes.update(
        len(payload)
        for mode, payload in encoded_lines
        if mode != RAW_LINE_MODE
    )

    best: IrregularLineEncoding | None = None
    for slot_size in sorted(candidate_slot_sizes):
        spill_line_index: int | None = None
        line_modes: list[int] = []
        line_payloads: list[bytes] = []
        valid = True
        for line_index, (mode, payload) in enumerate(encoded_lines):
            payload_length = len(payload)
            if payload_length <= slot_size and mode != RAW_LINE_MODE:
                line_modes.append(mode)
                line_payloads.append(payload)
                continue
            extra_needed = payload_length - slot_size
            if spill_line_index is not None or extra_needed > SPILL_SLACK_BYTES:
                valid = False
                break
            spill_line_index = line_index
            line_modes.append(mode)
            line_payloads.append(payload)
        if not valid:
            continue
        stored_size = _stored_size(slot_size, line_payloads, spill_line_index, len(tail))
        if stored_size >= len(page_bytes):
            continue
        candidate = IrregularLineEncoding(
            slot_size=slot_size,
            line_modes=line_modes,
            line_payloads=line_payloads,
            tail=tail,
            spill_line_index=spill_line_index,
            stored_size=stored_size,
            metadata_bytes=HEADER_BYTES + (len(line_payloads) * LINE_MODE_BYTES),
        )
        if best is None or (candidate.stored_size, candidate.slot_size) < (best.stored_size, best.slot_size):
            best = candidate
    return best


def try_direct_line_update(
    encoding: IrregularLineEncoding,
    *,
    original_size: int,
    line_index: int,
    updated_line: bytes,
) -> IrregularLineDirectUpdate | None:
    if line_index < 0 or line_index >= len(encoding.line_payloads):
        raise IndexError(f"line index {line_index} is out of range for {len(encoding.line_payloads)} lines")

    mode, payload = _line_payload(updated_line)
    if mode == encoding.line_modes[line_index] and payload == encoding.line_payloads[line_index]:
        current_slot_bytes = len(payload) if encoding.spill_line_index == line_index else encoding.slot_size
        return IrregularLineDirectUpdate(
            encoding=encoding,
            bytes_touched=HEADER_BYTES + LINE_MODE_BYTES + current_slot_bytes,
            write_amplification=0,
        )

    line_modes = list(encoding.line_modes)
    line_payloads = list(encoding.line_payloads)
    spill_line_index = encoding.spill_line_index
    payload_length = len(payload)

    if payload_length <= encoding.slot_size and mode != RAW_LINE_MODE:
        if spill_line_index == line_index:
            spill_line_index = None
        line_modes[line_index] = mode
        line_payloads[line_index] = payload
    else:
        extra_needed = payload_length - encoding.slot_size
        if extra_needed > SPILL_SLACK_BYTES:
            return None
        if spill_line_index is not None and spill_line_index != line_index:
            existing_spill_payload = line_payloads[spill_line_index]
            existing_spill_mode = line_modes[spill_line_index]
            if len(existing_spill_payload) > encoding.slot_size or existing_spill_mode == RAW_LINE_MODE:
                return None
            spill_line_index = None
        spill_line_index = line_index
        line_modes[line_index] = mode
        line_payloads[line_index] = payload

    stored_size = _stored_size(encoding.slot_size, line_payloads, spill_line_index, len(encoding.tail))
    if stored_size >= original_size:
        return None

    touched_slot_bytes = max(encoding.slot_size, payload_length)
    if encoding.spill_line_index not in {None, line_index} and spill_line_index == line_index:
        touched_slot_bytes += encoding.slot_size
    return IrregularLineDirectUpdate(
        encoding=IrregularLineEncoding(
            slot_size=encoding.slot_size,
            line_modes=line_modes,
            line_payloads=line_payloads,
            tail=encoding.tail,
            spill_line_index=spill_line_index,
            stored_size=stored_size,
            metadata_bytes=encoding.metadata_bytes,
        ),
        bytes_touched=HEADER_BYTES + LINE_MODE_BYTES + touched_slot_bytes,
        write_amplification=touched_slot_bytes,
    )


class IrregularLinePage(PromotablePage):
    def __init__(self, original: bytes, encoding: IrregularLineEncoding | None):
        super().__init__(original, "IRREGULAR_LINE_V1")
        self._encoding = encoding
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
        encoding = encode_irregular_lines(updated_page)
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
        current_slot_bytes = (
            len(self._encoding.line_payloads[line_index])
            if self._encoding.spill_line_index == line_index
            else self._encoding.slot_size
        )
        if next_value == current:
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=HEADER_BYTES + LINE_MODE_BYTES + current_slot_bytes,
                metadata_bytes=HEADER_BYTES + LINE_MODE_BYTES,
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
                metadata_bytes=HEADER_BYTES + LINE_MODE_BYTES,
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
        current_slot_bytes = (
            len(self._encoding.line_payloads[logical_index // WORDS_PER_LINE])
            if not self.is_promoted and self._encoding.spill_line_index == logical_index // WORDS_PER_LINE
            else (8 if self.is_promoted else self._encoding.slot_size)
        )
        if current != (expected & ((1 << 64) - 1)):
            return WordUpdateOutcome(
                path="RAW_FALLBACK" if self.is_promoted else "DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=(
                    8
                    if self.is_promoted
                    else HEADER_BYTES + LINE_MODE_BYTES + current_slot_bytes
                ),
                metadata_bytes=0 if self.is_promoted else HEADER_BYTES + LINE_MODE_BYTES,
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
        encoding = encode_irregular_lines(updated_page)
        if encoding is None:
            self._promote_to_raw(updated_page)
            self._record_write_amplification(self._original_size)
            return
        self._encoding = encoding
        self._record_write_amplification(encoding.stored_size)

    def _stats_compressed(self) -> CompressionStats:
        return CompressionStats(
            format_name="IRREGULAR_LINE_V1",
            original_size=self._original_size,
            stored_size=self._encoding.stored_size,
            metadata_bytes=self._encoding.metadata_bytes,
            random_access_cost=2,
            write_amplification=self._write_amplification,
            promoted_to_raw=False,
            notes={
                "slot_size": self._encoding.slot_size,
                "line_count": len(self._encoding.line_payloads),
                "spill_line_used": int(self._encoding.spill_line_index is not None),
                "tail_bytes": len(self._encoding.tail),
                "spill_slack_bytes": SPILL_SLACK_BYTES,
            },
        )

    def _decompress_compressed(self) -> bytes:
        out = bytearray()
        for line_index in range(len(self._encoding.line_payloads)):
            out.extend(self._decode_line(line_index))
        out.extend(self._encoding.tail)
        return bytes(out)


class IrregularLineFormat(PageFormat):
    name = "IRREGULAR_LINE_V1"

    def compress(self, page_bytes: bytes) -> IrregularLinePage:
        return IrregularLinePage(page_bytes, encode_irregular_lines(page_bytes))
