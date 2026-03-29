from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from benchmarks.realworld.collect import collect_trace_run
from benchmarks.realworld.irregular_family_v3 import run_irregular_family_v3
from simulator.page_formats.irregular_line_v2 import IrregularLineV2Format
from simulator.page_formats.irregular_line_v3 import IrregularLineV3Format


FIXTURE_ROOT = Path(__file__).resolve().parent.parent / "benchmarks" / "realworld" / "fixtures"


def _line_bytes(words: list[int]) -> bytes:
    return b"".join(int(word & ((1 << 64) - 1)).to_bytes(8, byteorder="little", signed=False) for word in words)


def _page_with_spill_pressure(raw_line_count: int) -> bytes:
    line_count = 64
    lines: list[bytes] = []
    for line_index in range(line_count - raw_line_count):
        base = 1_000 + (line_index * 32)
        lines.append(_line_bytes([base + word_index for word_index in range(7)] + [base + 100_000]))
    for line_index in range(raw_line_count):
        base = 10_000 + (line_index * 64)
        lines.append(_line_bytes([base + word_index for word_index in range(7)] + [(1 << 40) + line_index]))
    return b"".join(lines)


class IrregularLineV3Test(unittest.TestCase):
    def test_irregular_line_v3_encodes_three_spill_lines_exactly(self) -> None:
        page_bytes = _page_with_spill_pressure(raw_line_count=3)
        v2_page = IrregularLineV2Format().compress(page_bytes)
        v3_page = IrregularLineV3Format(max_spill_lines=3).compress(page_bytes)

        self.assertTrue(v2_page.is_promoted)
        self.assertFalse(v3_page.is_promoted)
        self.assertEqual(v3_page.decompress(), page_bytes)
        self.assertEqual(v3_page._encoding.slot_size, 40)
        self.assertEqual(v3_page._encoding.spill_line_indices, (61, 62, 63))
        self.assertEqual(v3_page._encoding.max_spill_lines, 3)

    def test_irregular_line_v3_direct_writes_use_configured_spill_budget(self) -> None:
        page = IrregularLineV3Format(max_spill_lines=3).compress(_page_with_spill_pressure(raw_line_count=2))

        outcome = page.point_write_word(23, (1 << 40) + 99)

        self.assertEqual(outcome.path, "DIRECT_COMPRESSED")
        self.assertFalse(page.is_promoted)
        self.assertEqual(len(page._encoding.spill_line_indices), 3)
        self.assertEqual(page._encoding.spill_line_indices, (2, 62, 63))

        v2_page = IrregularLineV2Format().compress(page.decompress())
        self.assertTrue(v2_page.is_promoted)

    def test_irregular_line_v3_benchmark_search_finds_spill8_winner(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_root = Path(temp_dir)
            pointer_run = collect_trace_run(
                workload="pointer-heavy",
                source_path=FIXTURE_ROOT / "pointer_heavy_export",
                run_id="pointer_exp23_test_run",
                trace_root=trace_root,
            )
            delta_run = collect_trace_run(
                workload="delta-heavy",
                source_path=FIXTURE_ROOT / "delta_heavy_export",
                run_id="delta_exp23_test_run",
                trace_root=trace_root,
            )
            mixed_run = collect_trace_run(
                workload="mixed-irregular",
                source_path=FIXTURE_ROOT / "mixed_irregular_export",
                run_id="mixed_exp23_test_run",
                trace_root=trace_root,
            )

            (
                update_rows,
                update_summary_rows,
                mixed_rows,
                mixed_summary_rows,
                pool_slot_rows,
                pool_summary_rows,
                candidate_summary_rows,
            ) = run_irregular_family_v3([pointer_run, delta_run, mixed_run])

            self.assertTrue(update_rows)
            self.assertTrue(mixed_rows)
            self.assertTrue(pool_slot_rows)
            self.assertTrue(pool_summary_rows)
            self.assertEqual(len(candidate_summary_rows), 3)
            self.assertTrue(all(row.exact_correct for row in candidate_summary_rows))

            by_name = {row.candidate_name: row for row in candidate_summary_rows}
            spill3 = by_name["IRREGULAR_LINE_V3_SPILL3"]
            spill5 = by_name["IRREGULAR_LINE_V3_SPILL5"]
            spill8 = by_name["IRREGULAR_LINE_V3_SPILL8"]

            self.assertGreater(spill3.update_mixed_hot_cold_earliest_collapse_step, 27)
            self.assertGreater(spill3.update_bursty_earliest_collapse_step, 48)
            self.assertGreater(spill3.mixed_mixed_hot_cold_earliest_promotion_step, 43)
            self.assertGreater(spill3.mixed_bursty_earliest_promotion_step, 60)

            self.assertEqual(spill5.update_mixed_hot_cold_earliest_collapse_step, 0)
            self.assertEqual(spill5.mixed_mixed_hot_cold_earliest_promotion_step, 0)
            self.assertGreater(spill5.update_bursty_earliest_collapse_step, 48)
            self.assertGreater(spill5.mixed_bursty_earliest_promotion_step, 60)

            self.assertEqual(spill8.update_mixed_hot_cold_earliest_collapse_step, 0)
            self.assertEqual(spill8.update_bursty_earliest_collapse_step, 0)
            self.assertEqual(spill8.mixed_mixed_hot_cold_earliest_promotion_step, 0)
            self.assertEqual(spill8.mixed_bursty_earliest_promotion_step, 0)
            self.assertGreater(spill8.balanced_guarded_minus_baseline, 0.0)
            self.assertGreater(spill8.churn_guarded_minus_baseline, 0.0)
            self.assertEqual(spill8.verdict, "winner")


if __name__ == "__main__":
    unittest.main()
