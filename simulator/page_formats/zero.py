from __future__ import annotations

from .base import CompressionStats, PageFormat, PromotablePage, replace_range


class ZeroPage(PromotablePage):
    def __init__(self, original: bytes):
        super().__init__(original, "ZERO")

    def _read_compressed(self, offset: int, length: int) -> bytes:
        return bytes(length)

    def _write_compressed(self, offset: int, data: bytes) -> None:
        if any(b != 0 for b in data):
            self._promote_to_raw(replace_range(bytes(self._original_size), offset, data))
            self._record_write_amplification(self._original_size)
            return
        self._record_write_amplification(len(data))

    def _stats_compressed(self) -> CompressionStats:
        return CompressionStats(
            format_name="ZERO",
            original_size=self._original_size,
            stored_size=8,  # header-like placeholder
            metadata_bytes=8,
            random_access_cost=1,
            write_amplification=self._write_amplification,
            promoted_to_raw=False,
        )

    def _decompress_compressed(self) -> bytes:
        return bytes(self._original_size)


class ZeroFormat(PageFormat):
    name = "ZERO"

    def compress(self, page_bytes: bytes) -> ZeroPage:
        page = ZeroPage(page_bytes)
        if any(b != 0 for b in page_bytes):
            page._promote_to_raw(page_bytes)
        return page
