from __future__ import annotations

import unittest

from benchmarks.realworld import exp62_dmu_gap_targeted_redesign_v1 as exp62


class Exp62DmuGapTargetedRedesignV1Test(unittest.TestCase):
    def test_zero_sparse_rule_covers_sparse_pages_but_zero_only_does_not(self) -> None:
        sparse_page = (b"\x00" * 3072) + (b"\x01" * 1024)

        self.assertFalse(exp62._rescue_rule_matches(sparse_page, "zero_only"))
        self.assertTrue(exp62._rescue_rule_matches(sparse_page, "zero_sparse"))

    def test_rescued_family_label_only_changes_raw_abstains(self) -> None:
        variant = next(spec for spec in exp62.VARIANT_SPECS if spec.system_id == "EXP62_ZERO_SPARSE")
        zero_page = bytes(4096)

        self.assertEqual(exp62._rescued_family_label("RAW", zero_page, variant), "mixed-irregular")
        self.assertEqual(exp62._rescued_family_label("delta-friendly", zero_page, variant), "delta-friendly")

    def test_scorecard_update_keeps_dmu_open_when_gap_remains(self) -> None:
        main_variant = exp62.Exp62VariantRow(
            system_id="EXP62_ZERO_SPARSE",
            system_label="Exp62 zero+sparse RAW rescue",
            rescue_rule_text="bounded rescue",
            improved_pool_count_vs_exp55=3,
            min_capacity_gain_vs_exp55=0.08,
            max_capacity_gain_vs_exp55=0.09,
            min_remaining_dmu_gap=0.14,
            max_remaining_dmu_gap=0.39,
            total_bytes_touched_delta_vs_exp55=-1000,
            total_hot_materialization_delta_vs_exp55=0,
            min_same_model_spill16_minus_spill14=0.003,
            max_same_model_spill16_minus_spill14=0.003,
            exact_correct_all_pools=True,
            verdict="selected_main_candidate",
            note="test",
        )
        comparison_rows = [
            exp62.Exp62ComparisonRow(
                pool_name="pool",
                exp55_capacity_multiplier=1.4,
                dmu_capacity_multiplier=1.9,
                exp62_zero_only_capacity_multiplier=1.47,
                exp62_zero_sparse_capacity_multiplier=1.52,
                exp62_main_minus_exp55_capacity_multiplier=0.12,
                dmu_minus_exp62_main_capacity_multiplier=0.38,
                dmu_gap_narrowed_vs_exp55=0.12,
                exp55_bytes_touched_proxy=100,
                dmu_bytes_touched_proxy=1000,
                exp62_zero_only_bytes_touched_proxy=90,
                exp62_zero_sparse_bytes_touched_proxy=85,
                exp55_hot_materialization_count=0,
                dmu_hot_materialization_count=10,
                exp62_zero_sparse_hot_materialization_count=0,
                exp55_same_model_spill16_minus_spill14=0.003,
                exp62_zero_only_same_model_spill16_minus_spill14=0.003,
                exp62_zero_sparse_same_model_spill16_minus_spill14=0.003,
                note="test",
            )
        ]

        payload = exp62._build_scorecard_update(main_variant, comparison_rows)

        decision = payload["decisions"][0]
        self.assertEqual(decision["comparator_id"], "DMU")
        self.assertEqual(decision["status"], "open_gap")
        self.assertIn("EXP62_ZERO_SPARSE", decision["blocking_gap"])
        self.assertEqual(decision["limitations_ref"], str(exp62.EXP60_LIMITATIONS_PATH))


if __name__ == "__main__":
    unittest.main()
