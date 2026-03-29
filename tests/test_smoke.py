from __future__ import annotations

import unittest

from benchmarks.synthetic.generate_pages import (
    PAGE_SIZE,
    delta_page,
    dictionary_page,
    line_delta_page,
    mixed_pages,
    random_page,
    zero_page,
)
from benchmarks.workload_runner.main import run
from simulator.page_formats.base_delta import BaseDeltaFormat
from simulator.page_formats.dictionary_tile import DictionaryTileFormat
from simulator.page_formats.fixed_size_line import FixedSizeLineFormat
from simulator.page_formats.raw import RawFormat
from simulator.page_formats.rle import SimpleRLEFormat
from simulator.page_formats.zero import ZeroFormat


class PageFormatSmokeTest(unittest.TestCase):
    def test_raw_roundtrip(self) -> None:
        page = bytes(range(256)) * (PAGE_SIZE // 256)
        obj = RawFormat().compress(page)
        self.assertEqual(obj.decompress(), page)
        self.assertEqual(obj.read(10, 4), page[10:14])

    def test_zero_roundtrip_and_promotion(self) -> None:
        page = zero_page()
        obj = ZeroFormat().compress(page)
        self.assertEqual(obj.decompress(), page)
        self.assertEqual(obj.read(7, 8), bytes(8))
        obj.write(0, b"\x01\x02")
        self.assertEqual(obj.decompress()[:2], b"\x01\x02")
        self.assertTrue(obj.stats().promoted_to_raw)

    def test_rle_roundtrip_and_write_falls_back(self) -> None:
        page = bytes([0]) * PAGE_SIZE
        obj = SimpleRLEFormat().compress(page)
        self.assertEqual(obj.decompress(), page)
        obj.write(100, b"\x03\x04")
        self.assertEqual(obj.read(100, 2), b"\x03\x04")
        self.assertTrue(obj.stats().promoted_to_raw)

    def test_base_delta_roundtrip(self) -> None:
        page = delta_page()
        obj = BaseDeltaFormat().compress(page)
        self.assertEqual(obj.decompress(), page)
        self.assertEqual(obj.read(64, 16), page[64:80])
        self.assertFalse(obj.stats().promoted_to_raw)

    def test_base_delta_aligned_word_write_uses_bounded_fast_path(self) -> None:
        page = delta_page()
        obj = BaseDeltaFormat().compress(page)
        logical_index = 10
        current = int.from_bytes(page[logical_index * 8: logical_index * 8 + 8], byteorder="little")
        updated = (current + 1).to_bytes(8, byteorder="little")
        obj.write(logical_index * 8, updated)
        self.assertEqual(obj.read(logical_index * 8, 8), updated)
        self.assertFalse(obj.stats().promoted_to_raw)
        self.assertEqual(obj.stats().write_amplification, 2)

    def test_base_delta_promotes_on_unfriendly_page(self) -> None:
        obj = BaseDeltaFormat().compress(random_page())
        self.assertTrue(obj.stats().promoted_to_raw)

    def test_dictionary_tile_roundtrip_and_write(self) -> None:
        page = dictionary_page()
        obj = DictionaryTileFormat().compress(page)
        self.assertEqual(obj.decompress(), page)
        self.assertEqual(obj.read(48, 32), page[48:80])
        obj.write(32, b"tile-update-1234")
        self.assertEqual(obj.decompress()[32:48], b"tile-update-1234")

    def test_fixed_size_line_roundtrip_and_write(self) -> None:
        page = line_delta_page()
        obj = FixedSizeLineFormat().compress(page)
        self.assertEqual(obj.decompress(), page)
        self.assertEqual(obj.read(96, 24), page[96:120])
        obj.write(128, (123456789).to_bytes(8, byteorder="little"))
        self.assertEqual(
            obj.decompress()[128:136],
            (123456789).to_bytes(8, byteorder="little"),
        )

    def test_fixed_size_line_aligned_word_write_uses_bounded_fast_path(self) -> None:
        page = line_delta_page()
        obj = FixedSizeLineFormat().compress(page)
        logical_index = 16
        current = int.from_bytes(page[logical_index * 8: logical_index * 8 + 8], byteorder="little")
        updated = (current + 1).to_bytes(8, byteorder="little")
        obj.write(logical_index * 8, updated)
        self.assertEqual(obj.read(logical_index * 8, 8), updated)
        self.assertFalse(obj.stats().promoted_to_raw)
        self.assertEqual(obj.stats().write_amplification, 16)

    def test_mixed_pages_have_expected_size(self) -> None:
        for _, page in mixed_pages(seed=123, count_per_family=2):
            self.assertEqual(len(page), PAGE_SIZE)

    def test_benchmark_rows_cover_all_baselines(self) -> None:
        rows = run()
        formats = {row.format for row in rows}
        self.assertEqual(
            formats,
            {"RAW", "ZERO", "RLE", "BASE_DELTA", "DICT_TILE", "FIXED_SIZE_LINE"},
        )
        self.assertTrue(all(row.verified for row in rows))


if __name__ == "__main__":
    unittest.main()
