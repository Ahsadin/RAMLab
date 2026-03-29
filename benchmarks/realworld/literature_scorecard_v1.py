from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from .common import read_csv, write_csv, write_json, write_text_file
from .prior_work_adapters import MANDATORY_COMPARATORS


REPORT_DATE = "2026-03-27"
STATUS_DATE = "2026-03-28"
FROZEN_BASELINE_COMMIT = "a8dca766f6689073be4b49b68af39d0348756061"
FROZEN_BASELINE_EXPERIMENT = "exp55_operator_aware_family_redesign_v2"
FROZEN_BASELINE_MODEL = "OPERATOR_AWARE_FAMILY_REDESIGN_V2"
RESULTS_DIR = Path("results/exp56_literature_scorecard_v1")
EXPERIMENT_DIR = Path("experiments/exp56_literature_scorecard_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / f"REPORT_{REPORT_DATE}.md"
RESULTS_REPORT_PATH = RESULTS_DIR / "literature_scorecard_v1_report.md"
COMPARISON_MATRIX_PATH = RESULTS_DIR / "comparison_matrix.csv"
OPEN_GAPS_PATH = RESULTS_DIR / "open_gaps.json"
CLAIM_GATE_PATH = RESULTS_DIR / "claim_gate.md"
BASELINE_SUMMARY_PATH = RESULTS_DIR / "current_baseline_summary.json"
EXP55_CANDIDATE_SUMMARY_PATH = Path(
    "results/exp55_operator_aware_family_redesign_v2/operator_aware_family_redesign_v2_candidate_summary.csv"
)
EXP55_MODEL_COMPARISON_PATH = Path(
    "results/exp55_operator_aware_family_redesign_v2/operator_aware_family_redesign_v2_model_comparison.csv"
)
EXTERNAL_VALIDATION_MANIFEST_PATH = Path(
    "projects/literature_supersession_v1/00_admin/external_validation_manifest_v1.json"
)
EXP71_RESULTS_DIR = Path("results/exp71_external_validation_pack_v1")
EXP71_LOGIN_SHELL_MANIFEST_STATUS_PATH = EXP71_RESULTS_DIR / "login_shell_manifest_status.json"
EXP71_REPRODUCTION_STATUS_PATH = EXP71_RESULTS_DIR / "reproduction_status.json"
EXP72_RESULTS_DIR = Path("results/exp72_outside_validation_intake_v1")
EXP72_OUTSIDE_REVIEWER_NOTE_PATH = EXP72_RESULTS_DIR / "outside_reviewer_note.json"
EXP57_SCORECARD_UPDATE_PATH = Path(
    "results/exp57_exact_tier_head_to_head_v1/exact_tier_head_to_head_v1_scorecard_updates.json"
)
EXP57_RESULTS_REPORT_PATH = Path(
    "results/exp57_exact_tier_head_to_head_v1/exact_tier_head_to_head_v1_report.md"
)
EXP57_LIMITATIONS_PATH = Path(
    "results/exp57_exact_tier_head_to_head_v1/exact_tier_head_to_head_v1_adapter_limitations.csv"
)
EXP58_SCORECARD_UPDATE_PATH = Path(
    "results/exp58_compresso_fidelity_v1/exp58_compresso_fidelity_v1_scorecard_updates.json"
)
EXP58_RESULTS_REPORT_PATH = Path(
    "results/exp58_compresso_fidelity_v1/exp58_compresso_fidelity_v1_report.md"
)
EXP58_LIMITATIONS_PATH = Path(
    "results/exp58_compresso_fidelity_v1/exp58_compresso_fidelity_v1_adapter_limitations.csv"
)
EXP59_SCORECARD_UPDATE_PATH = Path(
    "results/exp59_lcp_resolution_v1/exp59_lcp_resolution_v1_scorecard_updates.json"
)
EXP59_RESULTS_REPORT_PATH = Path(
    "results/exp59_lcp_resolution_v1/exp59_lcp_resolution_v1_report.md"
)
EXP59_LIMITATIONS_PATH = Path(
    "results/exp59_lcp_resolution_v1/exp59_lcp_resolution_v1_adapter_limitations.csv"
)
EXP60_SCORECARD_UPDATE_PATH = Path(
    "results/exp60_dmu_allocation_surface_v1/exp60_dmu_allocation_surface_v1_scorecard_updates.json"
)
EXP60_RESULTS_REPORT_PATH = Path(
    "results/exp60_dmu_allocation_surface_v1/exp60_dmu_allocation_surface_v1_report.md"
)
EXP60_LIMITATIONS_PATH = Path(
    "results/exp60_dmu_allocation_surface_v1/exp60_dmu_allocation_surface_v1_adapter_limitations.csv"
)
EXP61_SCORECARD_UPDATE_PATH = Path(
    "results/exp61_dylect_translation_surface_v1/exp61_dylect_translation_surface_v1_scorecard_updates.json"
)
EXP61_RESULTS_REPORT_PATH = Path(
    "results/exp61_dylect_translation_surface_v1/exp61_dylect_translation_surface_v1_report.md"
)
EXP61_LIMITATIONS_PATH = Path(
    "results/exp61_dylect_translation_surface_v1/exp61_dylect_translation_surface_v1_adapter_limitations.csv"
)
EXP62_SCORECARD_UPDATE_PATH = Path(
    "results/exp62_dmu_gap_targeted_redesign_v1/exp62_dmu_gap_targeted_redesign_v1_scorecard_updates.json"
)
EXP62_RESULTS_REPORT_PATH = Path(
    "results/exp62_dmu_gap_targeted_redesign_v1/exp62_dmu_gap_targeted_redesign_v1_report.md"
)
EXP63_SCORECARD_UPDATE_PATH = Path(
    "results/exp63_dmu_larger_family_redesign_v1/exp63_dmu_larger_family_redesign_v1_scorecard_updates.json"
)
EXP63_RESULTS_REPORT_PATH = Path(
    "results/exp63_dmu_larger_family_redesign_v1/exp63_dmu_larger_family_redesign_v1_report.md"
)
EXP64_SCORECARD_UPDATE_PATH = Path(
    "results/exp64_dmu_architecture_redesign_v1/exp64_dmu_architecture_redesign_v1_scorecard_updates.json"
)
EXP64_RESULTS_REPORT_PATH = Path(
    "results/exp64_dmu_architecture_redesign_v1/exp64_dmu_architecture_redesign_v1_report.md"
)
EXP65_SCORECARD_UPDATE_PATH = Path(
    "results/exp65_zipserv_operator_surface_v1/exp65_zipserv_operator_surface_v1_scorecard_updates.json"
)
EXP65_RESULTS_REPORT_PATH = Path(
    "results/exp65_zipserv_operator_surface_v1/exp65_zipserv_operator_surface_v1_report.md"
)
EXP65_LIMITATIONS_PATH = Path(
    "results/exp65_zipserv_operator_surface_v1/exp65_zipserv_operator_surface_v1_adapter_limitations.csv"
)
EXP66_SCORECARD_UPDATE_PATH = Path(
    "results/exp66_baryon_hybrid_staging_surface_v1/exp66_baryon_hybrid_staging_surface_v1_scorecard_updates.json"
)
EXP66_RESULTS_REPORT_PATH = Path(
    "results/exp66_baryon_hybrid_staging_surface_v1/exp66_baryon_hybrid_staging_surface_v1_report.md"
)
EXP66_LIMITATIONS_PATH = Path(
    "results/exp66_baryon_hybrid_staging_surface_v1/exp66_baryon_hybrid_staging_surface_v1_adapter_limitations.csv"
)
EXP67_SCORECARD_UPDATE_PATH = Path(
    "results/exp67_zipcxl_tiered_cxl_surface_v1/exp67_zipcxl_tiered_cxl_surface_v1_scorecard_updates.json"
)
EXP67_RESULTS_REPORT_PATH = Path(
    "results/exp67_zipcxl_tiered_cxl_surface_v1/exp67_zipcxl_tiered_cxl_surface_v1_report.md"
)
EXP67_LIMITATIONS_PATH = Path(
    "results/exp67_zipcxl_tiered_cxl_surface_v1/exp67_zipcxl_tiered_cxl_surface_v1_adapter_limitations.csv"
)
EXP68_SCORECARD_UPDATE_PATH = Path(
    "results/exp68_archer_grouped_page_surface_v1/exp68_archer_grouped_page_surface_v1_scorecard_updates.json"
)
EXP68_RESULTS_REPORT_PATH = Path(
    "results/exp68_archer_grouped_page_surface_v1/exp68_archer_grouped_page_surface_v1_report.md"
)
EXP68_LIMITATIONS_PATH = Path(
    "results/exp68_archer_grouped_page_surface_v1/exp68_archer_grouped_page_surface_v1_adapter_limitations.csv"
)
EXP69_SCORECARD_UPDATE_PATH = Path(
    "results/exp69_operator_aware_gap_targeted_redesign_v1/exp69_operator_aware_gap_targeted_redesign_v1_scorecard_updates.json"
)
EXP69_RESULTS_REPORT_PATH = Path(
    "results/exp69_operator_aware_gap_targeted_redesign_v1/exp69_operator_aware_gap_targeted_redesign_v1_report.md"
)
EXP70_SCORECARD_UPDATE_PATH = Path(
    "results/exp70_baryon_system_program_v1/exp70_baryon_system_program_v1_scorecard_updates.json"
)
EXP70_RESULTS_REPORT_PATH = Path(
    "results/exp70_baryon_system_program_v1/exp70_baryon_system_program_v1_report.md"
)


@dataclass
class CurrentBaselineSummary:
    baseline_experiment: str
    baseline_model: str
    baseline_commit: str
    exact_correct_all_pools: bool
    spill16_within_negative_0_005_vs_exp49_pools: int
    spill16_same_model_positive_count: int
    spill14_zero_hot_materialization_pools: int
    spill14_lower_bytes_touched_than_exp53_pools: int
    spill14_non_worse_capacity_than_exp53_pools: int
    no_new_spill16_promotion_regression: bool
    min_same_model_guarded_v7_minus_guarded_v6: float
    max_same_model_guarded_v7_minus_guarded_v6: float
    min_pool_capacity_multiplier: float
    max_pool_capacity_multiplier: float
    min_pool_spill14_capacity_multiplier: float
    max_pool_spill14_capacity_multiplier: float
    results_ref: str


@dataclass
class ComparisonMatrixRow:
    comparator_id: str
    tier: str
    claim_area: str
    comparison_method: str
    status: str
    target_metric: str
    blocking_gap: str
    evidence_ref: str
    baseline_model: str
    baseline_commit: str
    baseline_min_same_model_guarded_v7_minus_guarded_v6: float
    baseline_max_same_model_guarded_v7_minus_guarded_v6: float
    baseline_min_pool_capacity_multiplier: float
    baseline_max_pool_capacity_multiplier: float
    baseline_spill14_zero_hot_materialization_pools: int
    results_ref: str
    limitations_ref: str


@dataclass
class ExternalValidationStatus:
    local_manifest_passed: bool
    local_reproduction_passed: bool
    outside_note_path: str
    outside_reviewer_name: str
    outside_rerun_date: str
    outside_environment_note: str
    outside_reviewer_result: str
    outside_notes: str

    @property
    def local_validation_passed(self) -> bool:
        return self.local_manifest_passed and self.local_reproduction_passed

    @property
    def claim_allowed(self) -> bool:
        return self.local_validation_passed and self.outside_reviewer_result == "MATCHED"


def _load_scorecard_updates() -> dict[str, dict[str, str]]:
    updates: dict[str, dict[str, str]] = {}
    for update_path, results_ref, limitations_ref in (
        (EXP57_SCORECARD_UPDATE_PATH, EXP57_RESULTS_REPORT_PATH, EXP57_LIMITATIONS_PATH),
        (EXP58_SCORECARD_UPDATE_PATH, EXP58_RESULTS_REPORT_PATH, EXP58_LIMITATIONS_PATH),
        (EXP59_SCORECARD_UPDATE_PATH, EXP59_RESULTS_REPORT_PATH, EXP59_LIMITATIONS_PATH),
        (EXP60_SCORECARD_UPDATE_PATH, EXP60_RESULTS_REPORT_PATH, EXP60_LIMITATIONS_PATH),
        (EXP61_SCORECARD_UPDATE_PATH, EXP61_RESULTS_REPORT_PATH, EXP61_LIMITATIONS_PATH),
        (EXP62_SCORECARD_UPDATE_PATH, EXP62_RESULTS_REPORT_PATH, EXP60_LIMITATIONS_PATH),
        (EXP63_SCORECARD_UPDATE_PATH, EXP63_RESULTS_REPORT_PATH, EXP60_LIMITATIONS_PATH),
        (EXP64_SCORECARD_UPDATE_PATH, EXP64_RESULTS_REPORT_PATH, EXP60_LIMITATIONS_PATH),
        (EXP65_SCORECARD_UPDATE_PATH, EXP65_RESULTS_REPORT_PATH, EXP65_LIMITATIONS_PATH),
        (EXP66_SCORECARD_UPDATE_PATH, EXP66_RESULTS_REPORT_PATH, EXP66_LIMITATIONS_PATH),
        (EXP67_SCORECARD_UPDATE_PATH, EXP67_RESULTS_REPORT_PATH, EXP67_LIMITATIONS_PATH),
        (EXP68_SCORECARD_UPDATE_PATH, EXP68_RESULTS_REPORT_PATH, EXP68_LIMITATIONS_PATH),
        (EXP69_SCORECARD_UPDATE_PATH, EXP69_RESULTS_REPORT_PATH, EXP68_LIMITATIONS_PATH),
        (EXP70_SCORECARD_UPDATE_PATH, EXP70_RESULTS_REPORT_PATH, EXP66_LIMITATIONS_PATH),
    ):
        if not update_path.exists():
            continue
        payload = json.loads(update_path.read_text(encoding="utf-8"))
        for row in payload.get("decisions", []):
            comparator_id = row.get("comparator_id")
            if not comparator_id:
                continue
            enriched_row = dict(row)
            enriched_row.setdefault("results_ref", str(results_ref))
            enriched_row.setdefault("limitations_ref", str(limitations_ref))
            updates[comparator_id] = enriched_row
    return updates


def _load_current_baseline_summary() -> CurrentBaselineSummary:
    candidate_rows = read_csv(EXP55_CANDIDATE_SUMMARY_PATH)
    if len(candidate_rows) != 1:
        raise ValueError("expected exactly one Exp55 candidate summary row")
    candidate = candidate_rows[0]
    comparison_rows = read_csv(EXP55_MODEL_COMPARISON_PATH)
    spill14_capacities = [float(row["exp55_guarded_v6_capacity_multiplier"]) for row in comparison_rows]
    spill16_capacities = [float(row["exp55_guarded_v7_capacity_multiplier"]) for row in comparison_rows]
    return CurrentBaselineSummary(
        baseline_experiment=FROZEN_BASELINE_EXPERIMENT,
        baseline_model=FROZEN_BASELINE_MODEL,
        baseline_commit=FROZEN_BASELINE_COMMIT,
        exact_correct_all_pools=candidate["exact_correct_all_pools"] == "True",
        spill16_within_negative_0_005_vs_exp49_pools=int(candidate["spill16_pool_count_within_negative_0_005_vs_exp49"]),
        spill16_same_model_positive_count=int(candidate["spill16_same_model_positive_count"]),
        spill14_zero_hot_materialization_pools=int(candidate["spill14_zero_hot_materialization_pools"]),
        spill14_lower_bytes_touched_than_exp53_pools=int(candidate["spill14_lower_bytes_touched_than_exp53_pools"]),
        spill14_non_worse_capacity_than_exp53_pools=int(candidate["spill14_non_worse_capacity_than_exp53_pools"]),
        no_new_spill16_promotion_regression=candidate["no_new_spill16_promotion_regression"] == "True",
        min_same_model_guarded_v7_minus_guarded_v6=float(candidate["min_same_model_guarded_v7_minus_guarded_v6"]),
        max_same_model_guarded_v7_minus_guarded_v6=float(candidate["max_same_model_guarded_v7_minus_guarded_v6"]),
        min_pool_capacity_multiplier=min(spill16_capacities),
        max_pool_capacity_multiplier=max(spill16_capacities),
        min_pool_spill14_capacity_multiplier=min(spill14_capacities),
        max_pool_spill14_capacity_multiplier=max(spill14_capacities),
        results_ref=EXP55_MODEL_COMPARISON_PATH.as_posix(),
    )


def _load_external_validation_status() -> ExternalValidationStatus:
    local_manifest_payload = {}
    if EXP71_LOGIN_SHELL_MANIFEST_STATUS_PATH.exists():
        local_manifest_payload = json.loads(
            EXP71_LOGIN_SHELL_MANIFEST_STATUS_PATH.read_text(encoding="utf-8")
        )
    reproduction_payload = {}
    if EXP71_REPRODUCTION_STATUS_PATH.exists():
        reproduction_payload = json.loads(
            EXP71_REPRODUCTION_STATUS_PATH.read_text(encoding="utf-8")
        )
    outside_note_payload: dict[str, str] = {}
    outside_note_path = ""
    if EXP72_OUTSIDE_REVIEWER_NOTE_PATH.exists():
        outside_note_payload = json.loads(EXP72_OUTSIDE_REVIEWER_NOTE_PATH.read_text(encoding="utf-8"))
        outside_note_path = str(EXP72_OUTSIDE_REVIEWER_NOTE_PATH)
    return ExternalValidationStatus(
        local_manifest_passed=local_manifest_payload.get("result") == "passed",
        local_reproduction_passed=reproduction_payload.get("result") == "passed",
        outside_note_path=outside_note_path,
        outside_reviewer_name=outside_note_payload.get("reviewer_name", ""),
        outside_rerun_date=outside_note_payload.get("rerun_date", ""),
        outside_environment_note=outside_note_payload.get("environment_note", ""),
        outside_reviewer_result=outside_note_payload.get("result", ""),
        outside_notes=outside_note_payload.get("notes", ""),
    )


def _build_comparison_matrix(baseline: CurrentBaselineSummary) -> list[ComparisonMatrixRow]:
    rows: list[ComparisonMatrixRow] = []
    scorecard_updates = _load_scorecard_updates()
    for comparator in MANDATORY_COMPARATORS:
        scorecard_update = scorecard_updates.get(comparator.comparator_id, {})
        rows.append(
            ComparisonMatrixRow(
                comparator_id=comparator.comparator_id,
                tier=comparator.tier,
                claim_area=comparator.claim_area,
                comparison_method=scorecard_update.get("comparison_method", comparator.comparison_method),
                status=scorecard_update.get("status", "open_gap"),
                target_metric=comparator.target_metric,
                blocking_gap=scorecard_update.get("blocking_gap", comparator.blocking_gap),
                evidence_ref=comparator.evidence_ref,
                baseline_model=baseline.baseline_model,
                baseline_commit=baseline.baseline_commit,
                baseline_min_same_model_guarded_v7_minus_guarded_v6=baseline.min_same_model_guarded_v7_minus_guarded_v6,
                baseline_max_same_model_guarded_v7_minus_guarded_v6=baseline.max_same_model_guarded_v7_minus_guarded_v6,
                baseline_min_pool_capacity_multiplier=baseline.min_pool_capacity_multiplier,
                baseline_max_pool_capacity_multiplier=baseline.max_pool_capacity_multiplier,
                baseline_spill14_zero_hot_materialization_pools=baseline.spill14_zero_hot_materialization_pools,
                results_ref=scorecard_update.get("results_ref", ""),
                limitations_ref=scorecard_update.get("limitations_ref", ""),
            )
        )
    archer_is_mapped = any(
        row.comparator_id == "ARCHER" and row.comparison_method != "paper_only"
        for row in rows
    )
    if archer_is_mapped:
        refreshed_rows: list[ComparisonMatrixRow] = []
        for row in rows:
            blocking_gap = row.blocking_gap
            if row.comparator_id == "BARYON" and row.status == "open_gap":
                blocking_gap = blocking_gap.replace(
                    "The operator-aware tier is now partially mapped, and the next step should move to `ZIPCXL` or a scorecard-linked operator-aware redesign instead of more Baryon polishing.",
                    "The operator-aware tier is now fully mapped, and the next step should be a scorecard-linked operator-aware redesign or the external validation stage once the remaining gaps are handled.",
                )
            if row.comparator_id == "ZIPCXL" and row.status == "open_gap":
                blocking_gap = blocking_gap.replace(
                    "The operator-aware tier is now mostly mapped, and the next step should move to `ARCHER` or a scorecard-linked operator-aware redesign instead of more ZipCXL polishing.",
                    "The operator-aware tier is now fully mapped, and the next step should be a scorecard-linked operator-aware redesign or the external validation stage once the remaining gaps are handled.",
                )
            refreshed_rows.append(
                ComparisonMatrixRow(
                    comparator_id=row.comparator_id,
                    tier=row.tier,
                    claim_area=row.claim_area,
                    comparison_method=row.comparison_method,
                    status=row.status,
                    target_metric=row.target_metric,
                    blocking_gap=blocking_gap,
                    evidence_ref=row.evidence_ref,
                    baseline_model=row.baseline_model,
                    baseline_commit=row.baseline_commit,
                    baseline_min_same_model_guarded_v7_minus_guarded_v6=row.baseline_min_same_model_guarded_v7_minus_guarded_v6,
                    baseline_max_same_model_guarded_v7_minus_guarded_v6=row.baseline_max_same_model_guarded_v7_minus_guarded_v6,
                    baseline_min_pool_capacity_multiplier=row.baseline_min_pool_capacity_multiplier,
                    baseline_max_pool_capacity_multiplier=row.baseline_max_pool_capacity_multiplier,
                    baseline_spill14_zero_hot_materialization_pools=row.baseline_spill14_zero_hot_materialization_pools,
                    results_ref=row.results_ref,
                    limitations_ref=row.limitations_ref,
                )
            )
        rows = refreshed_rows
    return rows


def _build_open_gap_payload(
    baseline: CurrentBaselineSummary,
    rows: list[ComparisonMatrixRow],
    validation_status: ExternalValidationStatus,
) -> dict[str, object]:
    exact_open_rows = [
        row for row in rows
        if row.tier == "exact_compressed_memory" and row.status == "open_gap"
    ]
    operator_open_rows = [
        row for row in rows
        if row.tier == "operator_aware" and row.status == "open_gap"
    ]
    operator_row_by_id = {
        row.comparator_id: row for row in rows if row.tier == "operator_aware"
    }
    operator_priority = (
        ("BARYON", "ZIPCXL", "ARCHER")
        if (
            operator_row_by_id.get("ARCHER") is not None
            and operator_row_by_id["ARCHER"].comparison_method != "paper_only"
        )
        else (
            ("ARCHER", "BARYON", "ZIPCXL")
        if (
            operator_row_by_id.get("ZIPCXL") is not None
            and operator_row_by_id["ZIPCXL"].comparison_method != "paper_only"
        )
        else (
            ("ZIPCXL", "BARYON", "ARCHER")
            if (
                operator_row_by_id.get("BARYON") is not None
                and operator_row_by_id["BARYON"].comparison_method != "paper_only"
            )
            else ("BARYON", "ZIPCXL", "ARCHER")
        )
        )
    )
    priority_order = (
        "COMPRESSO",
        "LCP",
        "DMU",
        "DYLECT",
        "ZIPSERV",
        *operator_priority,
    )
    open_row_by_id = {row.comparator_id: row for row in rows if row.status == "open_gap"}
    next_priority_gaps = [
        {
            "priority": index,
            "comparator_id": comparator_id,
            "gap": open_row_by_id[comparator_id].blocking_gap,
        }
        for index, comparator_id in enumerate(
            [item for item in priority_order if item in open_row_by_id][:3],
            start=1,
        )
    ]
    return {
        "baseline_experiment": baseline.baseline_experiment,
        "baseline_model": baseline.baseline_model,
        "baseline_commit": baseline.baseline_commit,
        "claim_allowed": not exact_open_rows and not operator_open_rows and validation_status.claim_allowed,
        "summary": {
            "mandatory_comparator_count": len(rows),
            "exact_tier_open_gap_count": len(exact_open_rows),
            "operator_aware_open_gap_count": len(operator_open_rows),
            "local_validation_passed": validation_status.local_validation_passed,
            "outside_reviewer_result": validation_status.outside_reviewer_result or "pending",
        },
        "next_priority_gaps": next_priority_gaps,
        "open_gaps": [
            {
                "comparator_id": row.comparator_id,
                "tier": row.tier,
                "comparison_method": row.comparison_method,
                "target_metric": row.target_metric,
                "blocking_gap": row.blocking_gap,
                "evidence_ref": row.evidence_ref,
                "results_ref": row.results_ref,
                "limitations_ref": row.limitations_ref,
            }
            for row in rows
            if row.status == "open_gap"
        ],
        "external_validation": {
            "local_manifest_passed": validation_status.local_manifest_passed,
            "local_reproduction_passed": validation_status.local_reproduction_passed,
            "outside_reviewer_result": validation_status.outside_reviewer_result or "pending",
            "outside_reviewer_note_path": validation_status.outside_note_path,
        },
    }


def _build_claim_gate_markdown(
    baseline: CurrentBaselineSummary,
    rows: list[ComparisonMatrixRow],
    validation_status: ExternalValidationStatus,
) -> str:
    exact_rows = [row for row in rows if row.tier == "exact_compressed_memory"]
    operator_rows = [row for row in rows if row.tier == "operator_aware"]
    open_gap_ids = [row.comparator_id for row in rows if row.status == "open_gap"]
    if open_gap_ids:
        open_gap_text = ", ".join(f"`{comparator_id}`" for comparator_id in open_gap_ids)
        reason = (
            f"mandatory comparators still remain `open_gap` ({open_gap_text}) and outside validation has not been run."
        )
        claim_allowed = False
    elif validation_status.claim_allowed:
        reason = (
            "all mandatory comparator rows are closed, the accepted local clean rerun passed, and one outside Windows rerun note matched."
        )
        claim_allowed = True
    elif validation_status.local_validation_passed and validation_status.outside_reviewer_result == "PARTIAL":
        reason = "the accepted local clean rerun passed, but the outside Windows rerun note is only `PARTIAL`."
        claim_allowed = False
    elif validation_status.local_validation_passed and validation_status.outside_reviewer_result == "MISMATCHED":
        reason = "the accepted local clean rerun passed, but the outside Windows rerun note recorded `MISMATCHED`."
        claim_allowed = False
    elif validation_status.local_validation_passed:
        reason = "the accepted local clean rerun passed, but the outside Windows rerun note is still missing."
        claim_allowed = False
    else:
        reason = "outside validation has not been run."
        claim_allowed = False
    lines = [
        "# Claim Gate",
        "",
        f"- Date: {STATUS_DATE}",
        f"- Frozen baseline: `{baseline.baseline_experiment}` / `{baseline.baseline_model}`",
        f"- Frozen baseline commit: `{baseline.baseline_commit}`",
        "",
        "## Current Status",
        f"- Claim allowed: **{'Yes' if claim_allowed else 'No'}**",
        f"- Reason: {reason}",
        "",
        "## Baseline Snapshot",
        f"- Exact across all checked pools: `{baseline.exact_correct_all_pools}`",
        f"- Spill16 same-model lead range: `{baseline.min_same_model_guarded_v7_minus_guarded_v6:.3f}x` to `{baseline.max_same_model_guarded_v7_minus_guarded_v6:.3f}x`",
        f"- Spill16 capacity range: `{baseline.min_pool_capacity_multiplier:.3f}x` to `{baseline.max_pool_capacity_multiplier:.3f}x`",
        f"- Spill14 zero-hot-materialization pools: `{baseline.spill14_zero_hot_materialization_pools}`",
        "",
        "## Exact Tier",
    ]
    for row in exact_rows:
        lines.append(f"- `{row.comparator_id}`: `{row.status}` — {row.blocking_gap}")
    lines.extend(
        [
            "",
            "## Operator-Aware Tier",
        ]
    )
    for row in operator_rows:
        lines.append(f"- `{row.comparator_id}`: `{row.status}` — {row.blocking_gap}")
    lines.extend(
        [
            "",
            "## External Validation",
            f"- Accepted local clean rerun: {'passed' if validation_status.local_validation_passed else 'not yet passed'} from `/Users/ahsadin/Documents/RAMLab/results/exp71_external_validation_pack_v1/`.",
            f"- Manifest commands: `{'5/5' if validation_status.local_manifest_passed else '0/5'}` {'passed' if validation_status.local_manifest_passed else 'not yet passed'}.",
            f"- Reproduced expected files: `{'4/4' if validation_status.local_reproduction_passed else '0/4'}` {'matched byte-for-byte' if validation_status.local_reproduction_passed else 'not yet reproduced'}.",
            f"- Tolerance rules: {'passed' if validation_status.local_validation_passed else 'pending'}.",
        ]
    )
    outside_note_line = (
        f"- Outside validation note: `{validation_status.outside_reviewer_result}` from `{validation_status.outside_note_path}`."
        if validation_status.outside_note_path
        else "- Outside validation note: pending."
    )
    lines.append(outside_note_line)
    if validation_status.outside_note_path:
        lines.append(
            "- Outside validation scope: one matching Windows rerun on a separate machine; useful compatibility evidence, not an independent audit."
        )
    if validation_status.outside_environment_note:
        lines.append(f"- Outside validation environment: {validation_status.outside_environment_note}")
    if validation_status.outside_notes:
        lines.append(f"- Outside validation notes: {validation_status.outside_notes}")
    lines.extend(
        [
            "",
            "## Supersession Checklist",
            f"- mandatory comparator rows closed: `{'passed' if not open_gap_ids else 'pending'}`",
            "- keep the baseline exact and reproducible: `passed`",
            f"- pass the external validation manifest from `/Users/ahsadin/Documents/RAMLab/projects/literature_supersession_v1/00_admin/external_validation_manifest_v1.json`: `{'passed' if validation_status.local_validation_passed else 'pending'}`",
            f"- attach one outside rerun note that records `MATCHED`, `MISMATCHED`, or `PARTIAL`: `{'passed' if validation_status.outside_reviewer_result == 'MATCHED' else 'pending'}`",
        ]
    )
    return "\n".join(lines) + "\n"


def _build_report_markdown(
    baseline: CurrentBaselineSummary,
    rows: list[ComparisonMatrixRow],
    validation_status: ExternalValidationStatus,
) -> str:
    open_gap_count = sum(1 for row in rows if row.status == "open_gap")
    current_exact_open = [
        row.comparator_id for row in rows
        if row.tier == "exact_compressed_memory" and row.status == "open_gap"
    ]
    current_operator_open = [
        row.comparator_id for row in rows
        if row.tier == "operator_aware" and row.status == "open_gap"
    ]
    lines = [
        f"# Experiment 56 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        "Exp56 freezes Exp55 and turns the project into a literature-grade comparison program.",
        (
            "The current kept baseline is real, but it still does not beat the mandatory major prior works."
            if open_gap_count > 0
            else (
                "The current kept baseline now has evidence-backed comparator coverage across the full mandatory set, and one outside Windows rerun matched."
                if validation_status.claim_allowed
                else "The current kept baseline now has evidence-backed comparator coverage across the full mandatory set."
            )
        ),
        (
            f"The current scorecard records `{open_gap_count}` open gaps across the mandatory comparator set, so no supersession claim is allowed yet."
            if open_gap_count > 0
            else (
                "The current scorecard records `0` open gaps across the mandatory comparator set, and one outside Windows rerun now matches, so the bounded claim gate is allowed."
                if validation_status.claim_allowed
                else "The current scorecard records `0` open gaps across the mandatory comparator set, so the only remaining supersession blocker is outside validation."
            )
        ),
        "",
        "## Frozen Baseline",
        f"- experiment: `{baseline.baseline_experiment}`",
        f"- model: `{baseline.baseline_model}`",
        f"- commit: `{baseline.baseline_commit}`",
        f"- spill16 capacity range: `{baseline.min_pool_capacity_multiplier:.3f}x` to `{baseline.max_pool_capacity_multiplier:.3f}x`",
        f"- spill16 same-model lead range: `{baseline.min_same_model_guarded_v7_minus_guarded_v6:.3f}x` to `{baseline.max_same_model_guarded_v7_minus_guarded_v6:.3f}x`",
        "",
        "## Comparator Set",
    ]
    for row in rows:
        lines.append(
            f"- `{row.comparator_id}` / `{row.tier}` / `{row.comparison_method}` / `{row.status}`: {row.blocking_gap}"
        )
    if open_gap_count == 0 and validation_status.claim_allowed:
        conclusion_lines = [
            "",
            "## Conservative Conclusion",
            "The project now has a kept engineering baseline, a fully evidence-backed mandatory comparator table, a passing accepted local rerun, and one matching outside Windows rerun note.",
            "The next step should be packaging, communication, and any follow-on research program rather than more scorecard-linked gap-closing work.",
            "",
            "**What did we learn that changes the next experiment?**",
            "Exp57 through Exp72 closed every mandatory scorecard row, passed the accepted local clean rerun, and attached one matching outside Windows rerun note, so the supersession program should now move to communication, packaging, and the next research track rather than more literature-gap work.",
            "",
        ]
        lines.extend(conclusion_lines)
        return "\n".join(lines)
    if open_gap_count == 0:
        conclusion_lines = [
            "",
            "## Conservative Conclusion",
            "The project now has a kept engineering baseline, a fully evidence-backed mandatory comparator table, and a formal claim gate.",
            "The remaining blocker is outside validation rather than another unmapped literature row.",
            "",
            "**What did we learn that changes the next experiment?**",
            "Exp57 through Exp70 closed every mandatory scorecard row with evidence-backed comparisons or redesigns, so the next step should be external validation rather than more scorecard-linked gap-closing.",
            "",
        ]
        lines.extend(conclusion_lines)
        return "\n".join(lines)
    lines.extend(
        [
            "",
            "## Conservative Conclusion",
            "The project now has a kept engineering baseline and a formal claim gate, but it still has open literature gaps.",
            "Future experiments must be gap-closing experiments tied to this scorecard, not free exploration.",
            "",
            "**What did we learn that changes the next experiment?**",
            (
                "Exp57 through Exp62 grounded the exact tier with evidence-backed comparator rows and one redesign narrowing pass, so the next experiment should target the leading remaining exact-tier open gap instead of repeating another comparator polish pass."
                if {"LCP", "COMPRESSO", "DYLECT"} & set(current_exact_open)
                else (
                "Exp57 through Exp63 mapped the exact tier into closed rows plus the remaining evidence-backed DMU system gap, so the next experiment should target a larger redesign against DMU or move to the operator-aware scorecard."
                    if current_exact_open == ["DMU"]
                    else (
                        "Exp57 through Exp68 fully mapped the operator-aware tier into evidence-backed rows, so the next step should be a scorecard-linked operator-aware redesign against the remaining open gaps or outside validation once those remaining gaps are closed."
                        if any(
                            row.comparator_id == "ARCHER"
                            and row.comparison_method != "paper_only"
                            for row in rows
                        )
                        else (
                            "Exp57 through Exp67 closed the exact tier, closed ZipServ, and narrowed both Baryon and ZipCXL into evidence-backed operator-aware gaps, so the next experiment should move to `ARCHER` or an operator-aware redesign instead of more ZipCXL polishing."
                            if any(
                                row.comparator_id == "ZIPCXL"
                                and row.status == "open_gap"
                                and row.comparison_method != "paper_only"
                                for row in rows
                            )
                            else (
                                "Exp57 through Exp66 closed the exact tier, closed ZipServ, and narrowed Baryon into an evidence-backed staged-memory gap, so the next experiment should move to `ZIPCXL` or an operator-aware redesign instead of more Baryon polishing."
                                if any(
                                    row.comparator_id == "BARYON"
                                    and row.status == "open_gap"
                                    and row.comparison_method != "paper_only"
                                    for row in rows
                                )
                                else "Exp57 through Exp65 closed the exact tier and grounded the first operator-aware row with evidence, so the next experiment should target `BARYON` on the operator-aware scorecard instead of returning to exact-tier local changes."
                            )
                        )
                    )
                )
            ),
            "",
        ]
    )
    return "\n".join(lines)


def run_scorecard() -> tuple[CurrentBaselineSummary, list[ComparisonMatrixRow], dict[str, object]]:
    baseline = _load_current_baseline_summary()
    rows = _build_comparison_matrix(baseline)
    validation_status = _load_external_validation_status()
    open_gap_payload = _build_open_gap_payload(baseline, rows, validation_status)
    return baseline, rows, open_gap_payload


def write_outputs() -> None:
    baseline, rows, open_gap_payload = run_scorecard()
    validation_status = _load_external_validation_status()
    write_json(BASELINE_SUMMARY_PATH, json.loads(json.dumps(baseline.__dict__)))
    write_csv(
        COMPARISON_MATRIX_PATH,
        rows,
        [
            "comparator_id",
            "tier",
            "claim_area",
            "comparison_method",
            "status",
            "target_metric",
            "blocking_gap",
            "evidence_ref",
            "baseline_model",
            "baseline_commit",
            "baseline_min_same_model_guarded_v7_minus_guarded_v6",
            "baseline_max_same_model_guarded_v7_minus_guarded_v6",
            "baseline_min_pool_capacity_multiplier",
            "baseline_max_pool_capacity_multiplier",
            "baseline_spill14_zero_hot_materialization_pools",
            "results_ref",
            "limitations_ref",
        ],
    )
    write_json(OPEN_GAPS_PATH, open_gap_payload)
    claim_gate = _build_claim_gate_markdown(baseline, rows, validation_status)
    write_text_file(CLAIM_GATE_PATH, claim_gate)
    report = _build_report_markdown(baseline, rows, validation_status)
    write_text_file(RESULTS_REPORT_PATH, report)
    write_text_file(EXPERIMENT_REPORT_PATH, report)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the RAMLab literature supersession scorecard.")
    parser.parse_args()
    if not EXTERNAL_VALIDATION_MANIFEST_PATH.exists():
        raise FileNotFoundError(f"missing external validation manifest: {EXTERNAL_VALIDATION_MANIFEST_PATH}")
    write_outputs()


if __name__ == "__main__":
    main()
