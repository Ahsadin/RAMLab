from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from benchmarks.realworld.collect import collect_trace_run
from benchmarks.realworld.selector_v1 import SELECTOR_POLICY_NAME, run_selector_v1


FIXTURE_ROOT = Path(__file__).resolve().parent.parent / "benchmarks" / "realworld" / "fixtures"


class SelectorV1Test(unittest.TestCase):
    def test_selector_recovers_checked_split_routing_on_fixture_corpus(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_root = Path(temp_dir)
            pointer_run = collect_trace_run(
                workload="pointer-heavy",
                source_path=FIXTURE_ROOT / "pointer_heavy_export",
                run_id="pointer_exp12_test_run",
                trace_root=trace_root,
            )
            delta_run = collect_trace_run(
                workload="delta-heavy",
                source_path=FIXTURE_ROOT / "delta_heavy_export",
                run_id="delta_exp12_test_run",
                trace_root=trace_root,
            )
            mixed_run = collect_trace_run(
                workload="mixed-irregular",
                source_path=FIXTURE_ROOT / "mixed_irregular_export",
                run_id="mixed_exp12_test_run",
                trace_root=trace_root,
            )

            (
                page_rows,
                family_summary_rows,
                _breakdown_rows,
                abstain_summary,
                _selector_slot_rows,
                policy_rows,
                comparison_rows,
            ) = run_selector_v1([pointer_run, delta_run, mixed_run])

            self.assertTrue(page_rows)
            self.assertTrue(family_summary_rows)
            self.assertTrue(policy_rows)
            self.assertTrue(comparison_rows)
            self.assertTrue(all(row.exact_truth_match for row in page_rows))
            self.assertEqual(abstain_summary.abstain_count, 0)
            self.assertTrue(all(row.correct_fraction == 1.0 for row in family_summary_rows))

            selector_policy_rows = [row for row in policy_rows if row.policy_name == SELECTOR_POLICY_NAME]
            self.assertTrue(selector_policy_rows)
            self.assertTrue(all(row.exact_correct for row in selector_policy_rows))

            comparison_by_pool = {row.pool_name: row for row in comparison_rows}
            self.assertEqual(
                comparison_by_pool["balanced_structured_irregular_pages"].selector_minus_checked_label_split_capacity_multiplier,
                0.0,
            )
            self.assertEqual(
                comparison_by_pool["churn_heavy_mix"].selector_minus_split_maintenance_capacity_multiplier,
                0.0,
            )
            self.assertGreater(
                comparison_by_pool["balanced_structured_irregular_pages"].selector_minus_current_capacity_multiplier,
                0.0,
            )
            self.assertGreater(
                comparison_by_pool["churn_heavy_mix"].selector_minus_practical_capacity_multiplier,
                0.0,
            )


if __name__ == "__main__":
    unittest.main()
