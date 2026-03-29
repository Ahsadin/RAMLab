from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from benchmarks.realworld.collect import collect_trace_run
from benchmarks.realworld.irregular_family_v2 import run_irregular_family_v2
from simulator.page_formats.irregular_line_v2 import IrregularLineV2Format, RAW_LINE_MODE


FIXTURE_ROOT = Path(__file__).resolve().parent.parent / "benchmarks" / "realworld" / "fixtures"


def _words_to_bytes(words: list[int]) -> bytes:
    return b"".join(int(word & ((1 << 64) - 1)).to_bytes(8, byteorder="little", signed=False) for word in words)


class IrregularLineV2Test(unittest.TestCase):
    def test_irregular_line_v2_encodes_two_raw_spill_lines_exactly(self) -> None:
        regular_line = _words_to_bytes([100 + index for index in range(8)])
        raw_line_a = bytes(range(64))
        raw_line_b = bytes(reversed(range(64)))
        page_bytes = regular_line + raw_line_a + regular_line + raw_line_b

        page = IrregularLineV2Format().compress(page_bytes)

        self.assertFalse(page.is_promoted)
        self.assertEqual(page.decompress(), page_bytes)
        self.assertEqual(page._encoding.spill_line_indices, (1, 3))
        self.assertEqual(page._encoding.line_modes[1], RAW_LINE_MODE)
        self.assertEqual(page._encoding.line_modes[3], RAW_LINE_MODE)

    def test_irregular_line_v2_direct_write_uses_two_spill_slots(self) -> None:
        page_bytes = _words_to_bytes([100 + index for index in range(32)])
        page = IrregularLineV2Format().compress(page_bytes)

        first = page.point_write_word(7, 100_000)
        second = page.point_write_word(15, 200_000)

        self.assertEqual(first.path, "DIRECT_COMPRESSED")
        self.assertEqual(second.path, "DIRECT_COMPRESSED")
        self.assertFalse(page.is_promoted)
        self.assertEqual(page._encoding.spill_line_indices, (0, 1))
        self.assertEqual(
            int.from_bytes(page.read(7 * 8, 8), byteorder="little", signed=False),
            100_000,
        )
        self.assertEqual(
            int.from_bytes(page.read(15 * 8, 8), byteorder="little", signed=False),
            200_000,
        )

    def test_irregular_family_v2_benchmark_runs_on_checked_fixtures(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_root = Path(temp_dir)
            pointer_run = collect_trace_run(
                workload="pointer-heavy",
                source_path=FIXTURE_ROOT / "pointer_heavy_export",
                run_id="pointer_exp19_test_run",
                trace_root=trace_root,
            )
            delta_run = collect_trace_run(
                workload="delta-heavy",
                source_path=FIXTURE_ROOT / "delta_heavy_export",
                run_id="delta_exp19_test_run",
                trace_root=trace_root,
            )
            mixed_run = collect_trace_run(
                workload="mixed-irregular",
                source_path=FIXTURE_ROOT / "mixed_irregular_export",
                run_id="mixed_exp19_test_run",
                trace_root=trace_root,
            )

            (
                update_rows,
                update_summary_rows,
                mixed_rows,
                mixed_summary_rows,
                pool_slot_rows,
                pool_summary_rows,
                pool_comparison_rows,
            ) = run_irregular_family_v2([pointer_run, delta_run, mixed_run])

            self.assertTrue(update_rows)
            self.assertTrue(mixed_rows)
            self.assertTrue(pool_slot_rows)
            self.assertTrue(pool_comparison_rows)
            self.assertTrue(all(row.exact_correct for row in update_rows))
            self.assertTrue(all(row.exact_correct for row in mixed_rows))
            self.assertTrue(all(row.exact_correct for row in pool_slot_rows))

            update_by_key = {
                (row.stack_name, row.probe_family_label, row.pattern_label): row
                for row in update_summary_rows
                if row.operator == "point_write_word"
            }
            self.assertEqual(
                update_by_key[("IRREGULAR_LINE_V2", "mixed-irregular", "append_hot_region")].earliest_collapse_step,
                0,
            )
            self.assertGreater(
                update_by_key[("IRREGULAR_LINE_V2", "mixed-irregular", "mixed_hot_cold")].average_updates_completed_while_compressed,
                update_by_key[("IRREGULAR_LINE_V1", "mixed-irregular", "mixed_hot_cold")].average_updates_completed_while_compressed,
            )

            mixed_by_key = {
                (row.stack_name, row.probe_family_label, row.pattern_label): row
                for row in mixed_summary_rows
            }
            self.assertEqual(
                mixed_by_key[("IRREGULAR_LINE_V2", "mixed-irregular", "append_hot_region")].earliest_promotion_step,
                0,
            )
            self.assertGreater(
                mixed_by_key[("GUARDED_SELECTOR_SPLIT_V3", "mixed-irregular", "bursty_local_then_scattered")].average_operations_before_raw_promotion,
                mixed_by_key[("GUARDED_SELECTOR_SPLIT_V2", "mixed-irregular", "bursty_local_then_scattered")].average_operations_before_raw_promotion,
            )

            pool_by_key = {(row.pool_name, row.stack_name): row for row in pool_summary_rows}
            self.assertGreater(
                pool_by_key[("balanced_structured_irregular_pages", "IRREGULAR_LINE_V2")].effective_capacity_multiplier,
                pool_by_key[("balanced_structured_irregular_pages", "IRREGULAR_LINE_V1")].effective_capacity_multiplier,
            )
            self.assertGreater(
                pool_by_key[("balanced_structured_irregular_pages", "GUARDED_SELECTOR_SPLIT_V3")].effective_capacity_multiplier,
                pool_by_key[("balanced_structured_irregular_pages", "GUARDED_SELECTOR_SPLIT_V2")].effective_capacity_multiplier,
            )

            comparison_by_pool = {row.pool_name: row for row in pool_comparison_rows}
            self.assertGreater(
                comparison_by_pool["balanced_structured_irregular_pages"].irregular_v2_minus_v1_capacity_multiplier,
                0.0,
            )
            self.assertGreater(
                comparison_by_pool["churn_heavy_mix"].guarded_split_v3_minus_guarded_split_v2_capacity_multiplier,
                0.0,
            )


if __name__ == "__main__":
    unittest.main()
