from __future__ import annotations

import unittest

from benchmarks.realworld import exp59_lcp_resolution_v1 as exp59


def _line_from_words(words: list[int]) -> bytes:
    return b"".join(int(word).to_bytes(8, byteorder="little", signed=False) for word in words)


class Exp59LcpResolutionV1Test(unittest.TestCase):
    def test_lcp_fixed_page_rounding_uses_paper_sizes(self) -> None:
        self.assertEqual(exp59._round_up_lcp_page_bytes(500), 512)
        self.assertEqual(exp59._round_up_lcp_page_bytes(513), 1024)
        self.assertEqual(exp59._round_up_lcp_page_bytes(1500), 2048)
        self.assertEqual(exp59._round_up_lcp_page_bytes(2500), 4096)
        self.assertIsNone(exp59._round_up_lcp_page_bytes(4097))

    def test_fully_compressible_page_is_rounded_to_1kb(self) -> None:
        page_bytes = b"".join(_line_from_words([line_index + 1] * 8) for line_index in range(64))
        encoding = exp59.encode_lcp_fixed_page_allocation(page_bytes)

        self.assertIsNotNone(encoding)
        self.assertEqual(encoding.slot_size, 8)
        self.assertEqual(encoding.exact_stored_bytes, 576)
        self.assertEqual(encoding.allocated_page_bytes, 1024)


if __name__ == "__main__":
    unittest.main()
