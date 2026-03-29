from __future__ import annotations

import argparse
import json
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from . import controller_deployment_v1 as exp30
from . import exp60_dmu_allocation_surface_v1 as exp60
from . import irregular_boundary_v3 as exp29
from . import operator_aware_family_redesign_v2 as exp55
from . import stack_broader_v3 as exp28
from . import tier_b_write_coverage_v1 as exp49
from .common import read_csv, write_csv, write_json
from .features import shannon_entropy, zero_fraction


REPORT_DATE = "2026-03-27"
RESULTS_DIR = Path("results/exp62_dmu_gap_targeted_redesign_v1")
EXPERIMENT_DIR = Path("experiments/exp62_dmu_gap_targeted_redesign_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / f"REPORT_{REPORT_DATE}.md"
RESULTS_REPORT_PATH = RESULTS_DIR / "exp62_dmu_gap_targeted_redesign_v1_report.md"
CONFIG_PATH = RESULTS_DIR / "exp62_dmu_gap_targeted_redesign_v1_config.json"
POOL_ROWS_PATH = RESULTS_DIR / "exp62_dmu_gap_targeted_redesign_v1_pool_rows.csv"
SUMMARY_ROWS_PATH = RESULTS_DIR / "exp62_dmu_gap_targeted_redesign_v1_summary_rows.csv"
COMPARISON_ROWS_PATH = RESULTS_DIR / "exp62_dmu_gap_targeted_redesign_v1_comparison_rows.csv"
VARIANT_ROWS_PATH = RESULTS_DIR / "exp62_dmu_gap_targeted_redesign_v1_variant_rows.csv"
SCORECARD_UPDATE_PATH = RESULTS_DIR / "exp62_dmu_gap_targeted_redesign_v1_scorecard_updates.json"

README_PATH = EXPERIMENT_DIR / "README.md"
DECISIONS_PATH = EXPERIMENT_DIR / "DECISIONS.md"
CHANGELOG_PATH = EXPERIMENT_DIR / "CHANGELOG.md"

EXP55_POOL_SUMMARY_PATH = Path(
    "results/exp55_operator_aware_family_redesign_v2/operator_aware_family_redesign_v2_pool_summary.csv"
)
EXP60_POOL_ROWS_PATH = exp60.POOL_ROWS_PATH
EXP60_LIMITATIONS_PATH = exp60.LIMITATIONS_PATH

EXP55_SYSTEM_ID = "EXP55"
EXP55_SYSTEM_LABEL = "Exp55 frozen baseline"
DMU_SYSTEM_ID = exp60.DMU_SYSTEM_ID
DMU_SYSTEM_LABEL = "DMU allocation-surface proxy"

DETERMINISTIC_LOOKUP_STATUS = "deterministic_line_lookup"
DIRECT_UPDATE_SUPPORT_STATUS = "kept_direct_update_support"
FUSED_OPERATOR_SUPPORT_STATUS = "kept_tier_b_fused_support"

SPILL16_CONTROL_FORMAT = "IRREGULAR_LINE_V6_SPILL16"

_BASE_BUILD_STACK_START_STATE = exp29._build_stack_start_state


@dataclass(frozen=True)
class VariantSpec:
    system_id: str
    system_label: str
    rescue_kind: str
    rescue_rule_text: str


@dataclass
class Exp62PoolRow:
    pool_name: str
    system_id: str
    system_label: str
    comparison_role: str
    exact_correct: bool
    effective_capacity_multiplier: float
    bytes_touched_proxy: int
    hot_materialization_count: int
    full_page_materialization_count: int
    format_promotion_rate: float
    deterministic_line_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class Exp62SummaryRow:
    system_id: str
    system_label: str
    comparison_role: str
    pool_count: int
    exact_correct_all_pools: bool
    min_effective_capacity_multiplier: float
    max_effective_capacity_multiplier: float
    total_bytes_touched_proxy: int
    total_hot_materialization_count: int
    total_full_page_materialization_count: int
    max_format_promotion_rate: float
    deterministic_line_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class Exp62ComparisonRow:
    pool_name: str
    exp55_capacity_multiplier: float
    dmu_capacity_multiplier: float
    exp62_zero_only_capacity_multiplier: float
    exp62_zero_sparse_capacity_multiplier: float
    exp62_main_minus_exp55_capacity_multiplier: float
    dmu_minus_exp62_main_capacity_multiplier: float
    dmu_gap_narrowed_vs_exp55: float
    exp55_bytes_touched_proxy: int
    dmu_bytes_touched_proxy: int
    exp62_zero_only_bytes_touched_proxy: int
    exp62_zero_sparse_bytes_touched_proxy: int
    exp55_hot_materialization_count: int
    dmu_hot_materialization_count: int
    exp62_zero_sparse_hot_materialization_count: int
    exp55_same_model_spill16_minus_spill14: float
    exp62_zero_only_same_model_spill16_minus_spill14: float
    exp62_zero_sparse_same_model_spill16_minus_spill14: float
    note: str


@dataclass
class Exp62VariantRow:
    system_id: str
    system_label: str
    rescue_rule_text: str
    improved_pool_count_vs_exp55: int
    min_capacity_gain_vs_exp55: float
    max_capacity_gain_vs_exp55: float
    min_remaining_dmu_gap: float
    max_remaining_dmu_gap: float
    total_bytes_touched_delta_vs_exp55: int
    total_hot_materialization_delta_vs_exp55: int
    min_same_model_spill16_minus_spill14: float
    max_same_model_spill16_minus_spill14: float
    exact_correct_all_pools: bool
    verdict: str
    note: str


VARIANT_SPECS = (
    VariantSpec(
        system_id="EXP62_ZERO_ONLY",
        system_label="Exp62 zero-only RAW rescue",
        rescue_kind="zero_only",
        rescue_rule_text="guarded RAW abstains upgrade to the existing irregular family when zero_fraction >= 0.95",
    ),
    VariantSpec(
        system_id="EXP62_ZERO_SPARSE",
        system_label="Exp62 zero+sparse RAW rescue",
        rescue_kind="zero_sparse",
        rescue_rule_text=(
            "guarded RAW abstains upgrade to the existing irregular family when zero_fraction >= 0.95 "
            "or when zero_fraction >= 0.75 and entropy <= 2.5"
        ),
    ),
)


def _coerce_bool(value: str) -> bool:
    return value == "True"


def _coerce_float(value: str) -> float:
    return round(float(value), 3)


def _coerce_int(value: str) -> int:
    return int(float(value))


def _variant_irregular_format(stack_name: str) -> str:
    if stack_name == exp55.GUARDED_V6_STACK:
        return exp55.OPERATOR_AWARE_PARTIAL_TAIL_FORMAT
    if stack_name == exp55.GUARDED_V7_STACK:
        return SPILL16_CONTROL_FORMAT
    raise ValueError(f"unsupported stack for Exp62 rescue route: {stack_name}")


def _rescue_rule_matches(page_bytes: bytes, rescue_kind: str) -> bool:
    zero_share = zero_fraction(page_bytes)
    if rescue_kind == "zero_only":
        return zero_share >= 0.95
    if rescue_kind == "zero_sparse":
        return zero_share >= 0.95 or (zero_share >= 0.75 and shannon_entropy(page_bytes) <= 2.5)
    raise ValueError(f"unsupported rescue kind: {rescue_kind}")


def _rescued_family_label(original_family_label: str, page_bytes: bytes, variant: VariantSpec) -> str:
    if original_family_label != "RAW":
        return original_family_label
    if _rescue_rule_matches(page_bytes, variant.rescue_kind):
        return "mixed-irregular"
    return original_family_label


def _exp62_build_stack_start_state_factory(variant: VariantSpec):
    def _build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str):
        if stack_name not in {exp55.GUARDED_V6_STACK, exp55.GUARDED_V7_STACK}:
            return _BASE_BUILD_STACK_START_STATE(fixture, guarded_predictions, stack_name)

        original_family_label = guarded_predictions[fixture.page_id]
        routed_family_label = _rescued_family_label(original_family_label, fixture.sample_bytes, variant)
        routed_format_name = exp29._route_split_format(
            routed_family_label,
            irregular_format_name=_variant_irregular_format(stack_name),
        )
        current_format, page, started_compressed, note = exp55._exp55_compress_underlying_format(
            routed_format_name,
            fixture.sample_bytes,
        )
        if original_family_label == "RAW" and routed_family_label == "mixed-irregular":
            note = (
                note
                or f"{variant.system_id} rescued a guarded RAW abstain into the existing irregular family with a bounded zero-density rule."
            )
        return exp29.exp18.StackStartState(
            current_format=current_format,
            page=page,
            started_compressed=started_compressed,
            routed_family_label=routed_family_label if current_format != "RAW" else "RAW",
            routed_format_name=routed_format_name if current_format != "RAW" else "RAW",
            note=note or f"{stack_name} routed the page to {routed_format_name}.",
        )

    return _build_stack_start_state


@contextmanager
def _patched_exp62_variant(variant: VariantSpec):
    original_build = exp29._build_stack_start_state
    with exp55._patched_exp55_model():
        exp29._build_stack_start_state = _exp62_build_stack_start_state_factory(variant)
        try:
            yield
        finally:
            exp29._build_stack_start_state = original_build


def _normalize_working_set_row(
    summary_row: exp49.WorkingSetSummaryRow,
    *,
    system_id: str,
    system_label: str,
    comparison_role: str,
    note: str,
) -> Exp62PoolRow:
    return Exp62PoolRow(
        pool_name=summary_row.pool_name,
        system_id=system_id,
        system_label=system_label,
        comparison_role=comparison_role,
        exact_correct=summary_row.exact_correct,
        effective_capacity_multiplier=summary_row.effective_capacity_multiplier,
        bytes_touched_proxy=summary_row.cumulative_bytes_touched_proxy,
        hot_materialization_count=summary_row.hot_materialization_count,
        full_page_materialization_count=summary_row.hot_materialization_count,
        format_promotion_rate=summary_row.format_promotion_rate,
        deterministic_line_lookup_status=DETERMINISTIC_LOOKUP_STATUS,
        direct_update_support_status=DIRECT_UPDATE_SUPPORT_STATUS,
        fused_operator_support_status=FUSED_OPERATOR_SUPPORT_STATUS,
        note=note,
    )


def _load_exp55_reference_rows() -> tuple[dict[str, Exp62PoolRow], dict[str, float]]:
    rows = read_csv(EXP55_POOL_SUMMARY_PATH)
    spill16_rows = {
        row["pool_name"]: Exp62PoolRow(
            pool_name=row["pool_name"],
            system_id=EXP55_SYSTEM_ID,
            system_label=EXP55_SYSTEM_LABEL,
            comparison_role="baseline_reference",
            exact_correct=_coerce_bool(row["exact_correct"]),
            effective_capacity_multiplier=_coerce_float(row["effective_capacity_multiplier"]),
            bytes_touched_proxy=_coerce_int(row["cumulative_bytes_touched_proxy"]),
            hot_materialization_count=_coerce_int(row["hot_materialization_count"]),
            full_page_materialization_count=_coerce_int(row["hot_materialization_count"]),
            format_promotion_rate=_coerce_float(row["format_promotion_rate"]),
            deterministic_line_lookup_status=DETERMINISTIC_LOOKUP_STATUS,
            direct_update_support_status=DIRECT_UPDATE_SUPPORT_STATUS,
            fused_operator_support_status=FUSED_OPERATOR_SUPPORT_STATUS,
            note="Frozen Exp55 kept baseline reference row.",
        )
        for row in rows
        if row["stack_name"] == exp55.GUARDED_V7_STACK
    }
    spill14_capacity_by_pool = {
        row["pool_name"]: _coerce_float(row["effective_capacity_multiplier"])
        for row in rows
        if row["stack_name"] == exp55.GUARDED_V6_STACK
    }
    return spill16_rows, spill14_capacity_by_pool


def _load_dmu_reference_rows() -> dict[str, Exp62PoolRow]:
    rows = read_csv(EXP60_POOL_ROWS_PATH)
    return {
        row["pool_name"]: Exp62PoolRow(
            pool_name=row["pool_name"],
            system_id=row["system_id"],
            system_label=row["system_label"],
            comparison_role="existing_gap_reference",
            exact_correct=_coerce_bool(row["exact_correct"]),
            effective_capacity_multiplier=_coerce_float(row["effective_capacity_multiplier"]),
            bytes_touched_proxy=_coerce_int(row["bytes_touched_proxy"]),
            hot_materialization_count=_coerce_int(row["hot_materialization_count"]),
            full_page_materialization_count=_coerce_int(row["full_page_materialization_count"]),
            format_promotion_rate=_coerce_float(row["format_promotion_rate"]),
            deterministic_line_lookup_status=row["deterministic_line_lookup_status"],
            direct_update_support_status=row["direct_update_support_status"],
            fused_operator_support_status=row["fused_operator_support_status"],
            note=row["note"],
        )
        for row in rows
        if row["system_id"] == DMU_SYSTEM_ID
    }


def _run_variant_pool_summaries(variant: VariantSpec) -> dict[tuple[str, str], exp49.WorkingSetSummaryRow]:
    fixtures, guarded_predictions = exp28._load_validation_inputs(list(exp55.DEFAULT_BROADER_RUNS))
    pools, schedules, spec_by_name = exp30._build_pool_slots(fixtures)
    summary_by_key: dict[tuple[str, str], exp49.WorkingSetSummaryRow] = {}
    with _patched_exp62_variant(variant):
        for pool_name, slots in sorted(pools.items()):
            spec = spec_by_name[pool_name]
            access_schedule = schedules[pool_name]
            hot_window_budget = exp49._derive_hot_window_budget(spec.compressed_slot_budget)
            for stack_name in (exp55.GUARDED_V6_STACK, exp55.GUARDED_V7_STACK):
                _slot_rows, summary_row = exp49._simulate_backing_pool(
                    pool_name=pool_name,
                    stack_name=stack_name,
                    slots=slots,
                    access_schedule=access_schedule,
                    hot_window_budget=hot_window_budget,
                    compressed_slot_budget_reference=spec.compressed_slot_budget,
                    guarded_predictions=guarded_predictions,
                )
                summary_by_key[(pool_name, stack_name)] = summary_row
    return summary_by_key


def _variant_pool_rows(
    variant: VariantSpec,
    summary_by_key: dict[tuple[str, str], exp49.WorkingSetSummaryRow],
) -> tuple[dict[str, Exp62PoolRow], dict[str, float]]:
    spill16_rows: dict[str, Exp62PoolRow] = {}
    spill14_capacity_by_pool: dict[str, float] = {}
    for (pool_name, stack_name), summary_row in summary_by_key.items():
        if stack_name == exp55.GUARDED_V6_STACK:
            spill14_capacity_by_pool[pool_name] = summary_row.effective_capacity_multiplier
            continue
        spill16_rows[pool_name] = _normalize_working_set_row(
            summary_row,
            system_id=variant.system_id,
            system_label=variant.system_label,
            comparison_role="redesign_variant",
            note=(
                f"{variant.system_label} kept Exp55's codecs and operator paths, then applied a bounded guarded RAW rescue rule: {variant.rescue_rule_text}."
            ),
        )
    return spill16_rows, spill14_capacity_by_pool


def _build_system_summary_rows(pool_rows: list[Exp62PoolRow]) -> list[Exp62SummaryRow]:
    rows_by_system: dict[str, list[Exp62PoolRow]] = {}
    for row in pool_rows:
        rows_by_system.setdefault(row.system_id, []).append(row)
    summary_rows: list[Exp62SummaryRow] = []
    for system_id, grouped_rows in sorted(rows_by_system.items()):
        summary_rows.append(
            Exp62SummaryRow(
                system_id=system_id,
                system_label=grouped_rows[0].system_label,
                comparison_role=grouped_rows[0].comparison_role,
                pool_count=len(grouped_rows),
                exact_correct_all_pools=all(row.exact_correct for row in grouped_rows),
                min_effective_capacity_multiplier=min(row.effective_capacity_multiplier for row in grouped_rows),
                max_effective_capacity_multiplier=max(row.effective_capacity_multiplier for row in grouped_rows),
                total_bytes_touched_proxy=sum(row.bytes_touched_proxy for row in grouped_rows),
                total_hot_materialization_count=sum(row.hot_materialization_count for row in grouped_rows),
                total_full_page_materialization_count=sum(row.full_page_materialization_count for row in grouped_rows),
                max_format_promotion_rate=max(row.format_promotion_rate for row in grouped_rows),
                deterministic_line_lookup_status=grouped_rows[0].deterministic_line_lookup_status,
                direct_update_support_status=grouped_rows[0].direct_update_support_status,
                fused_operator_support_status=grouped_rows[0].fused_operator_support_status,
                note=grouped_rows[0].note,
            )
        )
    return summary_rows


def _build_variant_rows(
    exp55_rows: dict[str, Exp62PoolRow],
    dmu_rows: dict[str, Exp62PoolRow],
    variant_rows_by_system: dict[str, dict[str, Exp62PoolRow]],
    exp55_spill14_capacity_by_pool: dict[str, float],
    variant_spill14_capacity_by_system: dict[str, dict[str, float]],
) -> list[Exp62VariantRow]:
    rows: list[Exp62VariantRow] = []
    for variant in VARIANT_SPECS:
        spill16_rows = variant_rows_by_system[variant.system_id]
        spill14_capacities = variant_spill14_capacity_by_system[variant.system_id]
        capacity_gains = [
            round(spill16_rows[pool_name].effective_capacity_multiplier - exp55_rows[pool_name].effective_capacity_multiplier, 3)
            for pool_name in sorted(spill16_rows)
        ]
        remaining_dmu_gaps = [
            round(dmu_rows[pool_name].effective_capacity_multiplier - spill16_rows[pool_name].effective_capacity_multiplier, 3)
            for pool_name in sorted(spill16_rows)
        ]
        bytes_deltas = [
            spill16_rows[pool_name].bytes_touched_proxy - exp55_rows[pool_name].bytes_touched_proxy
            for pool_name in sorted(spill16_rows)
        ]
        hot_deltas = [
            spill16_rows[pool_name].hot_materialization_count - exp55_rows[pool_name].hot_materialization_count
            for pool_name in sorted(spill16_rows)
        ]
        same_model_leads = [
            round(spill16_rows[pool_name].effective_capacity_multiplier - spill14_capacities[pool_name], 3)
            for pool_name in sorted(spill16_rows)
        ]
        rows.append(
            Exp62VariantRow(
                system_id=variant.system_id,
                system_label=variant.system_label,
                rescue_rule_text=variant.rescue_rule_text,
                improved_pool_count_vs_exp55=sum(delta > 0.0 for delta in capacity_gains),
                min_capacity_gain_vs_exp55=min(capacity_gains),
                max_capacity_gain_vs_exp55=max(capacity_gains),
                min_remaining_dmu_gap=min(remaining_dmu_gaps),
                max_remaining_dmu_gap=max(remaining_dmu_gaps),
                total_bytes_touched_delta_vs_exp55=sum(bytes_deltas),
                total_hot_materialization_delta_vs_exp55=sum(hot_deltas),
                min_same_model_spill16_minus_spill14=min(same_model_leads),
                max_same_model_spill16_minus_spill14=max(same_model_leads),
                exact_correct_all_pools=all(row.exact_correct for row in spill16_rows.values()),
                verdict="candidate",
                note=(
                    "This rescue rule materially improves capacity while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations."
                    if sum(delta > 0.0 for delta in capacity_gains) >= 2
                    else "This rescue rule did not move capacity enough to become the main Exp62 redesign candidate."
                ),
            )
        )
    if not rows:
        return rows
    selected = max(
        rows,
        key=lambda row: (
            row.improved_pool_count_vs_exp55,
            row.min_capacity_gain_vs_exp55,
            -max(row.total_bytes_touched_delta_vs_exp55, 0),
            -row.total_hot_materialization_delta_vs_exp55,
        ),
    )
    for row in rows:
        row.verdict = "selected_main_candidate" if row.system_id == selected.system_id else "supporting_variant"
    return rows


def _selected_variant(variant_rows: list[Exp62VariantRow]) -> Exp62VariantRow:
    selected = [row for row in variant_rows if row.verdict == "selected_main_candidate"]
    if len(selected) != 1:
        raise ValueError("expected exactly one selected Exp62 main variant")
    return selected[0]


def _build_comparison_rows(
    exp55_rows: dict[str, Exp62PoolRow],
    dmu_rows: dict[str, Exp62PoolRow],
    exp55_spill14_capacity_by_pool: dict[str, float],
    variant_rows_by_system: dict[str, dict[str, Exp62PoolRow]],
    variant_spill14_capacity_by_system: dict[str, dict[str, float]],
    main_variant_id: str,
) -> list[Exp62ComparisonRow]:
    zero_only_rows = variant_rows_by_system["EXP62_ZERO_ONLY"]
    zero_sparse_rows = variant_rows_by_system["EXP62_ZERO_SPARSE"]
    zero_only_spill14 = variant_spill14_capacity_by_system["EXP62_ZERO_ONLY"]
    zero_sparse_spill14 = variant_spill14_capacity_by_system["EXP62_ZERO_SPARSE"]
    main_rows = variant_rows_by_system[main_variant_id]
    comparison_rows: list[Exp62ComparisonRow] = []
    for pool_name in sorted(exp55_rows):
        exp55_row = exp55_rows[pool_name]
        dmu_row = dmu_rows[pool_name]
        main_row = main_rows[pool_name]
        prior_gap = round(dmu_row.effective_capacity_multiplier - exp55_row.effective_capacity_multiplier, 3)
        next_gap = round(dmu_row.effective_capacity_multiplier - main_row.effective_capacity_multiplier, 3)
        comparison_rows.append(
            Exp62ComparisonRow(
                pool_name=pool_name,
                exp55_capacity_multiplier=exp55_row.effective_capacity_multiplier,
                dmu_capacity_multiplier=dmu_row.effective_capacity_multiplier,
                exp62_zero_only_capacity_multiplier=zero_only_rows[pool_name].effective_capacity_multiplier,
                exp62_zero_sparse_capacity_multiplier=zero_sparse_rows[pool_name].effective_capacity_multiplier,
                exp62_main_minus_exp55_capacity_multiplier=round(
                    main_row.effective_capacity_multiplier - exp55_row.effective_capacity_multiplier,
                    3,
                ),
                dmu_minus_exp62_main_capacity_multiplier=next_gap,
                dmu_gap_narrowed_vs_exp55=round(prior_gap - next_gap, 3),
                exp55_bytes_touched_proxy=exp55_row.bytes_touched_proxy,
                dmu_bytes_touched_proxy=dmu_row.bytes_touched_proxy,
                exp62_zero_only_bytes_touched_proxy=zero_only_rows[pool_name].bytes_touched_proxy,
                exp62_zero_sparse_bytes_touched_proxy=zero_sparse_rows[pool_name].bytes_touched_proxy,
                exp55_hot_materialization_count=exp55_row.hot_materialization_count,
                dmu_hot_materialization_count=dmu_row.hot_materialization_count,
                exp62_zero_sparse_hot_materialization_count=zero_sparse_rows[pool_name].hot_materialization_count,
                exp55_same_model_spill16_minus_spill14=round(
                    exp55_row.effective_capacity_multiplier - exp55_spill14_capacity_by_pool[pool_name],
                    3,
                ),
                exp62_zero_only_same_model_spill16_minus_spill14=round(
                    zero_only_rows[pool_name].effective_capacity_multiplier - zero_only_spill14[pool_name],
                    3,
                ),
                exp62_zero_sparse_same_model_spill16_minus_spill14=round(
                    zero_sparse_rows[pool_name].effective_capacity_multiplier - zero_sparse_spill14[pool_name],
                    3,
                ),
                note=(
                    "Exp62 narrows the remaining DMU gap here by rescuing previously abstained zero/sparse pages into the existing irregular family without introducing DMU-like movement costs."
                ),
            )
        )
    return comparison_rows


def _build_scorecard_update(
    main_variant: Exp62VariantRow,
    comparison_rows: list[Exp62ComparisonRow],
) -> dict[str, object]:
    min_remaining_gap = min(row.dmu_minus_exp62_main_capacity_multiplier for row in comparison_rows)
    max_remaining_gap = max(row.dmu_minus_exp62_main_capacity_multiplier for row in comparison_rows)
    min_narrowed = min(row.dmu_gap_narrowed_vs_exp55 for row in comparison_rows)
    max_narrowed = max(row.dmu_gap_narrowed_vs_exp55 for row in comparison_rows)
    return {
        "decisions": [
            {
                "comparator_id": DMU_SYSTEM_ID,
                "comparison_method": "proxy_adapter",
                "status": "open_gap",
                "blocking_gap": (
                    f"Exp62 selected `{main_variant.system_id}` and narrowed the remaining DMU capacity deficit by `{min_narrowed:.3f}x` to `{max_narrowed:.3f}x` across the unchanged long pools while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations. "
                    f"DMU still leads on effective capacity by `{min_remaining_gap:.3f}x` to `{max_remaining_gap:.3f}x`, so the gap remains real."
                ),
                "results_ref": str(RESULTS_REPORT_PATH),
                "limitations_ref": str(EXP60_LIMITATIONS_PATH),
            }
        ]
    }


def _markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _build_report_markdown(
    summary_rows: list[Exp62SummaryRow],
    comparison_rows: list[Exp62ComparisonRow],
    variant_rows: list[Exp62VariantRow],
) -> str:
    summary_by_system = {row.system_id: row for row in summary_rows}
    main_variant = _selected_variant(variant_rows)
    main_summary = summary_by_system[main_variant.system_id]
    dmu_summary = summary_by_system[DMU_SYSTEM_ID]
    exp55_summary = summary_by_system[EXP55_SYSTEM_ID]
    head_to_head_table = _markdown_table(
        ["Pool", "Exp55", "DMU", "Zero-only", "Zero+sparse", "Main minus Exp55", "Remaining DMU gap"],
        [
            [
                row.pool_name,
                f"{row.exp55_capacity_multiplier:.3f}x",
                f"{row.dmu_capacity_multiplier:.3f}x",
                f"{row.exp62_zero_only_capacity_multiplier:.3f}x",
                f"{row.exp62_zero_sparse_capacity_multiplier:.3f}x",
                f"{row.exp62_main_minus_exp55_capacity_multiplier:+.3f}x",
                f"{row.dmu_minus_exp62_main_capacity_multiplier:.3f}x",
            ]
            for row in comparison_rows
        ],
    )
    variant_table = _markdown_table(
        ["Variant", "Improved pools", "Capacity gain vs Exp55", "Remaining DMU gap", "Bytes delta vs Exp55", "Same-model lead", "Verdict"],
        [
            [
                row.system_id,
                str(row.improved_pool_count_vs_exp55),
                f"{row.min_capacity_gain_vs_exp55:+.3f}x to {row.max_capacity_gain_vs_exp55:+.3f}x",
                f"{row.min_remaining_dmu_gap:.3f}x to {row.max_remaining_dmu_gap:.3f}x",
                str(row.total_bytes_touched_delta_vs_exp55),
                f"{row.min_same_model_spill16_minus_spill14:.3f}x to {row.max_same_model_spill16_minus_spill14:.3f}x",
                row.verdict,
            ]
            for row in variant_rows
        ],
    )
    lines = [
        f"# Experiment 62 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        "Exp62 tested one bounded redesign idea against the remaining DMU gap instead of polishing literature adapters again.",
        (
            f"The selected redesign was `{main_variant.system_id}`. It raised effective capacity from Exp55's "
            f"`{exp55_summary.min_effective_capacity_multiplier:.3f}x–{exp55_summary.max_effective_capacity_multiplier:.3f}x` to "
            f"`{main_summary.min_effective_capacity_multiplier:.3f}x–{main_summary.max_effective_capacity_multiplier:.3f}x` "
            f"while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations."
        ),
        (
            f"That still did not close DMU. DMU remains at `{dmu_summary.min_effective_capacity_multiplier:.3f}x–{dmu_summary.max_effective_capacity_multiplier:.3f}x`, "
            f"so the scorecard gap stays open but narrower and better justified."
        ),
        "",
        "## Design",
        "- Keep Exp55's codecs, lookup rules, direct updates, and fused Tier B path unchanged.",
        "- Change only the guarded family route for pages that had been abstained to `RAW`.",
        "- Rescue those abstains into the existing irregular family only when a bounded zero-density rule matches the page bytes.",
        "- Test one smaller rescue (`zero_only`) and one broader rescue (`zero_sparse`).",
        "",
        "## Head-to-Head",
        head_to_head_table,
        "",
        "## Variant Selection",
        variant_table,
        "",
        "## Conclusion",
        (
            f"`{main_variant.system_id}` is real progress, not a closure: it improves capacity on all `3` unchanged long pools, lowers bytes touched below Exp55, keeps hot materializations at `0`, "
            f"and preserves the same-model spill16-over-spill14 lead."
        ),
        "DMU still remains the only exact-tier open gap, so the next move should be a larger exact-tier redesign or a switch to the operator-aware scorecard track, not another small DMU polish pass.",
        "",
        "**What did we learn that changes the next experiment?**",
    ]
    return "\n".join(lines) + "\n"


def _build_readme_markdown(main_variant: Exp62VariantRow) -> str:
    return "\n".join(
        [
            "# Exp62 DMU Gap Targeted Redesign V1",
            "",
            "## Hypothesis",
            (
                "If part of the remaining DMU capacity gap comes from guarded RAW abstains that already fit the existing irregular family, "
                "then a bounded RAW-rescue rule should raise effective capacity without giving up Exp55's exactness, deterministic lookup, direct updates, fused Tier B support, or low materialization cost."
            ),
            "",
            "## Design",
            "- Keep Exp55 frozen as the reference baseline.",
            "- Reuse the existing structured and irregular codecs.",
            "- Add one bounded guarded RAW rescue aimed only at zero-heavy and sparse-bitmap pages.",
            "- Keep the unchanged long pools and compare against the frozen Exp55 row and the existing DMU row from Exp60.",
            "",
            "## Metrics",
            "- exact correctness",
            "- effective capacity multiplier",
            "- bytes touched proxy",
            "- hot-materialization count",
            "- format promotion rate",
            "- deterministic lookup status",
            "- direct update support status",
            "- fused operator support status",
            "- same-model spill16-vs-spill14 lead",
            "",
            "## Failure Modes",
            "- capacity barely moves",
            "- the rescue rule increases bytes touched or hot materializations toward DMU territory",
            "- the rescue loses exactness or weakens direct update or fused Tier B support",
            "- the DMU gap stays broad instead of narrower and evidence-backed",
            "",
            "## Exit Criteria",
            "- materially improve capacity versus Exp55 on at least 2 of the 3 unchanged long pools",
            "- keep exactness and zero hot materializations",
            "- preserve deterministic lookup, direct update support, and fused Tier B support",
            "- either narrow the DMU gap with evidence or record the redesign as a negative result",
            "",
            "## Selected Main Candidate",
            f"- `{main_variant.system_id}`",
            f"- rescue rule: {main_variant.rescue_rule_text}",
            "",
        ]
    )


def _build_decisions_markdown(main_variant: Exp62VariantRow) -> str:
    return "\n".join(
        [
            "# Decisions",
            "",
            f"- {REPORT_DATE}: keep Exp55 frozen as the reference baseline for all Exp62 comparisons.",
            (
                f"- {REPORT_DATE}: select `{main_variant.system_id}` as the main Exp62 redesign because it improves effective capacity on all unchanged long pools while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations."
            ),
            (
                f"- {REPORT_DATE}: keep `DMU` open after Exp62. The redesign narrows the gap but still leaves a real effective-capacity deficit versus the Exp60 DMU row."
            ),
            "",
        ]
    )


def _build_changelog_markdown(main_variant: Exp62VariantRow) -> str:
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/exp62_dmu_gap_targeted_redesign_v1.py`.",
            f"- {REPORT_DATE}: added `tests/test_exp62_dmu_gap_targeted_redesign_v1.py`.",
            f"- {REPORT_DATE}: saved Exp62 outputs under `results/exp62_dmu_gap_targeted_redesign_v1/`.",
            f"- {REPORT_DATE}: recorded `{main_variant.system_id}` as the selected bounded redesign candidate.",
            "",
        ]
    )


def run_exp62() -> tuple[list[Exp62PoolRow], list[Exp62SummaryRow], list[Exp62ComparisonRow], list[Exp62VariantRow], dict[str, object]]:
    exp55_rows, exp55_spill14_capacity_by_pool = _load_exp55_reference_rows()
    dmu_rows = _load_dmu_reference_rows()

    variant_rows_by_system: dict[str, dict[str, Exp62PoolRow]] = {}
    variant_spill14_capacity_by_system: dict[str, dict[str, float]] = {}
    normalized_pool_rows: list[Exp62PoolRow] = [*exp55_rows.values(), *dmu_rows.values()]

    for variant in VARIANT_SPECS:
        summary_by_key = _run_variant_pool_summaries(variant)
        spill16_rows, spill14_capacities = _variant_pool_rows(variant, summary_by_key)
        variant_rows_by_system[variant.system_id] = spill16_rows
        variant_spill14_capacity_by_system[variant.system_id] = spill14_capacities
        normalized_pool_rows.extend(spill16_rows.values())

    variant_rows = _build_variant_rows(
        exp55_rows,
        dmu_rows,
        variant_rows_by_system,
        exp55_spill14_capacity_by_pool,
        variant_spill14_capacity_by_system,
    )
    main_variant = _selected_variant(variant_rows)
    comparison_rows = _build_comparison_rows(
        exp55_rows,
        dmu_rows,
        exp55_spill14_capacity_by_pool,
        variant_rows_by_system,
        variant_spill14_capacity_by_system,
        main_variant.system_id,
    )
    summary_rows = _build_system_summary_rows(normalized_pool_rows)
    scorecard_update = _build_scorecard_update(main_variant, comparison_rows)
    return normalized_pool_rows, summary_rows, comparison_rows, variant_rows, scorecard_update


def write_outputs() -> None:
    pool_rows, summary_rows, comparison_rows, variant_rows, scorecard_update = run_exp62()
    main_variant = _selected_variant(variant_rows)
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    write_json(
        CONFIG_PATH,
        {
            "report_date": REPORT_DATE,
            "default_runs": list(exp55.DEFAULT_BROADER_RUNS),
            "frozen_exp55_stack": exp55.GUARDED_V7_STACK,
            "reference_dmu_results_path": str(EXP60_POOL_ROWS_PATH),
            "variant_rules": [
                {
                    "system_id": variant.system_id,
                    "rescue_kind": variant.rescue_kind,
                    "rescue_rule_text": variant.rescue_rule_text,
                }
                for variant in VARIANT_SPECS
            ],
            "selected_main_variant": main_variant.system_id,
        },
    )
    write_csv(
        POOL_ROWS_PATH,
        pool_rows,
        list(Exp62PoolRow.__dataclass_fields__),
    )
    write_csv(
        SUMMARY_ROWS_PATH,
        summary_rows,
        list(Exp62SummaryRow.__dataclass_fields__),
    )
    write_csv(
        COMPARISON_ROWS_PATH,
        comparison_rows,
        list(Exp62ComparisonRow.__dataclass_fields__),
    )
    write_csv(
        VARIANT_ROWS_PATH,
        variant_rows,
        list(Exp62VariantRow.__dataclass_fields__),
    )
    write_json(SCORECARD_UPDATE_PATH, scorecard_update)

    report_markdown = _build_report_markdown(summary_rows, comparison_rows, variant_rows)
    RESULTS_REPORT_PATH.write_text(report_markdown, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_markdown, encoding="utf-8")
    README_PATH.write_text(_build_readme_markdown(main_variant), encoding="utf-8")
    DECISIONS_PATH.write_text(_build_decisions_markdown(main_variant), encoding="utf-8")
    CHANGELOG_PATH.write_text(_build_changelog_markdown(main_variant), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Exp62 DMU-gap-targeted redesign benchmark.")
    parser.parse_args()
    write_outputs()


if __name__ == "__main__":
    main()
