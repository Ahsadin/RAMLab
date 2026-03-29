from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from benchmarks.realworld.collect import collect_trace_run
from benchmarks.realworld.collapse_envelope_refresh import run_collapse_envelope_refresh


FIXTURE_ROOT = Path(__file__).resolve().parent.parent / "benchmarks" / "realworld" / "fixtures"


class CollapseEnvelopeRefreshTest(unittest.TestCase):
    def test_exp17_identifies_structured_family_as_current_main_blocker(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_root = Path(temp_dir)
            runs = [
                collect_trace_run(
                    workload="pointer-heavy",
                    source_path=FIXTURE_ROOT / "pointer_heavy_export",
                    run_id="pointer_exp17_test_run",
                    trace_root=trace_root,
                ),
                collect_trace_run(
                    workload="delta-heavy",
                    source_path=FIXTURE_ROOT / "delta_heavy_export",
                    run_id="delta_exp17_test_run",
                    trace_root=trace_root,
                ),
                collect_trace_run(
                    workload="mixed-irregular",
                    source_path=FIXTURE_ROOT / "mixed_irregular_export",
                    run_id="mixed_exp17_test_run",
                    trace_root=trace_root,
                ),
            ]

            update_rows, update_summary_rows, trace_rows, trace_summary_rows, pool_reference_rows, family_synthesis_rows = (
                run_collapse_envelope_refresh(runs)
            )

            self.assertTrue(update_rows)
            self.assertTrue(update_summary_rows)
            self.assertTrue(trace_rows)
            self.assertTrue(trace_summary_rows)
            self.assertTrue(pool_reference_rows)
            self.assertTrue(family_synthesis_rows)

            for row in pool_reference_rows:
                self.assertTrue(row.guarded_selector_exact_correct)
                self.assertEqual(row.guarded_minus_checked_label_split_capacity_multiplier, 0.0)

            main_blockers = [row for row in family_synthesis_rows if row.is_main_blocker]
            self.assertEqual(len(main_blockers), 1)
            self.assertEqual(main_blockers[0].routed_format_name, "STRUCTURED_DELTA_V1")

            guarded_structured = [
                row
                for row in trace_summary_rows
                if row.stack_name == "GUARDED_SELECTOR_SPLIT_V1"
                and row.routed_format_name == "STRUCTURED_DELTA_V1"
                and row.earliest_collapse_step > 0
            ]
            guarded_irregular = [
                row
                for row in trace_summary_rows
                if row.stack_name == "GUARDED_SELECTOR_SPLIT_V1"
                and row.routed_format_name == "IRREGULAR_LINE_V1"
                and row.earliest_collapse_step > 0
            ]

            self.assertTrue(all(row.dominant_collapse_pressure == "local_delta_width" for row in guarded_structured))
            self.assertTrue(all(row.dominant_collapse_pressure == "bounded_spill_slack" for row in guarded_irregular))


if __name__ == "__main__":
    unittest.main()
