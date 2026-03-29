from __future__ import annotations

from .base import CompressedPage, CompressionStats, PageFormat, WordUpdateOutcome, validate_slice


UINT64_MASK = (1 << 64) - 1


class RawPage(CompressedPage):
    def __init__(self, page_bytes: bytes):
        super().__init__(page_bytes)
        self._data = bytearray(page_bytes)
        self._writes = 0

    def read(self, offset: int, length: int) -> bytes:
        validate_slice(self._original_size, offset, length)
        return bytes(self._data[offset: offset + length])

    def write(self, offset: int, data: bytes) -> None:
        validate_slice(self._original_size, offset, len(data))
        self._writes += len(data)
        self._data[offset: offset + len(data)] = data

    def _read_word64(self, logical_index: int) -> int:
        offset = logical_index * 8
        validate_slice(self._original_size, offset, 8)
        return int.from_bytes(self._data[offset: offset + 8], byteorder="little", signed=False)

    def point_write_word(self, logical_index: int, value: int) -> WordUpdateOutcome:
        current = self._read_word64(logical_index)
        next_value = value & UINT64_MASK
        changed = next_value != current
        if changed:
            self.write(logical_index * 8, next_value.to_bytes(8, byteorder="little", signed=False))
        return WordUpdateOutcome(
            path="RAW_FALLBACK",
            changed=changed,
            read_back_word=next_value,
            bytes_touched=8,
            metadata_bytes=0,
            decode_work=1,
            write_amplification=0 if not changed else 8,
        )

    def point_increment_word(self, logical_index: int, delta: int) -> WordUpdateOutcome:
        current = self._read_word64(logical_index)
        next_value = (current + (delta & UINT64_MASK)) & UINT64_MASK
        return self.point_write_word(logical_index, next_value)

    def compare_and_swap_word(self, logical_index: int, expected: int, new_value: int) -> WordUpdateOutcome:
        current = self._read_word64(logical_index)
        expected_value = expected & UINT64_MASK
        if current != expected_value:
            return WordUpdateOutcome(
                path="RAW_FALLBACK",
                changed=False,
                read_back_word=current,
                bytes_touched=8,
                metadata_bytes=0,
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

    def stats(self) -> CompressionStats:
        return CompressionStats(
            format_name="RAW",
            original_size=self._original_size,
            stored_size=len(self._data),
            metadata_bytes=0,
            random_access_cost=1,
            write_amplification=self._writes,
            promoted_to_raw=False,
        )

    def decompress(self) -> bytes:
        return bytes(self._data)


class RawFormat(PageFormat):
    name = "RAW"

    def compress(self, page_bytes: bytes) -> RawPage:
        return RawPage(page_bytes)
