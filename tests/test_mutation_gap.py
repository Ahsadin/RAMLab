from __future__ import annotations

import unittest

from benchmarks.realworld.mutation_gap import (
    run_residency_mutation_gap,
    run_update_mutation_gap,
    build_family_synthesis,
)


class MutationGapTest(unittest.TestCase):
    def test_mutation_gap_finds_stable_dominant_causes_on_checked_corpus(self) -> None:
        runs = [
            "pointer_heavy_fixture_run",
            "delta_heavy_fixture_run",
            "mixed_irregular_fixture_run",
        ]

        update_rows, update_summary_rows = run_update_mutation_gap(runs)
        residency_rows, residency_summary_rows = run_residency_mutation_gap(runs)
        family_rows = build_family_synthesis(update_summary_rows, residency_summary_rows)

        self.assertTrue(update_rows)
        self.assertTrue(residency_rows)
        self.assertEqual(len(update_summary_rows), 24)
        self.assertEqual(len(residency_summary_rows), 6)
        self.assertEqual(len(family_rows), 3)

        summary_by_key = {
            (row.probe_family_label, row.format_name, row.pattern_label): row
            for row in update_summary_rows
        }
        self.assertEqual(
            summary_by_key[("mixed-irregular", "BASE_DELTA", "append_hot_region")].dominant_first_failure_cause,
            "already_incompressible_or_raw_only",
        )
        self.assertEqual(
            summary_by_key[("delta-friendly", "BASE_DELTA", "append_hot_region")].dominant_first_failure_cause,
            "delta_width_overflow",
        )
        self.assertEqual(
            summary_by_key[("pointer-rich", "BASE_DELTA", "pointer_churn_hotset")].dominant_first_failure_cause,
            "base_shift_invalidation",
        )
        self.assertEqual(
            summary_by_key[("pointer-rich", "FIXED_SIZE_LINE", "append_hot_region")].dominant_first_failure_cause,
            "fixed_line_slot_overflow",
        )

        residency_by_key = {(row.pool_name, row.policy_name): row for row in residency_summary_rows}
        self.assertEqual(
            residency_by_key[("mostly_structured_pages", "CURRENT_ADAPTIVE")].dominant_first_failure_cause,
            "base_shift_invalidation",
        )
        self.assertEqual(
            residency_by_key[("churn_heavy_mix", "CURRENT_ADAPTIVE")].dominant_first_failure_cause,
            "delta_width_overflow",
        )
        self.assertTrue(all(row.policy_alone_exhausted for row in residency_summary_rows))
        self.assertTrue(
            all(
                row.collapse_recompress_budget_exhaustion_fraction == 0.0
                and row.collapse_policy_missed_direct_update_fraction == 0.0
                for row in residency_summary_rows
            )
        )

        family_by_name = {row.probe_family_label: row for row in family_rows}
        self.assertEqual(family_by_name["delta-friendly"].dominant_gap_cause, "delta_width_overflow")
        self.assertEqual(family_by_name["pointer-rich"].dominant_gap_cause, "base_shift_invalidation")
        self.assertEqual(family_by_name["mixed-irregular"].dominant_gap_cause, "already_incompressible_or_raw_only")
        self.assertTrue(all(row.policy_alone_exhausted for row in family_rows))


if __name__ == "__main__":
    unittest.main()
