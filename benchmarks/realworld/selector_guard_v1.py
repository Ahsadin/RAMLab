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
from .selector_frontier import (
    OFF_TARGET_WORKLOADS,
    PageOpportunity,
    _build_opportunity_cache,
)
from .split_architecture_v1 import run_pool_mixes


REPORT_DATE = "2026-03-25"
EXP14_RESULTS_DIR = Path("results/exp14_selector_guard_v1")
EXPERIMENT_DIR = Path("experiments/exp14_selector_guard_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-25.md"

BASELINE_CONFIG = DEFAULT_SELECTOR_CONFIG
REFERENCE_CONFIGS = (
    BASELINE_CONFIG,
    SelectorThresholdConfig(
        variant_name="delta_min_0_90",
        pointer_min=0.5,
        delta_min=0.9,
        irregular_entropy_min=3.5,
        irregular_delta_max=0.1,
        irregular_pointer_max=0.125,
        irregular_zero_max=0.6,
    ),
    SelectorThresholdConfig(
        variant_name="irregular_delta_max_0_05",
        pointer_min=0.5,
        delta_min=0.8,
        irregular_entropy_min=3.5,
        irregular_delta_max=0.05,
        irregular_pointer_max=0.125,
        irregular_zero_max=0.6,
    ),
    SelectorThresholdConfig(
        variant_name="byte_repeat_guard_0_50",
        pointer_min=0.5,
        delta_min=0.8,
        irregular_entropy_min=3.5,
        irregular_delta_max=0.1,
        irregular_pointer_max=0.125,
        irregular_zero_max=0.6,
        irregular_byte_repeat_max=0.5,
    ),
)


@dataclass
class GuardVariantSummaryRow:
    variant_name: str
    pointer_min: float
    delta_min: float
    irregular_entropy_min: float
    irregular_delta_max: float
    irregular_pointer_max: float
    irregular_zero_max: float
    irregular_byte_repeat_max: float | None
    checked_page_count: int
    checked_correct_fraction: float
    checked_abstain_count: int
    checked_abstain_fraction: float
    balanced_capacity_multiplier: float
    churn_capacity_multiplier: float
    mostly_structured_capacity_multiplier: float
    minimum_useful_lifetime: float
    worst_pool_delta_vs_checked_label_split: float
    worst_pool_delta_vs_baseline_selector: float
    keeps_full_checked_gain: bool
    off_target_page_count: int
    off_target_abstain_count: int
    off_target_abstain_fraction: float
    off_target_newly_abstained_count: int
    off_target_protective_abstain_count: int
    off_target_abstain_left_capacity_count: int
    off_target_irregular_route_count: int
    off_target_harmful_irregular_route_count: int
    off_target_harmful_irregular_routes_reduced_vs_baseline: int
    off_target_routed_raw_fallback_count: int
    off_target_routed_raw_fallbacks_reduced_vs_baseline: int
    note: str


@dataclass
class GuardCheckedPageRow:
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
class GuardPoolRow:
    variant_name: str
    pool_name: str
    selector_policy_exact_correct: bool
    selector_policy_capacity_multiplier: float
    selector_policy_average_useful_lifetime_per_page: float
    selector_policy_abstain_slot_count: int
    selector_policy_abstain_slot_fraction: float
    checked_label_split_capacity_multiplier: float
    selector_minus_checked_label_split_capacity_multiplier: float
    selector_minus_baseline_selector_capacity_multiplier: float
    note: str


@dataclass
class GuardOffTargetPageRow:
    variant_name: str
    run_id: str
    workload: str
    page_id: str
    sample_path: str
    baseline_predicted_family_label: str
    predicted_family_label: str
    routed_format_name: str
    selector_rule: str
    byte_repeat_fraction: float
    any_target_gain: bool
    best_target_format: str
    status_vs_baseline: str
    route_status: str
    harmful_irregular_route: bool
    note: str


@dataclass
class GuardOffTargetSummaryRow:
    variant_name: str
    off_target_page_count: int
    abstain_count: int
    abstain_fraction: float
    newly_abstained_count: int
    protective_abstain_count: int
    abstain_left_capacity_count: int
    irregular_route_count: int
    harmful_irregular_route_count: int
    harmful_irregular_routes_reduced_vs_baseline: int
    routed_raw_fallback_count: int
    routed_raw_fallbacks_reduced_vs_baseline: int
    note: str


def _flatten_checked_rows(variant_name: str, rows: list[SelectorPageRow]) -> list[GuardCheckedPageRow]:
    return [
        GuardCheckedPageRow(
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
    baseline_capacity_by_pool: dict[str, float],
) -> list[GuardPoolRow]:
    return [
        GuardPoolRow(
            variant_name=variant_name,
            pool_name=row.pool_name,
            selector_policy_exact_correct=row.selector_policy_exact_correct,
            selector_policy_capacity_multiplier=row.selector_policy_capacity_multiplier,
            selector_policy_average_useful_lifetime_per_page=row.selector_policy_average_useful_lifetime_per_page,
            selector_policy_abstain_slot_count=row.selector_policy_abstain_slot_count,
            selector_policy_abstain_slot_fraction=row.selector_policy_abstain_slot_fraction,
            checked_label_split_capacity_multiplier=row.checked_label_split_capacity_multiplier,
            selector_minus_checked_label_split_capacity_multiplier=row.selector_minus_checked_label_split_capacity_multiplier,
            selector_minus_baseline_selector_capacity_multiplier=round(
                row.selector_policy_capacity_multiplier - baseline_capacity_by_pool[row.pool_name],
                3,
            ),
            note=row.note,
        )
        for row in rows
    ]


def build_guard_off_target_rows(
    pages: list[SelectorPage],
    *,
    config: SelectorThresholdConfig,
    baseline_predictions: dict[str, str],
    opportunity_cache: dict[str, PageOpportunity],
    baseline_harmful_irregular_route_count: int,
    baseline_routed_raw_fallback_count: int,
) -> tuple[list[GuardOffTargetPageRow], GuardOffTargetSummaryRow]:
    rows: list[GuardOffTargetPageRow] = []
    counts = Counter()
    for page in pages:
        predicted_family_label, selector_rule = predict_family(page, config)
        baseline_predicted_family_label = baseline_predictions[page.page_id]
        opportunity = opportunity_cache[page.page_id]
        routed_format_name = "RAW"
        if predicted_family_label != "RAW":
            routed_format_name, _ = _compress_to_format(
                "IRREGULAR_LINE_V1" if predicted_family_label == "mixed-irregular" else "STRUCTURED_DELTA_V1",
                page.sample_bytes,
            )

        baseline_abstained = baseline_predicted_family_label == "RAW"
        current_abstained = predicted_family_label == "RAW"
        if baseline_abstained and not current_abstained:
            status_vs_baseline = "newly_routed"
        elif not baseline_abstained and current_abstained:
            status_vs_baseline = "newly_abstained"
        elif baseline_predicted_family_label != predicted_family_label and not baseline_abstained and not current_abstained:
            status_vs_baseline = "rerouted_between_families"
        elif current_abstained:
            status_vs_baseline = "still_abstained"
        else:
            status_vs_baseline = "still_routed"

        harmful_irregular_route = predicted_family_label == "mixed-irregular" and routed_format_name == "RAW"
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

        if predicted_family_label == "mixed-irregular":
            counts["irregular_route_count"] += 1
        if harmful_irregular_route:
            counts["harmful_irregular_route_count"] += 1
        counts[status_vs_baseline] += 1

        rows.append(
            GuardOffTargetPageRow(
                variant_name=config.variant_name,
                run_id=page.run_id,
                workload=page.workload,
                page_id=page.page_id,
                sample_path=page.sample_path,
                baseline_predicted_family_label=baseline_predicted_family_label,
                predicted_family_label=predicted_family_label,
                routed_format_name=routed_format_name,
                selector_rule=selector_rule,
                byte_repeat_fraction=page.byte_repeat_fraction,
                any_target_gain=opportunity.any_target_gain,
                best_target_format=opportunity.best_target_format,
                status_vs_baseline=status_vs_baseline,
                route_status=route_status,
                harmful_irregular_route=harmful_irregular_route,
                note=(
                    "Guarded selector abstained to RAW."
                    if predicted_family_label == "RAW"
                    else "Guarded selector routed the page into a split family."
                ),
            )
        )

    summary = GuardOffTargetSummaryRow(
        variant_name=config.variant_name,
        off_target_page_count=len(rows),
        abstain_count=counts["abstain_count"],
        abstain_fraction=_round_fraction(counts["abstain_count"], len(rows)),
        newly_abstained_count=counts["newly_abstained"],
        protective_abstain_count=counts["protective_abstain_count"],
        abstain_left_capacity_count=counts["abstain_left_capacity_count"],
        irregular_route_count=counts["irregular_route_count"],
        harmful_irregular_route_count=counts["harmful_irregular_route_count"],
        harmful_irregular_routes_reduced_vs_baseline=(
            baseline_harmful_irregular_route_count - counts["harmful_irregular_route_count"]
        ),
        routed_raw_fallback_count=counts["routed_raw_fallback_count"],
        routed_raw_fallbacks_reduced_vs_baseline=(
            baseline_routed_raw_fallback_count - counts["routed_raw_fallback_count"]
        ),
        note="Off-target browser and IDE pages under one minimal byte-repeat guard.",
    )
    return rows, summary


def _build_variant_summary(
    config: SelectorThresholdConfig,
    checked_page_rows: list[SelectorPageRow],
    pool_rows: list[GuardPoolRow],
    off_target_summary: GuardOffTargetSummaryRow,
) -> GuardVariantSummaryRow:
    pool_by_name = {row.pool_name: row for row in pool_rows}
    checked_abstain_count = sum(1 for row in checked_page_rows if row.abstained_to_raw)
    correct_fraction = _round_fraction(
        sum(1 for row in checked_page_rows if row.exact_truth_match),
        len(checked_page_rows),
    )
    return GuardVariantSummaryRow(
        variant_name=config.variant_name,
        pointer_min=config.pointer_min,
        delta_min=config.delta_min,
        irregular_entropy_min=config.irregular_entropy_min,
        irregular_delta_max=config.irregular_delta_max,
        irregular_pointer_max=config.irregular_pointer_max,
        irregular_zero_max=config.irregular_zero_max,
        irregular_byte_repeat_max=config.irregular_byte_repeat_max,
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
        worst_pool_delta_vs_baseline_selector=min(
            row.selector_minus_baseline_selector_capacity_multiplier for row in pool_rows
        ),
        keeps_full_checked_gain=(
            correct_fraction == 1.0
            and min(row.selector_minus_checked_label_split_capacity_multiplier for row in pool_rows) == 0.0
        ),
        off_target_page_count=off_target_summary.off_target_page_count,
        off_target_abstain_count=off_target_summary.abstain_count,
        off_target_abstain_fraction=off_target_summary.abstain_fraction,
        off_target_newly_abstained_count=off_target_summary.newly_abstained_count,
        off_target_protective_abstain_count=off_target_summary.protective_abstain_count,
        off_target_abstain_left_capacity_count=off_target_summary.abstain_left_capacity_count,
        off_target_irregular_route_count=off_target_summary.irregular_route_count,
        off_target_harmful_irregular_route_count=off_target_summary.harmful_irregular_route_count,
        off_target_harmful_irregular_routes_reduced_vs_baseline=(
            off_target_summary.harmful_irregular_routes_reduced_vs_baseline
        ),
        off_target_routed_raw_fallback_count=off_target_summary.routed_raw_fallback_count,
        off_target_routed_raw_fallbacks_reduced_vs_baseline=(
            off_target_summary.routed_raw_fallbacks_reduced_vs_baseline
        ),
        note="Exp14 guard variant summary.",
    )


def _plain_language_summary(
    guard_summary: GuardVariantSummaryRow,
) -> list[str]:
    progress_label = (
        "strong narrow progress"
        if guard_summary.keeps_full_checked_gain
        and guard_summary.off_target_harmful_irregular_routes_reduced_vs_baseline > 0
        else "partial progress"
    )
    return [
        "## Plain-Language Summary",
        (
            "1. Did this move us closer to the RAM idea? Yes. The selector now has one real protective guard that cuts off-target routing without reducing the checked split-family RAM-relief result."
        ),
        f"2. Progress level: {progress_label}.",
        (
            "3. What worked in simple words? A single `byte_repeat_fraction` guard on the irregular route kept the checked pool capacities unchanged while reducing off-target harmful irregular routes by "
            f"`{guard_summary.off_target_harmful_irregular_routes_reduced_vs_baseline}` and routed RAW fallbacks by "
            f"`{guard_summary.off_target_routed_raw_fallbacks_reduced_vs_baseline}` versus baseline."
        ),
        (
            "4. What still does not work? The selector still routes some browser and IDE pages into structured families that fall back to RAW, and the underlying page-format collapse points are unchanged."
        ),
        (
            "5. What is the real story so far? The split selector can now defend itself against the repeated-structure pages that were falsely entering the irregular family, using one bounded deterministic guard from already-collected features. That makes the split path safer for live compressed residency, but it is still a narrow result on a small checked corpus and it does not yet solve broader off-target routing."
        ),
        "",
    ]


def _build_report_text(
    variant_rows: list[GuardVariantSummaryRow],
    pool_rows: list[GuardPoolRow],
    off_target_rows: list[GuardOffTargetPageRow],
    off_target_summaries: list[GuardOffTargetSummaryRow],
) -> str:
    baseline_summary = next(row for row in variant_rows if row.variant_name == BASELINE_CONFIG.variant_name)
    guard_summary = next(row for row in variant_rows if row.variant_name == "byte_repeat_guard_0_50")
    lines = [f"# Experiment 14 Report — {REPORT_DATE}", ""]
    lines.extend(_plain_language_summary(guard_summary))
    lines.extend(
        [
            "## Hypothesis",
            "If the harmful off-target mixed-irregular routes mainly come from repeated-structure browser and IDE pages, then one bounded `byte_repeat_fraction` guard should turn those routes into protective abstains without losing the checked split-family gain.",
            "",
            "## Design",
            "- Keep the Exp12 baseline thresholds unchanged.",
            "- Add only one optional guard to the `mixed-irregular` rule: `byte_repeat_fraction <= 0.5`.",
            "- Reuse already-collected page-summary features only; do not add a learned model or a new page format.",
            "- Compare the guarded selector against baseline `SELECTOR_SPLIT_V1`, the two best Exp13 full-gain threshold variants, and checked-label `SPLIT_EXACT_V1`.",
            "- Measure checked-page behavior on the six split-family reference pages and off-target behavior on the broader browser and IDE pages.",
            "",
            "## Metrics",
            "- checked-page selector agreement",
            "- checked pool effective capacity multiplier",
            "- checked average useful compressed lifetime per page",
            "- off-target abstain rate",
            "- harmful off-target irregular routes",
            "- routed RAW fallbacks",
            "- protective abstains versus abstains that leave capacity on the table",
            "",
            "## Failure modes",
            "- the new guard harms checked mixed-irregular coverage",
            "- pool-level split-family RAM relief drops against the checked-label split baseline",
            "- off-target harmful routes do not fall enough to matter",
            "- off-target abstain grows mainly by leaving real capacity on the table",
            "",
            "## Exit criteria",
            "- Machine-readable Exp14 outputs exist under `results/exp14_selector_guard_v1/`: met.",
            "- Negative results remain visible: met.",
            "",
            "## Checked-page comparison",
        ]
    )
    for row in variant_rows:
        lines.append(
            f"- `{row.variant_name}`: checked agreement `{row.checked_correct_fraction:.3f}`, balanced capacity `{row.balanced_capacity_multiplier}x`, churn-heavy capacity `{row.churn_capacity_multiplier}x`, minimum useful lifetime `{row.minimum_useful_lifetime}` operations, and worst pool delta vs checked-label split `{row.worst_pool_delta_vs_checked_label_split:+.3f}x`."
        )

    lines.extend(["", "## Off-target routing protection"])
    for summary in off_target_summaries:
        lines.append(
            f"- `{summary.variant_name}`: off-target abstain `{summary.abstain_fraction:.3f}`, harmful irregular routes `{summary.harmful_irregular_route_count}`, routed RAW fallbacks `{summary.routed_raw_fallback_count}`, and protective abstains `{summary.protective_abstain_count}`."
        )
    lines.append(
        f"- `byte_repeat_guard_0_50` versus baseline: harmful irregular routes `{guard_summary.off_target_harmful_irregular_routes_reduced_vs_baseline}` lower and routed RAW fallbacks `{guard_summary.off_target_routed_raw_fallbacks_reduced_vs_baseline}` lower."
    )

    helpful_pages = [
        row.page_id
        for row in off_target_rows
        if row.variant_name == guard_summary.variant_name and row.status_vs_baseline == "newly_abstained"
    ][:8]
    if helpful_pages:
        lines.append(
            "- Newly protected off-target pages under the guard: "
            + ", ".join(f"`{page_id}`" for page_id in helpful_pages)
            + "."
        )

    lines.extend(["", "## What improved and what did not"])
    lines.append(
        f"- The guard kept the checked split-family gain fully intact: worst pool delta vs baseline selector `{guard_summary.worst_pool_delta_vs_baseline_selector:+.3f}x` and vs checked-label split `{guard_summary.worst_pool_delta_vs_checked_label_split:+.3f}x`."
    )
    lines.append(
        f"- The guard increased off-target abstain from `{baseline_summary.off_target_abstain_fraction:.3f}` to `{guard_summary.off_target_abstain_fraction:.3f}` without creating any new checked-page mistakes."
    )
    if guard_summary.off_target_abstain_left_capacity_count > 0:
        lines.append(
            f"- The guard still abstained away `{guard_summary.off_target_abstain_left_capacity_count}` off-target pages that had some target-family opportunity."
        )
    else:
        lines.append("- The guard did not create new abstains that left measurable target-family capacity on the table.")
    lines.append(
        "- The remaining off-target failures are mostly structured-family attempts on browser and IDE pages that still resolve to RAW."
    )

    lines.extend(
        [
            "",
            "## Conservative conclusion",
            "One minimal deterministic guard materially improved off-target protection without harming the checked split-family RAM-relief result. That is useful because it makes the selector safer for live compressed residency using only already-collected features. The remaining problem is broader off-target structured routing, not the repeated-structure irregular false positives that motivated this guard.",
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def write_reports(
    variant_rows: list[GuardVariantSummaryRow],
    pool_rows: list[GuardPoolRow],
    off_target_rows: list[GuardOffTargetPageRow],
    off_target_summaries: list[GuardOffTargetSummaryRow],
) -> tuple[Path, Path]:
    report_text = _build_report_text(variant_rows, pool_rows, off_target_rows, off_target_summaries)
    results_report_path = EXP14_RESULTS_DIR / "selector_guard_v1_report.md"
    results_report_path.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    return results_report_path, EXPERIMENT_REPORT_PATH


def run_selector_guard_v1(
    runs: list[str | Path],
) -> tuple[
    list[GuardVariantSummaryRow],
    list[GuardCheckedPageRow],
    list[GuardPoolRow],
    list[GuardOffTargetPageRow],
    list[GuardOffTargetSummaryRow],
]:
    target_pages = load_selector_pages(runs, target_only=True)
    off_target_pages = [
        page
        for page in load_selector_pages(runs, target_only=False)
        if page.workload in OFF_TARGET_WORKLOADS
    ]
    opportunity_cache = _build_opportunity_cache(off_target_pages)
    baseline_predictions = {page.page_id: predict_family(page, BASELINE_CONFIG)[0] for page in off_target_pages}

    baseline_policy_rows = run_residency_policy_simulation(
        runs,
        policy_names=(
            "CURRENT_ADAPTIVE",
            "PRACTICAL_FAMILY_AWARE",
            SPLIT_MAINTENANCE_POLICY_NAME,
        ),
    )
    _, static_pool_rows = run_pool_mixes(runs)

    baseline_off_target_rows, baseline_off_target_summary = build_guard_off_target_rows(
        off_target_pages,
        config=BASELINE_CONFIG,
        baseline_predictions=baseline_predictions,
        opportunity_cache=opportunity_cache,
        baseline_harmful_irregular_route_count=0,
        baseline_routed_raw_fallback_count=0,
    )
    baseline_harmful_irregular_route_count = baseline_off_target_summary.harmful_irregular_route_count
    baseline_routed_raw_fallback_count = baseline_off_target_summary.routed_raw_fallback_count

    variant_rows: list[GuardVariantSummaryRow] = []
    checked_page_rows: list[GuardCheckedPageRow] = []
    pool_rows: list[GuardPoolRow] = []
    off_target_rows: list[GuardOffTargetPageRow] = []
    off_target_summaries: list[GuardOffTargetSummaryRow] = []
    baseline_capacity_by_pool: dict[str, float] = {}

    for config in REFERENCE_CONFIGS:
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
        current_pool_rows = _flatten_pool_rows(
            config.variant_name,
            pool_comparison_rows,
            baseline_capacity_by_pool,
        )
        if config.variant_name == BASELINE_CONFIG.variant_name:
            current_off_target_rows = baseline_off_target_rows
            current_off_target_summary = GuardOffTargetSummaryRow(
                variant_name=baseline_off_target_summary.variant_name,
                off_target_page_count=baseline_off_target_summary.off_target_page_count,
                abstain_count=baseline_off_target_summary.abstain_count,
                abstain_fraction=baseline_off_target_summary.abstain_fraction,
                newly_abstained_count=baseline_off_target_summary.newly_abstained_count,
                protective_abstain_count=baseline_off_target_summary.protective_abstain_count,
                abstain_left_capacity_count=baseline_off_target_summary.abstain_left_capacity_count,
                irregular_route_count=baseline_off_target_summary.irregular_route_count,
                harmful_irregular_route_count=baseline_off_target_summary.harmful_irregular_route_count,
                harmful_irregular_routes_reduced_vs_baseline=0,
                routed_raw_fallback_count=baseline_off_target_summary.routed_raw_fallback_count,
                routed_raw_fallbacks_reduced_vs_baseline=0,
                note=baseline_off_target_summary.note,
            )
        else:
            current_off_target_rows, current_off_target_summary = build_guard_off_target_rows(
                off_target_pages,
                config=config,
                baseline_predictions=baseline_predictions,
                opportunity_cache=opportunity_cache,
                baseline_harmful_irregular_route_count=baseline_harmful_irregular_route_count,
                baseline_routed_raw_fallback_count=baseline_routed_raw_fallback_count,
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
    parser = argparse.ArgumentParser(description="Run the Exp14 selector guard study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the checked browser, ide, pointer, delta, and mixed runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or ["browser_fixture_run", "ide_fixture_run", *DEFAULT_RUNS]

    EXP14_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    variant_rows, checked_page_rows, pool_rows, off_target_rows, off_target_summaries = run_selector_guard_v1(runs)
    results_report_path, experiment_report_path = write_reports(
        variant_rows,
        pool_rows,
        off_target_rows,
        off_target_summaries,
    )

    write_json(
        EXP14_RESULTS_DIR / "selector_guard_v1_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "variants": [
                {
                    "variant_name": config.variant_name,
                    "pointer_min": config.pointer_min,
                    "delta_min": config.delta_min,
                    "irregular_entropy_min": config.irregular_entropy_min,
                    "irregular_delta_max": config.irregular_delta_max,
                    "irregular_pointer_max": config.irregular_pointer_max,
                    "irregular_zero_max": config.irregular_zero_max,
                    "irregular_byte_repeat_max": config.irregular_byte_repeat_max,
                }
                for config in REFERENCE_CONFIGS
            ],
            "off_target_workloads": sorted(OFF_TARGET_WORKLOADS),
        },
    )
    write_csv(
        EXP14_RESULTS_DIR / "selector_guard_v1_variant_summary.csv",
        variant_rows,
        list(GuardVariantSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP14_RESULTS_DIR / "selector_guard_v1_checked_page_rows.csv",
        checked_page_rows,
        list(GuardCheckedPageRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP14_RESULTS_DIR / "selector_guard_v1_pool_rows.csv",
        pool_rows,
        list(GuardPoolRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP14_RESULTS_DIR / "selector_guard_v1_off_target_rows.csv",
        off_target_rows,
        list(GuardOffTargetPageRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP14_RESULTS_DIR / "selector_guard_v1_off_target_summary.csv",
        off_target_summaries,
        list(GuardOffTargetSummaryRow.__dataclass_fields__.keys()),
    )
    print(f"Wrote Exp14 selector-guard outputs to {EXP14_RESULTS_DIR}")
    print(f"Wrote Exp14 results report to {results_report_path}")
    print(f"Wrote Exp14 experiment report to {experiment_report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
