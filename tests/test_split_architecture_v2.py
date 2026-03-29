from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from benchmarks.realworld.collect import collect_trace_run
from benchmarks.realworld.split_architecture_v2 import run_split_architecture_v2


FIXTURE_ROOT = Path(__file__).resolve().parent.parent / "benchmarks" / "realworld" / "fixtures"


class SplitArchitectureV2Test(unittest.TestCase):
    def test_refreshed_split_architecture_benchmark_runs_on_checked_fixtures(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_root = Path(temp_dir)
            pointer_run = collect_trace_run(
                workload="pointer-heavy",
                source_path=FIXTURE_ROOT / "pointer_heavy_export",
                run_id="pointer_exp20_test_run",
                trace_root=trace_root,
            )
            delta_run = collect_trace_run(
                workload="delta-heavy",
                source_path=FIXTURE_ROOT / "delta_heavy_export",
                run_id="delta_exp20_test_run",
                trace_root=trace_root,
            )
            mixed_run = collect_trace_run(
                workload="mixed-irregular",
                source_path=FIXTURE_ROOT / "mixed_irregular_export",
                run_id="mixed_exp20_test_run",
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
            ) = run_split_architecture_v2([pointer_run, delta_run, mixed_run])

            self.assertTrue(update_rows)
            self.assertTrue(mixed_rows)
            self.assertTrue(pool_slot_rows)
            self.assertTrue(pool_comparison_rows)
            self.assertTrue(all(row.exact_correct for row in update_rows))
            self.assertTrue(all(row.exact_correct for row in mixed_rows))
            self.assertTrue(all(row.exact_correct for row in pool_slot_rows))

            mixed_by_key = {
                (row.stack_name, row.probe_family_label, row.pattern_label): row
                for row in mixed_summary_rows
            }
            self.assertGreater(
                mixed_by_key[("REFRESHED_GUARDED_SPLIT_EXACT_V2", "mixed-irregular", "append_hot_region")].average_operations_before_raw_promotion,
                mixed_by_key[("GUARDED_SELECTOR_SPLIT_V2", "mixed-irregular", "append_hot_region")].average_operations_before_raw_promotion,
            )
            self.assertEqual(
                mixed_by_key[("REFRESHED_GUARDED_SPLIT_EXACT_V2", "pointer-rich", "pointer_churn_hotset")].average_operations_before_raw_promotion,
                128.0,
            )

            pool_by_key = {(row.pool_name, row.stack_name): row for row in pool_summary_rows}
            self.assertGreater(
                pool_by_key[("balanced_structured_irregular_pages", "REFRESHED_GUARDED_SPLIT_EXACT_V2")].effective_capacity_multiplier,
                pool_by_key[("balanced_structured_irregular_pages", "GUARDED_SELECTOR_SPLIT_V2")].effective_capacity_multiplier,
            )
            self.assertEqual(
                pool_by_key[("mostly_structured_pages", "REFRESHED_GUARDED_SPLIT_EXACT_V2")].effective_capacity_multiplier,
                pool_by_key[("mostly_structured_pages", "GUARDED_SELECTOR_SPLIT_V2")].effective_capacity_multiplier,
            )

            comparison_by_pool = {row.pool_name: row for row in pool_comparison_rows}
            self.assertGreater(
                comparison_by_pool["balanced_structured_irregular_pages"].refreshed_guarded_minus_guarded_split_v2_capacity_multiplier,
                0.0,
            )
            self.assertGreater(
                comparison_by_pool["churn_heavy_mix"].refreshed_guarded_minus_guarded_split_v2_capacity_multiplier,
                0.0,
            )

            update_by_key = {
                (row.stack_name, row.probe_family_label, row.pattern_label): row
                for row in update_summary_rows
                if row.operator == "point_write_word"
            }
            self.assertEqual(
                update_by_key[("REFRESHED_GUARDED_SPLIT_EXACT_V2", "mixed-irregular", "append_hot_region")].earliest_collapse_step,
                0,
            )


if __name__ == "__main__":
    unittest.main()
