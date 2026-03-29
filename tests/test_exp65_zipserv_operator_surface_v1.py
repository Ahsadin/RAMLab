from __future__ import annotations

import unittest

from benchmarks.realworld import exp65_zipserv_operator_surface_v1 as exp65


class Exp65ZipServOperatorSurfaceV1Test(unittest.TestCase):
    def test_operator_surface_rows_capture_zipserv_read_only_coverage(self) -> None:
        rows = {row.pool_name: row for row in exp65._build_operator_surface_rows()}

        crossfire = rows["controller_crossfire_mix_96"]
        full_stack = rows["controller_full_stack_mix_120"]
        rotation = rows["controller_rotation_mix_72"]

        self.assertEqual(crossfire.total_access_count, 4096)
        self.assertEqual(crossfire.point_read_word_count, 866)
        self.assertEqual(crossfire.equality_first_match_count, 832)
        self.assertEqual(crossfire.point_write_word_count, 816)
        self.assertEqual(crossfire.point_increment_word_count, 800)
        self.assertEqual(crossfire.compare_and_swap_count, 782)
        self.assertEqual(crossfire.zipserv_operator_coverage, 0.415)
        self.assertEqual(full_stack.zipserv_operator_coverage, 0.416)
        self.assertEqual(rotation.zipserv_operator_coverage, 0.413)

    def test_scorecard_update_closes_zipserv_when_refs_are_non_worse(self) -> None:
        exp55_rows = {
            "pool_a": exp65.Exp65PoolRow(
                pool_name="pool_a",
                system_id="EXP55",
                system_label="Exp55",
                comparison_role="baseline",
                comparison_method="reference_system",
                adapter_kind="reference_system",
                exact_correct=True,
                effective_capacity_multiplier=1.4,
                bytes_touched_proxy=100,
                hot_materialization_count=0,
                full_page_materialization_count=0,
                fused_operator_hit_rate=0.7,
                operator_coverage=1.0,
                deterministic_line_lookup_status="deterministic_line_lookup",
                direct_update_support_status="kept_direct_update_support",
                fused_operator_support_status="kept_tier_b_read_and_write",
                note="test",
            )
        }
        exp64_rows = {
            "pool_a": exp65.Exp65PoolRow(
                pool_name="pool_a",
                system_id="EXP64_CHUNK_LZ_512",
                system_label="Exp64",
                comparison_role="reference",
                comparison_method="reference_system",
                adapter_kind="reference_system",
                exact_correct=True,
                effective_capacity_multiplier=2.6,
                bytes_touched_proxy=120,
                hot_materialization_count=0,
                full_page_materialization_count=0,
                fused_operator_hit_rate=0.99,
                operator_coverage=1.0,
                deterministic_line_lookup_status="deterministic_line_lookup",
                direct_update_support_status="kept_direct_update_support",
                fused_operator_support_status="kept_tier_b_read_and_write",
                note="test",
            )
        }
        zipserv_rows = {
            "pool_a": exp65.Exp65PoolRow(
                pool_name="pool_a",
                system_id="ZIPSERV",
                system_label="ZipServ",
                comparison_role="proxy",
                comparison_method="proxy_adapter",
                adapter_kind="proxy_adapter",
                exact_correct=True,
                effective_capacity_multiplier=2.2,
                bytes_touched_proxy=2000,
                hot_materialization_count=10,
                full_page_materialization_count=10,
                fused_operator_hit_rate=0.38,
                operator_coverage=0.415,
                deterministic_line_lookup_status="deterministic_line_lookup",
                direct_update_support_status="no_direct_compressed_update_support",
                fused_operator_support_status="read_only_fused_proxy",
                note="test",
            )
        }

        payload = exp65._build_scorecard_update(exp55_rows, exp64_rows, zipserv_rows)

        decision = payload["decisions"][0]
        self.assertEqual(decision["comparator_id"], "ZIPSERV")
        self.assertEqual(decision["status"], "subsumed_with_evidence")
        self.assertIn("Exp65 built a bounded ZipServ operator-surface proxy", decision["blocking_gap"])
        self.assertEqual(decision["limitations_ref"], str(exp65.LIMITATIONS_PATH))


if __name__ == "__main__":
    unittest.main()
