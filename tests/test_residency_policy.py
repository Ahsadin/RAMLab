from __future__ import annotations

import unittest

from benchmarks.realworld.residency_policy import run_residency_policy_simulation


class ResidencyPolicyTest(unittest.TestCase):
    def test_residency_policy_outputs_expected_pool_policy_matrix(self) -> None:
        rows = run_residency_policy_simulation(
            [
                "pointer_heavy_fixture_run",
                "delta_heavy_fixture_run",
                "mixed_irregular_fixture_run",
            ]
        )

        self.assertEqual(len(rows), 15)

        by_key = {(row.pool_name, row.policy_name): row for row in rows}
        expected_pools = {
            "mostly_structured_pages",
            "balanced_structured_irregular_pages",
            "churn_heavy_mix",
        }
        expected_policies = {
            "ALWAYS_RAW",
            "PROMOTE_ON_INVALIDATE",
            "CURRENT_ADAPTIVE",
            "PRACTICAL_FAMILY_AWARE",
            "ORACLE_UPPER_BOUND",
        }
        self.assertEqual({pool for pool, _ in by_key}, expected_pools)
        self.assertEqual({policy for _, policy in by_key}, expected_policies)

        always_raw = by_key[("mostly_structured_pages", "ALWAYS_RAW")]
        self.assertEqual(always_raw.effective_capacity_multiplier, 1.0)
        self.assertEqual(always_raw.average_compressed_page_count_over_time, 0.0)
        self.assertEqual(always_raw.supports_original_ram_idea, "not_at_all")

        practical_balanced = by_key[("balanced_structured_irregular_pages", "PRACTICAL_FAMILY_AWARE")]
        current_balanced = by_key[("balanced_structured_irregular_pages", "CURRENT_ADAPTIVE")]
        promote_balanced = by_key[("balanced_structured_irregular_pages", "PROMOTE_ON_INVALIDATE")]
        oracle_balanced = by_key[("balanced_structured_irregular_pages", "ORACLE_UPPER_BOUND")]

        self.assertTrue(practical_balanced.exact_correct)
        self.assertTrue(practical_balanced.long_enough_to_matter)
        self.assertGreater(practical_balanced.effective_capacity_multiplier, 1.0)
        self.assertGreater(
            practical_balanced.effective_capacity_multiplier,
            promote_balanced.effective_capacity_multiplier,
        )
        self.assertLessEqual(
            practical_balanced.effective_capacity_multiplier,
            oracle_balanced.effective_capacity_multiplier,
        )
        self.assertLess(
            practical_balanced.cumulative_bytes_touched_proxy,
            current_balanced.cumulative_bytes_touched_proxy,
        )
        self.assertLess(
            practical_balanced.cumulative_write_amplification_proxy,
            current_balanced.cumulative_write_amplification_proxy,
        )

        churn_practical = by_key[("churn_heavy_mix", "PRACTICAL_FAMILY_AWARE")]
        churn_current = by_key[("churn_heavy_mix", "CURRENT_ADAPTIVE")]
        self.assertTrue(churn_practical.exact_correct)
        self.assertFalse(churn_practical.long_enough_to_matter)
        self.assertEqual(churn_practical.supports_original_ram_idea, "weakly")
        self.assertGreaterEqual(
            churn_current.effective_capacity_multiplier,
            churn_practical.effective_capacity_multiplier,
        )

        for pool_name in expected_pools:
            self.assertEqual(
                by_key[(pool_name, "ORACLE_UPPER_BOUND")].deployable_class,
                "oracle-upper-bound",
            )


if __name__ == "__main__":
    unittest.main()
