from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from benchmarks.realworld.collect import collect_trace_run
from benchmarks.realworld.selector_frontier import run_selector_frontier


FIXTURE_ROOT = Path(__file__).resolve().parent.parent / "benchmarks" / "realworld" / "fixtures"


class SelectorFrontierTest(unittest.TestCase):
    def test_selector_frontier_finds_loose_and_tight_threshold_regions(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_root = Path(temp_dir)
            runs = [
                collect_trace_run(
                    workload="browser",
                    source_path=FIXTURE_ROOT / "browser_profile_export",
                    run_id="browser_exp13_test_run",
                    trace_root=trace_root,
                ),
                collect_trace_run(
                    workload="ide",
                    source_path=FIXTURE_ROOT / "ide_workspace_export",
                    run_id="ide_exp13_test_run",
                    trace_root=trace_root,
                ),
                collect_trace_run(
                    workload="pointer-heavy",
                    source_path=FIXTURE_ROOT / "pointer_heavy_export",
                    run_id="pointer_exp13_test_run",
                    trace_root=trace_root,
                ),
                collect_trace_run(
                    workload="delta-heavy",
                    source_path=FIXTURE_ROOT / "delta_heavy_export",
                    run_id="delta_exp13_test_run",
                    trace_root=trace_root,
                ),
                collect_trace_run(
                    workload="mixed-irregular",
                    source_path=FIXTURE_ROOT / "mixed_irregular_export",
                    run_id="mixed_exp13_test_run",
                    trace_root=trace_root,
                ),
            ]

            (
                variant_rows,
                checked_page_rows,
                _mistake_rows,
                pool_rows,
                off_target_rows,
                off_target_summaries,
            ) = run_selector_frontier(runs)

            self.assertTrue(variant_rows)
            self.assertTrue(checked_page_rows)
            self.assertTrue(pool_rows)
            self.assertTrue(off_target_rows)
            self.assertTrue(off_target_summaries)

            variant_by_name = {row.variant_name: row for row in variant_rows}
            baseline = variant_by_name["baseline"]
            self.assertTrue(baseline.keeps_full_split_gain)
            self.assertEqual(baseline.checked_correct_fraction, 1.0)

            self.assertTrue(variant_by_name["delta_min_0_90"].keeps_full_split_gain)
            self.assertGreater(
                variant_by_name["delta_min_0_90"].off_target_abstain_fraction,
                baseline.off_target_abstain_fraction,
            )

            self.assertFalse(variant_by_name["irregular_entropy_min_3_80"].keeps_full_split_gain)
            self.assertFalse(variant_by_name["irregular_entropy_min_4_50"].keeps_full_split_gain)
            self.assertGreater(
                variant_by_name["irregular_entropy_min_4_50"].off_target_abstain_fraction,
                baseline.off_target_abstain_fraction,
            )


if __name__ == "__main__":
    unittest.main()
