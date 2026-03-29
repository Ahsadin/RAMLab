from __future__ import annotations

import unittest

from benchmarks.realworld import exp70_baryon_system_program_v1 as exp70


class Exp70BaryonSystemProgramV1Test(unittest.TestCase):
    def test_exp70_variants_are_exact_and_improve_on_exp69(self) -> None:
        pool_rows, summary_rows, comparison_rows, variant_rows, scorecard_update = exp70.run_exp70()

        self.assertTrue(pool_rows)
        self.assertEqual(len(comparison_rows), 3)
        self.assertEqual(len(variant_rows), 2)
        main_summary = next(row for row in summary_rows if row.system_id == exp70.VARIANT_SPECS[0].system_id)
        variant_summary = next(row for row in summary_rows if row.system_id == exp70.VARIANT_SPECS[1].system_id)
        self.assertTrue(main_summary.exact_correct_all_pools)
        self.assertTrue(variant_summary.exact_correct_all_pools)
        self.assertEqual(main_summary.total_full_page_materialization_count, 0)
        self.assertEqual(main_summary.deterministic_lookup_status, exp70.DETERMINISTIC_LOOKUP_STATUS)
        self.assertEqual(main_summary.direct_update_support_status, exp70.DIRECT_UPDATE_SUPPORT_STATUS)
        self.assertEqual(main_summary.fused_operator_support_status, exp70.FUSED_OPERATOR_SUPPORT_STATUS)
        for row in comparison_rows:
            self.assertGreater(row.exp70_main_effective_capacity_multiplier, row.exp69_effective_capacity_multiplier)

        decision = scorecard_update["decisions"][0]
        self.assertEqual(decision["comparator_id"], exp70.BARYON_SYSTEM_ID)
        self.assertIn(decision["status"], {"open_gap", "subsumed_with_evidence"})


if __name__ == "__main__":
    unittest.main()
