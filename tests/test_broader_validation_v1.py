from __future__ import annotations

import unittest

from benchmarks.realworld.broader_validation_v1 import (
    DEFAULT_BROADER_RUNS,
    _build_route_rows,
    _load_validation_inputs,
    first_mixed_failure_step,
    first_update_failure_step,
)


class BroaderValidationV1Test(unittest.TestCase):
    def test_existing_broader_pages_route_cleanly_under_winner(self) -> None:
        fixtures, guarded_predictions = _load_validation_inputs(list(DEFAULT_BROADER_RUNS))
        route_rows = _build_route_rows(fixtures, guarded_predictions)
        rows = [
            row
            for row in route_rows
            if row.dataset_name == "existing_broader_pages"
            and row.stack_name == "REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8"
        ]

        self.assertEqual(len(rows), 34)
        self.assertEqual(sum(1 for row in rows if row.routed_non_raw), 10)
        self.assertEqual(sum(1 for row in rows if row.started_compressed), 10)
        self.assertTrue(all(row.routed_compressed_hit for row in rows if row.routed_non_raw))

    def test_adversarial_spill8_page_exposes_broader_failure(self) -> None:
        fixtures, guarded_predictions = _load_validation_inputs(list(DEFAULT_BROADER_RUNS))
        fixture = next(fixture for fixture in fixtures if fixture.page_id == "exp24_adversarial_spill8_seed1")

        self.assertEqual(guarded_predictions[fixture.page_id], "mixed-irregular")
        self.assertEqual(
            first_update_failure_step(
                fixture,
                guarded_predictions=guarded_predictions,
                stack_name="REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8",
                pattern_label="mixed_hot_cold",
            ),
            27,
        )
        self.assertEqual(
            first_mixed_failure_step(
                fixture,
                guarded_predictions=guarded_predictions,
                stack_name="REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8",
                pattern_label="mixed_hot_cold",
            ),
            43,
        )


if __name__ == "__main__":
    unittest.main()
