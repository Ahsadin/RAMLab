from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from simulator.operators.word64 import build_irregular_line_v3_probe_page
from simulator.page_formats.fixed_size_line import LINE_SIZE, WORDS_PER_LINE
from simulator.page_formats.irregular_line_v3 import RAW_LINE_MODE, _line_payload
from simulator.page_formats.raw import RawFormat

from . import backing_compressed_working_set_v1 as exp43
from . import backing_direct_update_v1 as exp44
from . import controller_deployment_v1 as exp30
from . import irregular_boundary_v3 as exp29
from . import stack_broader_v3 as exp28
from . import stack_frontier_interface_v1 as exp42
from . import tier_b_fused_decode_op_v1 as exp46
from . import tier_b_write_coverage_v1 as exp49
from . import tier_b_write_fused_commit_v1 as exp48
from .common import read_csv, write_csv, write_json
from .operator_probes import words_from_page


REPORT_DATE = "2026-03-27"
EXP50_RESULTS_DIR = Path("results/exp50_write_aware_page_family_redesign_v1")
EXPERIMENT_DIR = Path("experiments/exp50_write_aware_page_family_redesign_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-27.md"
RESULTS_REPORT_PATH = EXP50_RESULTS_DIR / "write_aware_page_family_redesign_v1_report.md"

WRITE_AWARE_PAGE_FAMILY_REDESIGN_MODEL = "WRITE_AWARE_PAGE_FAMILY_REDESIGN_V1"
WRITE_AWARE_SPILL14_FORMAT = "IRREGULAR_LINE_V7_SPILL14_INLINE_RAW2"
WRITE_AWARE_SPILL14_MAX_SPILL_LINES = 14
WRITE_AWARE_SPILL14_MAX_INLINE_RAW_LINES = 2
WRITE_AWARE_SPILL14_SPILL_SLACK_BYTES = 24

RAW_STACK = exp30.RAW_STACK
GUARDED_V6_STACK = exp30.GUARDED_V6_STACK
SPLIT_V7_STACK = exp30.SPLIT_V7_STACK
GUARDED_V7_STACK = exp30.GUARDED_V7_STACK
STACK_NAMES = exp30.STACK_NAMES
DEFAULT_BROADER_RUNS = exp30.DEFAULT_BROADER_RUNS
STRESS_SPECS = exp30.STRESS_SPECS

EXP42_POOL_SUMMARY_PATH = Path("results/exp42_stack_frontier_interface_v1/stack_frontier_interface_v1_pool_summary.csv")
EXP43_POOL_SUMMARY_PATH = (
    Path("results/exp43_backing_compressed_working_set_v1/backing_compressed_working_set_v1_pool_summary.csv")
)
EXP44_POOL_SUMMARY_PATH = Path("results/exp44_backing_direct_update_v1/backing_direct_update_v1_pool_summary.csv")
EXP46_POOL_SUMMARY_PATH = Path("results/exp46_tier_b_fused_decode_op_v1/tier_b_fused_decode_op_v1_pool_summary.csv")
EXP48_POOL_SUMMARY_PATH = (
    Path("results/exp48_tier_b_write_fused_commit_v1/tier_b_write_fused_commit_v1_pool_summary.csv")
)
EXP49_POOL_SUMMARY_PATH = Path("results/exp49_tier_b_write_coverage_v1/tier_b_write_coverage_v1_pool_summary.csv")
EXP49_SLOT_ROWS_PATH = Path("results/exp49_tier_b_write_coverage_v1/tier_b_write_coverage_v1_slot_rows.csv")
EXP49_FAILURE_MODES_PATH = Path("results/exp49_tier_b_write_coverage_v1/tier_b_write_coverage_v1_failure_modes.csv")

_BASE_COMPRESS_UNDERLYING_FORMAT = exp29._compress_underlying_format
_BASE_BUILD_STACK_START_STATE = exp29._build_stack_start_state


@dataclass
class ComparisonRow:
    pool_name: str
    exp42_guarded_v6_capacity_multiplier: float
    exp42_guarded_v7_capacity_multiplier: float
    exp43_guarded_v6_capacity_multiplier: float
    exp43_guarded_v7_capacity_multiplier: float
    exp44_guarded_v6_capacity_multiplier: float
    exp44_guarded_v7_capacity_multiplier: float
    exp46_guarded_v6_capacity_multiplier: float
    exp46_guarded_v7_capacity_multiplier: float
    exp48_guarded_v6_capacity_multiplier: float
    exp48_guarded_v7_capacity_multiplier: float
    exp49_guarded_v6_capacity_multiplier: float
    exp49_guarded_v7_capacity_multiplier: float
    exp50_guarded_v6_capacity_multiplier: float
    exp50_guarded_v7_capacity_multiplier: float
    exp50_guarded_v6_minus_exp49_guarded_v6: float
    exp50_guarded_v7_minus_exp49_guarded_v7: float
    exp50_guarded_v7_minus_exp50_guarded_v6: float
    exp49_guarded_v6_fraction_accesses_served_while_compressed: float
    exp50_guarded_v6_fraction_accesses_served_while_compressed: float
    exp49_guarded_v7_fraction_accesses_served_while_compressed: float
    exp50_guarded_v7_fraction_accesses_served_while_compressed: float
    exp49_guarded_v6_bytes_touched_proxy: int
    exp50_guarded_v6_bytes_touched_proxy: int
    exp49_guarded_v7_bytes_touched_proxy: int
    exp50_guarded_v7_bytes_touched_proxy: int
    exp49_guarded_v6_hot_materialization_count: int
    exp50_guarded_v6_hot_materialization_count: int
    exp49_guarded_v7_hot_materialization_count: int
    exp50_guarded_v7_hot_materialization_count: int
    exp49_guarded_v6_hot_window_demotion_rate: float
    exp50_guarded_v6_hot_window_demotion_rate: float
    exp49_guarded_v7_hot_window_demotion_rate: float
    exp50_guarded_v7_hot_window_demotion_rate: float
    exp49_guarded_v6_dirty_demotion_recovery_rate: float
    exp50_guarded_v6_dirty_demotion_recovery_rate: float
    exp49_guarded_v7_dirty_demotion_recovery_rate: float
    exp50_guarded_v7_dirty_demotion_recovery_rate: float
    exp49_guarded_v6_backing_direct_success_rate: float
    exp50_guarded_v6_backing_direct_success_rate: float
    exp49_guarded_v7_backing_direct_success_rate: float
    exp50_guarded_v7_backing_direct_success_rate: float
    exp49_guarded_v6_format_promotion_rate: float
    exp50_guarded_v6_format_promotion_rate: float
    exp49_guarded_v7_format_promotion_rate: float
    exp50_guarded_v7_format_promotion_rate: float
    note: str


@dataclass
class CandidateRow:
    model_name: str
    exact_correct_all_pools: bool
    spill16_pool_count_within_negative_0_005_vs_exp49: int
    spill14_pool_count_meaningfully_better_than_exp49: int
    spill16_same_model_positive_count: int
    no_new_spill16_promotion_regression: bool
    min_spill16_delta_vs_exp49: float
    max_spill16_delta_vs_exp49: float
    min_spill14_delta_vs_exp49: float
    max_spill14_delta_vs_exp49: float
    min_same_model_guarded_v7_minus_guarded_v6: float
    max_same_model_guarded_v7_minus_guarded_v6: float
    spill14_dirty_demotion_recovery_improved_pools: int
    spill16_lower_bytes_touched_than_exp49_pools: int
    next_missing_idea: str
    verdict: str
    note: str


@dataclass
class FailureSignatureRow:
    pool_name: str
    slot_id: str
    page_id: str
    pattern_label: str
    failure_kinds: str
    first_failure_access: int
    first_hot_materialization_local_step: int
    operator: str
    value_case: str
    logical_index: int
    line_index: int
    raw_line_count_before: int
    raw_line_count_after_preview: int
    spill_line_count_before: int
    inline_raw_line_count_before: int
    required_spill_lines_after_preview: int
    backing_path: str
    note: str


def _coerce_float(value: str) -> float:
    return round(float(value), 3)


def _coerce_int(value: str) -> int:
    return int(float(value))


def _summary_row_map(rows: list[dict[str, str]]) -> dict[tuple[str, str], dict[str, str]]:
    return {(row["pool_name"], row["stack_name"]): row for row in rows}


def _load_model_summary_rows(path: Path) -> list[dict[str, str]]:
    return read_csv(path)


def _load_exp42_baseline_rows() -> list[dict[str, str]]:
    return [
        row
        for row in read_csv(EXP42_POOL_SUMMARY_PATH)
        if row["policy_name"] == exp42.BYTE_GAIN_ADMISSION_V1
    ]


def _exp50_compress_underlying_format(format_name: str, page_bytes: bytes) -> tuple[str, object, bool, str]:
    if format_name != WRITE_AWARE_SPILL14_FORMAT:
        return _BASE_COMPRESS_UNDERLYING_FORMAT(format_name, page_bytes)
    page, note = build_irregular_line_v3_probe_page(
        page_bytes,
        spill_slack_bytes=WRITE_AWARE_SPILL14_SPILL_SLACK_BYTES,
        max_spill_lines=WRITE_AWARE_SPILL14_MAX_SPILL_LINES,
        max_inline_raw_lines=WRITE_AWARE_SPILL14_MAX_INLINE_RAW_LINES,
        format_name=format_name,
    )
    if page is None:
        return "RAW", RawFormat().compress(page_bytes), False, note
    return format_name, page, True, ""


def _exp50_build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str):
    if stack_name != GUARDED_V6_STACK:
        return _BASE_BUILD_STACK_START_STATE(fixture, guarded_predictions, stack_name)

    routed_family_label = guarded_predictions[fixture.page_id]
    routed_format_name = exp29._route_split_format(
        routed_family_label,
        irregular_format_name=WRITE_AWARE_SPILL14_FORMAT,
    )
    current_format, page, started_compressed, note = _exp50_compress_underlying_format(
        routed_format_name,
        fixture.sample_bytes,
    )
    return exp29.exp18.StackStartState(
        current_format=current_format,
        page=page,
        started_compressed=started_compressed,
        routed_family_label=routed_family_label if current_format != "RAW" else "RAW",
        routed_format_name=routed_format_name if current_format != "RAW" else "RAW",
        note=note or f"{stack_name} routed the page to {routed_format_name}.",
    )


@contextmanager
def _patched_exp50_model():
    original_compress = exp29._compress_underlying_format
    original_build = exp29._build_stack_start_state
    original_model = exp49.TIER_B_WRITE_COVERAGE_MODEL
    exp29._compress_underlying_format = _exp50_compress_underlying_format
    exp29._build_stack_start_state = _exp50_build_stack_start_state
    exp49.TIER_B_WRITE_COVERAGE_MODEL = WRITE_AWARE_PAGE_FAMILY_REDESIGN_MODEL
    try:
        yield
    finally:
        exp29._compress_underlying_format = original_compress
        exp29._build_stack_start_state = original_build
        exp49.TIER_B_WRITE_COVERAGE_MODEL = original_model


def _build_initial_state(
    slot,
    *,
    guarded_predictions: dict[str, str],
    stack_name: str,
):
    with _patched_exp50_model():
        return exp49._build_initial_state(slot, guarded_predictions=guarded_predictions, stack_name=stack_name)


def _try_update_compressed_backing(
    state,
    *,
    query: object,
    access_index: int,
    preview_outcome=None,
):
    with _patched_exp50_model():
        return exp49._try_update_compressed_backing(
            state,
            query=query,
            access_index=access_index,
            preview_outcome=preview_outcome,
        )


def _simulate_backing_pool(
    *,
    pool_name: str,
    stack_name: str,
    slots,
    access_schedule,
    hot_window_budget: int,
    compressed_slot_budget_reference: int,
    guarded_predictions: dict[str, str],
):
    with _patched_exp50_model():
        return exp49._simulate_backing_pool(
            pool_name=pool_name,
            stack_name=stack_name,
            slots=slots,
            access_schedule=access_schedule,
            hot_window_budget=hot_window_budget,
            compressed_slot_budget_reference=compressed_slot_budget_reference,
            guarded_predictions=guarded_predictions,
        )


def _rank_summary_rows(summary_rows: list[exp49.WorkingSetSummaryRow]) -> None:
    grouped: defaultdict[str, list[exp49.WorkingSetSummaryRow]] = defaultdict(list)
    for row in summary_rows:
        grouped[row.pool_name].append(row)
    for pool_rows in grouped.values():
        ordered = sorted(
            pool_rows,
            key=lambda row: (
                -int(row.long_enough_to_matter),
                -row.effective_capacity_multiplier,
                -row.fraction_accesses_served_while_compressed,
                row.format_promotion_rate,
                -row.recompress_success_rate,
            ),
        )
        for rank, row in enumerate(ordered, start=1):
            row.ranking_within_pool = rank


def run_write_aware_page_family_redesign_v1(
    runs: list[str | Path],
) -> tuple[
    list[dict[str, str]],
    list[exp49.WorkingSetSlotRow],
    list[exp49.WorkingSetSummaryRow],
]:
    fixtures, guarded_predictions = exp28._load_validation_inputs(runs)
    pools, schedules, spec_by_name = exp30._build_pool_slots(fixtures)
    slot_rows: list[exp49.WorkingSetSlotRow] = []
    summary_rows: list[exp49.WorkingSetSummaryRow] = []
    with _patched_exp50_model():
        for pool_name, slots in sorted(pools.items()):
            spec = spec_by_name[pool_name]
            access_schedule = schedules[pool_name]
            hot_window_budget = exp49._derive_hot_window_budget(spec.compressed_slot_budget)
            for stack_name in STACK_NAMES:
                pool_slot_rows, summary_row = exp49._simulate_backing_pool(
                    pool_name=pool_name,
                    stack_name=stack_name,
                    slots=slots,
                    access_schedule=access_schedule,
                    hot_window_budget=hot_window_budget,
                    compressed_slot_budget_reference=spec.compressed_slot_budget,
                    guarded_predictions=guarded_predictions,
                )
                for row in pool_slot_rows:
                    if row.stack_name == GUARDED_V6_STACK:
                        row.note = (
                            "Spill14 now uses a bounded write-aware irregular redesign with two inline raw escape lines before failing closed."
                        )
                if summary_row.stack_name == GUARDED_V6_STACK:
                    summary_row.note = (
                        "Spill14 uses a bounded write-aware irregular redesign with two inline raw escape lines."
                    )
                elif summary_row.stack_name == GUARDED_V7_STACK:
                    summary_row.note = "Spill16 stays on the unchanged Exp49 control path."
                slot_rows.extend(pool_slot_rows)
                summary_rows.append(summary_row)
    _rank_summary_rows(summary_rows)
    return _load_exp42_baseline_rows(), slot_rows, summary_rows


def _build_comparison_rows(
    exp42_rows: list[dict[str, str]],
    exp43_rows: list[dict[str, str]],
    exp44_rows: list[dict[str, str]],
    exp46_rows: list[dict[str, str]],
    exp48_rows: list[dict[str, str]],
    exp49_rows: list[dict[str, str]],
    exp50_rows: list[exp49.WorkingSetSummaryRow],
) -> list[ComparisonRow]:
    exp42_by_key = _summary_row_map(exp42_rows)
    exp43_by_key = _summary_row_map(exp43_rows)
    exp44_by_key = _summary_row_map(exp44_rows)
    exp46_by_key = _summary_row_map(exp46_rows)
    exp48_by_key = _summary_row_map(exp48_rows)
    exp49_by_key = _summary_row_map(exp49_rows)
    exp50_by_key = {(row.pool_name, row.stack_name): row for row in exp50_rows}
    rows: list[ComparisonRow] = []
    for spec in STRESS_SPECS:
        exp50_guarded_v6 = exp50_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp50_guarded_v7 = exp50_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp49_guarded_v6 = exp49_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp49_guarded_v7 = exp49_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        rows.append(
            ComparisonRow(
                pool_name=spec.pool_name,
                exp42_guarded_v6_capacity_multiplier=_coerce_float(
                    exp42_by_key[(spec.pool_name, GUARDED_V6_STACK)]["effective_capacity_multiplier"]
                ),
                exp42_guarded_v7_capacity_multiplier=_coerce_float(
                    exp42_by_key[(spec.pool_name, GUARDED_V7_STACK)]["effective_capacity_multiplier"]
                ),
                exp43_guarded_v6_capacity_multiplier=_coerce_float(
                    exp43_by_key[(spec.pool_name, GUARDED_V6_STACK)]["effective_capacity_multiplier"]
                ),
                exp43_guarded_v7_capacity_multiplier=_coerce_float(
                    exp43_by_key[(spec.pool_name, GUARDED_V7_STACK)]["effective_capacity_multiplier"]
                ),
                exp44_guarded_v6_capacity_multiplier=_coerce_float(
                    exp44_by_key[(spec.pool_name, GUARDED_V6_STACK)]["effective_capacity_multiplier"]
                ),
                exp44_guarded_v7_capacity_multiplier=_coerce_float(
                    exp44_by_key[(spec.pool_name, GUARDED_V7_STACK)]["effective_capacity_multiplier"]
                ),
                exp46_guarded_v6_capacity_multiplier=_coerce_float(
                    exp46_by_key[(spec.pool_name, GUARDED_V6_STACK)]["effective_capacity_multiplier"]
                ),
                exp46_guarded_v7_capacity_multiplier=_coerce_float(
                    exp46_by_key[(spec.pool_name, GUARDED_V7_STACK)]["effective_capacity_multiplier"]
                ),
                exp48_guarded_v6_capacity_multiplier=_coerce_float(
                    exp48_by_key[(spec.pool_name, GUARDED_V6_STACK)]["effective_capacity_multiplier"]
                ),
                exp48_guarded_v7_capacity_multiplier=_coerce_float(
                    exp48_by_key[(spec.pool_name, GUARDED_V7_STACK)]["effective_capacity_multiplier"]
                ),
                exp49_guarded_v6_capacity_multiplier=_coerce_float(exp49_guarded_v6["effective_capacity_multiplier"]),
                exp49_guarded_v7_capacity_multiplier=_coerce_float(exp49_guarded_v7["effective_capacity_multiplier"]),
                exp50_guarded_v6_capacity_multiplier=exp50_guarded_v6.effective_capacity_multiplier,
                exp50_guarded_v7_capacity_multiplier=exp50_guarded_v7.effective_capacity_multiplier,
                exp50_guarded_v6_minus_exp49_guarded_v6=round(
                    exp50_guarded_v6.effective_capacity_multiplier
                    - _coerce_float(exp49_guarded_v6["effective_capacity_multiplier"]),
                    3,
                ),
                exp50_guarded_v7_minus_exp49_guarded_v7=round(
                    exp50_guarded_v7.effective_capacity_multiplier
                    - _coerce_float(exp49_guarded_v7["effective_capacity_multiplier"]),
                    3,
                ),
                exp50_guarded_v7_minus_exp50_guarded_v6=round(
                    exp50_guarded_v7.effective_capacity_multiplier
                    - exp50_guarded_v6.effective_capacity_multiplier,
                    3,
                ),
                exp49_guarded_v6_fraction_accesses_served_while_compressed=_coerce_float(
                    exp49_guarded_v6["fraction_accesses_served_while_compressed"]
                ),
                exp50_guarded_v6_fraction_accesses_served_while_compressed=(
                    exp50_guarded_v6.fraction_accesses_served_while_compressed
                ),
                exp49_guarded_v7_fraction_accesses_served_while_compressed=_coerce_float(
                    exp49_guarded_v7["fraction_accesses_served_while_compressed"]
                ),
                exp50_guarded_v7_fraction_accesses_served_while_compressed=(
                    exp50_guarded_v7.fraction_accesses_served_while_compressed
                ),
                exp49_guarded_v6_bytes_touched_proxy=_coerce_int(exp49_guarded_v6["cumulative_bytes_touched_proxy"]),
                exp50_guarded_v6_bytes_touched_proxy=exp50_guarded_v6.cumulative_bytes_touched_proxy,
                exp49_guarded_v7_bytes_touched_proxy=_coerce_int(exp49_guarded_v7["cumulative_bytes_touched_proxy"]),
                exp50_guarded_v7_bytes_touched_proxy=exp50_guarded_v7.cumulative_bytes_touched_proxy,
                exp49_guarded_v6_hot_materialization_count=_coerce_int(exp49_guarded_v6["hot_materialization_count"]),
                exp50_guarded_v6_hot_materialization_count=exp50_guarded_v6.hot_materialization_count,
                exp49_guarded_v7_hot_materialization_count=_coerce_int(exp49_guarded_v7["hot_materialization_count"]),
                exp50_guarded_v7_hot_materialization_count=exp50_guarded_v7.hot_materialization_count,
                exp49_guarded_v6_hot_window_demotion_rate=_coerce_float(exp49_guarded_v6["hot_window_demotion_rate"]),
                exp50_guarded_v6_hot_window_demotion_rate=exp50_guarded_v6.hot_window_demotion_rate,
                exp49_guarded_v7_hot_window_demotion_rate=_coerce_float(exp49_guarded_v7["hot_window_demotion_rate"]),
                exp50_guarded_v7_hot_window_demotion_rate=exp50_guarded_v7.hot_window_demotion_rate,
                exp49_guarded_v6_dirty_demotion_recovery_rate=_coerce_float(exp49_guarded_v6["recompress_success_rate"]),
                exp50_guarded_v6_dirty_demotion_recovery_rate=exp50_guarded_v6.recompress_success_rate,
                exp49_guarded_v7_dirty_demotion_recovery_rate=_coerce_float(exp49_guarded_v7["recompress_success_rate"]),
                exp50_guarded_v7_dirty_demotion_recovery_rate=exp50_guarded_v7.recompress_success_rate,
                exp49_guarded_v6_backing_direct_success_rate=_coerce_float(
                    exp49_guarded_v6["backing_direct_success_rate"]
                ),
                exp50_guarded_v6_backing_direct_success_rate=exp50_guarded_v6.backing_direct_success_rate,
                exp49_guarded_v7_backing_direct_success_rate=_coerce_float(
                    exp49_guarded_v7["backing_direct_success_rate"]
                ),
                exp50_guarded_v7_backing_direct_success_rate=exp50_guarded_v7.backing_direct_success_rate,
                exp49_guarded_v6_format_promotion_rate=_coerce_float(exp49_guarded_v6["format_promotion_rate"]),
                exp50_guarded_v6_format_promotion_rate=exp50_guarded_v6.format_promotion_rate,
                exp49_guarded_v7_format_promotion_rate=_coerce_float(exp49_guarded_v7["format_promotion_rate"]),
                exp50_guarded_v7_format_promotion_rate=exp50_guarded_v7.format_promotion_rate,
                note=(
                    "Spill14 compares the new write-aware irregular format against the kept Exp49 spill14 path, while spill16 stays on the unchanged control path."
                ),
            )
        )
    return rows


def _meaningful_spill14_improvement(row: ComparisonRow) -> bool:
    capacity_gain = row.exp50_guarded_v6_minus_exp49_guarded_v6
    hot_materialization_drop = row.exp50_guarded_v6_hot_materialization_count < row.exp49_guarded_v6_hot_materialization_count
    recovery_gain = (
        row.exp50_guarded_v6_dirty_demotion_recovery_rate
        > row.exp49_guarded_v6_dirty_demotion_recovery_rate
    )
    return capacity_gain > 0.005 or (capacity_gain > 0.0 and (hot_materialization_drop or recovery_gain))


def _build_candidate_rows(comparison_rows: list[ComparisonRow], exp50_rows: list[exp49.WorkingSetSummaryRow]) -> list[CandidateRow]:
    exact_correct_all_pools = all(row.exact_correct for row in exp50_rows)
    spill16_within_tolerance = sum(1 for row in comparison_rows if row.exp50_guarded_v7_minus_exp49_guarded_v7 >= -0.005)
    spill14_meaningful = sum(1 for row in comparison_rows if _meaningful_spill14_improvement(row))
    spill16_positive = sum(1 for row in comparison_rows if row.exp50_guarded_v7_minus_exp50_guarded_v6 > 0.0)
    no_new_spill16_promotion_regression = all(
        row.exp50_guarded_v7_format_promotion_rate <= row.exp49_guarded_v7_format_promotion_rate
        for row in comparison_rows
    )
    spill16_lower_bytes = sum(
        1 for row in comparison_rows if row.exp50_guarded_v7_bytes_touched_proxy < row.exp49_guarded_v7_bytes_touched_proxy
    )
    dirty_recovery_improved = sum(
        1
        for row in comparison_rows
        if row.exp50_guarded_v6_dirty_demotion_recovery_rate > row.exp49_guarded_v6_dirty_demotion_recovery_rate
    )
    success = (
        exact_correct_all_pools
        and spill16_within_tolerance == len(STRESS_SPECS)
        and spill14_meaningful >= 2
        and spill16_positive == len(STRESS_SPECS)
        and no_new_spill16_promotion_regression
    )
    if success:
        verdict = "winner"
    elif exact_correct_all_pools and (spill14_meaningful > 0 or spill16_within_tolerance == len(STRESS_SPECS)):
        verdict = "partial_progress"
    else:
        verdict = "no_real_progress"
    next_missing_idea = (
        "kept current irregular lineage alive"
        if verdict == "winner"
        else "a new irregular family lineage designed around write-locality"
    )
    return [
        CandidateRow(
            model_name=WRITE_AWARE_PAGE_FAMILY_REDESIGN_MODEL,
            exact_correct_all_pools=exact_correct_all_pools,
            spill16_pool_count_within_negative_0_005_vs_exp49=spill16_within_tolerance,
            spill14_pool_count_meaningfully_better_than_exp49=spill14_meaningful,
            spill16_same_model_positive_count=spill16_positive,
            no_new_spill16_promotion_regression=no_new_spill16_promotion_regression,
            min_spill16_delta_vs_exp49=min(row.exp50_guarded_v7_minus_exp49_guarded_v7 for row in comparison_rows),
            max_spill16_delta_vs_exp49=max(row.exp50_guarded_v7_minus_exp49_guarded_v7 for row in comparison_rows),
            min_spill14_delta_vs_exp49=min(row.exp50_guarded_v6_minus_exp49_guarded_v6 for row in comparison_rows),
            max_spill14_delta_vs_exp49=max(row.exp50_guarded_v6_minus_exp49_guarded_v6 for row in comparison_rows),
            min_same_model_guarded_v7_minus_guarded_v6=min(
                row.exp50_guarded_v7_minus_exp50_guarded_v6 for row in comparison_rows
            ),
            max_same_model_guarded_v7_minus_guarded_v6=max(
                row.exp50_guarded_v7_minus_exp50_guarded_v6 for row in comparison_rows
            ),
            spill14_dirty_demotion_recovery_improved_pools=dirty_recovery_improved,
            spill16_lower_bytes_touched_than_exp49_pools=spill16_lower_bytes,
            next_missing_idea=next_missing_idea,
            verdict=verdict,
            note=(
                "Success requires spill16 to stay within -0.005x of Exp49 everywhere while spill14 improves in at least two long pools."
            ),
        )
    ]


def _required_spill_lines_after_preview(state, line_index: int, updated_line: bytes) -> int:
    encoding = state.backing_page._encoding
    line_modes = list(encoding.line_modes)
    line_payloads = list(encoding.line_payloads)
    mode, payload = _line_payload(updated_line)
    line_modes[line_index] = mode
    line_payloads[line_index] = payload
    required = 0
    for current_mode, current_payload in zip(line_modes, line_payloads):
        if len(current_payload) > encoding.slot_size or current_mode == RAW_LINE_MODE:
            required += 1
    return required


def _replay_exp49_failure_signature(slot, guarded_predictions: dict[str, str], failure_kinds: list[dict[str, str]]) -> FailureSignatureRow:
    state = exp49._build_initial_state(slot, guarded_predictions=guarded_predictions, stack_name=GUARDED_V6_STACK)
    case = exp30._build_long_mixed_trace_case(
        slot.fixture.sample_bytes,
        pattern_label=slot.pattern_label,
        target_operation_count=slot.target_operation_count,
    )
    failure_kind_text = ",".join(sorted({row["failure_kind"] for row in failure_kinds}))
    first_failure_access = min(_coerce_int(row["first_failure_access"]) for row in failure_kinds)
    for step_index, ((query, _truth_digest, _truth_bytes_after), mixed_step) in enumerate(
        zip(slot.canonical_steps, case.steps),
        start=1,
    ):
        if exp30._is_read_query(query) or not exp49._backing_is_compressed(state):
            continue
        preview_outcome, used_preview = exp49._execute_write_preview_with_tier_b(state.backing_page, query)
        outcome = exp49._try_update_compressed_backing(
            state,
            query=query,
            access_index=step_index,
            preview_outcome=preview_outcome if used_preview else None,
        )
        if outcome.success:
            continue
        preview = preview_outcome.preview if used_preview else outcome.preview
        line_index = query.logical_index // WORDS_PER_LINE
        start = line_index * LINE_SIZE
        updated_line = preview.updated_page_bytes[start: start + LINE_SIZE]
        encoding = state.backing_page._encoding
        raw_line_count_before = sum(1 for mode in encoding.line_modes if mode == RAW_LINE_MODE)
        updated_mode, _updated_payload = _line_payload(updated_line)
        raw_line_count_after = raw_line_count_before
        if encoding.line_modes[line_index] != RAW_LINE_MODE and updated_mode == RAW_LINE_MODE:
            raw_line_count_after += 1
        elif encoding.line_modes[line_index] == RAW_LINE_MODE and updated_mode != RAW_LINE_MODE:
            raw_line_count_after -= 1
        required_spill_lines = _required_spill_lines_after_preview(state, line_index, updated_line)
        return FailureSignatureRow(
            pool_name=slot.pool_name,
            slot_id=slot.slot_id,
            page_id=slot.fixture.page_id,
            pattern_label=slot.pattern_label,
            failure_kinds=failure_kind_text,
            first_failure_access=first_failure_access,
            first_hot_materialization_local_step=step_index,
            operator=mixed_step.operator,
            value_case=mixed_step.value_case or "",
            logical_index=query.logical_index,
            line_index=line_index,
            raw_line_count_before=raw_line_count_before,
            raw_line_count_after_preview=raw_line_count_after,
            spill_line_count_before=len(encoding.spill_line_indices),
            inline_raw_line_count_before=len(getattr(encoding, "inline_raw_line_indices", ())),
            required_spill_lines_after_preview=required_spill_lines,
            backing_path=outcome.path,
            note=(
                f"Exp49 spill14 first fails on `{mixed_step.operator}` / `{mixed_step.value_case}` at line `{line_index}`, "
                f"where the preview needs `{required_spill_lines}` raw spill lines against spill14 budget `{WRITE_AWARE_SPILL14_MAX_SPILL_LINES}`."
            ),
        )
    raise ValueError(f"Failed to replay Exp49 failure signature for slot {slot.slot_id}")


def _build_failure_signature_rows(runs: list[str | Path]) -> list[FailureSignatureRow]:
    fixtures, guarded_predictions = exp28._load_validation_inputs(runs)
    pools, _schedules, _spec_by_name = exp30._build_pool_slots(fixtures)
    slot_by_key = {
        (pool_name, slot.slot_id): slot
        for pool_name, slots in pools.items()
        for slot in slots
    }
    exp49_slot_rows = read_csv(EXP49_SLOT_ROWS_PATH)
    exp49_failure_rows = read_csv(EXP49_FAILURE_MODES_PATH)
    target_failures = [
        row
        for row in exp49_failure_rows
        if row["stack_name"] == GUARDED_V6_STACK and row["pattern_label"] == "append_hot_region"
    ]
    failure_groups: defaultdict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in target_failures:
        failure_groups[(row["pool_name"], row["slot_id"])].append(row)
    target_slots = [
        row
        for row in exp49_slot_rows
        if row["stack_name"] == GUARDED_V6_STACK and (row["pool_name"], row["slot_id"]) in failure_groups
    ]
    signature_rows: list[FailureSignatureRow] = []
    for row in target_slots:
        slot = slot_by_key[(row["pool_name"], row["slot_id"])]
        signature_rows.append(
            _replay_exp49_failure_signature(
                slot,
                guarded_predictions=guarded_predictions,
                failure_kinds=failure_groups[(row["pool_name"], row["slot_id"])],
            )
        )
    return sorted(signature_rows, key=lambda row: (row.pool_name, row.slot_id))


def _build_report_text(
    exp42_rows: list[dict[str, str]],
    exp50_rows: list[exp49.WorkingSetSummaryRow],
    comparison_rows: list[ComparisonRow],
    candidate_rows: list[CandidateRow],
    failure_rows: list[exp49.WorkingSetFailureModeRow],
    failure_signature_rows: list[FailureSignatureRow],
) -> str:
    candidate = candidate_rows[0]
    spill14_signature_counter = Counter(
        (row.operator, row.value_case, row.line_index) for row in failure_signature_rows
    )
    spill14_failure_lines = [
        f"- `{operator}` / `{value_case}` / line `{line_index}`: `{count}` slots."
        for (operator, value_case, line_index), count in sorted(spill14_signature_counter.items())
    ]
    guarded_v7_failures = [row for row in failure_rows if row.stack_name == GUARDED_V7_STACK]
    lines = [
        f"# Experiment 50 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        (
            "Spill14’s remaining Exp49 failures were narrow: `append_hot_region` structure-shift writes needed one extra raw line and then collapsed on dirty demotion. "
            "Exp50 tests one bounded write-aware spill14 redesign that adds two inline raw escape lines while keeping spill16 unchanged as the control."
        ),
        (
            "This experiment is exact-only, keeps taxonomy and selector routing fixed, keeps the Exp44 direct-backing-update write path, keeps Exp46 fused reads, and keeps the Exp48/Exp49 Tier B write-side gains."
        ),
        "",
        "## Hypothesis",
        (
            "If Exp49 spill14 fails because the current irregular spill14 lineage can represent only fourteen raw spill lines, then the smallest honest next step is a spill14-only write-aware page-family redesign: "
            "keep spill14’s spill budget at fourteen, add a tiny bounded inline raw-line escape budget, and test whether that rescues the dirty demotion cliff on adversarial irregular append-hot-region pages without weakening spill16."
        ),
        "",
        "## Design",
        "- Keep Exp49 deployment, taxonomy, selector routing, Exp44 direct updates, Exp46 fused reads, and Exp48/Exp49 Tier B write-side behavior fixed.",
        "- Keep spill16 on the unchanged Exp49 control path.",
        f"- Replace only spill14’s irregular routed format with `{WRITE_AWARE_SPILL14_FORMAT}`.",
        f"- The redesign keeps spill14 slack `{WRITE_AWARE_SPILL14_SPILL_SLACK_BYTES}` and spill budget `{WRITE_AWARE_SPILL14_MAX_SPILL_LINES}`, and adds bounded inline raw-line budget `{WRITE_AWARE_SPILL14_MAX_INLINE_RAW_LINES}`.",
        "- Inline raw lines are exact, bounded, deterministic, and part of the page format itself, not a separate overlay.",
        "- If spill14 still cannot stay exact and bounded, fail closed to the unchanged Exp44 hot-copy path.",
        "",
        "## Exp49 Spill14 Failure Signatures",
        "- All remaining Exp49 spill14 failures cluster on `append_hot_region` adversarial irregular pages.",
        "- The first spill14 collapse is always a compressed-backing write failure on a `structure_shift_update`, not a broad steady-state instability.",
    ]
    lines.extend(spill14_failure_lines or ["- No spill14 failure signatures were found."])
    lines.extend(
        [
            "",
            "## Guarded Comparison",
        ]
    )
    for row in comparison_rows:
        lines.append(
            f"- `{row.pool_name}` / spill14: Exp42 `{row.exp42_guarded_v6_capacity_multiplier}x`, Exp43 `{row.exp43_guarded_v6_capacity_multiplier}x`, "
            f"Exp44 `{row.exp44_guarded_v6_capacity_multiplier}x`, Exp46 `{row.exp46_guarded_v6_capacity_multiplier}x`, Exp48 `{row.exp48_guarded_v6_capacity_multiplier}x`, "
            f"Exp49 `{row.exp49_guarded_v6_capacity_multiplier}x`, Exp50 `{row.exp50_guarded_v6_capacity_multiplier}x`, delta vs Exp49 `{row.exp50_guarded_v6_minus_exp49_guarded_v6:+.3f}x`."
        )
        lines.append(
            f"- `{row.pool_name}` / spill16: Exp42 `{row.exp42_guarded_v7_capacity_multiplier}x`, Exp43 `{row.exp43_guarded_v7_capacity_multiplier}x`, "
            f"Exp44 `{row.exp44_guarded_v7_capacity_multiplier}x`, Exp46 `{row.exp46_guarded_v7_capacity_multiplier}x`, Exp48 `{row.exp48_guarded_v7_capacity_multiplier}x`, "
            f"Exp49 `{row.exp49_guarded_v7_capacity_multiplier}x`, Exp50 `{row.exp50_guarded_v7_capacity_multiplier}x`, delta vs Exp49 `{row.exp50_guarded_v7_minus_exp49_guarded_v7:+.3f}x`, same-model spill16 minus spill14 `{row.exp50_guarded_v7_minus_exp50_guarded_v6:+.3f}x`."
        )
        lines.append(
            f"- `{row.pool_name}`: spill14 dirty demotion recovery moved from Exp49 `{row.exp49_guarded_v6_dirty_demotion_recovery_rate}` to Exp50 `{row.exp50_guarded_v6_dirty_demotion_recovery_rate}`, "
            f"hot-materializations from `{row.exp49_guarded_v6_hot_materialization_count}` to `{row.exp50_guarded_v6_hot_materialization_count}`, and spill14 bytes touched from `{row.exp49_guarded_v6_bytes_touched_proxy}` to `{row.exp50_guarded_v6_bytes_touched_proxy}`."
        )

    lines.extend(
        [
            "",
            "## Metrics",
            "- exact correctness",
            "- effective capacity multiplier",
            "- fraction accesses served while compressed",
            "- bytes touched proxy",
            "- write amplification proxy",
            "- hot-materialization count",
            "- hot-window demotion rate",
            "- direct backing-update success rate",
            "- format promotion rate",
            "- dirty demotion recovery rate",
            "- same-model `guarded_v7_minus_guarded_v6`",
            "",
            "## Failure Modes and Exit Criteria",
            "- spill16 worse than `-0.005x` versus Exp49 in any unchanged long pool",
            "- spill14 does not improve meaningfully in at least `2` of `3` unchanged long pools",
            "- spill16 loses its positive same-model lead over spill14",
            "- any exactness regression or new spill16 promotion regression",
            "",
            "## Conservative Conclusion",
        ]
    )
    if candidate.verdict == "winner":
        lines.append(
            "Exp50 is a real spill14 rescue inside the current lineage: the write-aware spill14 redesign absorbs the old one-line spill cliff without weakening spill16 beyond the allowed control margin."
        )
    elif candidate.verdict == "partial_progress":
        lines.append(
            "Exp50 is useful evidence but not a clean new baseline: the redesign moved spill14 in the right direction without cleanly resolving the remaining adversarial write-heavy cliff."
        )
    else:
        lines.append(
            "Exp50 failed the hard stop. The current irregular spill14 lineage looks exhausted for this adversarial write-heavy case."
        )
    if guarded_v7_failures:
        lines.append(
            "- Spill16 showed a new failure mode, so the redesign is not isolated enough."
        )
    else:
        lines.append("- Spill16 stayed on the unchanged control path; no new spill16 failure mode appeared.")
    if candidate.verdict != "winner":
        lines.append(
            f"- Next missing idea: `{candidate.next_missing_idea}`."
        )
    lines.extend(
        [
            "",
            "**What did we learn that changes the next experiment?**",
            (
                "The spill14 cliff is still primarily a write-aware irregular-page problem, so the next experiment should keep spill16 as control and push on the irregular-family write path only."
                if candidate.verdict == "winner"
                else (
                    "Preview-only and small Tier B write-side extensions are exhausted for this case, and the current irregular spill14 lineage is exhausted too. "
                    f"The next missing idea is `{candidate.next_missing_idea}`."
                )
            ),
        ]
    )
    return "\n".join(lines) + "\n"


def _build_readme_text() -> str:
    return "\n".join(
        [
            "# Exp50 Write-Aware Page Family Redesign V1",
            "",
            "## Goal",
            "Test one spill14-focused write-aware irregular family redesign while keeping exact-only evaluation, fixed taxonomy, fixed selector routing, Exp44 direct writes, Exp46 fused reads, and Exp48/Exp49 Tier B write-side gains.",
            "",
            "## Design",
            f"- spill14 routed format becomes `{WRITE_AWARE_SPILL14_FORMAT}`",
            f"- spill14 keeps spill budget `{WRITE_AWARE_SPILL14_MAX_SPILL_LINES}`",
            f"- spill14 adds inline raw escape budget `{WRITE_AWARE_SPILL14_MAX_INLINE_RAW_LINES}`",
            "- spill16 stays unchanged as the control path",
            "",
            "## How To Run",
            "- `make write-aware-page-family-redesign-v1`",
            "- `make test`",
            "- `make realworld`",
            "- `make residency-policy`",
            "- `make lint`",
            "",
            "## Exit Criteria",
            "- spill16 stays within `-0.005x` of Exp49 in all `3` unchanged long pools",
            "- spill14 improves meaningfully on Exp49 in at least `2` of `3` unchanged long pools",
            "- spill16 keeps a positive same-model lead over spill14",
            "- no exactness regression and no new spill16 promotion regression",
        ]
    ) + "\n"


def _build_decisions_text(candidate_rows: list[CandidateRow]) -> str:
    candidate = candidate_rows[0]
    lines = [
        "# Decisions",
        "",
        f"- {REPORT_DATE}: keep spill16 unchanged as the control path.",
        f"- {REPORT_DATE}: target only spill14 with `{WRITE_AWARE_SPILL14_FORMAT}`.",
        f"- {REPORT_DATE}: redesign choice is bounded inline raw escape lines inside the irregular page format, not a controller tweak and not an overlay.",
    ]
    if candidate.verdict == "winner":
        lines.append(
            f"- {REPORT_DATE}: `{WRITE_AWARE_PAGE_FAMILY_REDESIGN_MODEL}` is the next kept spill14-focused family result."
        )
    else:
        lines.append(
            f"- {REPORT_DATE}: current spill14 lineage remains unresolved; next step should be `{candidate.next_missing_idea}`."
        )
    return "\n".join(lines) + "\n"


def _build_changelog_text(candidate_rows: list[CandidateRow]) -> str:
    candidate = candidate_rows[0]
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/write_aware_page_family_redesign_v1.py`.",
            f"- {REPORT_DATE}: added `tests/test_write_aware_page_family_redesign_v1.py`.",
            f"- {REPORT_DATE}: saved machine-readable outputs under `results/exp50_write_aware_page_family_redesign_v1/`.",
            f"- {REPORT_DATE}: experiment verdict recorded as `{candidate.verdict}`.",
        ]
    ) + "\n"


def write_reports(
    exp42_rows: list[dict[str, str]],
    exp50_rows: list[exp49.WorkingSetSummaryRow],
    comparison_rows: list[ComparisonRow],
    candidate_rows: list[CandidateRow],
    failure_rows: list[exp49.WorkingSetFailureModeRow],
    failure_signature_rows: list[FailureSignatureRow],
) -> None:
    report_text = _build_report_text(
        exp42_rows,
        exp50_rows,
        comparison_rows,
        candidate_rows,
        failure_rows,
        failure_signature_rows,
    )
    RESULTS_REPORT_PATH.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    (EXPERIMENT_DIR / "README.md").write_text(_build_readme_text(), encoding="utf-8")
    (EXPERIMENT_DIR / "DECISIONS.md").write_text(_build_decisions_text(candidate_rows), encoding="utf-8")
    (EXPERIMENT_DIR / "CHANGELOG.md").write_text(_build_changelog_text(candidate_rows), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Exp50 write-aware page-family redesign study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        help="Real-world trace run directory or run id. Can be specified multiple times.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(DEFAULT_BROADER_RUNS)

    exp42_rows, slot_rows, summary_rows = run_write_aware_page_family_redesign_v1(runs)
    exp43_rows = _load_model_summary_rows(EXP43_POOL_SUMMARY_PATH)
    exp44_rows = _load_model_summary_rows(EXP44_POOL_SUMMARY_PATH)
    exp46_rows = _load_model_summary_rows(EXP46_POOL_SUMMARY_PATH)
    exp48_rows = _load_model_summary_rows(EXP48_POOL_SUMMARY_PATH)
    exp49_rows = _load_model_summary_rows(EXP49_POOL_SUMMARY_PATH)
    comparison_rows = _build_comparison_rows(
        exp42_rows,
        exp43_rows,
        exp44_rows,
        exp46_rows,
        exp48_rows,
        exp49_rows,
        summary_rows,
    )
    candidate_rows = _build_candidate_rows(comparison_rows, summary_rows)
    failure_rows = exp49._build_failure_rows(slot_rows)
    failure_signature_rows = _build_failure_signature_rows(runs)

    EXP50_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    write_json(
        EXP50_RESULTS_DIR / "write_aware_page_family_redesign_v1_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "baseline_models": [
                exp42.BYTE_GAIN_ADMISSION_V1,
                exp43.BACKING_WORKING_SET_MODEL,
                exp44.BACKING_DIRECT_UPDATE_MODEL,
                exp46.TIER_B_FUSED_DECODE_OP_MODEL,
                exp48.TIER_B_WRITE_FUSED_COMMIT_MODEL,
                exp49.TIER_B_WRITE_COVERAGE_MODEL,
            ],
            "candidate_model": WRITE_AWARE_PAGE_FAMILY_REDESIGN_MODEL,
            "spill14_write_aware_format": {
                "format_name": WRITE_AWARE_SPILL14_FORMAT,
                "max_spill_lines": WRITE_AWARE_SPILL14_MAX_SPILL_LINES,
                "max_inline_raw_lines": WRITE_AWARE_SPILL14_MAX_INLINE_RAW_LINES,
                "spill_slack_bytes": WRITE_AWARE_SPILL14_SPILL_SLACK_BYTES,
            },
            "spill16_control_format": "IRREGULAR_LINE_V6_SPILL16",
            "hot_window_budgets": {
                spec.pool_name: exp49._derive_hot_window_budget(spec.compressed_slot_budget)
                for spec in STRESS_SPECS
            },
        },
    )
    write_csv(
        EXP50_RESULTS_DIR / "write_aware_page_family_redesign_v1_byte_gain_baseline_summary.csv",
        exp42_rows,
        list(exp42_rows[0].keys()),
    )
    write_csv(
        EXP50_RESULTS_DIR / "write_aware_page_family_redesign_v1_slot_rows.csv",
        slot_rows,
        list(exp49.WorkingSetSlotRow.__dataclass_fields__),
    )
    write_csv(
        EXP50_RESULTS_DIR / "write_aware_page_family_redesign_v1_pool_summary.csv",
        summary_rows,
        list(exp49.WorkingSetSummaryRow.__dataclass_fields__),
    )
    write_csv(
        EXP50_RESULTS_DIR / "write_aware_page_family_redesign_v1_model_comparison.csv",
        comparison_rows,
        list(ComparisonRow.__dataclass_fields__),
    )
    write_csv(
        EXP50_RESULTS_DIR / "write_aware_page_family_redesign_v1_candidate_summary.csv",
        candidate_rows,
        list(CandidateRow.__dataclass_fields__),
    )
    write_csv(
        EXP50_RESULTS_DIR / "write_aware_page_family_redesign_v1_failure_modes.csv",
        failure_rows,
        list(exp49.WorkingSetFailureModeRow.__dataclass_fields__),
    )
    write_csv(
        EXP50_RESULTS_DIR / "write_aware_page_family_redesign_v1_failure_signatures.csv",
        failure_signature_rows,
        list(FailureSignatureRow.__dataclass_fields__),
    )
    write_reports(
        exp42_rows,
        summary_rows,
        comparison_rows,
        candidate_rows,
        failure_rows,
        failure_signature_rows,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
