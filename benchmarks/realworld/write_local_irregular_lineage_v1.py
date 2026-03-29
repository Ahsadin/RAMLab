from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from simulator.operators.word64 import build_irregular_line_v3_probe_page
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
from . import write_aware_page_family_redesign_v1 as exp50
from .common import read_csv, write_csv, write_json


REPORT_DATE = "2026-03-27"
EXP51_RESULTS_DIR = Path("results/exp51_write_local_irregular_lineage_v1")
EXPERIMENT_DIR = Path("experiments/exp51_write_local_irregular_lineage_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-27.md"
RESULTS_REPORT_PATH = EXP51_RESULTS_DIR / "write_local_irregular_lineage_v1_report.md"

WRITE_LOCAL_IRREGULAR_LINEAGE_MODEL = "WRITE_LOCAL_IRREGULAR_LINEAGE_V1"
WRITE_LOCAL_SPILL14_FORMAT = "IRREGULAR_LINE_V8_WRITE_LOCAL_SPILL14"
WRITE_LOCAL_SPILL14_MAX_SPILL_LINES = 14
WRITE_LOCAL_SPILL14_SPILL_SLACK_BYTES = 24
WRITE_LOCAL_SPILL14_MAX_INLINE_RAW_LINES = 0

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
EXP50_POOL_SUMMARY_PATH = (
    Path("results/exp50_write_aware_page_family_redesign_v1/write_aware_page_family_redesign_v1_pool_summary.csv")
)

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
    exp51_guarded_v6_capacity_multiplier: float
    exp51_guarded_v7_capacity_multiplier: float
    exp51_guarded_v6_minus_exp50_guarded_v6: float
    exp51_guarded_v7_minus_exp49_guarded_v7: float
    exp50_guarded_v7_minus_exp50_guarded_v6: float
    exp51_guarded_v7_minus_exp51_guarded_v6: float
    exp50_guarded_v6_fraction_accesses_served_while_compressed: float
    exp51_guarded_v6_fraction_accesses_served_while_compressed: float
    exp50_guarded_v7_fraction_accesses_served_while_compressed: float
    exp51_guarded_v7_fraction_accesses_served_while_compressed: float
    exp50_guarded_v6_bytes_touched_proxy: int
    exp51_guarded_v6_bytes_touched_proxy: int
    exp50_guarded_v7_bytes_touched_proxy: int
    exp51_guarded_v7_bytes_touched_proxy: int
    exp50_guarded_v6_hot_materialization_count: int
    exp51_guarded_v6_hot_materialization_count: int
    exp50_guarded_v7_hot_materialization_count: int
    exp51_guarded_v7_hot_materialization_count: int
    exp50_guarded_v6_hot_window_demotion_rate: float
    exp51_guarded_v6_hot_window_demotion_rate: float
    exp50_guarded_v7_hot_window_demotion_rate: float
    exp51_guarded_v7_hot_window_demotion_rate: float
    exp50_guarded_v6_dirty_demotion_recovery_rate: float
    exp51_guarded_v6_dirty_demotion_recovery_rate: float
    exp50_guarded_v7_dirty_demotion_recovery_rate: float
    exp51_guarded_v7_dirty_demotion_recovery_rate: float
    exp49_guarded_v7_backing_direct_success_rate: float
    exp51_guarded_v7_backing_direct_success_rate: float
    exp49_guarded_v7_format_promotion_rate: float
    exp51_guarded_v7_format_promotion_rate: float
    note: str


@dataclass
class CandidateRow:
    model_name: str
    exact_correct_all_pools: bool
    spill16_pool_count_within_negative_0_005_vs_exp49: int
    spill14_pool_count_meaningfully_better_than_exp50: int
    spill16_same_model_positive_count: int
    no_new_spill16_promotion_regression: bool
    min_spill16_delta_vs_exp49: float
    max_spill16_delta_vs_exp49: float
    min_spill14_delta_vs_exp50: float
    max_spill14_delta_vs_exp50: float
    min_same_model_guarded_v7_minus_guarded_v6: float
    max_same_model_guarded_v7_minus_guarded_v6: float
    spill14_dirty_demotion_recovery_improved_pools: int
    spill14_lower_bytes_touched_than_exp50_pools: int
    next_missing_idea: str
    verdict: str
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


def _exp51_compress_underlying_format(format_name: str, page_bytes: bytes) -> tuple[str, object, bool, str]:
    if format_name != WRITE_LOCAL_SPILL14_FORMAT:
        return _BASE_COMPRESS_UNDERLYING_FORMAT(format_name, page_bytes)
    page, note = build_irregular_line_v3_probe_page(
        page_bytes,
        spill_slack_bytes=WRITE_LOCAL_SPILL14_SPILL_SLACK_BYTES,
        max_spill_lines=WRITE_LOCAL_SPILL14_MAX_SPILL_LINES,
        max_inline_raw_lines=WRITE_LOCAL_SPILL14_MAX_INLINE_RAW_LINES,
        allow_write_local_tail_mode=True,
        format_name=format_name,
    )
    if page is None:
        return "RAW", RawFormat().compress(page_bytes), False, note
    return format_name, page, True, ""


def _exp51_build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str):
    if stack_name != GUARDED_V6_STACK:
        return _BASE_BUILD_STACK_START_STATE(fixture, guarded_predictions, stack_name)

    routed_family_label = guarded_predictions[fixture.page_id]
    routed_format_name = exp29._route_split_format(
        routed_family_label,
        irregular_format_name=WRITE_LOCAL_SPILL14_FORMAT,
    )
    current_format, page, started_compressed, note = _exp51_compress_underlying_format(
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
def _patched_exp51_model():
    original_compress = exp29._compress_underlying_format
    original_build = exp29._build_stack_start_state
    original_model = exp49.TIER_B_WRITE_COVERAGE_MODEL
    exp29._compress_underlying_format = _exp51_compress_underlying_format
    exp29._build_stack_start_state = _exp51_build_stack_start_state
    exp49.TIER_B_WRITE_COVERAGE_MODEL = WRITE_LOCAL_IRREGULAR_LINEAGE_MODEL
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
    with _patched_exp51_model():
        return exp49._build_initial_state(slot, guarded_predictions=guarded_predictions, stack_name=stack_name)


def _try_update_compressed_backing(
    state,
    *,
    query: object,
    access_index: int,
    preview_outcome=None,
):
    with _patched_exp51_model():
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
    with _patched_exp51_model():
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


def run_write_local_irregular_lineage_v1(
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
    with _patched_exp51_model():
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
                            "Spill14 uses a new write-local irregular lineage with a bounded tail-local line mode and no inline raw escape lines."
                        )
                if summary_row.stack_name == GUARDED_V6_STACK:
                    summary_row.note = (
                        "Spill14 switches to a write-local irregular lineage that keeps the old spill14 budget but adds a bounded tail-local line mode."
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
    exp50_rows: list[dict[str, str]],
    exp51_rows: list[exp49.WorkingSetSummaryRow],
) -> list[ComparisonRow]:
    exp42_by_key = _summary_row_map(exp42_rows)
    exp43_by_key = _summary_row_map(exp43_rows)
    exp44_by_key = _summary_row_map(exp44_rows)
    exp46_by_key = _summary_row_map(exp46_rows)
    exp48_by_key = _summary_row_map(exp48_rows)
    exp49_by_key = _summary_row_map(exp49_rows)
    exp50_by_key = _summary_row_map(exp50_rows)
    exp51_by_key = {(row.pool_name, row.stack_name): row for row in exp51_rows}
    rows: list[ComparisonRow] = []
    for spec in STRESS_SPECS:
        exp49_guarded_v7 = exp49_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp50_guarded_v6 = exp50_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp50_guarded_v7 = exp50_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp51_guarded_v6 = exp51_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp51_guarded_v7 = exp51_by_key[(spec.pool_name, GUARDED_V7_STACK)]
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
                exp49_guarded_v6_capacity_multiplier=_coerce_float(
                    exp49_by_key[(spec.pool_name, GUARDED_V6_STACK)]["effective_capacity_multiplier"]
                ),
                exp49_guarded_v7_capacity_multiplier=_coerce_float(exp49_guarded_v7["effective_capacity_multiplier"]),
                exp50_guarded_v6_capacity_multiplier=_coerce_float(
                    exp50_guarded_v6["effective_capacity_multiplier"]
                ),
                exp50_guarded_v7_capacity_multiplier=_coerce_float(
                    exp50_guarded_v7["effective_capacity_multiplier"]
                ),
                exp51_guarded_v6_capacity_multiplier=exp51_guarded_v6.effective_capacity_multiplier,
                exp51_guarded_v7_capacity_multiplier=exp51_guarded_v7.effective_capacity_multiplier,
                exp51_guarded_v6_minus_exp50_guarded_v6=round(
                    exp51_guarded_v6.effective_capacity_multiplier
                    - _coerce_float(exp50_guarded_v6["effective_capacity_multiplier"]),
                    3,
                ),
                exp51_guarded_v7_minus_exp49_guarded_v7=round(
                    exp51_guarded_v7.effective_capacity_multiplier
                    - _coerce_float(exp49_guarded_v7["effective_capacity_multiplier"]),
                    3,
                ),
                exp50_guarded_v7_minus_exp50_guarded_v6=round(
                    _coerce_float(exp50_guarded_v7["effective_capacity_multiplier"])
                    - _coerce_float(exp50_guarded_v6["effective_capacity_multiplier"]),
                    3,
                ),
                exp51_guarded_v7_minus_exp51_guarded_v6=round(
                    exp51_guarded_v7.effective_capacity_multiplier
                    - exp51_guarded_v6.effective_capacity_multiplier,
                    3,
                ),
                exp50_guarded_v6_fraction_accesses_served_while_compressed=_coerce_float(
                    exp50_guarded_v6["fraction_accesses_served_while_compressed"]
                ),
                exp51_guarded_v6_fraction_accesses_served_while_compressed=(
                    exp51_guarded_v6.fraction_accesses_served_while_compressed
                ),
                exp50_guarded_v7_fraction_accesses_served_while_compressed=_coerce_float(
                    exp50_guarded_v7["fraction_accesses_served_while_compressed"]
                ),
                exp51_guarded_v7_fraction_accesses_served_while_compressed=(
                    exp51_guarded_v7.fraction_accesses_served_while_compressed
                ),
                exp50_guarded_v6_bytes_touched_proxy=_coerce_int(exp50_guarded_v6["cumulative_bytes_touched_proxy"]),
                exp51_guarded_v6_bytes_touched_proxy=exp51_guarded_v6.cumulative_bytes_touched_proxy,
                exp50_guarded_v7_bytes_touched_proxy=_coerce_int(exp50_guarded_v7["cumulative_bytes_touched_proxy"]),
                exp51_guarded_v7_bytes_touched_proxy=exp51_guarded_v7.cumulative_bytes_touched_proxy,
                exp50_guarded_v6_hot_materialization_count=_coerce_int(exp50_guarded_v6["hot_materialization_count"]),
                exp51_guarded_v6_hot_materialization_count=exp51_guarded_v6.hot_materialization_count,
                exp50_guarded_v7_hot_materialization_count=_coerce_int(exp50_guarded_v7["hot_materialization_count"]),
                exp51_guarded_v7_hot_materialization_count=exp51_guarded_v7.hot_materialization_count,
                exp50_guarded_v6_hot_window_demotion_rate=_coerce_float(exp50_guarded_v6["hot_window_demotion_rate"]),
                exp51_guarded_v6_hot_window_demotion_rate=exp51_guarded_v6.hot_window_demotion_rate,
                exp50_guarded_v7_hot_window_demotion_rate=_coerce_float(exp50_guarded_v7["hot_window_demotion_rate"]),
                exp51_guarded_v7_hot_window_demotion_rate=exp51_guarded_v7.hot_window_demotion_rate,
                exp50_guarded_v6_dirty_demotion_recovery_rate=_coerce_float(
                    exp50_guarded_v6["recompress_success_rate"]
                ),
                exp51_guarded_v6_dirty_demotion_recovery_rate=exp51_guarded_v6.recompress_success_rate,
                exp50_guarded_v7_dirty_demotion_recovery_rate=_coerce_float(
                    exp50_guarded_v7["recompress_success_rate"]
                ),
                exp51_guarded_v7_dirty_demotion_recovery_rate=exp51_guarded_v7.recompress_success_rate,
                exp49_guarded_v7_backing_direct_success_rate=_coerce_float(
                    exp49_guarded_v7["backing_direct_success_rate"]
                ),
                exp51_guarded_v7_backing_direct_success_rate=exp51_guarded_v7.backing_direct_success_rate,
                exp49_guarded_v7_format_promotion_rate=_coerce_float(exp49_guarded_v7["format_promotion_rate"]),
                exp51_guarded_v7_format_promotion_rate=exp51_guarded_v7.format_promotion_rate,
                note=(
                    "Exp51 compares a new spill14-only write-local irregular lineage against Exp50 while keeping spill16 on the unchanged control path."
                ),
            )
        )
    return rows


def _meaningful_spill14_improvement(row: ComparisonRow) -> bool:
    capacity_gain = row.exp51_guarded_v6_minus_exp50_guarded_v6
    bytes_drop = row.exp51_guarded_v6_bytes_touched_proxy < row.exp50_guarded_v6_bytes_touched_proxy
    recovery_gain = (
        row.exp51_guarded_v6_dirty_demotion_recovery_rate
        > row.exp50_guarded_v6_dirty_demotion_recovery_rate
    )
    hot_materialization_drop = (
        row.exp51_guarded_v6_hot_materialization_count < row.exp50_guarded_v6_hot_materialization_count
    )
    lead_restored = row.exp51_guarded_v7_minus_exp51_guarded_v6 > row.exp50_guarded_v7_minus_exp50_guarded_v6
    if capacity_gain > 0.005:
        return True
    return capacity_gain >= 0.0 and sum(
        (bytes_drop, recovery_gain, hot_materialization_drop, lead_restored)
    ) >= 2


def _build_candidate_rows(
    comparison_rows: list[ComparisonRow],
    exp51_rows: list[exp49.WorkingSetSummaryRow],
) -> list[CandidateRow]:
    exact_correct_all_pools = all(row.exact_correct for row in exp51_rows)
    spill16_within_tolerance = sum(1 for row in comparison_rows if row.exp51_guarded_v7_minus_exp49_guarded_v7 >= -0.005)
    spill14_meaningful = sum(1 for row in comparison_rows if _meaningful_spill14_improvement(row))
    spill16_positive = sum(1 for row in comparison_rows if row.exp51_guarded_v7_minus_exp51_guarded_v6 > 0.0)
    no_new_spill16_promotion_regression = all(
        row.exp51_guarded_v7_format_promotion_rate <= row.exp49_guarded_v7_format_promotion_rate
        for row in comparison_rows
    )
    spill14_lower_bytes = sum(
        1 for row in comparison_rows if row.exp51_guarded_v6_bytes_touched_proxy < row.exp50_guarded_v6_bytes_touched_proxy
    )
    dirty_recovery_improved = sum(
        1
        for row in comparison_rows
        if row.exp51_guarded_v6_dirty_demotion_recovery_rate > row.exp50_guarded_v6_dirty_demotion_recovery_rate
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
    elif exact_correct_all_pools and (spill14_meaningful > 0 or spill16_positive > 0):
        verdict = "partial_progress"
    else:
        verdict = "no_real_progress"
    next_missing_idea = (
        "keep the write-local irregular lineage"
        if verdict == "winner"
        else "a broader operator-aware format redesign"
    )
    return [
        CandidateRow(
            model_name=WRITE_LOCAL_IRREGULAR_LINEAGE_MODEL,
            exact_correct_all_pools=exact_correct_all_pools,
            spill16_pool_count_within_negative_0_005_vs_exp49=spill16_within_tolerance,
            spill14_pool_count_meaningfully_better_than_exp50=spill14_meaningful,
            spill16_same_model_positive_count=spill16_positive,
            no_new_spill16_promotion_regression=no_new_spill16_promotion_regression,
            min_spill16_delta_vs_exp49=min(row.exp51_guarded_v7_minus_exp49_guarded_v7 for row in comparison_rows),
            max_spill16_delta_vs_exp49=max(row.exp51_guarded_v7_minus_exp49_guarded_v7 for row in comparison_rows),
            min_spill14_delta_vs_exp50=min(row.exp51_guarded_v6_minus_exp50_guarded_v6 for row in comparison_rows),
            max_spill14_delta_vs_exp50=max(row.exp51_guarded_v6_minus_exp50_guarded_v6 for row in comparison_rows),
            min_same_model_guarded_v7_minus_guarded_v6=min(
                row.exp51_guarded_v7_minus_exp51_guarded_v6 for row in comparison_rows
            ),
            max_same_model_guarded_v7_minus_guarded_v6=max(
                row.exp51_guarded_v7_minus_exp51_guarded_v6 for row in comparison_rows
            ),
            spill14_dirty_demotion_recovery_improved_pools=dirty_recovery_improved,
            spill14_lower_bytes_touched_than_exp50_pools=spill14_lower_bytes,
            next_missing_idea=next_missing_idea,
            verdict=verdict,
            note=(
                "Success requires spill16 to stay within -0.005x of Exp49 everywhere, spill14 to improve meaningfully on Exp50 in at least two long pools, and spill16 to keep a positive same-model lead."
            ),
        )
    ]


def _build_report_text(
    comparison_rows: list[ComparisonRow],
    candidate_rows: list[CandidateRow],
    failure_rows: list[exp49.WorkingSetFailureModeRow],
    failure_signature_rows: list[exp50.FailureSignatureRow],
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
        f"# Experiment 51 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        (
            "Exp50 proved the old spill14 cliff was narrow: `append_hot_region` structure-shift writes on line `31` or `32` needed a fifteenth raw spill line and then collapsed on dirty demotion. "
            "Exp51 tests a new spill14-only irregular lineage aimed directly at that shape."
        ),
        (
            "This experiment keeps exact-only evaluation, fixed taxonomy, fixed selector routing, Exp44 direct-backing-update writes, Exp46 fused reads, and Exp48/Exp49 Tier B write-side gains. "
            "Spill16 stays unchanged as the control path."
        ),
        "",
        "## Hypothesis",
        (
            "If the remaining spill14 failure is really a write-local tail-shift shape, then the smallest honest new lineage is not another spill-budget extension. "
            "It is a spill14-only irregular format that keeps the old spill14 budget, adds one bounded tail-local compressed line mode, and fails closed to the unchanged Exp44 hot path when that mode is not safe."
        ),
        "",
        "## Design",
        "- Keep Exp49 deployment, selector routing, taxonomy, Exp44 direct updates, Exp46 fused reads, and Exp48/Exp49 Tier B write-side behavior fixed.",
        "- Keep spill16 on the unchanged Exp49 control path.",
        f"- Replace only spill14’s irregular routed format with `{WRITE_LOCAL_SPILL14_FORMAT}`.",
        f"- Spill14 keeps spill slack `{WRITE_LOCAL_SPILL14_SPILL_SLACK_BYTES}`, spill budget `{WRITE_LOCAL_SPILL14_MAX_SPILL_LINES}`, and inline raw budget `{WRITE_LOCAL_SPILL14_MAX_INLINE_RAW_LINES}`.",
        "- Add one bounded write-local tail mode: words `0..6` stay delta-coded from a base word, while word `7` can stay as an exact tail literal.",
        "- If the page cannot stay exact and bounded under that mode, fail closed to the unchanged Exp44 hot-copy path.",
        "",
        "## Instrumented Exp49 Failure Signature",
        "- All remaining Exp49 spill14 failures still cluster on `append_hot_region` adversarial irregular pages.",
        "- The first collapse is always a `structure_shift_update`, not a broad steady-state spill14 weakness.",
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
            f"Exp49 `{row.exp49_guarded_v6_capacity_multiplier}x`, Exp50 `{row.exp50_guarded_v6_capacity_multiplier}x`, Exp51 `{row.exp51_guarded_v6_capacity_multiplier}x`, delta vs Exp50 `{row.exp51_guarded_v6_minus_exp50_guarded_v6:+.3f}x`."
        )
        lines.append(
            f"- `{row.pool_name}` / spill16: Exp42 `{row.exp42_guarded_v7_capacity_multiplier}x`, Exp43 `{row.exp43_guarded_v7_capacity_multiplier}x`, "
            f"Exp44 `{row.exp44_guarded_v7_capacity_multiplier}x`, Exp46 `{row.exp46_guarded_v7_capacity_multiplier}x`, Exp48 `{row.exp48_guarded_v7_capacity_multiplier}x`, "
            f"Exp49 `{row.exp49_guarded_v7_capacity_multiplier}x`, Exp50 `{row.exp50_guarded_v7_capacity_multiplier}x`, Exp51 `{row.exp51_guarded_v7_capacity_multiplier}x`, delta vs Exp49 `{row.exp51_guarded_v7_minus_exp49_guarded_v7:+.3f}x`."
        )
        lines.append(
            f"- `{row.pool_name}`: spill14 bytes touched moved from Exp50 `{row.exp50_guarded_v6_bytes_touched_proxy}` to Exp51 `{row.exp51_guarded_v6_bytes_touched_proxy}`, "
            f"spill14 hot-materializations from `{row.exp50_guarded_v6_hot_materialization_count}` to `{row.exp51_guarded_v6_hot_materialization_count}`, "
            f"and same-model spill16 minus spill14 from Exp50 `{row.exp50_guarded_v7_minus_exp50_guarded_v6:+.3f}x` to Exp51 `{row.exp51_guarded_v7_minus_exp51_guarded_v6:+.3f}x`."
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
            "- spill14 does not improve meaningfully on Exp50 in at least `2` of `3` unchanged long pools",
            "- spill16 loses its positive same-model lead over spill14",
            "- any exactness regression or new spill16 promotion regression",
            "",
            "## Conservative Conclusion",
        ]
    )
    if candidate.verdict == "winner":
        lines.append(
            "Exp51 is the first new spill14 lineage that rescues the old raw-spill cliff without giving up spill16’s control-path separation."
        )
    elif candidate.verdict == "partial_progress":
        lines.append(
            "Exp51 is useful evidence but not a clean new baseline: the new write-local spill14 lineage helped some of the old cliff, but it did not clear every control-path requirement."
        )
    else:
        lines.append(
            "Exp51 failed the hard stop. Even a new write-local spill14 lineage is not enough to cleanly rescue this adversarial write-heavy case."
        )
    if guarded_v7_failures:
        lines.append("- Spill16 showed a new failure mode, so the new lineage is not isolated enough.")
    else:
        lines.append("- Spill16 stayed on the unchanged control path; no new spill16 failure mode appeared.")
    if candidate.verdict != "winner":
        lines.append(f"- Next missing idea: `{candidate.next_missing_idea}`.")
    lines.extend(
        [
            "",
            "**What did we learn that changes the next experiment?**",
            (
                "The next step should keep spill16 as control and build on the new write-local irregular lineage."
                if candidate.verdict == "winner"
                else (
                    "The new write-local irregular lineage still does not fully solve the adversarial spill14 case without risking the control-path bar. "
                    f"The next missing idea is `{candidate.next_missing_idea}`."
                )
            ),
        ]
    )
    return "\n".join(lines) + "\n"


def _build_readme_text() -> str:
    return "\n".join(
        [
            "# Exp51 Write-Local Irregular Lineage V1",
            "",
            "## Goal",
            "Test a new spill14-only irregular family lineage designed around write-locality while keeping exact-only evaluation, fixed taxonomy, fixed selector routing, Exp44 direct writes, Exp46 fused reads, and Exp48/Exp49 Tier B write-side gains.",
            "",
            "## Design",
            f"- spill14 routed format becomes `{WRITE_LOCAL_SPILL14_FORMAT}`",
            f"- spill14 keeps spill budget `{WRITE_LOCAL_SPILL14_MAX_SPILL_LINES}`",
            f"- spill14 keeps inline raw budget `{WRITE_LOCAL_SPILL14_MAX_INLINE_RAW_LINES}`",
            "- spill14 adds one bounded write-local tail mode",
            "- spill16 stays unchanged as the control path",
            "",
            "## How To Run",
            "- `make write-local-irregular-lineage-v1`",
            "- `make test`",
            "- `make realworld`",
            "- `make residency-policy`",
            "- `make lint`",
            "",
            "## Exit Criteria",
            "- spill16 stays within `-0.005x` of Exp49 in all `3` unchanged long pools",
            "- spill14 improves meaningfully on Exp50 in at least `2` of `3` unchanged long pools",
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
        f"- {REPORT_DATE}: target only spill14 with `{WRITE_LOCAL_SPILL14_FORMAT}`.",
        f"- {REPORT_DATE}: redesign choice is a bounded write-local tail mode inside the irregular page format, not a controller tweak and not an overlay.",
    ]
    if candidate.verdict == "winner":
        lines.append(
            f"- {REPORT_DATE}: `{WRITE_LOCAL_IRREGULAR_LINEAGE_MODEL}` is the next kept spill14-focused family result."
        )
    else:
        lines.append(
            f"- {REPORT_DATE}: the new spill14 lineage is still not enough; next step should be `{candidate.next_missing_idea}`."
        )
    return "\n".join(lines) + "\n"


def _build_changelog_text(candidate_rows: list[CandidateRow]) -> str:
    candidate = candidate_rows[0]
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/write_local_irregular_lineage_v1.py`.",
            f"- {REPORT_DATE}: added `tests/test_write_local_irregular_lineage_v1.py`.",
            f"- {REPORT_DATE}: saved machine-readable outputs under `results/exp51_write_local_irregular_lineage_v1/`.",
            f"- {REPORT_DATE}: experiment verdict recorded as `{candidate.verdict}`.",
        ]
    ) + "\n"


def write_reports(
    comparison_rows: list[ComparisonRow],
    candidate_rows: list[CandidateRow],
    failure_rows: list[exp49.WorkingSetFailureModeRow],
    failure_signature_rows: list[exp50.FailureSignatureRow],
) -> None:
    report_text = _build_report_text(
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
    parser = argparse.ArgumentParser(description="Run Exp51 write-local irregular lineage study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        help="Real-world trace run directory or run id. Can be specified multiple times.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(DEFAULT_BROADER_RUNS)

    exp42_rows, slot_rows, summary_rows = run_write_local_irregular_lineage_v1(runs)
    exp43_rows = _load_model_summary_rows(EXP43_POOL_SUMMARY_PATH)
    exp44_rows = _load_model_summary_rows(EXP44_POOL_SUMMARY_PATH)
    exp46_rows = _load_model_summary_rows(EXP46_POOL_SUMMARY_PATH)
    exp48_rows = _load_model_summary_rows(EXP48_POOL_SUMMARY_PATH)
    exp49_rows = _load_model_summary_rows(EXP49_POOL_SUMMARY_PATH)
    exp50_rows = _load_model_summary_rows(EXP50_POOL_SUMMARY_PATH)
    comparison_rows = _build_comparison_rows(
        exp42_rows,
        exp43_rows,
        exp44_rows,
        exp46_rows,
        exp48_rows,
        exp49_rows,
        exp50_rows,
        summary_rows,
    )
    candidate_rows = _build_candidate_rows(comparison_rows, summary_rows)
    failure_rows = exp49._build_failure_rows(slot_rows)
    failure_signature_rows = exp50._build_failure_signature_rows(runs)

    EXP51_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    write_json(
        EXP51_RESULTS_DIR / "write_local_irregular_lineage_v1_config.json",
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
                exp50.WRITE_AWARE_PAGE_FAMILY_REDESIGN_MODEL,
            ],
            "candidate_model": WRITE_LOCAL_IRREGULAR_LINEAGE_MODEL,
            "spill14_write_local_format": {
                "format_name": WRITE_LOCAL_SPILL14_FORMAT,
                "max_spill_lines": WRITE_LOCAL_SPILL14_MAX_SPILL_LINES,
                "max_inline_raw_lines": WRITE_LOCAL_SPILL14_MAX_INLINE_RAW_LINES,
                "spill_slack_bytes": WRITE_LOCAL_SPILL14_SPILL_SLACK_BYTES,
                "allow_write_local_tail_mode": True,
            },
            "spill16_control_format": "IRREGULAR_LINE_V6_SPILL16",
            "hot_window_budgets": {
                spec.pool_name: exp49._derive_hot_window_budget(spec.compressed_slot_budget)
                for spec in STRESS_SPECS
            },
        },
    )
    write_csv(
        EXP51_RESULTS_DIR / "write_local_irregular_lineage_v1_byte_gain_baseline_summary.csv",
        exp42_rows,
        list(exp42_rows[0].keys()),
    )
    write_csv(
        EXP51_RESULTS_DIR / "write_local_irregular_lineage_v1_slot_rows.csv",
        slot_rows,
        list(exp49.WorkingSetSlotRow.__dataclass_fields__),
    )
    write_csv(
        EXP51_RESULTS_DIR / "write_local_irregular_lineage_v1_pool_summary.csv",
        summary_rows,
        list(exp49.WorkingSetSummaryRow.__dataclass_fields__),
    )
    write_csv(
        EXP51_RESULTS_DIR / "write_local_irregular_lineage_v1_model_comparison.csv",
        comparison_rows,
        list(ComparisonRow.__dataclass_fields__),
    )
    write_csv(
        EXP51_RESULTS_DIR / "write_local_irregular_lineage_v1_candidate_summary.csv",
        candidate_rows,
        list(CandidateRow.__dataclass_fields__),
    )
    write_csv(
        EXP51_RESULTS_DIR / "write_local_irregular_lineage_v1_failure_modes.csv",
        failure_rows,
        list(exp49.WorkingSetFailureModeRow.__dataclass_fields__),
    )
    write_csv(
        EXP51_RESULTS_DIR / "write_local_irregular_lineage_v1_failure_signatures.csv",
        failure_signature_rows,
        list(exp50.FailureSignatureRow.__dataclass_fields__),
    )
    write_reports(
        comparison_rows,
        candidate_rows,
        failure_rows,
        failure_signature_rows,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
