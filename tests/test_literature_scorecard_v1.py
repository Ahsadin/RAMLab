from __future__ import annotations

import unittest

from benchmarks.realworld import literature_scorecard_v1 as exp56
from benchmarks.realworld.prior_work_adapters import MANDATORY_COMPARATOR_IDS


class LiteratureScorecardV1Test(unittest.TestCase):
    def _normalize_repo_ref(self, value: str) -> str:
        return value.replace("\\", "/")

    def test_mandatory_comparators_are_all_present(self) -> None:
        baseline, rows, open_gap_payload = exp56.run_scorecard()

        self.assertEqual(tuple(row.comparator_id for row in rows), MANDATORY_COMPARATOR_IDS)
        self.assertTrue(baseline.exact_correct_all_pools)
        self.assertEqual(open_gap_payload["summary"]["mandatory_comparator_count"], len(MANDATORY_COMPARATOR_IDS))

    def test_scorecard_uses_latest_exact_tier_updates(self) -> None:
        baseline, rows, open_gap_payload = exp56.run_scorecard()

        self.assertEqual(baseline.baseline_model, exp56.FROZEN_BASELINE_MODEL)
        self.assertGreater(baseline.min_same_model_guarded_v7_minus_guarded_v6, 0.0)
        self.assertTrue(open_gap_payload["claim_allowed"])
        lcp_row = next(row for row in rows if row.comparator_id == "LCP")
        compresso_row = next(row for row in rows if row.comparator_id == "COMPRESSO")
        dmu_row = next(row for row in rows if row.comparator_id == "DMU")
        dylect_row = next(row for row in rows if row.comparator_id == "DYLECT")
        zipserv_row = next(row for row in rows if row.comparator_id == "ZIPSERV")
        baryon_row = next(row for row in rows if row.comparator_id == "BARYON")
        zipcxl_row = next(row for row in rows if row.comparator_id == "ZIPCXL")
        archer_row = next(row for row in rows if row.comparator_id == "ARCHER")
        self.assertEqual(lcp_row.comparison_method, "runnable_adapter")
        self.assertEqual(compresso_row.comparison_method, "proxy_adapter")
        self.assertEqual(dmu_row.comparison_method, "proxy_adapter")
        self.assertEqual(dylect_row.comparison_method, "proxy_adapter")
        self.assertEqual(zipserv_row.comparison_method, "proxy_adapter")
        self.assertEqual(baryon_row.comparison_method, "proxy_adapter")
        self.assertEqual(zipcxl_row.comparison_method, "proxy_adapter")
        self.assertEqual(archer_row.comparison_method, "proxy_adapter")
        self.assertIn("Exp59", lcp_row.blocking_gap)
        self.assertIn("Exp58", compresso_row.blocking_gap)
        self.assertIn("Exp64", dmu_row.blocking_gap)
        self.assertIn("Exp61", dylect_row.blocking_gap)
        self.assertIn("Exp65", zipserv_row.blocking_gap)
        self.assertIn("Exp70", baryon_row.blocking_gap)
        self.assertIn("Exp69", zipcxl_row.blocking_gap)
        self.assertIn("Exp68", archer_row.blocking_gap)
        self.assertEqual(self._normalize_repo_ref(lcp_row.results_ref), exp56.EXP59_RESULTS_REPORT_PATH.as_posix())
        self.assertEqual(self._normalize_repo_ref(lcp_row.limitations_ref), exp56.EXP59_LIMITATIONS_PATH.as_posix())
        self.assertEqual(self._normalize_repo_ref(compresso_row.results_ref), exp56.EXP58_RESULTS_REPORT_PATH.as_posix())
        self.assertEqual(self._normalize_repo_ref(compresso_row.limitations_ref), exp56.EXP58_LIMITATIONS_PATH.as_posix())
        self.assertEqual(self._normalize_repo_ref(dmu_row.results_ref), exp56.EXP64_RESULTS_REPORT_PATH.as_posix())
        self.assertEqual(self._normalize_repo_ref(dmu_row.limitations_ref), exp56.EXP60_LIMITATIONS_PATH.as_posix())
        self.assertEqual(self._normalize_repo_ref(dylect_row.results_ref), exp56.EXP61_RESULTS_REPORT_PATH.as_posix())
        self.assertEqual(self._normalize_repo_ref(dylect_row.limitations_ref), exp56.EXP61_LIMITATIONS_PATH.as_posix())
        self.assertEqual(self._normalize_repo_ref(zipserv_row.results_ref), exp56.EXP65_RESULTS_REPORT_PATH.as_posix())
        self.assertEqual(self._normalize_repo_ref(zipserv_row.limitations_ref), exp56.EXP65_LIMITATIONS_PATH.as_posix())
        self.assertEqual(self._normalize_repo_ref(baryon_row.results_ref), exp56.EXP70_RESULTS_REPORT_PATH.as_posix())
        self.assertEqual(self._normalize_repo_ref(baryon_row.limitations_ref), exp56.EXP66_LIMITATIONS_PATH.as_posix())
        self.assertEqual(self._normalize_repo_ref(zipcxl_row.results_ref), exp56.EXP69_RESULTS_REPORT_PATH.as_posix())
        self.assertEqual(self._normalize_repo_ref(zipcxl_row.limitations_ref), exp56.EXP67_LIMITATIONS_PATH.as_posix())
        self.assertEqual(self._normalize_repo_ref(archer_row.results_ref), exp56.EXP68_RESULTS_REPORT_PATH.as_posix())
        self.assertEqual(self._normalize_repo_ref(archer_row.limitations_ref), exp56.EXP68_LIMITATIONS_PATH.as_posix())
        self.assertIn(lcp_row.status, {"open_gap", "subsumed_with_evidence"})
        self.assertIn(compresso_row.status, {"open_gap", "subsumed_with_evidence"})
        self.assertEqual(dmu_row.status, "subsumed_with_evidence")
        self.assertEqual(dylect_row.status, "subsumed_with_evidence")
        self.assertEqual(zipserv_row.status, "subsumed_with_evidence")
        self.assertEqual(baryon_row.status, "subsumed_with_evidence")
        self.assertEqual(zipcxl_row.status, "subsumed_with_evidence")
        self.assertEqual(archer_row.status, "subsumed_with_evidence")
        self.assertEqual(open_gap_payload["summary"]["exact_tier_open_gap_count"], 0)
        self.assertEqual(open_gap_payload["summary"]["operator_aware_open_gap_count"], 0)
        self.assertTrue(open_gap_payload["summary"]["local_validation_passed"])
        self.assertEqual(open_gap_payload["summary"]["outside_reviewer_result"], "MATCHED")
        self.assertEqual(open_gap_payload["next_priority_gaps"], [])

    def test_claim_gate_mentions_manifest_and_outside_match(self) -> None:
        baseline, rows, _ = exp56.run_scorecard()
        claim_gate = exp56._build_claim_gate_markdown(
            baseline,
            rows,
            exp56._load_external_validation_status(),
        )

        self.assertIn("Claim allowed: **Yes**", claim_gate)
        self.assertIn("external_validation_manifest_v1.json", claim_gate)
        self.assertIn("Outside validation note: `MATCHED`", claim_gate)
        self.assertIn("one matching Windows rerun", claim_gate)
        self.assertIn("exp72_outside_validation_intake_v1/outside_reviewer_note.json", claim_gate)
        self.assertIn("LCP", claim_gate)
        self.assertIn("DMU", claim_gate)
        self.assertIn("ZIPSERV", claim_gate)
        self.assertIn("BARYON", claim_gate)
        self.assertIn("ZIPCXL", claim_gate)
        self.assertIn("ARCHER", claim_gate)
        self.assertIn("subsumed_with_evidence", claim_gate)


if __name__ == "__main__":
    unittest.main()
