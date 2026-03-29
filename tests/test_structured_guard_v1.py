from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from benchmarks.realworld.collect import collect_trace_run
from benchmarks.realworld.structured_guard_v1 import run_structured_guard_v1


FIXTURE_ROOT = Path(__file__).resolve().parent.parent / "benchmarks" / "realworld" / "fixtures"


class StructuredGuardV1Test(unittest.TestCase):
    def test_delta_route_guard_removes_remaining_off_target_raw_fallbacks(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_root = Path(temp_dir)
            runs = [
                collect_trace_run(
                    workload="browser",
                    source_path=FIXTURE_ROOT / "browser_profile_export",
                    run_id="browser_exp15_test_run",
                    trace_root=trace_root,
                ),
                collect_trace_run(
                    workload="ide",
                    source_path=FIXTURE_ROOT / "ide_workspace_export",
                    run_id="ide_exp15_test_run",
                    trace_root=trace_root,
                ),
                collect_trace_run(
                    workload="pointer-heavy",
                    source_path=FIXTURE_ROOT / "pointer_heavy_export",
                    run_id="pointer_exp15_test_run",
                    trace_root=trace_root,
                ),
                collect_trace_run(
                    workload="delta-heavy",
                    source_path=FIXTURE_ROOT / "delta_heavy_export",
                    run_id="delta_exp15_test_run",
                    trace_root=trace_root,
                ),
                collect_trace_run(
                    workload="mixed-irregular",
                    source_path=FIXTURE_ROOT / "mixed_irregular_export",
                    run_id="mixed_exp15_test_run",
                    trace_root=trace_root,
                ),
            ]

            variant_rows, checked_page_rows, pool_rows, _off_target_rows, off_target_summaries = run_structured_guard_v1(
                runs
            )

            self.assertTrue(variant_rows)
            self.assertTrue(checked_page_rows)
            self.assertTrue(pool_rows)
            self.assertTrue(off_target_summaries)

            variant_by_name = {row.variant_name: row for row in variant_rows}
            exp14_guard = variant_by_name["byte_repeat_guard_0_50"]
            exp15_guard = variant_by_name["delta_route_repeat_guard_0_50"]

            self.assertTrue(exp15_guard.keeps_full_checked_gain)
            self.assertEqual(exp15_guard.checked_correct_fraction, 1.0)
            self.assertEqual(exp15_guard.worst_pool_delta_vs_checked_label_split, 0.0)
            self.assertEqual(exp15_guard.worst_pool_delta_vs_exp14_guard, 0.0)
            self.assertGreater(
                exp15_guard.off_target_abstain_fraction,
                exp14_guard.off_target_abstain_fraction,
            )
            self.assertEqual(exp15_guard.off_target_routed_raw_fallback_count, 0)
            self.assertEqual(exp15_guard.off_target_delta_raw_fallback_count, 0)
            self.assertGreater(
                exp15_guard.off_target_raw_fallbacks_reduced_vs_exp14_guard,
                0,
            )
            self.assertGreater(
                exp15_guard.off_target_delta_raw_fallbacks_reduced_vs_exp14_guard,
                0,
            )


if __name__ == "__main__":
    unittest.main()
