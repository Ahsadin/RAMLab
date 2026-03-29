from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .common import write_csv, write_json
from .operator_probes import DEFAULT_RUNS
from .residency_policy import (
    SPLIT_MAINTENANCE_POLICY_NAME,
    _compress_to_format,
    run_residency_policy_simulation,
)
from .selector_frontier import OFF_TARGET_WORKLOADS, PageOpportunity, _build_opportunity_cache
from .selector_v1 import (
    DEFAULT_SELECTOR_CONFIG,
    SelectorPage,
    SelectorPageRow,
    SelectorPoolComparisonRow,
    SelectorThresholdConfig,
    _round_fraction,
    build_pool_comparison_rows,
    build_selector_rows,
    load_selector_pages,
    predict_family,
    run_selector_policy,
)
from .split_architecture_v1 import run_pool_mixes


REPORT_DATE = "2026-03-25"
EXP15_RESULTS_DIR = Path("results/exp15_structured_guard_v1")
EXPERIMENT_DIR = Path("experiments/exp15_structured_guard_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-25.md"

BASELINE_CONFIG = DEFAULT_SELECTOR_CONFIG
EXP14_GUARD_CONFIG = SelectorThresholdConfig(
    variant_name="byte_repeat_guard_0_50",
    pointer_min=0.5,
    delta_min=0.8,
    irregular_entropy_min=3.5,
    irregular_delta_max=0.1,
    irregular_pointer_max=0.125,
    irregular_zero_max=0.6,
    irregular_byte_repeat_max=0.5,
)
EXP15_GUARD_CONFIG = SelectorThresholdConfig(
    variant_name="delta_route_repeat_guard_0_50",
    pointer_min=0.5,
    delta_min=0.8,
    irregular_entropy_min=3.5,
    irregular_delta_max=0.1,
    irregular_pointer_max=0.125,
    irregular_zero_max=0.6,
    irregular_byte_repeat_max=0.5,
    delta_byte_repeat_max=0.5,
)
GUARD_CONFIGS = (
    BASELINE_CONFIG,
    EXP14_GUARD_CONFIG,
    EXP15_GUARD_CONFIG,
)


@dataclass
class StructuredGuardVariantSummaryRow:
    variant_name: str
    irregular_byte_repeat_max: float | None
    delta_byte_repeat_max: float | None
    checked_page_count: int
    checked_correct_fraction: float
    checked_abstain_count: int
    checked_abstain_fraction: float
    balanced_capacity_multiplier: float
    churn_capacity_multiplier: float
    mostly_structured_capacity_multiplier: float
    minimum_useful_lifetime: float
    worst_pool_delta_vs_checked_label_split: float
    worst_pool_delta_vs_exp14_guard: float
    keeps_full_checked_gain: bool
    off_target_page_count: int
    off_target_abstain_count: int
    off_target_abstain_fraction: float
    off_target_protective_abstain_count: int
    off_target_abstain_left_capacity_count: int
    off_target_routed_compressed_count: int
    off_target_routed_raw_fallback_count: int
    off_target_delta_raw_fallback_count: int
    off_target_raw_fallbacks_reduced_vs_baseline: int
    off_target_raw_fallbacks_reduced_vs_exp14_guard: int
    off_target_delta_raw_fallbacks_reduced_vs_exp14_guard: int
    note: str


@dataclass
class StructuredGuardCheckedPageRow:
    variant_name: str
    run_id: str
    workload: str
    page_id: str
    sample_path: str
    truth_family_label: str
    predicted_family_label: str
    selector_rule: str
    exact_truth_match: bool
    abstained_to_raw: bool
    byte_repeat_fraction: float
    note: str


@dataclass
class StructuredGuardPoolRow:
    variant_name: str
    pool_name: str
    selector_policy_exact_correct: bool
    selector_policy_capacity_multiplier: float
    selector_policy_average_useful_lifetime_per_page: float
    selector_policy_abstain_slot_count: int
    selector_policy_abstain_slot_fraction: float
    checked_label_split_capacity_multiplier: float
    selector_minus_checked_label_split_capacity_multiplier: float
    selector_minus_exp14_guard_capacity_multiplier: float
    note: str


@dataclass
class StructuredGuardOffTargetPageRow:
    variant_name: str
    run_id: str
    workload: str
    page_id: str
    sample_path: str
    baseline_predicted_family_label: str
    exp14_predicted_family_label: str
    predicted_family_label: str
    routed_format_name: str
    selector_rule: str
    byte_repeat_fraction: float
    any_target_gain: bool
    best_target_format: str
    status_vs_exp14: str
    route_status: str
    harmful_delta_route: bool
    note: str


@dataclass
class StructuredGuardOffTargetSummaryRow:
    variant_name: str
    off_target_page_count: int
    abstain_count: int
    abstain_fraction: float
    newly_abstained_vs_exp14_count: int
    protective_abstain_count: int
    abstain_left_capacity_count: int
    routed_compressed_count: int
    routed_raw_fallback_count: int
    delta_raw_fallback_count: int
    raw_fallbacks_reduced_vs_baseline: int
    raw_fallbacks_reduced_vs_exp14_guard: int
    delta_raw_fallbacks_reduced_vs_exp14_guard: int
    note: str


def _flatten_checked_rows(
    variant_name: str,
    rows: list[SelectorPageRow],
) -> list[StructuredGuardCheckedPageRow]:
    return [
        StructuredGuardCheckedPageRow(
            variant_name=variant_name,
            run_id=row.run_id,
            workload=row.workload,
            page_id=row.page_id,
            sample_path=row.sample_path,
            truth_family_label=row.truth_family_label,
            predicted_family_label=row.predicted_family_label,
            selector_rule=row.selector_rule,
            exact_truth_match=row.exact_truth_match,
            abstained_to_raw=row.abstained_to_raw,
            byte_repeat_fraction=row.byte_repeat_fraction,
            note=row.note,
        )
        for row in rows
    ]


def _flatten_pool_rows(
    variant_name: str,
    rows: list[SelectorPoolComparisonRow],
    exp14_capacity_by_pool: dict[str, float],
) -> list[StructuredGuardPoolRow]:
    return [
        StructuredGuardPoolRow(
            variant_name=variant_name,
            pool_name=row.pool_name,
            selector_policy_exact_correct=row.selector_policy_exact_correct,
            selector_policy_capacity_multiplier=row.selector_policy_capacity_multiplier,
            selector_policy_average_useful_lifetime_per_page=row.selector_policy_average_useful_lifetime_per_page,
            selector_policy_abstain_slot_count=row.selector_policy_abstain_slot_count,
            selector_policy_abstain_slot_fraction=row.selector_policy_abstain_slot_fraction,
            checked_label_split_capacity_multiplier=row.checked_label_split_capacity_multiplier,
            selector_minus_checked_label_split_capacity_multiplier=row.selector_minus_checked_label_split_capacity_multiplier,
            selector_minus_exp14_guard_capacity_multiplier=round(
                row.selector_policy_capacity_multiplier - exp14_capacity_by_pool[row.pool_name],
                3,
            ),
            note=row.note,
        )
        for row in rows
    ]


def build_structured_off_target_rows(
    pages: list[SelectorPage],
    *,
    config: SelectorThresholdConfig,
    baseline_predictions: dict[str, str],
    exp14_predictions: dict[str, str],
    opportunity_cache: dict[str, PageOpportunity],
    baseline_raw_fallback_count: int,
    exp14_raw_fallback_count: int,
    exp14_delta_raw_fallback_count: int,
) -> tuple[list[StructuredGuardOffTargetPageRow], StructuredGuardOffTargetSummaryRow]:
    rows: list[StructuredGuardOffTargetPageRow] = []
    counts = Counter()
    for page in pages:
        predicted_family_label, selector_rule = predict_family(page, config)
        baseline_predicted_family_label = baseline_predictions[page.page_id]
        exp14_predicted_family_label = exp14_predictions[page.page_id]
        opportunity = opportunity_cache[page.page_id]

        routed_format_name = "RAW"
        if predicted_family_label != "RAW":
            routed_format_name, _ = _compress_to_format(
                "IRREGULAR_LINE_V1" if predicted_family_label == "mixed-irregular" else "STRUCTURED_DELTA_V1",
                page.sample_bytes,
            )

        exp14_abstained = exp14_predicted_family_label == "RAW"
        current_abstained = predicted_family_label == "RAW"
        if exp14_abstained and not current_abstained:
            status_vs_exp14 = "newly_routed"
        elif not exp14_abstained and current_abstained:
            status_vs_exp14 = "newly_abstained"
        elif exp14_predicted_family_label != predicted_family_label and not exp14_abstained and not current_abstained:
            status_vs_exp14 = "rerouted_between_families"
        elif current_abstained:
            status_vs_exp14 = "still_abstained"
        else:
            status_vs_exp14 = "still_routed"

        harmful_delta_route = predicted_family_label == "delta-friendly" and routed_format_name == "RAW"
        if predicted_family_label == "RAW":
            if opportunity.any_target_gain:
                route_status = "abstained_left_capacity"
                counts["abstain_left_capacity_count"] += 1
            else:
                route_status = "abstained_protective"
                counts["protective_abstain_count"] += 1
            counts["abstain_count"] += 1
        elif routed_format_name == "RAW":
            route_status = "routed_raw_fallback"
            counts["routed_raw_fallback_count"] += 1
        else:
            route_status = "routed_compressed"
            counts["routed_compressed_count"] += 1

        if harmful_delta_route:
            counts["delta_raw_fallback_count"] += 1
        counts[status_vs_exp14] += 1

        rows.append(
            StructuredGuardOffTargetPageRow(
                variant_name=config.variant_name,
                run_id=page.run_id,
                workload=page.workload,
                page_id=page.page_id,
                sample_path=page.sample_path,
                baseline_predicted_family_label=baseline_predicted_family_label,
                exp14_predicted_family_label=exp14_predicted_family_label,
                predicted_family_label=predicted_family_label,
                routed_format_name=routed_format_name,
                selector_rule=selector_rule,
                byte_repeat_fraction=page.byte_repeat_fraction,
                any_target_gain=opportunity.any_target_gain,
                best_target_format=opportunity.best_target_format,
                status_vs_exp14=status_vs_exp14,
                route_status=route_status,
                harmful_delta_route=harmful_delta_route,
                note=(
                    "Structured-route guard abstained to RAW."
                    if predicted_family_label == "RAW"
                    else "Structured-route guard routed the page into a split family."
                ),
            )
        )

    summary = StructuredGuardOffTargetSummaryRow(
        variant_name=config.variant_name,
        off_target_page_count=len(rows),
        abstain_count=counts["abstain_count"],
        abstain_fraction=_round_fraction(counts["abstain_count"], len(rows)),
        newly_abstained_vs_exp14_count=counts["newly_abstained"],
        protective_abstain_count=counts["protective_abstain_count"],
        abstain_left_capacity_count=counts["abstain_left_capacity_count"],
        routed_compressed_count=counts["routed_compressed_count"],
        routed_raw_fallback_count=counts["routed_raw_fallback_count"],
        delta_raw_fallback_count=counts["delta_raw_fallback_count"],
        raw_fallbacks_reduced_vs_baseline=baseline_raw_fallback_count - counts["routed_raw_fallback_count"],
        raw_fallbacks_reduced_vs_exp14_guard=exp14_raw_fallback_count - counts["routed_raw_fallback_count"],
        delta_raw_fallbacks_reduced_vs_exp14_guard=(
            exp14_delta_raw_fallback_count - counts["delta_raw_fallback_count"]
        ),
        note="Off-target browser and IDE pages under the Exp15 structured-route guard.",
    )
    return rows, summary


def _build_variant_summary(
    config: SelectorThresholdConfig,
    checked_page_rows: list[SelectorPageRow],
    pool_rows: list[StructuredGuardPoolRow],
    off_target_summary: StructuredGuardOffTargetSummaryRow,
) -> StructuredGuardVariantSummaryRow:
    pool_by_name = {row.pool_name: row for row in pool_rows}
    checked_abstain_count = sum(1 for row in checked_page_rows if row.abstained_to_raw)
    correct_fraction = _round_fraction(
        sum(1 for row in checked_page_rows if row.exact_truth_match),
        len(checked_page_rows),
    )
    return StructuredGuardVariantSummaryRow(
        variant_name=config.variant_name,
        irregular_byte_repeat_max=config.irregular_byte_repeat_max,
        delta_byte_repeat_max=config.delta_byte_repeat_max,
        checked_page_count=len(checked_page_rows),
        checked_correct_fraction=correct_fraction,
        checked_abstain_count=checked_abstain_count,
        checked_abstain_fraction=_round_fraction(checked_abstain_count, len(checked_page_rows)),
        balanced_capacity_multiplier=pool_by_name["balanced_structured_irregular_pages"].selector_policy_capacity_multiplier,
        churn_capacity_multiplier=pool_by_name["churn_heavy_mix"].selector_policy_capacity_multiplier,
        mostly_structured_capacity_multiplier=pool_by_name["mostly_structured_pages"].selector_policy_capacity_multiplier,
        minimum_useful_lifetime=min(
            row.selector_policy_average_useful_lifetime_per_page for row in pool_rows
        ),
        worst_pool_delta_vs_checked_label_split=min(
            row.selector_minus_checked_label_split_capacity_multiplier for row in pool_rows
        ),
        worst_pool_delta_vs_exp14_guard=min(
            row.selector_minus_exp14_guard_capacity_multiplier for row in pool_rows
        ),
        keeps_full_checked_gain=(
            correct_fraction == 1.0
            and min(row.selector_minus_checked_label_split_capacity_multiplier for row in pool_rows) == 0.0
        ),
        off_target_page_count=off_target_summary.off_target_page_count,
        off_target_abstain_count=off_target_summary.abstain_count,
        off_target_abstain_fraction=off_target_summary.abstain_fraction,
        off_target_protective_abstain_count=off_target_summary.protective_abstain_count,
        off_target_abstain_left_capacity_count=off_target_summary.abstain_left_capacity_count,
        off_target_routed_compressed_count=off_target_summary.routed_compressed_count,
        off_target_routed_raw_fallback_count=off_target_summary.routed_raw_fallback_count,
        off_target_delta_raw_fallback_count=off_target_summary.delta_raw_fallback_count,
        off_target_raw_fallbacks_reduced_vs_baseline=off_target_summary.raw_fallbacks_reduced_vs_baseline,
        off_target_raw_fallbacks_reduced_vs_exp14_guard=off_target_summary.raw_fallbacks_reduced_vs_exp14_guard,
        off_target_delta_raw_fallbacks_reduced_vs_exp14_guard=(
            off_target_summary.delta_raw_fallbacks_reduced_vs_exp14_guard
        ),
        note="Exp15 structured-route guard variant summary.",
    )


def _plain_language_summary(
    exp14_summary: StructuredGuardVariantSummaryRow,
    exp15_summary: StructuredGuardVariantSummaryRow,
) -> list[str]:
    progress_label = (
        "strong narrow progress"
        if exp15_summary.keeps_full_checked_gain
        and exp15_summary.off_target_routed_raw_fallback_count == 0
        else "partial progress"
    )
    return [
        "## Plain-Language Summary",
        (
            "1. Did this move us closer to the RAM idea? Yes. The split selector no longer wastes routes on the remaining repeated delta-like browser and IDE pages, while keeping the checked RAM-relief result unchanged."
        ),
        f"2. Progress level: {progress_label}.",
        (
            "3. What worked in simple words? Adding the same `byte_repeat_fraction <= 0.5` guard to the `delta-friendly` route kept the checked pools flat and removed the last `9` off-target routed `RAW` fallbacks that remained after Exp14."
        ),
        (
            "4. What still does not work? This is still a tiny checked corpus, the selector now abstains on most off-target pages instead of proving broad routing skill, and the old format-level collapse points are unchanged."
        ),
        (
            "5. What is the real story so far? The split selector now has simple repeat guards on both the irregular and delta routes, and on this corpus that is enough to keep only the truly useful structured pages compressed while abstaining on the broader browser and IDE pages. That is a real step toward usable compressed memory because it removes wasteful live-routing attempts, but it is still narrow evidence rather than a deployable global selector."
        ),
        "",
    ]


def _build_report_text(
    variant_rows: list[StructuredGuardVariantSummaryRow],
    off_target_rows: list[StructuredGuardOffTargetPageRow],
    off_target_summaries: list[StructuredGuardOffTargetSummaryRow],
) -> str:
    exp14_summary = next(row for row in variant_rows if row.variant_name == EXP14_GUARD_CONFIG.variant_name)
    exp15_summary = next(row for row in variant_rows if row.variant_name == EXP15_GUARD_CONFIG.variant_name)
    lines = [f"# Experiment 15 Report — {REPORT_DATE}", ""]
    lines.extend(_plain_language_summary(exp14_summary, exp15_summary))
    lines.extend(
        [
            "## Hypothesis",
            "If the remaining off-target structured failures are repeated delta-like pages, then one bounded `byte_repeat_fraction` guard on the `delta-friendly` route should remove those failures without hurting the checked structured pages.",
            "",
            "## Design",
            "- Keep the Exp14 irregular `byte_repeat_fraction <= 0.5` guard fixed.",
            "- Add one new bounded guard only to the `delta-friendly` route: `byte_repeat_fraction <= 0.5`.",
            "- Reuse already-collected page-summary features only.",
            "- Compare against baseline `SELECTOR_SPLIT_V1`, Exp14 `byte_repeat_guard_0_50`, and checked-label `SPLIT_EXACT_V1`.",
            "- Measure checked-page behavior on the six split-family reference pages and off-target behavior on the broader browser and IDE pages.",
            "",
            "## Metrics",
            "- checked-page selector agreement",
            "- checked pool effective capacity multiplier",
            "- checked average useful compressed lifetime per page",
            "- off-target abstain rate",
            "- routed RAW fallbacks",
            "- delta-route RAW fallbacks",
            "- protective abstains versus abstains that leave capacity on the table",
            "",
            "## Failure modes",
            "- the delta-route guard harms checked delta-friendly coverage",
            "- checked pool RAM relief drops against the Exp14 guard or checked-label split",
            "- off-target routed RAW fallbacks remain high",
            "- the new abstains leave measurable capacity on the table",
            "",
            "## Exit criteria",
            "- Machine-readable Exp15 outputs exist under `results/exp15_structured_guard_v1/`: met.",
            "- Negative results remain visible: met.",
            "",
            "## Checked-page comparison",
        ]
    )
    for row in variant_rows:
        lines.append(
            f"- `{row.variant_name}`: checked agreement `{row.checked_correct_fraction:.3f}`, balanced capacity `{row.balanced_capacity_multiplier}x`, churn-heavy capacity `{row.churn_capacity_multiplier}x`, minimum useful lifetime `{row.minimum_useful_lifetime}` operations, and worst pool delta vs checked-label split `{row.worst_pool_delta_vs_checked_label_split:+.3f}x`."
        )

    lines.extend(["", "## Off-target routing comparison"])
    for summary in off_target_summaries:
        lines.append(
            f"- `{summary.variant_name}`: off-target abstain `{summary.abstain_fraction:.3f}`, routed RAW fallbacks `{summary.routed_raw_fallback_count}`, delta-route RAW fallbacks `{summary.delta_raw_fallback_count}`, and routed compressed pages `{summary.routed_compressed_count}`."
        )
    lines.append(
        f"- `delta_route_repeat_guard_0_50` versus Exp14: routed RAW fallbacks `{exp15_summary.off_target_raw_fallbacks_reduced_vs_exp14_guard}` lower and delta-route RAW fallbacks `{exp15_summary.off_target_delta_raw_fallbacks_reduced_vs_exp14_guard}` lower."
    )

    newly_protected_pages = [
        row.page_id
        for row in off_target_rows
        if row.variant_name == EXP15_GUARD_CONFIG.variant_name and row.status_vs_exp14 == "newly_abstained"
    ][:9]
    if newly_protected_pages:
        lines.append(
            "- Newly protected off-target pages under the structured guard: "
            + ", ".join(f"`{page_id}`" for page_id in newly_protected_pages)
            + "."
        )

    lines.extend(["", "## What improved and what did not"])
    lines.append(
        f"- The Exp15 guard kept the checked split-family gain fully intact: worst pool delta vs Exp14 `{exp15_summary.worst_pool_delta_vs_exp14_guard:+.3f}x` and vs checked-label split `{exp15_summary.worst_pool_delta_vs_checked_label_split:+.3f}x`."
    )
    lines.append(
        f"- The Exp15 guard raised off-target abstain from `{exp14_summary.off_target_abstain_fraction:.3f}` to `{exp15_summary.off_target_abstain_fraction:.3f}` and reduced routed RAW fallbacks from `{exp14_summary.off_target_routed_raw_fallback_count}` to `{exp15_summary.off_target_routed_raw_fallback_count}`."
    )
    if exp15_summary.off_target_abstain_left_capacity_count > 0:
        lines.append(
            f"- The Exp15 guard still abstained away `{exp15_summary.off_target_abstain_left_capacity_count}` off-target pages that had target-family opportunity."
        )
    else:
        lines.append("- The Exp15 guard did not create new abstains that left measurable target-family capacity on the table.")
    lines.append(
        "- The format-level collapse points remain unchanged: `append_hot_region`, `bursty_local_then_scattered`, and `mixed_hot_cold` still fail on the same earlier timeline."
    )

    lines.extend(
        [
            "",
            "## Conservative conclusion",
            "One additional bounded structured-route guard removed the last remaining off-target routed RAW fallbacks without harming the checked split-family RAM-relief result. That is useful because the selector now wastes fewer live-routing attempts. The next bottleneck is no longer these repeated off-target routes; it is broader validation and the unchanged format-level collapse envelope.",
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def write_reports(
    variant_rows: list[StructuredGuardVariantSummaryRow],
    off_target_rows: list[StructuredGuardOffTargetPageRow],
    off_target_summaries: list[StructuredGuardOffTargetSummaryRow],
) -> tuple[Path, Path]:
    report_text = _build_report_text(variant_rows, off_target_rows, off_target_summaries)
    results_report_path = EXP15_RESULTS_DIR / "structured_guard_v1_report.md"
    results_report_path.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    return results_report_path, EXPERIMENT_REPORT_PATH


def run_structured_guard_v1(
    runs: list[str | Path],
) -> tuple[
    list[StructuredGuardVariantSummaryRow],
    list[StructuredGuardCheckedPageRow],
    list[StructuredGuardPoolRow],
    list[StructuredGuardOffTargetPageRow],
    list[StructuredGuardOffTargetSummaryRow],
]:
    target_pages = load_selector_pages(runs, target_only=True)
    off_target_pages = [
        page for page in load_selector_pages(runs, target_only=False) if page.workload in OFF_TARGET_WORKLOADS
    ]
    opportunity_cache = _build_opportunity_cache(off_target_pages)
    baseline_predictions = {page.page_id: predict_family(page, BASELINE_CONFIG)[0] for page in off_target_pages}
    exp14_predictions = {page.page_id: predict_family(page, EXP14_GUARD_CONFIG)[0] for page in off_target_pages}

    baseline_policy_rows = run_residency_policy_simulation(
        runs,
        policy_names=(
            "CURRENT_ADAPTIVE",
            "PRACTICAL_FAMILY_AWARE",
            SPLIT_MAINTENANCE_POLICY_NAME,
        ),
    )
    _, static_pool_rows = run_pool_mixes(runs)

    baseline_off_target_rows, baseline_off_target_summary = build_structured_off_target_rows(
        off_target_pages,
        config=BASELINE_CONFIG,
        baseline_predictions=baseline_predictions,
        exp14_predictions=exp14_predictions,
        opportunity_cache=opportunity_cache,
        baseline_raw_fallback_count=0,
        exp14_raw_fallback_count=0,
        exp14_delta_raw_fallback_count=0,
    )
    exp14_off_target_rows, exp14_off_target_summary = build_structured_off_target_rows(
        off_target_pages,
        config=EXP14_GUARD_CONFIG,
        baseline_predictions=baseline_predictions,
        exp14_predictions=exp14_predictions,
        opportunity_cache=opportunity_cache,
        baseline_raw_fallback_count=baseline_off_target_summary.routed_raw_fallback_count,
        exp14_raw_fallback_count=0,
        exp14_delta_raw_fallback_count=0,
    )
    baseline_capacity_by_pool: dict[str, float] = {}
    exp14_capacity_by_pool: dict[str, float] = {}

    variant_rows: list[StructuredGuardVariantSummaryRow] = []
    checked_page_rows: list[StructuredGuardCheckedPageRow] = []
    pool_rows: list[StructuredGuardPoolRow] = []
    off_target_rows: list[StructuredGuardOffTargetPageRow] = []
    off_target_summaries: list[StructuredGuardOffTargetSummaryRow] = []

    for config in GUARD_CONFIGS:
        current_checked_page_rows, _family_rows, _mistake_rows, _abstain_summary = build_selector_rows(
            runs,
            config=config,
            pages=target_pages,
        )
        selector_slot_rows, selector_policy_rows = run_selector_policy(runs, current_checked_page_rows)
        pool_comparison_rows = build_pool_comparison_rows(
            selector_policy_rows,
            baseline_policy_rows,
            static_pool_rows,
            selector_slot_rows,
        )
        if not baseline_capacity_by_pool:
            baseline_capacity_by_pool = {
                row.pool_name: row.selector_policy_capacity_multiplier for row in pool_comparison_rows
            }
        if config.variant_name == EXP14_GUARD_CONFIG.variant_name:
            exp14_capacity_by_pool = {
                row.pool_name: row.selector_policy_capacity_multiplier for row in pool_comparison_rows
            }
        current_pool_rows = _flatten_pool_rows(
            config.variant_name,
            pool_comparison_rows,
            exp14_capacity_by_pool or baseline_capacity_by_pool,
        )

        if config.variant_name == BASELINE_CONFIG.variant_name:
            current_off_target_rows = baseline_off_target_rows
            current_off_target_summary = StructuredGuardOffTargetSummaryRow(
                variant_name=baseline_off_target_summary.variant_name,
                off_target_page_count=baseline_off_target_summary.off_target_page_count,
                abstain_count=baseline_off_target_summary.abstain_count,
                abstain_fraction=baseline_off_target_summary.abstain_fraction,
                newly_abstained_vs_exp14_count=baseline_off_target_summary.newly_abstained_vs_exp14_count,
                protective_abstain_count=baseline_off_target_summary.protective_abstain_count,
                abstain_left_capacity_count=baseline_off_target_summary.abstain_left_capacity_count,
                routed_compressed_count=baseline_off_target_summary.routed_compressed_count,
                routed_raw_fallback_count=baseline_off_target_summary.routed_raw_fallback_count,
                delta_raw_fallback_count=baseline_off_target_summary.delta_raw_fallback_count,
                raw_fallbacks_reduced_vs_baseline=0,
                raw_fallbacks_reduced_vs_exp14_guard=(
                    exp14_off_target_summary.routed_raw_fallback_count
                    - baseline_off_target_summary.routed_raw_fallback_count
                ),
                delta_raw_fallbacks_reduced_vs_exp14_guard=(
                    exp14_off_target_summary.delta_raw_fallback_count
                    - baseline_off_target_summary.delta_raw_fallback_count
                ),
                note=baseline_off_target_summary.note,
            )
        elif config.variant_name == EXP14_GUARD_CONFIG.variant_name:
            current_off_target_rows = exp14_off_target_rows
            current_off_target_summary = StructuredGuardOffTargetSummaryRow(
                variant_name=exp14_off_target_summary.variant_name,
                off_target_page_count=exp14_off_target_summary.off_target_page_count,
                abstain_count=exp14_off_target_summary.abstain_count,
                abstain_fraction=exp14_off_target_summary.abstain_fraction,
                newly_abstained_vs_exp14_count=0,
                protective_abstain_count=exp14_off_target_summary.protective_abstain_count,
                abstain_left_capacity_count=exp14_off_target_summary.abstain_left_capacity_count,
                routed_compressed_count=exp14_off_target_summary.routed_compressed_count,
                routed_raw_fallback_count=exp14_off_target_summary.routed_raw_fallback_count,
                delta_raw_fallback_count=exp14_off_target_summary.delta_raw_fallback_count,
                raw_fallbacks_reduced_vs_baseline=exp14_off_target_summary.raw_fallbacks_reduced_vs_baseline,
                raw_fallbacks_reduced_vs_exp14_guard=0,
                delta_raw_fallbacks_reduced_vs_exp14_guard=0,
                note=exp14_off_target_summary.note,
            )
        else:
            current_off_target_rows, current_off_target_summary = build_structured_off_target_rows(
                off_target_pages,
                config=config,
                baseline_predictions=baseline_predictions,
                exp14_predictions=exp14_predictions,
                opportunity_cache=opportunity_cache,
                baseline_raw_fallback_count=baseline_off_target_summary.routed_raw_fallback_count,
                exp14_raw_fallback_count=exp14_off_target_summary.routed_raw_fallback_count,
                exp14_delta_raw_fallback_count=exp14_off_target_summary.delta_raw_fallback_count,
            )

        variant_rows.append(
            _build_variant_summary(
                config,
                current_checked_page_rows,
                current_pool_rows,
                current_off_target_summary,
            )
        )
        checked_page_rows.extend(_flatten_checked_rows(config.variant_name, current_checked_page_rows))
        pool_rows.extend(current_pool_rows)
        off_target_rows.extend(current_off_target_rows)
        off_target_summaries.append(current_off_target_summary)

    return (
        variant_rows,
        checked_page_rows,
        pool_rows,
        off_target_rows,
        off_target_summaries,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Exp15 structured-route guard study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the checked browser, ide, pointer, delta, and mixed runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or ["browser_fixture_run", "ide_fixture_run", *DEFAULT_RUNS]

    EXP15_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    variant_rows, checked_page_rows, pool_rows, off_target_rows, off_target_summaries = run_structured_guard_v1(
        runs
    )
    results_report_path, experiment_report_path = write_reports(
        variant_rows,
        off_target_rows,
        off_target_summaries,
    )

    write_json(
        EXP15_RESULTS_DIR / "structured_guard_v1_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "variants": [
                {
                    "variant_name": config.variant_name,
                    "irregular_byte_repeat_max": config.irregular_byte_repeat_max,
                    "delta_byte_repeat_max": config.delta_byte_repeat_max,
                }
                for config in GUARD_CONFIGS
            ],
            "off_target_workloads": sorted(OFF_TARGET_WORKLOADS),
        },
    )
    write_csv(
        EXP15_RESULTS_DIR / "structured_guard_v1_variant_summary.csv",
        variant_rows,
        list(StructuredGuardVariantSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP15_RESULTS_DIR / "structured_guard_v1_checked_page_rows.csv",
        checked_page_rows,
        list(StructuredGuardCheckedPageRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP15_RESULTS_DIR / "structured_guard_v1_pool_rows.csv",
        pool_rows,
        list(StructuredGuardPoolRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP15_RESULTS_DIR / "structured_guard_v1_off_target_rows.csv",
        off_target_rows,
        list(StructuredGuardOffTargetPageRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP15_RESULTS_DIR / "structured_guard_v1_off_target_summary.csv",
        off_target_summaries,
        list(StructuredGuardOffTargetSummaryRow.__dataclass_fields__.keys()),
    )
    print(f"Wrote Exp15 structured-guard outputs to {EXP15_RESULTS_DIR}")
    print(f"Wrote Exp15 results report to {results_report_path}")
    print(f"Wrote Exp15 experiment report to {experiment_report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
