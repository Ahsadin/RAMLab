from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from benchmarks.realworld.collect import collect_trace_run
from benchmarks.realworld.irregular_family_v1 import run_irregular_family_v1
from simulator.page_formats.irregular_line_v1 import IrregularLineFormat, RAW_LINE_MODE


FIXTURE_ROOT = Path(__file__).resolve().parent.parent / "benchmarks" / "realworld" / "fixtures"


def _words_to_bytes(words: list[int]) -> bytes:
    return b"".join(int(word & ((1 << 64) - 1)).to_bytes(8, byteorder="little", signed=False) for word in words)


class IrregularLineV1Test(unittest.TestCase):
    def test_irregular_line_encodes_one_raw_spill_line_exactly(self) -> None:
        regular_line = _words_to_bytes([100 + index for index in range(8)])
        raw_line = bytes(range(64))
        page_bytes = regular_line * 3 + raw_line

        page = IrregularLineFormat().compress(page_bytes)

        self.assertFalse(page.is_promoted)
        self.assertEqual(page.decompress(), page_bytes)
        self.assertEqual(page._encoding.spill_line_index, 3)
        self.assertEqual(page._encoding.line_modes[3], RAW_LINE_MODE)

    def test_irregular_line_direct_write_uses_spill_slot(self) -> None:
        page_bytes = _words_to_bytes([100 + index for index in range(32)])
        page = IrregularLineFormat().compress(page_bytes)

        outcome = page.point_write_word(7, 100_000)

        self.assertEqual(outcome.path, "DIRECT_COMPRESSED")
        self.assertTrue(outcome.changed)
        self.assertFalse(page.is_promoted)
        self.assertEqual(page._encoding.spill_line_index, 0)
        self.assertEqual(
            int.from_bytes(page.read(7 * 8, 8), byteorder="little", signed=False),
            100_000,
        )

    def test_irregular_family_benchmark_runs_on_checked_fixtures(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_root = Path(temp_dir)
            pointer_run = collect_trace_run(
                workload="pointer-heavy",
                source_path=FIXTURE_ROOT / "pointer_heavy_export",
                run_id="pointer_exp09_test_run",
                trace_root=trace_root,
            )
            delta_run = collect_trace_run(
                workload="delta-heavy",
                source_path=FIXTURE_ROOT / "delta_heavy_export",
                run_id="delta_exp09_test_run",
                trace_root=trace_root,
            )
            mixed_run = collect_trace_run(
                workload="mixed-irregular",
                source_path=FIXTURE_ROOT / "mixed_irregular_export",
                run_id="mixed_exp09_test_run",
                trace_root=trace_root,
            )

            (
                update_rows,
                update_summary_rows,
                mixed_rows,
                mixed_summary_rows,
                pool_slot_rows,
                pool_summary_rows,
            ) = run_irregular_family_v1([pointer_run, delta_run, mixed_run])

            self.assertTrue(update_rows)
            self.assertTrue(mixed_rows)
            self.assertTrue(pool_slot_rows)
            self.assertTrue(all(row.exact_correct for row in update_rows))
            self.assertTrue(all(row.exact_correct for row in mixed_rows))
            self.assertTrue(all(row.exact_correct for row in pool_slot_rows))

            update_by_key = {
                (row.format_name, row.operator, row.pattern_label): row
                for row in update_summary_rows
            }
            self.assertGreater(
                update_by_key[("IRREGULAR_LINE_V1", "point_write_word", "pointer_churn_hotset")].average_updates_completed_while_compressed,
                update_by_key[("FIXED_SIZE_LINE", "point_write_word", "pointer_churn_hotset")].average_updates_completed_while_compressed,
            )

            mixed_by_key = {(row.format_name, row.pattern_label): row for row in mixed_summary_rows}
            self.assertGreater(
                mixed_by_key[("IRREGULAR_LINE_V1", "append_hot_region")].average_operations_before_raw_promotion,
                mixed_by_key[("FIXED_SIZE_LINE", "append_hot_region")].average_operations_before_raw_promotion,
            )

            pool_by_key = {(row.pool_name, row.format_name): row for row in pool_summary_rows}
            self.assertGreater(
                pool_by_key[("balanced_structured_irregular_pages", "IRREGULAR_LINE_V1")].effective_capacity_multiplier,
                pool_by_key[("balanced_structured_irregular_pages", "FIXED_SIZE_LINE")].effective_capacity_multiplier,
            )
            self.assertGreater(
                pool_by_key[("churn_heavy_mix", "SPLIT_FAMILY_V1")].effective_capacity_multiplier,
                pool_by_key[("churn_heavy_mix", "IRREGULAR_LINE_V1")].effective_capacity_multiplier,
            )


if __name__ == "__main__":
    unittest.main()
