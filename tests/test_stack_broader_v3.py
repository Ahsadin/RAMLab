from __future__ import annotations

import unittest

from benchmarks.realworld import stack_broader_v3 as exp28


class StackBroaderV3Test(unittest.TestCase):
    def test_winner_stays_clean_on_existing_and_broader_structured_pages(self) -> None:
        fixtures, guarded_predictions = exp28._load_validation_inputs(list(exp28.DEFAULT_BROADER_RUNS))
        route_rows = exp28._build_route_rows(fixtures, guarded_predictions)

        existing_rows = [
            row
            for row in route_rows
            if row.dataset_name == exp28.DATASET_EXISTING
            and row.stack_name == "REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14"
        ]
        structured_rows = [
            row
            for row in route_rows
            if row.dataset_name == exp28.DATASET_STRUCTURED
            and row.stack_name == "REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14"
        ]

        self.assertEqual(len(existing_rows), 34)
        self.assertTrue(all(row.routed_compressed_hit for row in existing_rows if row.routed_non_raw))

        self.assertEqual(len(structured_rows), 12)
        self.assertTrue(all(row.started_compressed for row in structured_rows))
        self.assertTrue(all(row.routed_compressed_hit for row in structured_rows))

    def test_spill14_frontier_exposes_next_guarded_v6_cliff(self) -> None:
        fixtures, guarded_predictions = exp28._load_validation_inputs(list(exp28.DEFAULT_BROADER_RUNS))
        spill13 = next(fixture for fixture in fixtures if fixture.page_id == "exp28_irregular_spill13_seed1")
        spill14 = next(fixture for fixture in fixtures if fixture.page_id == "exp28_irregular_spill14_seed1")

        self.assertEqual(guarded_predictions[spill13.page_id], "mixed-irregular")
        self.assertEqual(guarded_predictions[spill14.page_id], "mixed-irregular")

        spill14_v4 = exp28.exp27._build_stack_start_state(
            spill14,
            guarded_predictions,
            "IRREGULAR_LINE_V4_SPILL12",
        )
        spill14_guarded_v5 = exp28.exp27._build_stack_start_state(
            spill14,
            guarded_predictions,
            "REFRESHED_GUARDED_SPLIT_EXACT_V5_SPILL12",
        )
        spill14_guarded_v6 = exp28.exp27._build_stack_start_state(
            spill14,
            guarded_predictions,
            "REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14",
        )

        self.assertFalse(spill14_v4.started_compressed)
        self.assertEqual(spill14_v4.current_format, "RAW")
        self.assertFalse(spill14_guarded_v5.started_compressed)
        self.assertEqual(spill14_guarded_v5.current_format, "RAW")
        self.assertTrue(spill14_guarded_v6.started_compressed)
        self.assertEqual(spill14_guarded_v6.current_format, "IRREGULAR_LINE_V5_SPILL14")

        self.assertEqual(
            exp28.first_update_failure_step(
                spill13,
                guarded_predictions=guarded_predictions,
                stack_name="REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14",
                pattern_label="append_hot_region",
            ),
            48,
        )
        self.assertEqual(
            exp28.first_mixed_failure_step(
                spill13,
                guarded_predictions=guarded_predictions,
                stack_name="REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14",
                pattern_label="append_hot_region",
            ),
            48,
        )
        self.assertEqual(
            exp28.first_update_failure_step(
                spill14,
                guarded_predictions=guarded_predictions,
                stack_name="REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14",
                pattern_label="append_hot_region",
            ),
            40,
        )
        self.assertEqual(
            exp28.first_mixed_failure_step(
                spill14,
                guarded_predictions=guarded_predictions,
                stack_name="REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14",
                pattern_label="append_hot_region",
            ),
            40,
        )


if __name__ == "__main__":
    unittest.main()
