from __future__ import annotations

import unittest

from benchmarks.realworld import exp66_baryon_hybrid_staging_surface_v1 as exp66


class Exp66BaryonHybridStagingSurfaceV1Test(unittest.TestCase):
    def test_query_groups_for_equality_stop_after_first_match(self) -> None:
        page = bytearray(4096)
        target_index = 40
        page[target_index * 8: (target_index + 1) * 8] = (123).to_bytes(8, byteorder="little", signed=False)

        groups = exp66._query_groups(bytes(page), exp66.EqualityFirstMatchQuery(target=123))

        self.assertEqual(groups, [0, 1])

    def test_scorecard_update_keeps_baryon_open_when_capacity_still_leads(self) -> None:
        exp55_rows = {
            "pool_a": exp66.Exp66PoolRow(
                pool_name="pool_a",
                system_id="EXP55",
                system_label="Exp55",
                comparison_method="reference",
                adapter_kind="reference_system",
                exact_correct=True,
                effective_capacity_multiplier=1.4,
                bytes_touched_proxy=100,
                hot_materialization_count=0,
                full_page_materialization_count=0,
                staged_movement_count=0,
                average_staged_metadata_overhead_bytes=0.0,
                deterministic_lookup_status="deterministic_line_lookup",
                direct_update_support_status="kept_direct_update_support",
                fused_operator_support_status="kept_tier_b_read_and_write",
                note="test",
            )
        }
        exp64_rows = {
            "pool_a": exp66.Exp66PoolRow(
                pool_name="pool_a",
                system_id="EXP64_CHUNK_LZ_512",
                system_label="Exp64",
                comparison_method="reference",
                adapter_kind="reference_system",
                exact_correct=True,
                effective_capacity_multiplier=2.6,
                bytes_touched_proxy=120,
                hot_materialization_count=0,
                full_page_materialization_count=0,
                staged_movement_count=0,
                average_staged_metadata_overhead_bytes=0.0,
                deterministic_lookup_status="deterministic_line_lookup",
                direct_update_support_status="kept_direct_update_support",
                fused_operator_support_status="kept_tier_b_read_and_write",
                note="test",
            )
        }
        baryon_rows = {
            "pool_a": exp66.Exp66PoolRow(
                pool_name="pool_a",
                system_id="BARYON",
                system_label="Baryon",
                comparison_method="proxy_adapter",
                adapter_kind="proxy_adapter",
                exact_correct=True,
                effective_capacity_multiplier=4.4,
                bytes_touched_proxy=200,
                hot_materialization_count=3,
                full_page_materialization_count=3,
                staged_movement_count=50,
                average_staged_metadata_overhead_bytes=100.0,
                deterministic_lookup_status="staged_tag_and_remap_lookup",
                direct_update_support_status="limited_staged_sub_block_update",
                fused_operator_support_status="no_fused_operator_support",
                note="test",
            )
        }

        payload = exp66._build_scorecard_update(exp55_rows, exp64_rows, baryon_rows)

        decision = payload["decisions"][0]
        self.assertEqual(decision["comparator_id"], "BARYON")
        self.assertEqual(decision["status"], "open_gap")
        self.assertIn("bounded staged hybrid-memory proxy", decision["blocking_gap"])
        self.assertIn("ZIPCXL", decision["blocking_gap"])


if __name__ == "__main__":
    unittest.main()
