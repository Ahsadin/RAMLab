from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from benchmarks.realworld.collect import collect_trace_run
from benchmarks.realworld.split_policy_v1 import run_split_policy_v1
from benchmarks.realworld.residency_policy import SPLIT_MAINTENANCE_POLICY_NAME


FIXTURE_ROOT = Path(__file__).resolve().parent.parent / "benchmarks" / "realworld" / "fixtures"


class SplitPolicyV1Test(unittest.TestCase):
    def test_split_policy_matches_static_split_and_stays_exact(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_root = Path(temp_dir)
            pointer_run = collect_trace_run(
                workload="pointer-heavy",
                source_path=FIXTURE_ROOT / "pointer_heavy_export",
                run_id="pointer_exp11_test_run",
                trace_root=trace_root,
            )
            delta_run = collect_trace_run(
                workload="delta-heavy",
                source_path=FIXTURE_ROOT / "delta_heavy_export",
                run_id="delta_exp11_test_run",
                trace_root=trace_root,
            )
            mixed_run = collect_trace_run(
                workload="mixed-irregular",
                source_path=FIXTURE_ROOT / "mixed_irregular_export",
                run_id="mixed_exp11_test_run",
                trace_root=trace_root,
            )

            policy_rows, comparison_rows, failure_rows = run_split_policy_v1([pointer_run, delta_run, mixed_run])

            self.assertTrue(policy_rows)
            self.assertTrue(comparison_rows)
            self.assertTrue(failure_rows)

            split_policy_rows = [
                row for row in policy_rows if row.policy_name == SPLIT_MAINTENANCE_POLICY_NAME
            ]
            self.assertTrue(split_policy_rows)
            self.assertTrue(all(row.exact_correct for row in split_policy_rows))

            comparison_by_pool = {row.pool_name: row for row in comparison_rows}
            self.assertEqual(
                comparison_by_pool["balanced_structured_irregular_pages"].split_policy_minus_static_split_capacity_multiplier,
                0.0,
            )
            self.assertEqual(
                comparison_by_pool["churn_heavy_mix"].split_policy_minus_static_split_capacity_multiplier,
                0.0,
            )
            self.assertGreater(
                comparison_by_pool["balanced_structured_irregular_pages"].split_policy_minus_current_capacity_multiplier,
                0.0,
            )
            self.assertGreater(
                comparison_by_pool["churn_heavy_mix"].split_policy_minus_practical_capacity_multiplier,
                0.0,
            )


if __name__ == "__main__":
    unittest.main()
