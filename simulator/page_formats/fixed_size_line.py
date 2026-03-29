from __future__ import annotations

from dataclasses import dataclass
from typing import List

from .base import CompressionStats, PageFormat, PromotablePage, WordUpdateOutcome, replace_range


LINE_SIZE = 64
LINE_WORD_SIZE = 8
WORDS_PER_LINE = LINE_SIZE // LINE_WORD_SIZE
LINE_MODE_BYTES = 1
HEADER_BYTES = 16
LINE_DELTA_BYTES = (0, 1, 2, 4)


@dataclass
class FixedSizeLineEncoding:
    slot_size: int
    line_modes: List[int]
    slots: List[bytes]
    tail: bytes
    stored_size: int
    metadata_bytes: int


def _signed_bounds(byte_width: int) -> tuple[int, int]:
    bits = byte_width * 8
    return -(1 << (bits - 1)), (1 << (bits - 1)) - 1


def _encode_line(line: bytes) -> tuple[int, bytes] | None:
    words = [
        int.from_bytes(line[idx: idx + LINE_WORD_SIZE], byteorder="little", signed=False)
        for idx in range(0, len(line), LINE_WORD_SIZE)
    ]
    base = min(words)
    deltas = [word - base for word in words]
    if all(delta == 0 for delta in deltas):
        return 0, int(base).to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False)
    for delta_size in LINE_DELTA_BYTES[1:]:
        lo, hi = _signed_bounds(delta_size)
        if all(lo <= delta <= hi for delta in deltas):
            payload = bytearray(int(base).to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False))
            for delta in deltas:
                payload.extend(int(delta).to_bytes(delta_size, byteorder="little", signed=True))
            return delta_size, bytes(payload)
    return None


def encode_fixed_size_lines(page_bytes: bytes) -> FixedSizeLineEncoding | None:
    line_region = len(page_bytes) - (len(page_bytes) % LINE_SIZE)
    tail = page_bytes[line_region:]
    line_payloads: List[tuple[int, bytes]] = []
    slot_candidates: set[int] = set()
    for idx in range(0, line_region, LINE_SIZE):
        encoded = _encode_line(page_bytes[idx: idx + LINE_SIZE])
        if encoded is None:
            return None
        line_payloads.append(encoded)
        slot_candidates.add(len(encoded[1]))
    best: FixedSizeLineEncoding | None = None
    for slot_size in sorted(slot_candidates):
        if any(len(payload) > slot_size for _, payload in line_payloads):
            continue
        slots = [payload.ljust(slot_size, b"\x00") for _, payload in line_payloads]
        metadata_bytes = HEADER_BYTES + len(slots) * LINE_MODE_BYTES
        stored_size = metadata_bytes + len(slots) * slot_size + len(tail)
        candidate = FixedSizeLineEncoding(
            slot_size=slot_size,
            line_modes=[mode for mode, _ in line_payloads],
            slots=slots,
            tail=tail,
            stored_size=stored_size,
            metadata_bytes=metadata_bytes,
        )
        if best is None or candidate.stored_size < best.stored_size:
            best = candidate
    if best is None or best.stored_size >= len(page_bytes):
        return None
    return best


class FixedSizeLinePage(PromotablePage):
    def __init__(self, original: bytes, encoding: FixedSizeLineEncoding | None):
        super().__init__(original, "FIXED_SIZE_LINE")
        self._encoding = encoding
        if encoding is None:
            self._promote_to_raw(original)

    def _decode_line(self, line_index: int) -> bytes:
        mode = self._encoding.line_modes[line_index]
        slot = self._encoding.slots[line_index]
        base = int.from_bytes(slot[:LINE_WORD_SIZE], byteorder="little", signed=False)
        if mode == 0:
            word = int(base).to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False)
            return word * WORDS_PER_LINE
        out = bytearray()
        delta_data = slot[LINE_WORD_SIZE: LINE_WORD_SIZE + mode * WORDS_PER_LINE]
        for idx in range(0, len(delta_data), mode):
            delta = int.from_bytes(delta_data[idx: idx + mode], byteorder="little", signed=True)
            word = int(base + delta).to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False)
            out.extend(word)
        return bytes(out)

    def _line_count(self) -> int:
        return len(self._encoding.slots)

    def _word_count(self) -> int:
        return self._line_count() * WORDS_PER_LINE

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
        encoding = encode_fixed_size_lines(updated_page)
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
        if next_value == current:
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=HEADER_BYTES + LINE_MODE_BYTES + self._encoding.slot_size,
                metadata_bytes=HEADER_BYTES + LINE_MODE_BYTES,
                decode_work=WORDS_PER_LINE,
                write_amplification=0,
            )

        line_words = [
            int.from_bytes(line_bytes, byteorder="little", signed=False)
            for line_bytes in (
                self._decode_line(line_index)[idx: idx + LINE_WORD_SIZE]
                for idx in range(0, LINE_SIZE, LINE_WORD_SIZE)
            )
        ]
        line_words[word_index] = next_value
        updated_line = b"".join(
            int(word & ((1 << 64) - 1)).to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False)
            for word in line_words
        )
        encoded_line = _encode_line(updated_line)
        if encoded_line is not None and len(encoded_line[1]) <= self._encoding.slot_size:
            mode, payload = encoded_line
            mode_changed = mode != self._encoding.line_modes[line_index]
            self._encoding.line_modes[line_index] = mode
            self._encoding.slots[line_index] = payload.ljust(self._encoding.slot_size, b"\x00")
            rewritten = self._encoding.slot_size + (LINE_MODE_BYTES if mode_changed else 0)
            self._record_write_amplification(rewritten)
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=True,
                read_back_word=next_value,
                bytes_touched=HEADER_BYTES + LINE_MODE_BYTES + self._encoding.slot_size,
                metadata_bytes=HEADER_BYTES + LINE_MODE_BYTES,
                decode_work=WORDS_PER_LINE,
                write_amplification=rewritten,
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
            int.from_bytes(self._promoted_data[logical_index * 8: logical_index * 8 + 8], byteorder="little", signed=False)
            if self.is_promoted
            else self._read_word_value(logical_index)
        )
        next_value = (current + (delta & ((1 << 64) - 1))) & ((1 << 64) - 1)
        return self.point_write_word(logical_index, next_value)

    def compare_and_swap_word(self, logical_index: int, expected: int, new_value: int) -> WordUpdateOutcome:
        current = (
            int.from_bytes(self._promoted_data[logical_index * 8: logical_index * 8 + 8], byteorder="little", signed=False)
            if self.is_promoted
            else self._read_word_value(logical_index)
        )
        if current != (expected & ((1 << 64) - 1)):
            return WordUpdateOutcome(
                path="RAW_FALLBACK" if self.is_promoted else "DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=8 if self.is_promoted else HEADER_BYTES + LINE_MODE_BYTES + self._encoding.slot_size,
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
        line_region = len(self._encoding.slots) * LINE_SIZE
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
        line_region = len(self._encoding.slots) * LINE_SIZE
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
        encoding = encode_fixed_size_lines(updated_page)
        if encoding is None:
            self._promote_to_raw(updated_page)
            self._record_write_amplification(self._original_size)
            return
        self._encoding = encoding
        self._record_write_amplification(encoding.stored_size)

    def _stats_compressed(self) -> CompressionStats:
        return CompressionStats(
            format_name="FIXED_SIZE_LINE",
            original_size=self._original_size,
            stored_size=self._encoding.stored_size,
            metadata_bytes=self._encoding.metadata_bytes,
            random_access_cost=2,
            write_amplification=self._write_amplification,
            promoted_to_raw=False,
            notes={
                "slot_size": self._encoding.slot_size,
                "line_count": len(self._encoding.slots),
                "tail_bytes": len(self._encoding.tail),
            },
        )

    def _decompress_compressed(self) -> bytes:
        out = bytearray()
        for line_index in range(len(self._encoding.slots)):
            out.extend(self._decode_line(line_index))
        out.extend(self._encoding.tail)
        return bytes(out)


class FixedSizeLineFormat(PageFormat):
    name = "FIXED_SIZE_LINE"

    def compress(self, page_bytes: bytes) -> FixedSizeLinePage:
        return FixedSizeLinePage(page_bytes, encode_fixed_size_lines(page_bytes))
