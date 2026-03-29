from __future__ import annotations

import unittest

from benchmarks.realworld import exact_tier_head_to_head_v1 as exp57


def _line_from_words(words: list[int]) -> bytes:
    return b"".join(int(word).to_bytes(8, byteorder="little", signed=False) for word in words)


def _compressible_line(seed: int) -> bytes:
    return _line_from_words([seed] * 8)


def _incompressible_line(seed: int) -> bytes:
    return _line_from_words([(seed + index) << 48 for index in range(8)])


class ExactTierHeadToHeadV1AdapterTest(unittest.TestCase):
    def test_lcp_adapter_keeps_exception_line_exact(self) -> None:
        page_bytes = b"".join(
            _compressible_line(line_index)
            if line_index != 3
            else _incompressible_line(17)
            for line_index in range(64)
        )
        page, note = exp57.build_lcp_probe_page(page_bytes)

        self.assertIsNotNone(page, note)
        self.assertFalse(page.is_promoted)
        self.assertGreaterEqual(sum(1 for slot in page._encoding.exception_slots if slot is not None), 1)

        line_index = 3
        logical_index = line_index * 8
        next_value = (99 << 48) & exp57.UINT64_MASK
        outcome = page.point_write_word(logical_index, next_value)

        self.assertEqual(outcome.path, "DIRECT_COMPRESSED")
        self.assertEqual(page._read_word_value(logical_index), next_value)
        expected_page = bytearray(page_bytes)
        expected_page[logical_index * 8: logical_index * 8 + 8] = next_value.to_bytes(8, byteorder="little", signed=False)
        self.assertEqual(page.decompress(), bytes(expected_page))

    def test_compresso_proxy_uses_inflation_room_for_growth(self) -> None:
        page_bytes = b"".join(_compressible_line(line_index + 1) for line_index in range(64))
        page, note = exp57.build_compresso_proxy_probe_page(page_bytes)

        self.assertIsNotNone(page, note)
        self.assertFalse(page.is_promoted)

        line_index = 5
        logical_index = line_index * 8
        next_value = (123 << 48) & exp57.UINT64_MASK
        outcome = page.point_write_word(logical_index, next_value)

        self.assertEqual(outcome.path, "DIRECT_COMPRESSED")
        self.assertGreaterEqual(page._encoding.inflation_slot_by_line[line_index], 0)
        self.assertEqual(page._read_word_value(logical_index), next_value)
        expected_page = bytearray(page_bytes)
        expected_page[logical_index * 8: logical_index * 8 + 8] = next_value.to_bytes(8, byteorder="little", signed=False)
        self.assertEqual(page.decompress(), bytes(expected_page))


if __name__ == "__main__":
    unittest.main()
