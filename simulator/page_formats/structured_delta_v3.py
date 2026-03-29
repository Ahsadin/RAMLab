from __future__ import annotations

from dataclasses import dataclass
from math import ceil

from .base import CompressionStats, PageFormat, PromotablePage, WordUpdateOutcome, replace_range


WORD_SIZE = 8
DELTA_BYTES = (1, 2, 4)
HEADER_BYTES = 16
BASE_EXCEPTION_BYTES = 8
WIDE_DELTA_EXTRA_BYTES = 6
DEFAULT_MAX_WIDE_DELTA_SLOTS = 3


@dataclass
class StructuredDeltaV3Encoding:
    word_size: int
    base: int
    delta_size: int
    deltas: list[int]
    tail: bytes
    base_exception_index: int | None
    base_exception_value: int | None
    wide_delta_indices: tuple[int, ...]
    wide_delta_values: tuple[int, ...]
    max_wide_delta_slots: int
    format_name: str
    stored_size: int

    @property
    def wide_delta_size(self) -> int:
        return self.delta_size + WIDE_DELTA_EXTRA_BYTES


@dataclass(frozen=True)
class StructuredDeltaV3DirectUpdate:
    encoding: StructuredDeltaV3Encoding
    bytes_touched: int
    write_amplification: int


def _signed_bounds(byte_width: int) -> tuple[int, int]:
    bits = byte_width * 8
    return -(1 << (bits - 1)), (1 << (bits - 1)) - 1


def _stored_size(
    word_count: int,
    delta_size: int,
    tail_size: int,
    *,
    has_exception: bool,
    wide_delta_count: int,
) -> int:
    return (
        HEADER_BYTES
        + (word_count * delta_size)
        + tail_size
        + (BASE_EXCEPTION_BYTES if has_exception else 0)
        + (wide_delta_count * WIDE_DELTA_EXTRA_BYTES)
    )


def _build_encoding_for_base(
    words: list[int],
    tail: bytes,
    *,
    base: int,
    delta_size: int,
    base_exception_index: int | None,
    base_exception_value: int | None,
    max_wide_delta_slots: int,
    format_name: str,
) -> StructuredDeltaV3Encoding | None:
    regular_lo, regular_hi = _signed_bounds(delta_size)
    wide_lo, wide_hi = _signed_bounds(delta_size + WIDE_DELTA_EXTRA_BYTES)

    deltas: list[int] = []
    wide_delta_indices: list[int] = []
    wide_delta_values: list[int] = []

    for index, word in enumerate(words):
        if base_exception_index is not None and index == base_exception_index:
            deltas.append(0)
            continue
        delta = word - base
        if delta < 0:
            return None
        if regular_lo <= delta <= regular_hi:
            deltas.append(delta)
            continue
        if not (wide_lo <= delta <= wide_hi):
            return None
        if len(wide_delta_indices) >= max_wide_delta_slots:
            return None
        wide_delta_indices.append(index)
        wide_delta_values.append(delta)
        deltas.append(0)

    stored_size = _stored_size(
        len(words),
        delta_size,
        len(tail),
        has_exception=base_exception_index is not None,
        wide_delta_count=len(wide_delta_indices),
    )
    return StructuredDeltaV3Encoding(
        word_size=WORD_SIZE,
        base=base,
        delta_size=delta_size,
        deltas=deltas,
        tail=tail,
        base_exception_index=base_exception_index,
        base_exception_value=base_exception_value,
        wide_delta_indices=tuple(wide_delta_indices),
        wide_delta_values=tuple(wide_delta_values),
        max_wide_delta_slots=max_wide_delta_slots,
        format_name=format_name,
        stored_size=stored_size,
    )


def encode_structured_delta_v3(
    page_bytes: bytes,
    *,
    max_wide_delta_slots: int = DEFAULT_MAX_WIDE_DELTA_SLOTS,
    format_name: str = "STRUCTURED_DELTA_V3",
) -> StructuredDeltaV3Encoding | None:
    word_region = len(page_bytes) - (len(page_bytes) % WORD_SIZE)
    if word_region == 0:
        return None
    tail = page_bytes[word_region:]
    words = [
        int.from_bytes(page_bytes[offset: offset + WORD_SIZE], byteorder="little", signed=False)
        for offset in range(0, word_region, WORD_SIZE)
    ]
    if not words:
        return None

    minimum = min(words)
    minimum_indices = [index for index, word in enumerate(words) if word == minimum]
    second_minimum = min((word for word in words if word != minimum), default=None)
    base_cases = [(minimum, None, None)]
    if len(minimum_indices) == 1 and second_minimum is not None:
        base_cases.append((second_minimum, minimum_indices[0], minimum))

    best: StructuredDeltaV3Encoding | None = None
    for base, base_exception_index, base_exception_value in base_cases:
        for delta_size in DELTA_BYTES:
            candidate = _build_encoding_for_base(
                words,
                tail,
                base=base,
                delta_size=delta_size,
                base_exception_index=base_exception_index,
                base_exception_value=base_exception_value,
                max_wide_delta_slots=max_wide_delta_slots,
                format_name=format_name,
            )
            if candidate is None or candidate.stored_size >= len(page_bytes):
                continue
            if best is None or (
                candidate.stored_size,
                candidate.delta_size,
                int(candidate.base_exception_index is not None),
                len(candidate.wide_delta_indices),
                candidate.base,
            ) < (
                best.stored_size,
                best.delta_size,
                int(best.base_exception_index is not None),
                len(best.wide_delta_indices),
                best.base,
            ):
                best = candidate
    return best


def _decode_word_value(encoding: StructuredDeltaV3Encoding, index: int) -> int:
    mask = (1 << (encoding.word_size * 8)) - 1
    if encoding.base_exception_index == index and encoding.base_exception_value is not None:
        return encoding.base_exception_value & mask
    for wide_index, wide_value in zip(encoding.wide_delta_indices, encoding.wide_delta_values):
        if wide_index == index:
            return (encoding.base + wide_value) & mask
    return (encoding.base + encoding.deltas[index]) & mask


def try_direct_update(
    encoding: StructuredDeltaV3Encoding,
    *,
    original_size: int,
    logical_index: int,
    value: int,
) -> StructuredDeltaV3DirectUpdate | None:
    if logical_index < 0 or logical_index >= len(encoding.deltas):
        raise IndexError(f"logical word index {logical_index} is out of range for {len(encoding.deltas)} words")

    next_value = value & ((1 << (encoding.word_size * 8)) - 1)
    current_value = _decode_word_value(encoding, logical_index)
    if next_value == current_value:
        return StructuredDeltaV3DirectUpdate(
            encoding=encoding,
            bytes_touched=HEADER_BYTES + encoding.delta_size,
            write_amplification=0,
        )

    deltas = list(encoding.deltas)
    base_exception_index = encoding.base_exception_index
    base_exception_value = encoding.base_exception_value
    wide_delta_map = {
        wide_index: wide_value
        for wide_index, wide_value in zip(encoding.wide_delta_indices, encoding.wide_delta_values)
    }
    regular_lo, regular_hi = _signed_bounds(encoding.delta_size)
    wide_lo, wide_hi = _signed_bounds(encoding.wide_delta_size)
    payload_bytes = encoding.delta_size

    def release_redundant_slots() -> None:
        nonlocal base_exception_index
        nonlocal base_exception_value
        if base_exception_index is not None and base_exception_index != logical_index and base_exception_value is not None:
            if base_exception_value >= encoding.base:
                recovered_delta = base_exception_value - encoding.base
                if regular_lo <= recovered_delta <= regular_hi:
                    deltas[base_exception_index] = recovered_delta
                    base_exception_index = None
                    base_exception_value = None
        for wide_index, wide_value in list(wide_delta_map.items()):
            if wide_index == logical_index:
                continue
            if regular_lo <= wide_value <= regular_hi:
                deltas[wide_index] = wide_value
                del wide_delta_map[wide_index]

    release_redundant_slots()

    if base_exception_index == logical_index:
        base_exception_index = None
        base_exception_value = None
        payload_bytes += BASE_EXCEPTION_BYTES
    if logical_index in wide_delta_map:
        del wide_delta_map[logical_index]
        payload_bytes += WIDE_DELTA_EXTRA_BYTES

    if next_value < encoding.base:
        if base_exception_index is not None:
            return None
        base_exception_index = logical_index
        base_exception_value = next_value
        deltas[logical_index] = 0
        payload_bytes += BASE_EXCEPTION_BYTES
    else:
        next_delta = next_value - encoding.base
        if regular_lo <= next_delta <= regular_hi:
            deltas[logical_index] = next_delta
        else:
            if not (wide_lo <= next_delta <= wide_hi):
                return None
            if len(wide_delta_map) >= encoding.max_wide_delta_slots:
                return None
            wide_delta_map[logical_index] = next_delta
            deltas[logical_index] = 0
            payload_bytes += WIDE_DELTA_EXTRA_BYTES

    wide_delta_pairs = sorted(wide_delta_map.items())
    stored_size = _stored_size(
        len(deltas),
        encoding.delta_size,
        len(encoding.tail),
        has_exception=base_exception_index is not None,
        wide_delta_count=len(wide_delta_pairs),
    )
    if stored_size >= original_size:
        return None

    return StructuredDeltaV3DirectUpdate(
        encoding=StructuredDeltaV3Encoding(
            word_size=encoding.word_size,
            base=encoding.base,
            delta_size=encoding.delta_size,
            deltas=deltas,
            tail=encoding.tail,
            base_exception_index=base_exception_index,
            base_exception_value=base_exception_value,
            wide_delta_indices=tuple(index for index, _ in wide_delta_pairs),
            wide_delta_values=tuple(delta for _, delta in wide_delta_pairs),
            max_wide_delta_slots=encoding.max_wide_delta_slots,
            format_name=encoding.format_name,
            stored_size=stored_size,
        ),
        bytes_touched=HEADER_BYTES + payload_bytes,
        write_amplification=payload_bytes,
    )


class StructuredDeltaV3Page(PromotablePage):
    def __init__(
        self,
        original: bytes,
        encoding: StructuredDeltaV3Encoding | None,
        *,
        max_wide_delta_slots: int,
        format_name: str,
    ):
        super().__init__(original, format_name)
        self._encoding = encoding
        self._max_wide_delta_slots = max_wide_delta_slots
        if encoding is None:
            self._promote_to_raw(original)

    def _word_count(self) -> int:
        return len(self._encoding.deltas)

    def _decode_word_value(self, index: int) -> int:
        return _decode_word_value(self._encoding, index)

    def _decode_word_bytes(self, index: int) -> bytes:
        return int(self._decode_word_value(index)).to_bytes(self._encoding.word_size, byteorder="little", signed=False)

    def _rewrite_page(self, updated_page: bytes) -> WordUpdateOutcome:
        initial_stats = self._stats_compressed()
        encoding = encode_structured_delta_v3(
            updated_page,
            max_wide_delta_slots=self._max_wide_delta_slots,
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
                decode_work=self._original_size // WORD_SIZE,
                write_amplification=self._original_size,
            )
        self._encoding = encoding
        self._record_write_amplification(encoding.stored_size)
        return WordUpdateOutcome(
            path="FULL_RECOMPRESS",
            changed=True,
            read_back_word=0,
            bytes_touched=initial_stats.stored_size + encoding.stored_size,
            metadata_bytes=initial_stats.metadata_bytes + HEADER_BYTES,
            decode_work=self._original_size // WORD_SIZE,
            write_amplification=encoding.stored_size,
        )

    def _raw_update_word(self, logical_index: int, value: int) -> WordUpdateOutcome:
        offset = logical_index * WORD_SIZE
        current = int.from_bytes(self._promoted_data[offset: offset + WORD_SIZE], byteorder="little", signed=False)
        next_value = value & ((1 << (WORD_SIZE * 8)) - 1)
        changed = next_value != current
        if changed:
            self._promoted_data[offset: offset + WORD_SIZE] = next_value.to_bytes(
                WORD_SIZE,
                byteorder="little",
                signed=False,
            )
            self._record_write_amplification(WORD_SIZE)
        return WordUpdateOutcome(
            path="RAW_FALLBACK",
            changed=changed,
            read_back_word=next_value if changed else current,
            bytes_touched=WORD_SIZE,
            metadata_bytes=0,
            decode_work=1,
            write_amplification=0 if not changed else WORD_SIZE,
        )

    def point_write_word(self, logical_index: int, value: int) -> WordUpdateOutcome:
        if self.is_promoted:
            return self._raw_update_word(logical_index, value)
        current_value = self._decode_word_value(logical_index)
        next_value = value & ((1 << (WORD_SIZE * 8)) - 1)
        direct_update = try_direct_update(
            self._encoding,
            original_size=self._original_size,
            logical_index=logical_index,
            value=next_value,
        )
        if direct_update is not None:
            self._encoding = direct_update.encoding
            self._record_write_amplification(direct_update.write_amplification)
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=next_value != current_value,
                read_back_word=next_value,
                bytes_touched=direct_update.bytes_touched,
                metadata_bytes=HEADER_BYTES,
                decode_work=1,
                write_amplification=direct_update.write_amplification,
            )

        updated_page = replace_range(
            self._decompress_compressed(),
            logical_index * WORD_SIZE,
            next_value.to_bytes(WORD_SIZE, byteorder="little", signed=False),
        )
        outcome = self._rewrite_page(updated_page)
        outcome.read_back_word = next_value
        return outcome

    def point_increment_word(self, logical_index: int, delta: int) -> WordUpdateOutcome:
        current = (
            int.from_bytes(
                self._promoted_data[logical_index * WORD_SIZE: logical_index * WORD_SIZE + WORD_SIZE],
                byteorder="little",
                signed=False,
            )
            if self.is_promoted
            else self._decode_word_value(logical_index)
        )
        next_value = (current + (delta & ((1 << (WORD_SIZE * 8)) - 1))) & ((1 << (WORD_SIZE * 8)) - 1)
        return self.point_write_word(logical_index, next_value)

    def compare_and_swap_word(self, logical_index: int, expected: int, new_value: int) -> WordUpdateOutcome:
        current = (
            int.from_bytes(
                self._promoted_data[logical_index * WORD_SIZE: logical_index * WORD_SIZE + WORD_SIZE],
                byteorder="little",
                signed=False,
            )
            if self.is_promoted
            else self._decode_word_value(logical_index)
        )
        if current != (expected & ((1 << (WORD_SIZE * 8)) - 1)):
            return WordUpdateOutcome(
                path="RAW_FALLBACK" if self.is_promoted else "DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=WORD_SIZE if self.is_promoted else HEADER_BYTES + self._encoding.delta_size,
                metadata_bytes=0 if self.is_promoted else HEADER_BYTES,
                decode_work=1,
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
        cursor = offset
        word_region = len(self._encoding.deltas) * self._encoding.word_size
        out = bytearray()
        while cursor < target_end:
            if cursor < word_region:
                word_index = cursor // self._encoding.word_size
                word_offset = cursor % self._encoding.word_size
                word_bytes = self._decode_word_bytes(word_index)
                take = min(target_end - cursor, self._encoding.word_size - word_offset)
                out.extend(word_bytes[word_offset: word_offset + take])
                cursor += take
                continue
            tail_offset = cursor - word_region
            take = min(target_end - cursor, len(self._encoding.tail) - tail_offset)
            out.extend(self._encoding.tail[tail_offset: tail_offset + take])
            cursor += take
        return bytes(out)

    def _write_compressed(self, offset: int, data: bytes) -> None:
        word_region = len(self._encoding.deltas) * self._encoding.word_size
        if (
            len(data) == WORD_SIZE
            and offset % WORD_SIZE == 0
            and offset < word_region
            and offset + len(data) <= word_region
        ):
            self.point_write_word(
                logical_index=offset // WORD_SIZE,
                value=int.from_bytes(data, byteorder="little", signed=False),
            )
            return
        updated_page = replace_range(self._decompress_compressed(), offset, data)
        encoding = encode_structured_delta_v3(
            updated_page,
            max_wide_delta_slots=self._max_wide_delta_slots,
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
            metadata_bytes=HEADER_BYTES,
            random_access_cost=1 + ceil(64 / self._encoding.word_size),
            write_amplification=self._write_amplification,
            promoted_to_raw=False,
            notes={
                "delta_size": self._encoding.delta_size,
                "tail_bytes": len(self._encoding.tail),
                "base_exception_used": int(self._encoding.base_exception_index is not None),
                "wide_delta_used_count": len(self._encoding.wide_delta_indices),
                "max_wide_delta_slots": self._max_wide_delta_slots,
            },
        )

    def _decompress_compressed(self) -> bytes:
        out = bytearray()
        for index in range(len(self._encoding.deltas)):
            out.extend(self._decode_word_bytes(index))
        out.extend(self._encoding.tail)
        return bytes(out)


class StructuredDeltaV3Format(PageFormat):
    name = "STRUCTURED_DELTA_V3"

    def __init__(
        self,
        *,
        max_wide_delta_slots: int = DEFAULT_MAX_WIDE_DELTA_SLOTS,
        format_name: str | None = None,
    ):
        self.max_wide_delta_slots = max_wide_delta_slots
        self.name = format_name or f"STRUCTURED_DELTA_V3_SLOT{max_wide_delta_slots}"

    def compress(self, page_bytes: bytes) -> StructuredDeltaV3Page:
        return StructuredDeltaV3Page(
            page_bytes,
            encode_structured_delta_v3(
                page_bytes,
                max_wide_delta_slots=self.max_wide_delta_slots,
                format_name=self.name,
            ),
            max_wide_delta_slots=self.max_wide_delta_slots,
            format_name=self.name,
        )
