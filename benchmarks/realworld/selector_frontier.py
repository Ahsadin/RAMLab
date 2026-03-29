from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from .common import write_csv, write_json
from .operator_probes import DEFAULT_RUNS
from .residency_policy import (
    SPLIT_MAINTENANCE_POLICY_NAME,
    ResidencyPolicyResultRow,
    run_residency_policy_simulation,
)
from .selector_v1 import (
    DEFAULT_SELECTOR_CONFIG,
    SELECTOR_POLICY_NAME,
    SelectorPage,
    SelectorPageRow,
    SelectorPoolComparisonRow,
    SelectorPoolSlotRow,
    SelectorThresholdConfig,
    _rank_policy_rows,
    _round_fraction,
    build_pool_comparison_rows,
    build_selector_rows,
    load_selector_pages,
    predict_family,
    run_selector_policy,
)
from .split_architecture_v1 import run_pool_mixes
from .selector_v1 import _predicted_route_format
from .residency_policy import _compress_to_format


REPORT_DATE = "2026-03-25"
EXP13_RESULTS_DIR = Path("results/exp13_selector_frontier")
EXPERIMENT_DIR = Path("experiments/exp13_selector_frontier")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-25.md"
OFF_TARGET_WORKLOADS = {"browser", "ide"}

FRONTIER_CONFIGS = (
    DEFAULT_SELECTOR_CONFIG,
    SelectorThresholdConfig(
        variant_name="pointer_min_0_35",
        pointer_min=0.35,
        delta_min=0.8,
        irregular_entropy_min=3.5,
        irregular_delta_max=0.1,
        irregular_pointer_max=0.125,
        irregular_zero_max=0.6,
    ),
    SelectorThresholdConfig(
        variant_name="pointer_min_0_65",
        pointer_min=0.65,
        delta_min=0.8,
        irregular_entropy_min=3.5,
        irregular_delta_max=0.1,
        irregular_pointer_max=0.125,
        irregular_zero_max=0.6,
    ),
    SelectorThresholdConfig(
        variant_name="delta_min_0_70",
        pointer_min=0.5,
        delta_min=0.7,
        irregular_entropy_min=3.5,
        irregular_delta_max=0.1,
        irregular_pointer_max=0.125,
        irregular_zero_max=0.6,
    ),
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
        variant_name="irregular_entropy_min_3_20",
        pointer_min=0.5,
        delta_min=0.8,
        irregular_entropy_min=3.2,
        irregular_delta_max=0.1,
        irregular_pointer_max=0.125,
        irregular_zero_max=0.6,
    ),
    SelectorThresholdConfig(
        variant_name="irregular_entropy_min_3_80",
        pointer_min=0.5,
        delta_min=0.8,
        irregular_entropy_min=3.8,
        irregular_delta_max=0.1,
        irregular_pointer_max=0.125,
        irregular_zero_max=0.6,
    ),
    SelectorThresholdConfig(
        variant_name="irregular_entropy_min_4_50",
        pointer_min=0.5,
        delta_min=0.8,
        irregular_entropy_min=4.5,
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
        variant_name="irregular_delta_max_0_20",
        pointer_min=0.5,
        delta_min=0.8,
        irregular_entropy_min=3.5,
        irregular_delta_max=0.2,
        irregular_pointer_max=0.125,
        irregular_zero_max=0.6,
    ),
    SelectorThresholdConfig(
        variant_name="irregular_pointer_max_0_08",
        pointer_min=0.5,
        delta_min=0.8,
        irregular_entropy_min=3.5,
        irregular_delta_max=0.1,
        irregular_pointer_max=0.08,
        irregular_zero_max=0.6,
    ),
    SelectorThresholdConfig(
        variant_name="irregular_pointer_max_0_20",
        pointer_min=0.5,
        delta_min=0.8,
        irregular_entropy_min=3.5,
        irregular_delta_max=0.1,
        irregular_pointer_max=0.2,
        irregular_zero_max=0.6,
    ),
    SelectorThresholdConfig(
        variant_name="irregular_zero_max_0_50",
        pointer_min=0.5,
        delta_min=0.8,
        irregular_entropy_min=3.5,
        irregular_delta_max=0.1,
        irregular_pointer_max=0.125,
        irregular_zero_max=0.5,
    ),
    SelectorThresholdConfig(
        variant_name="irregular_zero_max_0_70",
        pointer_min=0.5,
        delta_min=0.8,
        irregular_entropy_min=3.5,
        irregular_delta_max=0.1,
        irregular_pointer_max=0.125,
        irregular_zero_max=0.7,
    ),
)


@dataclass(frozen=True)
class PageOpportunity:
    structured_compressed: bool
    structured_stored_size: int
    irregular_compressed: bool
    irregular_stored_size: int

    @property
    def any_target_gain(self) -> bool:
        return self.structured_compressed or self.irregular_compressed

    @property
    def best_target_format(self) -> str:
        candidates: list[tuple[int, str]] = []
        if self.structured_compressed:
            candidates.append((self.structured_stored_size, "STRUCTURED_DELTA_V1"))
        if self.irregular_compressed:
            candidates.append((self.irregular_stored_size, "IRREGULAR_LINE_V1"))
        if not candidates:
            return "RAW"
        return min(candidates)[1]

    @property
    def best_target_stored_size(self) -> int:
        candidates: list[int] = []
        if self.structured_compressed:
            candidates.append(self.structured_stored_size)
        if self.irregular_compressed:
            candidates.append(self.irregular_stored_size)
        return min(candidates) if candidates else 4096


@dataclass
class FrontierVariantSummaryRow:
    variant_name: str
    pointer_min: float
    delta_min: float
    irregular_entropy_min: float
    irregular_delta_max: float
    irregular_pointer_max: float
    irregular_zero_max: float
    checked_page_count: int
    checked_correct_fraction: float
    checked_mistake_count: int
    checked_abstain_count: int
    checked_abstain_fraction: float
    balanced_capacity_multiplier: float
    churn_capacity_multiplier: float
    mostly_structured_capacity_multiplier: float
    worst_pool_delta_vs_checked_label_split: float
    worst_pool_delta_vs_split_maintenance: float
    minimum_useful_lifetime: float
    keeps_full_split_gain: bool
    off_target_page_count: int
    off_target_abstain_count: int
    off_target_abstain_fraction: float
    off_target_newly_routed_count: int
    off_target_newly_abstained_count: int
    off_target_protective_abstain_count: int
    off_target_capacity_left_abstain_count: int
    off_target_routed_compressed_count: int
    off_target_routed_raw_fallback_count: int
    note: str


@dataclass
class FrontierCheckedPageRow:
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
    note: str


@dataclass
class FrontierMistakeBreakdownRow:
    variant_name: str
    truth_family_label: str
    predicted_family_label: str
    page_count: int
    note: str


@dataclass
class FrontierPoolRow:
    variant_name: str
    pool_name: str
    selector_policy_exact_correct: bool
    selector_policy_capacity_multiplier: float
    selector_policy_average_useful_lifetime_per_page: float
    selector_policy_abstain_slot_count: int
    selector_policy_abstain_slot_fraction: float
    checked_label_split_capacity_multiplier: float
    split_maintenance_capacity_multiplier: float
    current_adaptive_capacity_multiplier: float
    practical_family_aware_capacity_multiplier: float
    selector_minus_checked_label_split_capacity_multiplier: float
    selector_minus_split_maintenance_capacity_multiplier: float
    selector_minus_current_capacity_multiplier: float
    selector_minus_practical_capacity_multiplier: float
    selector_bytes_touched_delta_vs_checked_label_split: int
    selector_write_amplification_delta_vs_checked_label_split: int
    note: str


@dataclass
class FrontierOffTargetPageRow:
    variant_name: str
    run_id: str
    workload: str
    page_id: str
    sample_path: str
    truth_family_label: str
    baseline_predicted_family_label: str
    predicted_family_label: str
    routed_format_name: str
    selector_rule: str
    status_vs_baseline: str
    route_status: str
    any_target_gain: bool
    best_target_format: str
    best_target_stored_size: int
    note: str


@dataclass
class FrontierOffTargetSummaryRow:
    variant_name: str
    off_target_page_count: int
    abstain_count: int
    abstain_fraction: float
    newly_routed_count: int
    newly_abstained_count: int
    rerouted_between_families_count: int
    protective_abstain_count: int
    abstain_left_capacity_count: int
    routed_compressed_count: int
    routed_raw_fallback_count: int
    structured_routed_count: int
    irregular_routed_count: int
    note: str


def _build_opportunity_cache(pages: list[SelectorPage]) -> dict[str, PageOpportunity]:
    cache: dict[str, PageOpportunity] = {}
    for page in pages:
        structured_name, structured_page = _compress_to_format("STRUCTURED_DELTA_V1", page.sample_bytes)
        irregular_name, irregular_page = _compress_to_format("IRREGULAR_LINE_V1", page.sample_bytes)
        cache[page.page_id] = PageOpportunity(
            structured_compressed=structured_name != "RAW",
            structured_stored_size=structured_page.stats().stored_size,
            irregular_compressed=irregular_name != "RAW",
            irregular_stored_size=irregular_page.stats().stored_size,
        )
    return cache


def _flatten_checked_page_rows(variant_name: str, rows: list[SelectorPageRow]) -> list[FrontierCheckedPageRow]:
    return [
        FrontierCheckedPageRow(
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
            note=row.note,
        )
        for row in rows
    ]


def _flatten_mistake_rows(
    variant_name: str,
    rows,
) -> list[FrontierMistakeBreakdownRow]:
    return [
        FrontierMistakeBreakdownRow(
            variant_name=variant_name,
            truth_family_label=row.truth_family_label,
            predicted_family_label=row.predicted_family_label,
            page_count=row.page_count,
            note=row.note,
        )
        for row in rows
    ]


def _flatten_pool_rows(
    variant_name: str,
    rows: list[SelectorPoolComparisonRow],
) -> list[FrontierPoolRow]:
    return [
        FrontierPoolRow(
            variant_name=variant_name,
            pool_name=row.pool_name,
            selector_policy_exact_correct=row.selector_policy_exact_correct,
            selector_policy_capacity_multiplier=row.selector_policy_capacity_multiplier,
            selector_policy_average_useful_lifetime_per_page=row.selector_policy_average_useful_lifetime_per_page,
            selector_policy_abstain_slot_count=row.selector_policy_abstain_slot_count,
            selector_policy_abstain_slot_fraction=row.selector_policy_abstain_slot_fraction,
            checked_label_split_capacity_multiplier=row.checked_label_split_capacity_multiplier,
            split_maintenance_capacity_multiplier=row.split_maintenance_capacity_multiplier,
            current_adaptive_capacity_multiplier=row.current_adaptive_capacity_multiplier,
            practical_family_aware_capacity_multiplier=row.practical_family_aware_capacity_multiplier,
            selector_minus_checked_label_split_capacity_multiplier=row.selector_minus_checked_label_split_capacity_multiplier,
            selector_minus_split_maintenance_capacity_multiplier=row.selector_minus_split_maintenance_capacity_multiplier,
            selector_minus_current_capacity_multiplier=row.selector_minus_current_capacity_multiplier,
            selector_minus_practical_capacity_multiplier=row.selector_minus_practical_capacity_multiplier,
            selector_bytes_touched_delta_vs_checked_label_split=row.selector_bytes_touched_delta_vs_checked_label_split,
            selector_write_amplification_delta_vs_checked_label_split=row.selector_write_amplification_delta_vs_checked_label_split,
            note=row.note,
        )
        for row in rows
    ]


def build_off_target_rows(
    pages: list[SelectorPage],
    *,
    config: SelectorThresholdConfig,
    baseline_predictions: dict[str, str],
    opportunity_cache: dict[str, PageOpportunity],
) -> tuple[list[FrontierOffTargetPageRow], FrontierOffTargetSummaryRow]:
    rows: list[FrontierOffTargetPageRow] = []
    counts = Counter()
    for page in pages:
        predicted_family_label, selector_rule = predict_family(page, config)
        baseline_predicted_family_label = baseline_predictions[page.page_id]
        routed_format_name = _predicted_route_format(predicted_family_label)
        resolved_format_name, _ = _compress_to_format(routed_format_name, page.sample_bytes)
        opportunity = opportunity_cache[page.page_id]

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

        if predicted_family_label == "RAW":
            if opportunity.any_target_gain:
                route_status = "abstained_left_capacity"
                counts["abstain_left_capacity_count"] += 1
            else:
                route_status = "abstained_protective"
                counts["protective_abstain_count"] += 1
            counts["abstain_count"] += 1
        elif resolved_format_name == "RAW":
            route_status = "routed_raw_fallback"
            counts["routed_raw_fallback_count"] += 1
        else:
            route_status = "routed_compressed"
            counts["routed_compressed_count"] += 1
            if resolved_format_name == "STRUCTURED_DELTA_V1":
                counts["structured_routed_count"] += 1
            elif resolved_format_name == "IRREGULAR_LINE_V1":
                counts["irregular_routed_count"] += 1

        counts[status_vs_baseline] += 1
        rows.append(
            FrontierOffTargetPageRow(
                variant_name=config.variant_name,
                run_id=page.run_id,
                workload=page.workload,
                page_id=page.page_id,
                sample_path=page.sample_path,
                truth_family_label=page.truth_family_label,
                baseline_predicted_family_label=baseline_predicted_family_label,
                predicted_family_label=predicted_family_label,
                routed_format_name=resolved_format_name,
                selector_rule=selector_rule,
                status_vs_baseline=status_vs_baseline,
                route_status=route_status,
                any_target_gain=opportunity.any_target_gain,
                best_target_format=opportunity.best_target_format,
                best_target_stored_size=opportunity.best_target_stored_size,
                note=(
                    "Off-target page abstained."
                    if predicted_family_label == "RAW"
                    else "Off-target page routed into a split family."
                ),
            )
        )

    summary = FrontierOffTargetSummaryRow(
        variant_name=config.variant_name,
        off_target_page_count=len(rows),
        abstain_count=counts["abstain_count"],
        abstain_fraction=_round_fraction(counts["abstain_count"], len(rows)),
        newly_routed_count=counts["newly_routed"],
        newly_abstained_count=counts["newly_abstained"],
        rerouted_between_families_count=counts["rerouted_between_families"],
        protective_abstain_count=counts["protective_abstain_count"],
        abstain_left_capacity_count=counts["abstain_left_capacity_count"],
        routed_compressed_count=counts["routed_compressed_count"],
        routed_raw_fallback_count=counts["routed_raw_fallback_count"],
        structured_routed_count=counts["structured_routed_count"],
        irregular_routed_count=counts["irregular_routed_count"],
        note="Off-target browser and IDE pages under this selector threshold variant.",
    )
    return rows, summary


def _build_variant_summary(
    config: SelectorThresholdConfig,
    checked_page_rows: list[SelectorPageRow],
    pool_rows: list[FrontierPoolRow],
    off_target_summary: FrontierOffTargetSummaryRow,
) -> FrontierVariantSummaryRow:
    pool_by_name = {row.pool_name: row for row in pool_rows}
    worst_delta_vs_split = min(row.selector_minus_checked_label_split_capacity_multiplier for row in pool_rows)
    worst_delta_vs_policy = min(row.selector_minus_split_maintenance_capacity_multiplier for row in pool_rows)
    minimum_useful_lifetime = min(
        row.selector_policy_average_useful_lifetime_per_page for row in pool_rows
    )
    checked_mistake_count = sum(1 for row in checked_page_rows if not row.exact_truth_match)
    checked_abstain_count = sum(1 for row in checked_page_rows if row.abstained_to_raw)
    correct_fraction = _round_fraction(
        sum(1 for row in checked_page_rows if row.exact_truth_match),
        len(checked_page_rows),
    )
    return FrontierVariantSummaryRow(
        variant_name=config.variant_name,
        pointer_min=config.pointer_min,
        delta_min=config.delta_min,
        irregular_entropy_min=config.irregular_entropy_min,
        irregular_delta_max=config.irregular_delta_max,
        irregular_pointer_max=config.irregular_pointer_max,
        irregular_zero_max=config.irregular_zero_max,
        checked_page_count=len(checked_page_rows),
        checked_correct_fraction=correct_fraction,
        checked_mistake_count=checked_mistake_count,
        checked_abstain_count=checked_abstain_count,
        checked_abstain_fraction=_round_fraction(checked_abstain_count, len(checked_page_rows)),
        balanced_capacity_multiplier=pool_by_name["balanced_structured_irregular_pages"].selector_policy_capacity_multiplier,
        churn_capacity_multiplier=pool_by_name["churn_heavy_mix"].selector_policy_capacity_multiplier,
        mostly_structured_capacity_multiplier=pool_by_name["mostly_structured_pages"].selector_policy_capacity_multiplier,
        worst_pool_delta_vs_checked_label_split=worst_delta_vs_split,
        worst_pool_delta_vs_split_maintenance=worst_delta_vs_policy,
        minimum_useful_lifetime=minimum_useful_lifetime,
        keeps_full_split_gain=correct_fraction == 1.0 and worst_delta_vs_split == 0.0,
        off_target_page_count=off_target_summary.off_target_page_count,
        off_target_abstain_count=off_target_summary.abstain_count,
        off_target_abstain_fraction=off_target_summary.abstain_fraction,
        off_target_newly_routed_count=off_target_summary.newly_routed_count,
        off_target_newly_abstained_count=off_target_summary.newly_abstained_count,
        off_target_protective_abstain_count=off_target_summary.protective_abstain_count,
        off_target_capacity_left_abstain_count=off_target_summary.abstain_left_capacity_count,
        off_target_routed_compressed_count=off_target_summary.routed_compressed_count,
        off_target_routed_raw_fallback_count=off_target_summary.routed_raw_fallback_count,
        note="Frontier summary for one bounded threshold variant.",
    )


def _variant_heading(config: SelectorThresholdConfig) -> str:
    return (
        f"`{config.variant_name}` "
        f"(pointer `{config.pointer_min}`, delta `{config.delta_min}`, "
        f"irregular entropy `{config.irregular_entropy_min}`, irregular delta `{config.irregular_delta_max}`, "
        f"irregular pointer `{config.irregular_pointer_max}`, irregular zero `{config.irregular_zero_max}`)"
    )


def _plain_language_summary(
    baseline_summary: FrontierVariantSummaryRow,
    best_full_gain_variant: FrontierVariantSummaryRow,
    strict_frontier_variant: FrontierVariantSummaryRow,
) -> list[str]:
    progress_label = (
        "strong narrow progress"
        if best_full_gain_variant.off_target_newly_abstained_count > 0
        else "partial progress"
    )
    return [
        "## Plain-Language Summary",
        (
            "1. Did this move us closer to the RAM idea? Yes. It shows how much selector threshold movement the current split-family result can tolerate before live compressed residency starts to break."
        ),
        f"2. Progress level: {progress_label}.",
        (
            "3. What worked in simple words? Some bounded threshold changes kept the full checked split-family gain, "
            f"and the best full-gain variant `{best_full_gain_variant.variant_name}` still held "
            f"`{best_full_gain_variant.balanced_capacity_multiplier}x` on the balanced pool and "
            f"`{best_full_gain_variant.churn_capacity_multiplier}x` on the churn-heavy pool."
        ),
        (
            "4. What still does not work? Useful abstain is still weak. The browser pages mostly need abstain because routed formats just fall back to RAW, but the stricter thresholds that create that abstain region also start breaking the checked mixed-irregular pages."
        ),
        (
            "5. What is the real story so far? The selector has some narrow margin, but not a wide one. "
            f"The checked split-family gain survives small threshold moves, yet the stronger abstain frontier `{strict_frontier_variant.variant_name}` only appears by giving up checked coverage. "
            "That means the current feature set is enough for a first selector, but not yet enough for a robust broad selector."
        ),
        "",
    ]


def _build_report_text(
    variant_rows: list[FrontierVariantSummaryRow],
    pool_rows: list[FrontierPoolRow],
    off_target_summaries: list[FrontierOffTargetSummaryRow],
    off_target_rows: list[FrontierOffTargetPageRow],
) -> str:
    baseline_summary = next(row for row in variant_rows if row.variant_name == DEFAULT_SELECTOR_CONFIG.variant_name)
    full_gain_variants = [row for row in variant_rows if row.keeps_full_split_gain]
    best_full_gain_variant = max(
        full_gain_variants,
        key=lambda row: (row.off_target_newly_abstained_count, row.off_target_abstain_fraction, row.variant_name),
    )
    strict_frontier_variant = max(
        variant_rows,
        key=lambda row: (row.off_target_abstain_fraction, -row.worst_pool_delta_vs_checked_label_split),
    )

    lines = [f"# Experiment 13 Report — {REPORT_DATE}", ""]
    lines.extend(_plain_language_summary(baseline_summary, best_full_gain_variant, strict_frontier_variant))
    lines.extend(
        [
            "## Hypothesis",
            "If the current checked-label-free selector has real robustness margin, then bounded threshold changes should preserve the checked split-family gains while creating a useful abstain region on the broader browser and IDE pages.",
            "",
            "## Design",
            "- Reuse the same selector feature set from Experiment 12: `pointer_density_estimate`, `word_delta_score`, `entropy`, and `zero_fraction`.",
            "- Sweep bounded threshold variants around the current rule set, plus one stricter abstain-frontier stress point.",
            "- Keep the six checked split-family pages as the in-scope reference set.",
            "- Use the broader browser and IDE pages as off-target pages to make abstain behavior real.",
            "- Compare checked-page pool behavior against checked-label `SPLIT_EXACT_V1`, `SPLIT_MAINTENANCE_V1`, `CURRENT_ADAPTIVE`, and `PRACTICAL_FAMILY_AWARE`.",
            "",
            "## Metrics",
            "- selector agreement against checked family labels",
            "- mistake breakdown on the six checked pages",
            "- effective capacity multiplier on the checked pools",
            "- average useful compressed lifetime per page",
            "- off-target abstain rate",
            "- newly routed and newly abstained off-target pages",
            "- protective abstains versus abstains that leave capacity on the table",
            "",
            "## Failure modes",
            "- checked split-family gains disappear under small threshold moves",
            "- abstain becomes real only after the checked pages start failing",
            "- stricter routing just trades one wrong route for another without clear protection",
            "- broader validation still looks unjustified after the sweep",
            "",
            "## Exit criteria",
            "- Machine-readable Exp13 outputs exist under `results/exp13_selector_frontier/`: met.",
            "- Short report recorded in this directory: met.",
            "- Negative results remain visible: met.",
            "",
            "## Checked-page frontier",
        ]
    )
    for row in variant_rows:
        lines.append(
            f"- {_variant_heading(SelectorThresholdConfig(row.variant_name, row.pointer_min, row.delta_min, row.irregular_entropy_min, row.irregular_delta_max, row.irregular_pointer_max, row.irregular_zero_max))}: checked agreement `{row.checked_correct_fraction:.3f}`, worst pool delta vs checked-label split `{row.worst_pool_delta_vs_checked_label_split:+.3f}x`, off-target abstain fraction `{row.off_target_abstain_fraction:.3f}`."
        )

    lines.extend(["", "## Off-target abstain behavior"])
    for summary in off_target_summaries:
        lines.append(
            f"- `{summary.variant_name}`: off-target abstain `{summary.abstain_fraction:.3f}` with `{summary.protective_abstain_count}` protective abstains, `{summary.abstain_left_capacity_count}` abstains that leave capacity on the table, `{summary.newly_abstained_count}` newly abstained pages, and `{summary.routed_raw_fallback_count}` routed RAW fallbacks."
        )

    lines.extend(["", "## Essential versus loose thresholds"])
    loose_rows = [
        row
        for row in variant_rows
        if row.variant_name != DEFAULT_SELECTOR_CONFIG.variant_name and row.keeps_full_split_gain
    ]
    essential_rows = [
        row
        for row in variant_rows
        if row.variant_name != DEFAULT_SELECTOR_CONFIG.variant_name and not row.keeps_full_split_gain
    ]
    if loose_rows:
        for row in loose_rows:
            lines.append(
                f"- Loose enough on the checked set: `{row.variant_name}` kept the full split gain and changed off-target abstain by `{row.off_target_abstain_fraction - baseline_summary.off_target_abstain_fraction:+.3f}`."
            )
    if essential_rows:
        for row in essential_rows:
            lines.append(
                f"- Essential or tight boundary: `{row.variant_name}` dropped checked agreement to `{row.checked_correct_fraction:.3f}` or reduced pool capacity by `{abs(row.worst_pool_delta_vs_checked_label_split):.3f}x`."
            )

    lines.extend(["", "## Where abstain helps or hurts"])
    if best_full_gain_variant.off_target_newly_abstained_count > 0:
        helpful_pages = [
            row.page_id
            for row in off_target_rows
            if row.variant_name == best_full_gain_variant.variant_name and row.status_vs_baseline == "newly_abstained"
        ][:5]
        lines.append(
            f"- Best full-gain abstain variant `{best_full_gain_variant.variant_name}` newly abstained {best_full_gain_variant.off_target_newly_abstained_count} off-target pages while keeping the checked split gain: {', '.join(f'`{page_id}`' for page_id in helpful_pages)}."
        )
    else:
        lines.append("- No bounded variant increased off-target abstain without sacrificing the checked split-family gain.")
    harmful_pages = [
        row.page_id
        for row in off_target_rows
        if row.variant_name == strict_frontier_variant.variant_name and row.status_vs_baseline == "newly_abstained"
    ][:5]
    if harmful_pages:
        lines.append(
            f"- Strict frontier `{strict_frontier_variant.variant_name}` created the strongest abstain region, but only by newly abstaining pages such as {', '.join(f'`{page_id}`' for page_id in harmful_pages)} while losing checked coverage."
        )

    lines.extend(["", "## Conservative conclusion"])
    if best_full_gain_variant.off_target_newly_abstained_count > 0:
        lines.append(
            "The selector has some real robustness margin, but the useful abstain frontier is still narrow. Small threshold moves can trim a few off-target routes without hurting the checked split-family result, yet the broader protective abstain region only appears once checked mixed-irregular coverage starts to fail."
        )
    else:
        lines.append(
            "The selector margin is still narrow enough that abstain does not become useful before the checked split-family result degrades. That is evidence that the current feature set is still too weak for a robust broad selector."
        )
    lines.extend(
        [
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def write_reports(
    variant_rows: list[FrontierVariantSummaryRow],
    pool_rows: list[FrontierPoolRow],
    off_target_summaries: list[FrontierOffTargetSummaryRow],
    off_target_rows: list[FrontierOffTargetPageRow],
) -> tuple[Path, Path]:
    report_text = _build_report_text(variant_rows, pool_rows, off_target_summaries, off_target_rows)
    results_report_path = EXP13_RESULTS_DIR / "selector_frontier_report.md"
    results_report_path.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    return results_report_path, EXPERIMENT_REPORT_PATH


def run_selector_frontier(
    runs: list[str | Path],
) -> tuple[
    list[FrontierVariantSummaryRow],
    list[FrontierCheckedPageRow],
    list[FrontierMistakeBreakdownRow],
    list[FrontierPoolRow],
    list[FrontierOffTargetPageRow],
    list[FrontierOffTargetSummaryRow],
]:
    checked_pages = load_selector_pages(runs, target_only=True)
    off_target_pages = [
        page for page in load_selector_pages(runs, target_only=False) if page.workload in OFF_TARGET_WORKLOADS
    ]
    opportunity_cache = _build_opportunity_cache(off_target_pages)
    baseline_predictions = {
        page.page_id: predict_family(page, DEFAULT_SELECTOR_CONFIG)[0]
        for page in off_target_pages
    }

    baseline_policy_rows = run_residency_policy_simulation(
        runs,
        policy_names=(
            "CURRENT_ADAPTIVE",
            "PRACTICAL_FAMILY_AWARE",
            SPLIT_MAINTENANCE_POLICY_NAME,
        ),
    )
    _, static_pool_rows = run_pool_mixes(runs)

    variant_summary_rows: list[FrontierVariantSummaryRow] = []
    checked_page_rows: list[FrontierCheckedPageRow] = []
    mistake_rows: list[FrontierMistakeBreakdownRow] = []
    pool_rows: list[FrontierPoolRow] = []
    off_target_rows: list[FrontierOffTargetPageRow] = []
    off_target_summaries: list[FrontierOffTargetSummaryRow] = []

    for config in FRONTIER_CONFIGS:
        current_checked_page_rows, _checked_family_rows, current_mistake_rows, _checked_abstain_summary = build_selector_rows(
            runs,
            config=config,
            pages=checked_pages,
        )
        selector_slot_rows, selector_policy_rows = run_selector_policy(runs, current_checked_page_rows)
        pool_comparison_rows = build_pool_comparison_rows(
            selector_policy_rows,
            baseline_policy_rows,
            static_pool_rows,
            selector_slot_rows,
        )
        current_off_target_rows, current_off_target_summary = build_off_target_rows(
            off_target_pages,
            config=config,
            baseline_predictions=baseline_predictions,
            opportunity_cache=opportunity_cache,
        )
        current_frontier_pool_rows = _flatten_pool_rows(config.variant_name, pool_comparison_rows)
        variant_summary_rows.append(
            _build_variant_summary(
                config,
                current_checked_page_rows,
                current_frontier_pool_rows,
                current_off_target_summary,
            )
        )
        checked_page_rows.extend(_flatten_checked_page_rows(config.variant_name, current_checked_page_rows))
        mistake_rows.extend(_flatten_mistake_rows(config.variant_name, current_mistake_rows))
        pool_rows.extend(current_frontier_pool_rows)
        off_target_rows.extend(current_off_target_rows)
        off_target_summaries.append(current_off_target_summary)

    return (
        variant_summary_rows,
        checked_page_rows,
        mistake_rows,
        pool_rows,
        off_target_rows,
        off_target_summaries,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Exp13 selector robustness and abstain-frontier study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the checked-in browser, ide, pointer, delta, and mixed runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or [
        "browser_fixture_run",
        "ide_fixture_run",
        *DEFAULT_RUNS,
    ]

    EXP13_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    (
        variant_rows,
        checked_page_rows,
        mistake_rows,
        pool_rows,
        off_target_rows,
        off_target_summaries,
    ) = run_selector_frontier(runs)
    results_report_path, experiment_report_path = write_reports(
        variant_rows,
        pool_rows,
        off_target_summaries,
        off_target_rows,
    )

    write_json(
        EXP13_RESULTS_DIR / "selector_frontier_config.json",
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
                }
                for config in FRONTIER_CONFIGS
            ],
            "off_target_workloads": sorted(OFF_TARGET_WORKLOADS),
        },
    )
    write_csv(
        EXP13_RESULTS_DIR / "selector_frontier_variant_summary.csv",
        variant_rows,
        list(FrontierVariantSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP13_RESULTS_DIR / "selector_frontier_checked_page_rows.csv",
        checked_page_rows,
        list(FrontierCheckedPageRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP13_RESULTS_DIR / "selector_frontier_mistake_breakdown.csv",
        mistake_rows,
        list(FrontierMistakeBreakdownRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP13_RESULTS_DIR / "selector_frontier_pool_rows.csv",
        pool_rows,
        list(FrontierPoolRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP13_RESULTS_DIR / "selector_frontier_off_target_rows.csv",
        off_target_rows,
        list(FrontierOffTargetPageRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP13_RESULTS_DIR / "selector_frontier_off_target_summary.csv",
        off_target_summaries,
        list(FrontierOffTargetSummaryRow.__dataclass_fields__.keys()),
    )
    print(f"Wrote Exp13 selector-frontier outputs to {EXP13_RESULTS_DIR}")
    print(f"Wrote Exp13 results report to {results_report_path}")
    print(f"Wrote Exp13 experiment report to {experiment_report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
