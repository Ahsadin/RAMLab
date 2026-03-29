from __future__ import annotations

import unittest

from benchmarks.realworld import exp68_archer_grouped_page_surface_v1 as exp68


class Exp68ArcherGroupedPageSurfaceV1Test(unittest.TestCase):
    def test_group_encoding_only_takes_bounded_half_credit_for_cross_page_savings(self) -> None:
        page_a = (b"ABCD" * 1024)
        page_b = (b"ABCD" * 1024)

        encoding = exp68._build_group_encoding(
            [page_a, page_b],
            average_pair_confidence=1.0,
        )

        self.assertEqual(encoding.page_count, 2)
        self.assertLess(encoding.stored_bytes, encoding.individual_stored_bytes)
        self.assertGreaterEqual(encoding.stored_bytes, encoding.grouped_stored_bytes)

    def test_scorecard_update_closes_archer_when_refs_are_non_worse(self) -> None:
        exp55_rows = {
            "pool_a": exp68.Exp68PoolRow(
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
                grouped_page_movement_count=0,
                average_grouped_metadata_overhead_bytes=0.0,
                deterministic_lookup_status="deterministic_line_lookup",
                direct_update_support_status="kept_direct_update_support",
                fused_operator_support_status="kept_tier_b_read_and_write",
                note="test",
            )
        }
        exp64_rows = {
            "pool_a": exp68.Exp68PoolRow(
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
                grouped_page_movement_count=0,
                average_grouped_metadata_overhead_bytes=0.0,
                deterministic_lookup_status="deterministic_line_lookup",
                direct_update_support_status="kept_direct_update_support",
                fused_operator_support_status="kept_tier_b_read_and_write",
                note="test",
            )
        }
        archer_rows = {
            "pool_a": exp68.Exp68PoolRow(
                pool_name="pool_a",
                system_id="ARCHER",
                system_label="Archer",
                comparison_method="proxy_adapter",
                adapter_kind="proxy_adapter",
                exact_correct=True,
                effective_capacity_multiplier=2.3,
                bytes_touched_proxy=2000,
                hot_materialization_count=5,
                full_page_materialization_count=5,
                grouped_page_movement_count=20,
                average_grouped_metadata_overhead_bytes=100.0,
                deterministic_lookup_status="pte_flag_then_group_handle_then_vhandle_lookup",
                direct_update_support_status="swap_cache_write_then_dirty_group_recompress",
                fused_operator_support_status="no_fused_operator_support",
                note="test",
            )
        }

        payload = exp68._build_scorecard_update(exp55_rows, exp64_rows, archer_rows)

        decision = payload["decisions"][0]
        self.assertEqual(decision["comparator_id"], "ARCHER")
        self.assertEqual(decision["status"], "subsumed_with_evidence")
        self.assertIn("Exp68 built a bounded Archer grouped-page proxy", decision["blocking_gap"])


if __name__ == "__main__":
    unittest.main()
