from __future__ import annotations

import unittest

from benchmarks.realworld.requirements_ablation import (
    build_pool_comparison_rows,
    derive_requirement_spec,
    run_residency_requirements_ablation,
    run_update_requirements_ablation,
)
from benchmarks.realworld.residency_policy import run_residency_policy_simulation


class RequirementsAblationTest(unittest.TestCase):
    def test_requirements_ablation_supports_split_exact_families(self) -> None:
        runs = [
            "pointer_heavy_fixture_run",
            "delta_heavy_fixture_run",
            "mixed_irregular_fixture_run",
        ]

        requirement_spec, requirement_rows = derive_requirement_spec(runs)
        update_rows, update_summary_rows = run_update_requirements_ablation(runs, requirement_spec)
        residency_rows, residency_summary_rows = run_residency_requirements_ablation(runs, requirement_spec)
        comparison_rows = build_pool_comparison_rows(
            residency_summary_rows,
            run_residency_policy_simulation(runs),
        )

        self.assertTrue(requirement_rows)
        self.assertTrue(update_rows)
        self.assertTrue(residency_rows)
        self.assertEqual(requirement_spec.base_exception_bytes, 8)
        self.assertEqual(requirement_spec.wider_local_delta_extra_bytes, 6)
        self.assertEqual(requirement_spec.fixed_line_slack_bytes_by_family["mixed-irregular"], 24)

        update_by_key = {
            (row.scenario_name, row.probe_family_label, row.pattern_label): row
            for row in update_summary_rows
        }
        self.assertEqual(
            update_by_key[("UNIFIED_STRUCTURED_REQUIREMENTS", "mixed-irregular", "append_hot_region")].average_updates_completed_while_compressed,
            0.0,
        )
        self.assertEqual(
            update_by_key[("SPLIT_REFERENCE", "mixed-irregular", "append_hot_region")].average_updates_completed_while_compressed,
            39.0,
        )
        self.assertEqual(
            update_by_key[("SPLIT_WITH_LINE_SLACK", "mixed-irregular", "pointer_churn_hotset")].final_survival_fraction,
            1.0,
        )

        residency_by_key = {(row.scenario_name, row.pool_name): row for row in residency_summary_rows}
        self.assertGreater(
            residency_by_key[("SPLIT_FULL_REQUIREMENTS", "balanced_structured_irregular_pages")].effective_capacity_multiplier,
            residency_by_key[("UNIFIED_STRUCTURED_REQUIREMENTS", "balanced_structured_irregular_pages")].effective_capacity_multiplier,
        )
        self.assertGreater(
            residency_by_key[("SPLIT_WITH_LINE_SLACK", "churn_heavy_mix")].average_useful_compressed_lifetime_per_page,
            residency_by_key[("SPLIT_REFERENCE", "churn_heavy_mix")].average_useful_compressed_lifetime_per_page,
        )
        self.assertGreater(
            residency_by_key[("SPLIT_FULL_REQUIREMENTS", "churn_heavy_mix")].effective_capacity_multiplier,
            residency_by_key[("UNIFIED_STRUCTURED_REQUIREMENTS", "churn_heavy_mix")].effective_capacity_multiplier,
        )

        comparison_by_key = {(row.scenario_name, row.pool_name): row for row in comparison_rows}
        self.assertGreater(
            comparison_by_key[("SPLIT_FULL_REQUIREMENTS", "churn_heavy_mix")].delta_vs_practical_family_aware_capacity_multiplier,
            0.4,
        )
        self.assertGreater(
            comparison_by_key[("SPLIT_WITH_LINE_SLACK", "churn_heavy_mix")].delta_vs_practical_family_aware_lifetime,
            18.0,
        )


if __name__ == "__main__":
    unittest.main()
