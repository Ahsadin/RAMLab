from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from benchmarks.realworld.collect import collect_trace_run
from benchmarks.realworld.selector_broader_validation import run_selector_broader_validation


FIXTURE_ROOT = Path(__file__).resolve().parent.parent / "benchmarks" / "realworld" / "fixtures"


class SelectorBroaderValidationTest(unittest.TestCase):
    def test_exp15_selector_stays_safe_on_broader_existing_corpus(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_root = Path(temp_dir)
            runs = [
                collect_trace_run(
                    workload="browser",
                    source_path=FIXTURE_ROOT / "browser_profile_export",
                    run_id="browser_exp16_test_run",
                    trace_root=trace_root,
                ),
                collect_trace_run(
                    workload="ide",
                    source_path=FIXTURE_ROOT / "ide_workspace_export",
                    run_id="ide_exp16_test_run",
                    trace_root=trace_root,
                ),
                collect_trace_run(
                    workload="pointer-heavy",
                    source_path=FIXTURE_ROOT / "pointer_heavy_export",
                    run_id="pointer_exp16_test_run",
                    trace_root=trace_root,
                ),
                collect_trace_run(
                    workload="delta-heavy",
                    source_path=FIXTURE_ROOT / "delta_heavy_export",
                    run_id="delta_exp16_test_run",
                    trace_root=trace_root,
                ),
                collect_trace_run(
                    workload="mixed-irregular",
                    source_path=FIXTURE_ROOT / "mixed_irregular_export",
                    run_id="mixed_exp16_test_run",
                    trace_root=trace_root,
                ),
            ]

            variant_rows, checked_page_rows, pool_rows, _off_target_rows, off_target_summaries = run_selector_broader_validation(
                runs
            )

            self.assertTrue(variant_rows)
            self.assertTrue(checked_page_rows)
            self.assertTrue(pool_rows)
            self.assertTrue(off_target_summaries)

            variant_by_name = {row.variant_name: row for row in variant_rows}
            exp15_guard = variant_by_name["delta_route_repeat_guard_0_50"]
            baseline = variant_by_name["baseline"]

            self.assertTrue(exp15_guard.keeps_full_checked_gain)
            self.assertEqual(exp15_guard.checked_correct_fraction, 1.0)
            self.assertEqual(exp15_guard.worst_pool_delta_vs_checked_label_split, 0.0)
            self.assertEqual(exp15_guard.worst_pool_delta_vs_exp15_guard, 0.0)
            self.assertEqual(exp15_guard.broader_harmful_route_count, 0)
            self.assertEqual(exp15_guard.broader_false_abstain_count, 0)
            self.assertGreater(
                exp15_guard.broader_routed_compressed_hit_rate,
                baseline.broader_routed_compressed_hit_rate,
            )
            self.assertTrue(exp15_guard.looks_robust_enough_to_stop_tuning)


if __name__ == "__main__":
    unittest.main()
