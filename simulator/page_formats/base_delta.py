from __future__ import annotations

from dataclasses import dataclass
from math import ceil
from typing import List

from .base import CompressionStats, PageFormat, PromotablePage, WordUpdateOutcome, replace_range


WORD_SIZES = (8,)
DELTA_BYTES = (1, 2, 4)
HEADER_BYTES = 16


@dataclass
class BaseDeltaEncoding:
    word_size: int
    base: int
    delta_size: int
    deltas: List[int]
    tail: bytes
    stored_size: int


def _signed_bounds(byte_width: int) -> tuple[int, int]:
    bits = byte_width * 8
    return -(1 << (bits - 1)), (1 << (bits - 1)) - 1


def encode_base_delta(page_bytes: bytes) -> BaseDeltaEncoding | None:
    best: BaseDeltaEncoding | None = None
    for word_size in WORD_SIZES:
        word_region = len(page_bytes) - (len(page_bytes) % word_size)
        if word_region == 0:
            continue
        tail = page_bytes[word_region:]
        words = [
            int.from_bytes(page_bytes[idx: idx + word_size], byteorder="little", signed=False)
            for idx in range(0, word_region, word_size)
        ]
        base = min(words)
        deltas = [word - base for word in words]
        for delta_size in DELTA_BYTES:
            lo, hi = _signed_bounds(delta_size)
            if all(lo <= delta <= hi for delta in deltas):
                stored_size = HEADER_BYTES + len(deltas) * delta_size + len(tail)
                candidate = BaseDeltaEncoding(
                    word_size=word_size,
                    base=base,
                    delta_size=delta_size,
                    deltas=deltas,
                    tail=tail,
                    stored_size=stored_size,
                )
                if best is None or candidate.stored_size < best.stored_size:
                    best = candidate
                break
    if best is None or best.stored_size >= len(page_bytes):
        return None
    return best


class BaseDeltaPage(PromotablePage):
    def __init__(self, original: bytes, encoding: BaseDeltaEncoding | None):
        super().__init__(original, "BASE_DELTA")
        self._encoding = encoding
        if encoding is None:
            self._promote_to_raw(original)

    def _decode_word(self, index: int) -> bytes:
        word = self._encoding.base + self._encoding.deltas[index]
        return int(word).to_bytes(self._encoding.word_size, byteorder="little", signed=False)

    def _decode_word_value(self, index: int) -> int:
        return (self._encoding.base + self._encoding.deltas[index]) & ((1 << (self._encoding.word_size * 8)) - 1)

    def _word_count(self) -> int:
        return len(self._encoding.deltas)

    def _rewrite_page(self, updated_page: bytes) -> WordUpdateOutcome:
        initial_stats = self._stats_compressed()
        encoding = encode_base_delta(updated_page)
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
            metadata_bytes=initial_stats.metadata_bytes + HEADER_BYTES,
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
        if self._encoding.word_size != 8 or self._encoding.tail:
            updated_page = replace_range(
                self._decompress_compressed(),
                logical_index * 8,
                int(value & ((1 << 64) - 1)).to_bytes(8, byteorder="little", signed=False),
            )
            outcome = self._rewrite_page(updated_page)
            outcome.read_back_word = value & ((1 << 64) - 1)
            return outcome

        if logical_index < 0 or logical_index >= self._word_count():
            raise IndexError(f"logical word index {logical_index} is out of range for {self._word_count()} words")

        current = self._decode_word_value(logical_index)
        next_value = value & ((1 << 64) - 1)
        if next_value == current:
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=HEADER_BYTES + self._encoding.delta_size,
                metadata_bytes=HEADER_BYTES,
                decode_work=1,
                write_amplification=0,
            )

        current_delta = self._encoding.deltas[logical_index]
        zero_count = sum(1 for delta in self._encoding.deltas if delta == 0)
        base_can_stay = next_value >= self._encoding.base and (
            current_delta != 0 or next_value == self._encoding.base or zero_count > 1
        )
        if base_can_stay:
            new_delta = next_value - self._encoding.base
            lo, hi = _signed_bounds(self._encoding.delta_size)
            if lo <= new_delta <= hi:
                self._encoding.deltas[logical_index] = new_delta
                self._record_write_amplification(self._encoding.delta_size)
                return WordUpdateOutcome(
                    path="DIRECT_COMPRESSED",
                    changed=True,
                    read_back_word=next_value,
                    bytes_touched=HEADER_BYTES + self._encoding.delta_size,
                    metadata_bytes=HEADER_BYTES,
                    decode_work=1,
                    write_amplification=self._encoding.delta_size,
                )

        updated_page = replace_range(
            self._decompress_compressed(),
            logical_index * 8,
            next_value.to_bytes(8, byteorder="little", signed=False),
        )
        outcome = self._rewrite_page(updated_page)
        outcome.read_back_word = next_value
        return outcome

    def point_increment_word(self, logical_index: int, delta: int) -> WordUpdateOutcome:
        if self.is_promoted:
            current = int.from_bytes(self._promoted_data[logical_index * 8: logical_index * 8 + 8], byteorder="little", signed=False)
        else:
            if logical_index < 0 or logical_index >= self._word_count():
                raise IndexError(f"logical word index {logical_index} is out of range for {self._word_count()} words")
            current = self._decode_word_value(logical_index)
        next_value = (current + (delta & ((1 << 64) - 1))) & ((1 << 64) - 1)
        return self.point_write_word(logical_index, next_value)

    def compare_and_swap_word(self, logical_index: int, expected: int, new_value: int) -> WordUpdateOutcome:
        if self.is_promoted:
            current = int.from_bytes(self._promoted_data[logical_index * 8: logical_index * 8 + 8], byteorder="little", signed=False)
        else:
            if logical_index < 0 or logical_index >= self._word_count():
                raise IndexError(f"logical word index {logical_index} is out of range for {self._word_count()} words")
            current = self._decode_word_value(logical_index)
        if current != (expected & ((1 << 64) - 1)):
            return WordUpdateOutcome(
                path="RAW_FALLBACK" if self.is_promoted else "DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=8 if self.is_promoted else HEADER_BYTES + self._encoding.delta_size,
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
        out = bytearray()
        word_region = len(self._encoding.deltas) * self._encoding.word_size
        cursor = offset
        while cursor < target_end:
            if cursor < word_region:
                word_index = cursor // self._encoding.word_size
                word_offset = cursor % self._encoding.word_size
                word_bytes = self._decode_word(word_index)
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
            len(data) == 8
            and offset % 8 == 0
            and offset < word_region
            and offset + len(data) <= word_region
        ):
            self.point_write_word(
                logical_index=offset // 8,
                value=int.from_bytes(data, byteorder="little", signed=False),
            )
            return
        updated_page = replace_range(self._decompress_compressed(), offset, data)
        encoding = encode_base_delta(updated_page)
        if encoding is None:
            self._promote_to_raw(updated_page)
            self._record_write_amplification(self._original_size)
            return
        self._encoding = encoding
        self._record_write_amplification(encoding.stored_size)

    def _stats_compressed(self) -> CompressionStats:
        return CompressionStats(
            format_name="BASE_DELTA",
            original_size=self._original_size,
            stored_size=self._encoding.stored_size,
            metadata_bytes=HEADER_BYTES,
            random_access_cost=1 + ceil(64 / self._encoding.word_size),
            write_amplification=self._write_amplification,
            promoted_to_raw=False,
            notes={
                "word_size": self._encoding.word_size,
                "delta_size": self._encoding.delta_size,
                "tail_bytes": len(self._encoding.tail),
            },
        )

    def _decompress_compressed(self) -> bytes:
        out = bytearray()
        for idx in range(len(self._encoding.deltas)):
            out.extend(self._decode_word(idx))
        out.extend(self._encoding.tail)
        return bytes(out)


class BaseDeltaFormat(PageFormat):
    name = "BASE_DELTA"

    def compress(self, page_bytes: bytes) -> BaseDeltaPage:
        return BaseDeltaPage(page_bytes, encode_base_delta(page_bytes))
