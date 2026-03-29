from __future__ import annotations

import unittest

from benchmarks.realworld import exp64_dmu_architecture_redesign_v1 as exp64


class Exp64DmuArchitectureRedesignV1Test(unittest.TestCase):
    def test_chunk_lz_encoding_uses_bounded_metadata(self) -> None:
        page = ((b"const value = 42;\n" * 256)[:4096]).ljust(4096, b" ")

        encoding = exp64.encode_chunk_lz(page, 512)

        self.assertIsNotNone(encoding)
        self.assertEqual(encoding.chunk_size_bytes, 512)
        self.assertEqual(encoding.metadata_bytes, exp64.CHUNK_LZ_HEADER_BYTES + (4096 // 512) * exp64.CHUNK_LZ_OFFSET_BYTES)
        self.assertLess(encoding.stored_size, len(page))

    def test_scorecard_update_closes_dmu_when_no_deficits_remain(self) -> None:
        main_variant = exp64.Exp64VariantRow(
            system_id="EXP64_CHUNK_LZ_512",
            system_label="Exp64 chunk-local exact LZ (512B chunks)",
            chunk_size_bytes=512,
            improved_pool_count_vs_exp63=3,
            improved_pool_count_vs_exp62=3,
            closed_dmu_pool_count=3,
            min_capacity_gain_vs_exp63=0.70,
            max_capacity_gain_vs_exp63=0.75,
            min_capacity_gain_vs_exp62=1.00,
            max_capacity_gain_vs_exp62=1.10,
            min_remaining_dmu_gap=-0.90,
            max_remaining_dmu_gap=-0.60,
            total_bytes_touched_delta_vs_exp63=-5000000,
            total_hot_materialization_delta_vs_exp63=0,
            min_same_model_spill16_minus_spill14=0.0,
            max_same_model_spill16_minus_spill14=0.0,
            preserves_rotation_win_vs_dmu=True,
            exact_correct_all_pools=True,
            verdict="selected_main_candidate",
            note="test",
        )
        comparison_rows = [
            exp64.Exp64ComparisonRow(
                pool_name="pool_a",
                exp55_capacity_multiplier=1.4,
                exp62_capacity_multiplier=1.5,
                exp63_capacity_multiplier=1.8,
                dmu_capacity_multiplier=1.9,
                exp64_chunk_lz_256_capacity_multiplier=2.4,
                exp64_chunk_lz_512_capacity_multiplier=2.6,
                exp64_main_minus_exp63_capacity_multiplier=0.8,
                exp64_main_minus_exp62_capacity_multiplier=1.1,
                exp64_main_minus_exp55_capacity_multiplier=1.2,
                dmu_minus_exp64_main_capacity_multiplier=-0.7,
                dmu_gap_narrowed_vs_exp63=0.8,
                exp55_bytes_touched_proxy=10,
                exp62_bytes_touched_proxy=9,
                exp63_bytes_touched_proxy=30,
                dmu_bytes_touched_proxy=100,
                exp64_chunk_lz_256_bytes_touched_proxy=8,
                exp64_chunk_lz_512_bytes_touched_proxy=9,
                exp55_hot_materialization_count=0,
                exp62_hot_materialization_count=0,
                exp63_hot_materialization_count=0,
                dmu_hot_materialization_count=10,
                exp64_main_hot_materialization_count=0,
                exp55_same_model_spill16_minus_spill14=0.003,
                exp62_same_model_spill16_minus_spill14=0.003,
                exp63_same_model_spill16_minus_spill14=0.005,
                exp64_chunk_lz_256_same_model_spill16_minus_spill14=0.0,
                exp64_chunk_lz_512_same_model_spill16_minus_spill14=0.0,
                remaining_dmu_capacity_deficit_by_pool=-0.7,
                note="test",
            )
        ]

        payload = exp64._build_scorecard_update(main_variant, comparison_rows)

        decision = payload["decisions"][0]
        self.assertEqual(decision["comparator_id"], "DMU")
        self.assertEqual(decision["status"], "subsumed_with_evidence")
        self.assertIn("EXP64_CHUNK_LZ_512", decision["blocking_gap"])
        self.assertIn("removed the remaining DMU capacity crossover", decision["blocking_gap"])
        self.assertEqual(decision["limitations_ref"], str(exp64.EXP60_LIMITATIONS_PATH))


if __name__ == "__main__":
    unittest.main()
