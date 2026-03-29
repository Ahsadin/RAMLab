from __future__ import annotations

import unittest

from benchmarks.realworld import exp69_operator_aware_gap_targeted_redesign_v1 as exp69


class Exp69OperatorAwareGapTargetedRedesignV1Test(unittest.TestCase):
    def test_choose_chunk_size_prefers_cold_route_for_lower_pressure_slots(self) -> None:
        class DummySlot:
            def __init__(self, target_operation_count: int):
                self.target_operation_count = target_operation_count

        main_variant = next(spec for spec in exp69.VARIANT_SPECS if spec.system_id == exp69.EXP69_MAIN_ID)
        self.assertEqual(exp69._choose_chunk_size(DummySlot(20), main_variant), exp69.EXP69_COLD_CHUNK_BYTES)
        self.assertEqual(exp69._choose_chunk_size(DummySlot(60), main_variant), exp69.EXP69_HOT_CHUNK_BYTES)

    def test_scorecard_update_closes_zipcxl_and_keeps_baryon_open_when_main_variant_beats_only_zipcxl(self) -> None:
        baryon_rows = {
            "pool_a": exp69.Exp69PoolRow(
                pool_name="pool_a",
                system_id="BARYON",
                system_label="Baryon",
                comparison_method="proxy_adapter",
                adapter_kind="proxy_adapter",
                exact_correct=True,
                effective_capacity_multiplier=4.0,
                bytes_touched_proxy=1000,
                hot_materialization_count=1,
                full_page_materialization_count=1,
                staged_or_remote_movement_count=10,
                average_control_metadata_overhead_bytes=100.0,
                routed_hot_chunk_slot_count=0,
                routed_cold_chunk_slot_count=0,
                retained_prior_route_slot_count=0,
                deterministic_lookup_status="staged_lookup",
                direct_update_support_status="limited",
                fused_operator_support_status="no",
                note="test",
            )
        }
        zipcxl_rows = {
            "pool_a": exp69.Exp69PoolRow(
                pool_name="pool_a",
                system_id="ZIPCXL",
                system_label="ZipCXL",
                comparison_method="proxy_adapter",
                adapter_kind="proxy_adapter",
                exact_correct=True,
                effective_capacity_multiplier=2.6,
                bytes_touched_proxy=5000,
                hot_materialization_count=10,
                full_page_materialization_count=10,
                staged_or_remote_movement_count=20,
                average_control_metadata_overhead_bytes=200.0,
                routed_hot_chunk_slot_count=0,
                routed_cold_chunk_slot_count=0,
                retained_prior_route_slot_count=0,
                deterministic_lookup_status="remote_lookup",
                direct_update_support_status="buffered",
                fused_operator_support_status="no",
                note="test",
            )
        }
        exp69_main_rows = {
            "pool_a": exp69.Exp69PoolRow(
                pool_name="pool_a",
                system_id=exp69.EXP69_MAIN_ID,
                system_label="Exp69 main",
                comparison_method=exp69.EXP69_COMPARISON_METHOD,
                adapter_kind=exp69.EXP69_ADAPTER_KIND,
                exact_correct=True,
                effective_capacity_multiplier=3.1,
                bytes_touched_proxy=1200,
                hot_materialization_count=0,
                full_page_materialization_count=0,
                staged_or_remote_movement_count=0,
                average_control_metadata_overhead_bytes=20.0,
                routed_hot_chunk_slot_count=1,
                routed_cold_chunk_slot_count=1,
                retained_prior_route_slot_count=0,
                deterministic_lookup_status=exp69.DETERMINISTIC_LOOKUP_STATUS,
                direct_update_support_status=exp69.DIRECT_UPDATE_SUPPORT_STATUS,
                fused_operator_support_status=exp69.FUSED_OPERATOR_SUPPORT_STATUS,
                note="test",
            )
        }

        payload = exp69._build_scorecard_update(
            baryon_rows=baryon_rows,
            zipcxl_rows=zipcxl_rows,
            exp69_main_rows=exp69_main_rows,
        )

        zipcxl_decision = next(item for item in payload["decisions"] if item["comparator_id"] == "ZIPCXL")
        baryon_decision = next(item for item in payload["decisions"] if item["comparator_id"] == "BARYON")
        self.assertEqual(zipcxl_decision["status"], "subsumed_with_evidence")
        self.assertEqual(baryon_decision["status"], "open_gap")
        self.assertIn("ZipCXL", zipcxl_decision["blocking_gap"])
        self.assertIn("Baryon", baryon_decision["blocking_gap"])


if __name__ == "__main__":
    unittest.main()
