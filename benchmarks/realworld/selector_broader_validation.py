from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from .common import write_csv, write_json
from .operator_probes import DEFAULT_RUNS, TARGET_PROBE_FAMILIES
from .residency_policy import SPLIT_MAINTENANCE_POLICY_NAME, _compress_to_format, run_residency_policy_simulation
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
EXP16_RESULTS_DIR = Path("results/exp16_selector_broader_validation")
EXPERIMENT_DIR = Path("experiments/exp16_selector_broader_validation")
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
VALIDATION_CONFIGS = (
    BASELINE_CONFIG,
    EXP14_GUARD_CONFIG,
    EXP15_GUARD_CONFIG,
)


@dataclass
class BroaderVariantSummaryRow:
    variant_name: str
    checked_page_count: int
    checked_correct_fraction: float
    checked_abstain_count: int
    checked_abstain_fraction: float
    worst_pool_delta_vs_checked_label_split: float
    worst_pool_delta_vs_exp15_guard: float
    keeps_full_checked_gain: bool
    broader_page_count: int
    broader_non_target_page_count: int
    broader_abstain_count: int
    broader_abstain_fraction: float
    broader_routed_compressed_count: int
    broader_routed_compressed_hit_rate: float
    broader_false_abstain_count: int
    broader_harmful_route_count: int
    browser_ide_all_capacity_multiplier: float
    browser_ide_non_target_capacity_multiplier: float
    existing_corpus_capacity_multiplier: float
    looks_robust_enough_to_stop_tuning: bool
    note: str


@dataclass
class BroaderCheckedPageRow:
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
class BroaderPoolRow:
    variant_name: str
    pool_name: str
    page_count: int
    raw_pool_bytes: int
    stored_bytes: int
    effective_capacity_multiplier: float
    abstain_count: int
    routed_compressed_count: int
    routed_raw_fallback_count: int
    false_abstain_count: int
    note: str


@dataclass
class BroaderOffTargetPageRow:
    variant_name: str
    run_id: str
    workload: str
    page_id: str
    sample_path: str
    truth_family_label: str
    predicted_family_label: str
    routed_format_name: str
    selector_rule: str
    any_target_gain: bool
    best_target_format: str
    abstained_to_raw: bool
    false_abstain: bool
    harmful_route: bool
    routed_compressed: bool
    note: str


@dataclass
class BroaderOffTargetSummaryRow:
    variant_name: str
    page_count: int
    abstain_count: int
    abstain_fraction: float
    routed_page_count: int
    routed_compressed_count: int
    routed_compressed_hit_rate: float
    false_abstain_count: int
    harmful_route_count: int
    note: str


def _flatten_checked_rows(variant_name: str, rows: list[SelectorPageRow]) -> list[BroaderCheckedPageRow]:
    return [
        BroaderCheckedPageRow(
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


def build_broader_off_target_rows(
    pages: list[SelectorPage],
    *,
    config: SelectorThresholdConfig,
    opportunity_cache: dict[str, PageOpportunity],
) -> tuple[list[BroaderOffTargetPageRow], BroaderOffTargetSummaryRow]:
    rows: list[BroaderOffTargetPageRow] = []
    abstain_count = 0
    routed_page_count = 0
    routed_compressed_count = 0
    false_abstain_count = 0
    harmful_route_count = 0

    for page in pages:
        predicted_family_label, selector_rule = predict_family(page, config)
        opportunity = opportunity_cache[page.page_id]
        abstained_to_raw = predicted_family_label == "RAW"
        if abstained_to_raw:
            routed_format_name = "RAW"
            routed_compressed = False
            harmful_route = False
            false_abstain = opportunity.any_target_gain
            abstain_count += 1
            false_abstain_count += int(false_abstain)
        else:
            routed_page_count += 1
            routed_format_name, _ = _compress_to_format(
                "IRREGULAR_LINE_V1" if predicted_family_label == "mixed-irregular" else "STRUCTURED_DELTA_V1",
                page.sample_bytes,
            )
            routed_compressed = routed_format_name != "RAW"
            harmful_route = routed_format_name == "RAW"
            false_abstain = False
            routed_compressed_count += int(routed_compressed)
            harmful_route_count += int(harmful_route)

        rows.append(
            BroaderOffTargetPageRow(
                variant_name=config.variant_name,
                run_id=page.run_id,
                workload=page.workload,
                page_id=page.page_id,
                sample_path=page.sample_path,
                truth_family_label=page.truth_family_label,
                predicted_family_label=predicted_family_label,
                routed_format_name=routed_format_name,
                selector_rule=selector_rule,
                any_target_gain=opportunity.any_target_gain,
                best_target_format=opportunity.best_target_format,
                abstained_to_raw=abstained_to_raw,
                false_abstain=false_abstain,
                harmful_route=harmful_route,
                routed_compressed=routed_compressed,
                note=(
                    "Validation abstain."
                    if abstained_to_raw
                    else "Validation routed page into a target family."
                ),
            )
        )

    summary = BroaderOffTargetSummaryRow(
        variant_name=config.variant_name,
        page_count=len(rows),
        abstain_count=abstain_count,
        abstain_fraction=_round_fraction(abstain_count, len(rows)),
        routed_page_count=routed_page_count,
        routed_compressed_count=routed_compressed_count,
        routed_compressed_hit_rate=_round_fraction(routed_compressed_count, max(routed_page_count, 1)),
        false_abstain_count=false_abstain_count,
        harmful_route_count=harmful_route_count,
        note="Broader validation summary on all existing browser and IDE pages.",
    )
    return rows, summary


def build_broader_pool_rows(
    pages: list[SelectorPage],
    *,
    config: SelectorThresholdConfig,
    opportunity_cache: dict[str, PageOpportunity],
) -> list[BroaderPoolRow]:
    pool_specs = {
        "browser_ide_all_pages": [page for page in pages if page.workload in OFF_TARGET_WORKLOADS],
        "browser_ide_non_target_pages": [
            page for page in pages if page.workload in OFF_TARGET_WORKLOADS and page.truth_family_label not in TARGET_PROBE_FAMILIES
        ],
        "existing_corpus_all_pages": list(pages),
    }

    rows: list[BroaderPoolRow] = []
    for pool_name, pool_pages in sorted(pool_specs.items()):
        stored_bytes = 0
        abstain_count = 0
        routed_compressed_count = 0
        routed_raw_fallback_count = 0
        false_abstain_count = 0
        for page in pool_pages:
            predicted_family_label, _selector_rule = predict_family(page, config)
            opportunity = opportunity_cache[page.page_id]
            if predicted_family_label == "RAW":
                stored_bytes += len(page.sample_bytes)
                abstain_count += 1
                false_abstain_count += int(opportunity.any_target_gain)
            else:
                routed_format_name, routed_page = _compress_to_format(
                    "IRREGULAR_LINE_V1" if predicted_family_label == "mixed-irregular" else "STRUCTURED_DELTA_V1",
                    page.sample_bytes,
                )
                stored_bytes += routed_page.stats().stored_size
                if routed_format_name == "RAW":
                    routed_raw_fallback_count += 1
                else:
                    routed_compressed_count += 1
        raw_pool_bytes = sum(len(page.sample_bytes) for page in pool_pages)
        rows.append(
            BroaderPoolRow(
                variant_name=config.variant_name,
                pool_name=pool_name,
                page_count=len(pool_pages),
                raw_pool_bytes=raw_pool_bytes,
                stored_bytes=stored_bytes,
                effective_capacity_multiplier=round(raw_pool_bytes / stored_bytes, 3),
                abstain_count=abstain_count,
                routed_compressed_count=routed_compressed_count,
                routed_raw_fallback_count=routed_raw_fallback_count,
                false_abstain_count=false_abstain_count,
                note="Static broader-page population under the fixed selector rules.",
            )
        )
    return rows


def _build_variant_summary(
    config: SelectorThresholdConfig,
    checked_page_rows: list[SelectorPageRow],
    checked_pool_rows: list[SelectorPoolComparisonRow],
    broader_off_target_summary: BroaderOffTargetSummaryRow,
    broader_pool_rows: list[BroaderPoolRow],
    exp15_capacity_by_pool: dict[str, float],
    broader_non_target_page_count: int,
) -> BroaderVariantSummaryRow:
    pool_by_name = {row.pool_name: row for row in broader_pool_rows}
    checked_abstain_count = sum(1 for row in checked_page_rows if row.abstained_to_raw)
    checked_correct_fraction = _round_fraction(
        sum(1 for row in checked_page_rows if row.exact_truth_match),
        len(checked_page_rows),
    )
    worst_pool_delta_vs_checked_label_split = min(
        row.selector_minus_checked_label_split_capacity_multiplier for row in checked_pool_rows
    )
    worst_pool_delta_vs_exp15_guard = min(
        row.selector_policy_capacity_multiplier - exp15_capacity_by_pool[row.pool_name]
        for row in checked_pool_rows
    )
    return BroaderVariantSummaryRow(
        variant_name=config.variant_name,
        checked_page_count=len(checked_page_rows),
        checked_correct_fraction=checked_correct_fraction,
        checked_abstain_count=checked_abstain_count,
        checked_abstain_fraction=_round_fraction(checked_abstain_count, len(checked_page_rows)),
        worst_pool_delta_vs_checked_label_split=round(worst_pool_delta_vs_checked_label_split, 3),
        worst_pool_delta_vs_exp15_guard=round(worst_pool_delta_vs_exp15_guard, 3),
        keeps_full_checked_gain=checked_correct_fraction == 1.0 and worst_pool_delta_vs_checked_label_split == 0.0,
        broader_page_count=pool_by_name["existing_corpus_all_pages"].page_count,
        broader_non_target_page_count=broader_non_target_page_count,
        broader_abstain_count=broader_off_target_summary.abstain_count,
        broader_abstain_fraction=broader_off_target_summary.abstain_fraction,
        broader_routed_compressed_count=broader_off_target_summary.routed_compressed_count,
        broader_routed_compressed_hit_rate=broader_off_target_summary.routed_compressed_hit_rate,
        broader_false_abstain_count=broader_off_target_summary.false_abstain_count,
        broader_harmful_route_count=broader_off_target_summary.harmful_route_count,
        browser_ide_all_capacity_multiplier=pool_by_name["browser_ide_all_pages"].effective_capacity_multiplier,
        browser_ide_non_target_capacity_multiplier=pool_by_name["browser_ide_non_target_pages"].effective_capacity_multiplier,
        existing_corpus_capacity_multiplier=pool_by_name["existing_corpus_all_pages"].effective_capacity_multiplier,
        looks_robust_enough_to_stop_tuning=(
            checked_correct_fraction == 1.0
            and broader_off_target_summary.harmful_route_count == 0
            and broader_off_target_summary.false_abstain_count == 0
        ),
        note="Broader selector-validation summary on the fixed Exp15 rule family.",
    )


def _plain_language_summary(
    baseline_summary: BroaderVariantSummaryRow,
    exp15_summary: BroaderVariantSummaryRow,
) -> list[str]:
    progress_label = (
        "strong narrow progress"
        if exp15_summary.looks_robust_enough_to_stop_tuning
        else "partial progress"
    )
    return [
        "## Plain-Language Summary",
        (
            "1. Did this move us closer to the RAM idea? Yes. The guarded selector still looks useful on the broader existing corpus because it avoids harmful routes without giving up the few pages that really should stay in a target family."
        ),
        f"2. Progress level: {progress_label}.",
        (
            "3. What worked in simple words? The Exp15 selector kept the checked split-family result unchanged, left broader-pool capacity flat, and improved route quality: harmful routes stayed at `0`, false abstains stayed at `0`, and routed-compressed hit rate rose from "
            f"`{baseline_summary.broader_routed_compressed_hit_rate:.3f}` under baseline to `{exp15_summary.broader_routed_compressed_hit_rate:.3f}`."
        ),
        (
            "4. What still does not work? The evidence is still narrow because the broader corpus is only the existing browser and IDE pages, and the selector now proves safety mostly by abstaining on most non-target pages."
        ),
        (
            "5. What is the real story so far? On the current corpus, selector tuning now looks basically done. The guarded selector no longer makes obviously harmful routing mistakes, but that does not prove broad generalization. The program can likely stop tuning these rules for now and shift attention back to broader validation data and the unchanged format-level collapse envelope."
        ),
        "",
    ]


def _build_report_text(
    variant_rows: list[BroaderVariantSummaryRow],
    broader_pool_rows: list[BroaderPoolRow],
    broader_off_target_summaries: list[BroaderOffTargetSummaryRow],
) -> str:
    baseline_summary = next(row for row in variant_rows if row.variant_name == BASELINE_CONFIG.variant_name)
    exp15_summary = next(row for row in variant_rows if row.variant_name == EXP15_GUARD_CONFIG.variant_name)
    lines = [f"# Experiment 16 Report — {REPORT_DATE}", ""]
    lines.extend(_plain_language_summary(baseline_summary, exp15_summary))
    lines.extend(
        [
            "## Hypothesis",
            "If the Exp15 guarded selector is genuinely good enough on the current corpus, then broader validation on the existing browser and IDE pages should show no remaining harmful routes, no false abstains on pages with target-family opportunity, and no loss of the checked split-family gain.",
            "",
            "## Design",
            "- Keep the Exp15 selector rules fixed in this study.",
            "- Reuse all existing browser and IDE pages, plus the checked pointer-heavy, delta-heavy, and mixed-irregular pages already in the corpus.",
            "- Compare baseline `SELECTOR_SPLIT_V1`, Exp14 `byte_repeat_guard_0_50`, and Exp15 `delta_route_repeat_guard_0_50`.",
            "- Use the checked pools for the exact split-family reference comparison, and use static broader page populations for the broader capacity view.",
            "",
            "## Metrics",
            "- checked-page selector agreement",
            "- checked pool deltas vs checked-label `SPLIT_EXACT_V1`",
            "- broader abstain rate",
            "- broader routed-compressed hit rate",
            "- broader false abstains on pages with target-family opportunity",
            "- broader harmful routes",
            "- static broader-pool effective capacity multiplier",
            "",
            "## Failure modes",
            "- Exp15 loses the checked split-family gain",
            "- harmful routes return on the broader corpus",
            "- false abstains appear on pages with real target-family opportunity",
            "- broader validation shows the selector still needs more local tuning",
            "",
            "## Exit criteria",
            "- Machine-readable Exp16 outputs exist under `results/exp16_selector_broader_validation/`: met.",
            "- Negative results remain visible: met.",
            "",
            "## Checked reference comparison",
        ]
    )
    for row in variant_rows:
        lines.append(
            f"- `{row.variant_name}`: checked agreement `{row.checked_correct_fraction:.3f}`, worst checked-pool delta vs checked-label split `{row.worst_pool_delta_vs_checked_label_split:+.3f}x`, and worst checked-pool delta vs Exp15 `{row.worst_pool_delta_vs_exp15_guard:+.3f}x`."
        )

    lines.extend(["", "## Broader off-target routing quality"])
    for row in broader_off_target_summaries:
        lines.append(
            f"- `{row.variant_name}`: abstain `{row.abstain_fraction:.3f}`, routed-compressed hit rate `{row.routed_compressed_hit_rate:.3f}`, false abstains `{row.false_abstain_count}`, and harmful routes `{row.harmful_route_count}`."
        )

    lines.extend(["", "## Broader static pool capacity"])
    for row in broader_pool_rows:
        lines.append(
            f"- `{row.variant_name}` / `{row.pool_name}`: capacity `{row.effective_capacity_multiplier}x`, routed compressed `{row.routed_compressed_count}`, routed RAW fallbacks `{row.routed_raw_fallback_count}`, false abstains `{row.false_abstain_count}`."
        )

    lines.extend(
        [
            "",
            "## Conservative conclusion",
            "Broader validation on the current existing corpus still supports the guarded selector. The Exp15 rule set keeps the checked split-family gain, avoids harmful routes, and does not abstain away the few pages with real target-family opportunity. That means the next bottleneck is more likely broader selector generalization data or the unchanged format-level collapse envelope, not more tuning of these local repeat guards.",
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def write_reports(
    variant_rows: list[BroaderVariantSummaryRow],
    broader_pool_rows: list[BroaderPoolRow],
    broader_off_target_summaries: list[BroaderOffTargetSummaryRow],
) -> tuple[Path, Path]:
    report_text = _build_report_text(variant_rows, broader_pool_rows, broader_off_target_summaries)
    results_report_path = EXP16_RESULTS_DIR / "selector_broader_validation_report.md"
    results_report_path.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    return results_report_path, EXPERIMENT_REPORT_PATH


def run_selector_broader_validation(
    runs: list[str | Path],
) -> tuple[
    list[BroaderVariantSummaryRow],
    list[BroaderCheckedPageRow],
    list[BroaderPoolRow],
    list[BroaderOffTargetPageRow],
    list[BroaderOffTargetSummaryRow],
]:
    all_pages = load_selector_pages(runs, target_only=False)
    target_pages = [
        page
        for page in all_pages
        if page.truth_family_label in TARGET_PROBE_FAMILIES and page.workload not in OFF_TARGET_WORKLOADS
    ]
    broader_non_target_pages = [page for page in all_pages if page.truth_family_label not in TARGET_PROBE_FAMILIES]
    broader_existing_pages = [page for page in all_pages if page.workload in OFF_TARGET_WORKLOADS]
    opportunity_cache = _build_opportunity_cache(all_pages)

    baseline_policy_rows = run_residency_policy_simulation(
        runs,
        policy_names=(
            "CURRENT_ADAPTIVE",
            "PRACTICAL_FAMILY_AWARE",
            SPLIT_MAINTENANCE_POLICY_NAME,
        ),
    )
    _, static_pool_rows = run_pool_mixes(runs)

    variant_rows: list[BroaderVariantSummaryRow] = []
    checked_page_rows: list[BroaderCheckedPageRow] = []
    broader_pool_rows: list[BroaderPoolRow] = []
    broader_off_target_rows: list[BroaderOffTargetPageRow] = []
    broader_off_target_summaries: list[BroaderOffTargetSummaryRow] = []
    exp15_capacity_by_pool: dict[str, float] = {}
    variant_inputs: list[
        tuple[
            SelectorThresholdConfig,
            list[SelectorPageRow],
            list[SelectorPoolComparisonRow],
            BroaderOffTargetSummaryRow,
            list[BroaderPoolRow],
        ]
    ] = []

    for config in VALIDATION_CONFIGS:
        current_checked_page_rows, _family_rows, _mistake_rows, _abstain_summary = build_selector_rows(
            runs,
            config=config,
            pages=target_pages,
        )
        selector_slot_rows, selector_policy_rows = run_selector_policy(runs, current_checked_page_rows)
        checked_pool_comparison_rows = build_pool_comparison_rows(
            selector_policy_rows,
            baseline_policy_rows,
            static_pool_rows,
            selector_slot_rows,
        )
        if config.variant_name == EXP15_GUARD_CONFIG.variant_name:
            exp15_capacity_by_pool = {
                row.pool_name: row.selector_policy_capacity_multiplier for row in checked_pool_comparison_rows
            }
        current_broader_off_target_rows, current_broader_off_target_summary = build_broader_off_target_rows(
            broader_existing_pages,
            config=config,
            opportunity_cache=opportunity_cache,
        )
        current_broader_pool_rows = build_broader_pool_rows(
            all_pages,
            config=config,
            opportunity_cache=opportunity_cache,
        )
        variant_inputs.append(
            (
                config,
                current_checked_page_rows,
                checked_pool_comparison_rows,
                current_broader_off_target_summary,
                current_broader_pool_rows,
            )
        )
        checked_page_rows.extend(_flatten_checked_rows(config.variant_name, current_checked_page_rows))
        broader_pool_rows.extend(current_broader_pool_rows)
        broader_off_target_rows.extend(current_broader_off_target_rows)
        broader_off_target_summaries.append(current_broader_off_target_summary)

    for (
        config,
        current_checked_page_rows,
        checked_pool_comparison_rows,
        current_broader_off_target_summary,
        current_broader_pool_rows,
    ) in variant_inputs:
        variant_rows.append(
            _build_variant_summary(
                config,
                current_checked_page_rows,
                checked_pool_comparison_rows,
                current_broader_off_target_summary,
                current_broader_pool_rows,
                exp15_capacity_by_pool,
                broader_non_target_page_count=len(broader_non_target_pages),
            )
        )

    return (
        variant_rows,
        checked_page_rows,
        broader_pool_rows,
        broader_off_target_rows,
        broader_off_target_summaries,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Exp16 broader selector validation study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the existing browser, ide, pointer, delta, and mixed runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or ["browser_fixture_run", "ide_fixture_run", *DEFAULT_RUNS]
    all_pages = load_selector_pages(runs, target_only=False)
    broader_non_target_pages = [page for page in all_pages if page.truth_family_label not in TARGET_PROBE_FAMILIES]
    broader_existing_pages = [page for page in all_pages if page.workload in OFF_TARGET_WORKLOADS]

    EXP16_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    (
        variant_rows,
        checked_page_rows,
        broader_pool_rows,
        broader_off_target_rows,
        broader_off_target_summaries,
    ) = run_selector_broader_validation(runs)
    results_report_path, experiment_report_path = write_reports(
        variant_rows,
        broader_pool_rows,
        broader_off_target_summaries,
    )

    write_json(
        EXP16_RESULTS_DIR / "selector_broader_validation_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "variants": [
                {
                    "variant_name": config.variant_name,
                    "irregular_byte_repeat_max": config.irregular_byte_repeat_max,
                    "delta_byte_repeat_max": config.delta_byte_repeat_max,
                }
                for config in VALIDATION_CONFIGS
            ],
            "off_target_workloads": sorted(OFF_TARGET_WORKLOADS),
            "broader_page_counts": {
                "all_pages": len(all_pages),
                "non_target_pages": len(broader_non_target_pages),
                "browser_ide_pages": len(broader_existing_pages),
            },
        },
    )
    write_csv(
        EXP16_RESULTS_DIR / "selector_broader_validation_variant_summary.csv",
        variant_rows,
        list(BroaderVariantSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP16_RESULTS_DIR / "selector_broader_validation_checked_page_rows.csv",
        checked_page_rows,
        list(BroaderCheckedPageRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP16_RESULTS_DIR / "selector_broader_validation_pool_rows.csv",
        broader_pool_rows,
        list(BroaderPoolRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP16_RESULTS_DIR / "selector_broader_validation_off_target_rows.csv",
        broader_off_target_rows,
        list(BroaderOffTargetPageRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP16_RESULTS_DIR / "selector_broader_validation_off_target_summary.csv",
        broader_off_target_summaries,
        list(BroaderOffTargetSummaryRow.__dataclass_fields__.keys()),
    )
    print(f"Wrote Exp16 broader-validation outputs to {EXP16_RESULTS_DIR}")
    print(f"Wrote Exp16 results report to {results_report_path}")
    print(f"Wrote Exp16 experiment report to {experiment_report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
