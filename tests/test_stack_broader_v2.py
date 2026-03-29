from __future__ import annotations

import unittest

from benchmarks.realworld import irregular_boundary_v1 as exp25
from benchmarks.realworld.stack_broader_v2 import (
    DATASET_EXISTING,
    DATASET_STRUCTURED,
    DEFAULT_BROADER_RUNS,
    _build_route_rows,
    _load_validation_inputs,
    first_mixed_failure_step,
    first_update_failure_step,
)


class StackBroaderV2Test(unittest.TestCase):
    def test_winner_stays_clean_on_existing_and_structured_boundary_pages(self) -> None:
        fixtures, guarded_predictions = _load_validation_inputs(list(DEFAULT_BROADER_RUNS))
        route_rows = _build_route_rows(fixtures, guarded_predictions)

        existing_rows = [
            row
            for row in route_rows
            if row.dataset_name == DATASET_EXISTING
            and row.stack_name == "REFRESHED_GUARDED_SPLIT_EXACT_V5_SPILL12"
        ]
        structured_rows = [
            row
            for row in route_rows
            if row.dataset_name == DATASET_STRUCTURED
            and row.stack_name == "REFRESHED_GUARDED_SPLIT_EXACT_V5_SPILL12"
        ]

        self.assertEqual(len(existing_rows), 34)
        self.assertEqual(sum(1 for row in existing_rows if row.started_compressed), 10)
        self.assertTrue(all(row.routed_compressed_hit for row in existing_rows if row.routed_non_raw))

        self.assertEqual(len(structured_rows), 6)
        self.assertTrue(all(row.started_compressed for row in structured_rows))
        self.assertTrue(all(row.routed_compressed_hit for row in structured_rows))

    def test_spill12_boundary_exposes_next_guarded_v5_cliff(self) -> None:
        fixtures, guarded_predictions = _load_validation_inputs(list(DEFAULT_BROADER_RUNS))
        fixture = next(fixture for fixture in fixtures if fixture.page_id == "exp26_irregular_spill12_seed1")

        self.assertEqual(guarded_predictions[fixture.page_id], "mixed-irregular")

        baseline_start = exp25._build_stack_start_state(
            fixture,
            guarded_predictions,
            "REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8",
        )
        winner_start = exp25._build_stack_start_state(
            fixture,
            guarded_predictions,
            "REFRESHED_GUARDED_SPLIT_EXACT_V5_SPILL12",
        )

        self.assertFalse(baseline_start.started_compressed)
        self.assertEqual(baseline_start.current_format, "RAW")
        self.assertTrue(winner_start.started_compressed)
        self.assertEqual(winner_start.current_format, "IRREGULAR_LINE_V4_SPILL12")

        self.assertEqual(
            first_update_failure_step(
                fixture,
                guarded_predictions=guarded_predictions,
                stack_name="REFRESHED_GUARDED_SPLIT_EXACT_V5_SPILL12",
                pattern_label="mixed_hot_cold",
            ),
            31,
        )
        self.assertEqual(
            first_mixed_failure_step(
                fixture,
                guarded_predictions=guarded_predictions,
                stack_name="REFRESHED_GUARDED_SPLIT_EXACT_V5_SPILL12",
                pattern_label="append_hot_region",
            ),
            40,
        )


if __name__ == "__main__":
    unittest.main()
