from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from benchmarks.realworld.collect import collect_trace_run
from benchmarks.realworld.selector_guard_v1 import run_selector_guard_v1


FIXTURE_ROOT = Path(__file__).resolve().parent.parent / "benchmarks" / "realworld" / "fixtures"


class SelectorGuardV1Test(unittest.TestCase):
    def test_byte_repeat_guard_protects_off_target_pages_without_losing_checked_gain(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_root = Path(temp_dir)
            runs = [
                collect_trace_run(
                    workload="browser",
                    source_path=FIXTURE_ROOT / "browser_profile_export",
                    run_id="browser_exp14_test_run",
                    trace_root=trace_root,
                ),
                collect_trace_run(
                    workload="ide",
                    source_path=FIXTURE_ROOT / "ide_workspace_export",
                    run_id="ide_exp14_test_run",
                    trace_root=trace_root,
                ),
                collect_trace_run(
                    workload="pointer-heavy",
                    source_path=FIXTURE_ROOT / "pointer_heavy_export",
                    run_id="pointer_exp14_test_run",
                    trace_root=trace_root,
                ),
                collect_trace_run(
                    workload="delta-heavy",
                    source_path=FIXTURE_ROOT / "delta_heavy_export",
                    run_id="delta_exp14_test_run",
                    trace_root=trace_root,
                ),
                collect_trace_run(
                    workload="mixed-irregular",
                    source_path=FIXTURE_ROOT / "mixed_irregular_export",
                    run_id="mixed_exp14_test_run",
                    trace_root=trace_root,
                ),
            ]

            variant_rows, checked_page_rows, pool_rows, _off_target_rows, off_target_summaries = run_selector_guard_v1(
                runs
            )

            self.assertTrue(variant_rows)
            self.assertTrue(checked_page_rows)
            self.assertTrue(pool_rows)
            self.assertTrue(off_target_summaries)

            variant_by_name = {row.variant_name: row for row in variant_rows}
            baseline = variant_by_name["baseline"]
            guard = variant_by_name["byte_repeat_guard_0_50"]
            delta_ref = variant_by_name["delta_min_0_90"]
            irregular_ref = variant_by_name["irregular_delta_max_0_05"]

            self.assertTrue(guard.keeps_full_checked_gain)
            self.assertEqual(guard.checked_correct_fraction, 1.0)
            self.assertEqual(guard.worst_pool_delta_vs_checked_label_split, 0.0)
            self.assertGreater(guard.off_target_abstain_fraction, baseline.off_target_abstain_fraction)
            self.assertGreater(
                guard.off_target_harmful_irregular_routes_reduced_vs_baseline,
                0,
            )
            self.assertGreater(
                guard.off_target_routed_raw_fallbacks_reduced_vs_baseline,
                0,
            )
            self.assertLess(
                guard.off_target_harmful_irregular_route_count,
                delta_ref.off_target_harmful_irregular_route_count,
            )
            self.assertLess(
                guard.off_target_harmful_irregular_route_count,
                irregular_ref.off_target_harmful_irregular_route_count,
            )


if __name__ == "__main__":
    unittest.main()
