from __future__ import annotations

import unittest

from benchmarks.realworld import exp67_zipcxl_tiered_cxl_surface_v1 as exp67


class Exp67ZipCxlTieredCxlSurfaceV1Test(unittest.TestCase):
    def test_blocks_for_equality_stop_after_first_matching_1k_block(self) -> None:
        page = bytearray(4096)
        target_index = 300
        page[target_index * 8: (target_index + 1) * 8] = (777).to_bytes(8, byteorder="little", signed=False)
        encoding = exp67.ZipCxlEncoding(
            mode=exp67.ZIPCXL_1K_MODE,
            block_stored_bytes=(256, 256, 256, 256),
            block_raw_bytes=(1024, 1024, 1024, 1024),
            total_stored_bytes=1056,
            metadata_bytes=32,
            compression_ratio=3.879,
        )

        blocks = exp67._blocks_for_query(bytes(page), exp67.EqualityFirstMatchQuery(target=777), encoding)

        self.assertEqual(blocks, [0, 1, 2])

    def test_scorecard_update_keeps_zipcxl_open_when_capacity_still_leads(self) -> None:
        exp55_rows = {
            "pool_a": exp67.Exp67PoolRow(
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
                remote_tier_movement_count=0,
                average_remote_tier_metadata_overhead_bytes=0.0,
                deterministic_lookup_status="deterministic_line_lookup",
                direct_update_support_status="kept_direct_update_support",
                fused_operator_support_status="kept_tier_b_read_and_write",
                note="test",
            )
        }
        exp64_rows = {
            "pool_a": exp67.Exp67PoolRow(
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
                remote_tier_movement_count=0,
                average_remote_tier_metadata_overhead_bytes=0.0,
                deterministic_lookup_status="deterministic_line_lookup",
                direct_update_support_status="kept_direct_update_support",
                fused_operator_support_status="kept_tier_b_read_and_write",
                note="test",
            )
        }
        zipcxl_rows = {
            "pool_a": exp67.Exp67PoolRow(
                pool_name="pool_a",
                system_id="ZIPCXL",
                system_label="ZipCXL",
                comparison_method="proxy_adapter",
                adapter_kind="proxy_adapter",
                exact_correct=True,
                effective_capacity_multiplier=2.7,
                bytes_touched_proxy=2000,
                hot_materialization_count=5,
                full_page_materialization_count=5,
                remote_tier_movement_count=50,
                average_remote_tier_metadata_overhead_bytes=300.0,
                deterministic_lookup_status="mapping_table_lookup_then_local_or_remote_block_lookup",
                direct_update_support_status="local_write_buffer_then_remote_writeback",
                fused_operator_support_status="no_fused_operator_support",
                note="test",
            )
        }

        payload = exp67._build_scorecard_update(exp55_rows, exp64_rows, zipcxl_rows)

        decision = payload["decisions"][0]
        self.assertEqual(decision["comparator_id"], "ZIPCXL")
        self.assertEqual(decision["status"], "open_gap")
        self.assertIn("bounded tiered-CXL proxy", decision["blocking_gap"])
        self.assertIn("ARCHER", decision["blocking_gap"])


if __name__ == "__main__":
    unittest.main()
