from __future__ import annotations

from typing import List, Tuple

from .base import CompressionStats, PageFormat, PromotablePage, replace_range


Run = Tuple[int, int]  # (value, run_length)


class SimpleRLEPage(PromotablePage):
    def __init__(self, original: bytes, runs: List[Run]):
        super().__init__(original, "RLE")
        self._runs = list(runs)

    def _read_compressed(self, offset: int, length: int) -> bytes:
        target_end = offset + length
        out = bytearray()
        pos = 0
        for value, run_len in self._runs:
            next_pos = pos + run_len
            if next_pos <= offset:
                pos = next_pos
                continue
            if pos >= target_end:
                break
            start = max(offset, pos)
            end = min(target_end, next_pos)
            out.extend(bytes([value]) * (end - start))
            pos = next_pos
        return bytes(out)

    def _write_compressed(self, offset: int, data: bytes) -> None:
        # Keep the baseline conservative: any real mutation promotes to RAW.
        self._promote_to_raw(replace_range(self._decompress_compressed(), offset, data))
        self._record_write_amplification(self._original_size)

    def _stats_compressed(self) -> CompressionStats:
        stored_size = len(self._runs) * 2 + 8
        return CompressionStats(
            format_name="RLE",
            original_size=self._original_size,
            stored_size=stored_size,
            metadata_bytes=8,
            random_access_cost=max(1, len(self._runs) // 8),
            write_amplification=self._write_amplification,
            promoted_to_raw=False,
            notes={"run_count": len(self._runs)},
        )

    def _decompress_compressed(self) -> bytes:
        out = bytearray()
        for value, run_len in self._runs:
            out.extend(bytes([value]) * run_len)
        return bytes(out)


class SimpleRLEFormat(PageFormat):
    name = "RLE"

    def compress(self, page_bytes: bytes) -> SimpleRLEPage:
        if not page_bytes:
            return SimpleRLEPage(page_bytes, [])
        runs: List[Run] = []
        current = page_bytes[0]
        run_len = 1
        for b in page_bytes[1:]:
            if b == current and run_len < 255:
                run_len += 1
            else:
                runs.append((current, run_len))
                current = b
                run_len = 1
        runs.append((current, run_len))
        stored_size = len(runs) * 2 + 8
        page = SimpleRLEPage(page_bytes, runs)
        if stored_size >= len(page_bytes):
            page._promote_to_raw(page_bytes)
        return page
