from __future__ import annotations

import unittest

from benchmarks.realworld import exp58_compresso_fidelity_v1 as exp58


def _line_from_words(words: list[int]) -> bytes:
    return b"".join(int(word).to_bytes(8, byteorder="little", signed=False) for word in words)


def _compressible_line(seed: int) -> bytes:
    return _line_from_words([seed] * 8)


class Exp58CompressoFidelityV1Test(unittest.TestCase):
    def test_bpc_aligned_bucket_proxy_uses_published_bins(self) -> None:
        zero_line = b"\x00" * 64
        repeated_line = _compressible_line(7)
        small_delta_line = _line_from_words([1000 + index for index in range(8)])
        wide_delta_line = _line_from_words([(index + 1) << 48 for index in range(8)])

        self.assertEqual(exp58._bpc_aligned_bucket_for_line(zero_line), 0)
        self.assertEqual(exp58._bpc_aligned_bucket_for_line(repeated_line), 8)
        self.assertEqual(exp58._bpc_aligned_bucket_for_line(small_delta_line), 32)
        self.assertEqual(exp58._bpc_aligned_bucket_for_line(wide_delta_line), 64)

    def test_metadata_cache_hits_and_eviction_repack_are_bounded(self) -> None:
        page_bytes = b"".join(_compressible_line(line_index + 1) for line_index in range(64))
        page1, note1 = exp58.build_compresso_fidelity_probe_page(page_bytes, page_id="page1")
        page2, note2 = exp58.build_compresso_fidelity_probe_page(page_bytes, page_id="page2")

        self.assertIsNotNone(page1, note1)
        self.assertIsNotNone(page2, note2)
        self.assertEqual(page1._encoding.allocated_chunk_bytes, 1024)

        for line_index in range(8):
            logical_index = line_index * 8
            next_value = ((line_index + 17) << 48) & exp58.UINT64_MASK
            outcome = page1.point_write_word(logical_index, next_value)
            self.assertEqual(outcome.path, "DIRECT_COMPRESSED")
        self.assertEqual(page1._encoding.allocated_chunk_bytes, 1536)

        for line_index in range(8):
            logical_index = line_index * 8
            outcome = page1.point_write_word(logical_index, line_index + 1)
            self.assertEqual(outcome.path, "DIRECT_COMPRESSED")
        self.assertEqual(page1._encoding.allocated_chunk_bytes, 1536)

        cache = exp58.CompressoMetadataCacheModel(capacity_bytes=64)
        cache.register_page(page1)
        cache.register_page(page2)

        first_access = cache.access(page1)
        second_access = cache.access(page1)
        eviction_access = cache.access(page2)

        self.assertEqual(first_access.metadata_bytes_touched, 64)
        self.assertEqual(second_access.metadata_bytes_touched, 0)
        self.assertTrue(second_access.cache_hit)
        self.assertEqual(eviction_access.eviction_count, 1)
        self.assertEqual(eviction_access.repack_count, 1)
        self.assertEqual(page1._encoding.allocated_chunk_bytes, 1024)


if __name__ == "__main__":
    unittest.main()
