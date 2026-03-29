from __future__ import annotations

import unittest
from unittest import mock

from benchmarks.realworld import exp63_dmu_larger_family_redesign_v1 as exp63


class Exp63DmuLargerFamilyRedesignV1Test(unittest.TestCase):
    def test_route_match_targets_repeated_and_tokenizable_only(self) -> None:
        repeated_page = ((b"foo=bar;\n" * 400)[:4096]).ljust(4096, b" ")
        tokenizable_page = bytes(4096)

        self.assertTrue(exp63._dict_tile_route_matches(repeated_page, "repeated_only"))
        with mock.patch.object(exp63, "_classify_from_bytes", return_value="tokenizable-text-code"):
            self.assertFalse(exp63._dict_tile_route_matches(tokenizable_page, "repeated_only"))
            self.assertTrue(exp63._dict_tile_route_matches(tokenizable_page, "repeated_and_tokenizable"))

    def test_scorecard_update_keeps_dmu_open_when_two_pool_deficits_remain(self) -> None:
        main_variant = exp63.Exp63VariantRow(
            system_id="EXP63_REPEATED_TOKEN",
            system_label="Exp63 repeated+tokenizable dict-tile rescue",
            route_rule_text="bounded dict-tile route",
            improved_pool_count_vs_exp62=3,
            improved_pool_count_vs_exp55=3,
            min_capacity_gain_vs_exp62=0.27,
            max_capacity_gain_vs_exp62=0.31,
            min_capacity_gain_vs_exp55=0.34,
            max_capacity_gain_vs_exp55=0.39,
            min_remaining_dmu_gap=-0.13,
            max_remaining_dmu_gap=0.08,
            dmu_lead_pool_count=2,
            exp63_lead_pool_count=1,
            total_bytes_touched_delta_vs_exp62=6000000,
            total_hot_materialization_delta_vs_exp62=0,
            min_same_model_spill16_minus_spill14=0.004,
            max_same_model_spill16_minus_spill14=0.005,
            exact_correct_all_pools=True,
            verdict="selected_main_candidate",
            note="test",
        )
        comparison_rows = [
            exp63.Exp63ComparisonRow(
                pool_name="pool_a",
                exp55_capacity_multiplier=1.45,
                exp62_capacity_multiplier=1.55,
                dmu_capacity_multiplier=1.90,
                exp63_repeated_only_capacity_multiplier=1.82,
                exp63_repeated_token_capacity_multiplier=1.86,
                exp63_main_minus_exp62_capacity_multiplier=0.31,
                exp63_main_minus_exp55_capacity_multiplier=0.41,
                dmu_minus_exp63_main_capacity_multiplier=0.04,
                dmu_gap_narrowed_vs_exp62=0.31,
                exp55_bytes_touched_proxy=10,
                exp62_bytes_touched_proxy=9,
                dmu_bytes_touched_proxy=100,
                exp63_repeated_only_bytes_touched_proxy=20,
                exp63_repeated_token_bytes_touched_proxy=30,
                exp55_hot_materialization_count=0,
                exp62_hot_materialization_count=0,
                dmu_hot_materialization_count=10,
                exp63_main_hot_materialization_count=0,
                exp55_same_model_spill16_minus_spill14=0.003,
                exp62_same_model_spill16_minus_spill14=0.003,
                exp63_repeated_only_same_model_spill16_minus_spill14=0.004,
                exp63_repeated_token_same_model_spill16_minus_spill14=0.005,
                remaining_dmu_capacity_deficit_by_pool=0.04,
                note="test",
            ),
            exp63.Exp63ComparisonRow(
                pool_name="pool_b",
                exp55_capacity_multiplier=1.46,
                exp62_capacity_multiplier=1.56,
                dmu_capacity_multiplier=1.69,
                exp63_repeated_only_capacity_multiplier=1.79,
                exp63_repeated_token_capacity_multiplier=1.83,
                exp63_main_minus_exp62_capacity_multiplier=0.27,
                exp63_main_minus_exp55_capacity_multiplier=0.37,
                dmu_minus_exp63_main_capacity_multiplier=-0.14,
                dmu_gap_narrowed_vs_exp62=0.27,
                exp55_bytes_touched_proxy=10,
                exp62_bytes_touched_proxy=9,
                dmu_bytes_touched_proxy=100,
                exp63_repeated_only_bytes_touched_proxy=20,
                exp63_repeated_token_bytes_touched_proxy=30,
                exp55_hot_materialization_count=0,
                exp62_hot_materialization_count=0,
                dmu_hot_materialization_count=10,
                exp63_main_hot_materialization_count=0,
                exp55_same_model_spill16_minus_spill14=0.003,
                exp62_same_model_spill16_minus_spill14=0.003,
                exp63_repeated_only_same_model_spill16_minus_spill14=0.004,
                exp63_repeated_token_same_model_spill16_minus_spill14=0.004,
                remaining_dmu_capacity_deficit_by_pool=-0.14,
                note="test",
            ),
        ]

        payload = exp63._build_scorecard_update(main_variant, comparison_rows)

        decision = payload["decisions"][0]
        self.assertEqual(decision["comparator_id"], "DMU")
        self.assertEqual(decision["status"], "open_gap")
        self.assertIn("EXP63_REPEATED_TOKEN", decision["blocking_gap"])
        self.assertIn("pool_a", decision["blocking_gap"])
        self.assertIn("pool_b", decision["blocking_gap"])
        self.assertEqual(decision["limitations_ref"], str(exp63.EXP60_LIMITATIONS_PATH))


if __name__ == "__main__":
    unittest.main()
