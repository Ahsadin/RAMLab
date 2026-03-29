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
from . import write_local_irregular_lineage_v1 as exp51
from .common import read_csv, write_csv, write_json


REPORT_DATE = "2026-03-27"
EXP52_RESULTS_DIR = Path("results/exp52_operator_aware_format_redesign_v1")
EXPERIMENT_DIR = Path("experiments/exp52_operator_aware_format_redesign_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-27.md"
RESULTS_REPORT_PATH = EXP52_RESULTS_DIR / "operator_aware_format_redesign_v1_report.md"

OPERATOR_AWARE_FORMAT_REDESIGN_MODEL = "OPERATOR_AWARE_FORMAT_REDESIGN_V1"
OPERATOR_AWARE_SPILL14_FORMAT = "IRREGULAR_LINE_V9_OPERATOR_TAIL_UPDATE_INLINE_RAW1_SPILL14"
OPERATOR_AWARE_SPILL14_MAX_SPILL_LINES = 14
OPERATOR_AWARE_SPILL14_SPILL_SLACK_BYTES = 24
OPERATOR_AWARE_SPILL14_MAX_INLINE_RAW_LINES = 1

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
EXP51_POOL_SUMMARY_PATH = Path("results/exp51_write_local_irregular_lineage_v1/write_local_irregular_lineage_v1_pool_summary.csv")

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
    exp52_guarded_v6_capacity_multiplier: float
    exp52_guarded_v7_capacity_multiplier: float
    exp52_guarded_v6_minus_exp49_guarded_v6: float
    exp52_guarded_v6_minus_exp51_guarded_v6: float
    exp52_guarded_v7_minus_exp49_guarded_v7: float
    exp51_guarded_v7_minus_exp51_guarded_v6: float
    exp52_guarded_v7_minus_exp52_guarded_v6: float
    exp50_guarded_v6_bytes_touched_proxy: int
    exp51_guarded_v6_bytes_touched_proxy: int
    exp52_guarded_v6_bytes_touched_proxy: int
    exp50_guarded_v7_bytes_touched_proxy: int
    exp51_guarded_v7_bytes_touched_proxy: int
    exp52_guarded_v7_bytes_touched_proxy: int
    exp50_guarded_v6_hot_materialization_count: int
    exp51_guarded_v6_hot_materialization_count: int
    exp52_guarded_v6_hot_materialization_count: int
    exp52_guarded_v7_hot_materialization_count: int
    exp50_guarded_v6_dirty_demotion_recovery_rate: float
    exp51_guarded_v6_dirty_demotion_recovery_rate: float
    exp52_guarded_v6_dirty_demotion_recovery_rate: float
    exp49_guarded_v7_format_promotion_rate: float
    exp52_guarded_v7_format_promotion_rate: float
    note: str


@dataclass
class CandidateRow:
    model_name: str
    exact_correct_all_pools: bool
    spill16_pool_count_within_negative_0_005_vs_exp49: int
    spill14_rotation_rescue_met: bool
    spill14_crossfire_rescue_met: bool
    spill14_full_stack_non_worse_than_exp49: bool
    spill16_same_model_positive_count: int
    spill16_same_model_non_negative_count: int
    no_new_spill16_promotion_regression: bool
    min_spill16_delta_vs_exp49: float
    max_spill16_delta_vs_exp49: float
    min_spill14_delta_vs_exp49: float
    max_spill14_delta_vs_exp49: float
    min_same_model_guarded_v7_minus_guarded_v6: float
    max_same_model_guarded_v7_minus_guarded_v6: float
    spill14_lower_bytes_touched_than_exp51_pools: int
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


def _exp52_compress_underlying_format(format_name: str, page_bytes: bytes) -> tuple[str, object, bool, str]:
    if format_name != OPERATOR_AWARE_SPILL14_FORMAT:
        return _BASE_COMPRESS_UNDERLYING_FORMAT(format_name, page_bytes)
    page, note = build_irregular_line_v3_probe_page(
        page_bytes,
        spill_slack_bytes=OPERATOR_AWARE_SPILL14_SPILL_SLACK_BYTES,
        max_spill_lines=OPERATOR_AWARE_SPILL14_MAX_SPILL_LINES,
        max_inline_raw_lines=OPERATOR_AWARE_SPILL14_MAX_INLINE_RAW_LINES,
        allow_write_local_tail_mode=False,
        allow_write_local_tail_update_mode=True,
        format_name=format_name,
    )
    if page is None:
        return "RAW", RawFormat().compress(page_bytes), False, note
    return format_name, page, True, ""


def _exp52_build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str):
    if stack_name != GUARDED_V6_STACK:
        return _BASE_BUILD_STACK_START_STATE(fixture, guarded_predictions, stack_name)

    routed_family_label = guarded_predictions[fixture.page_id]
    routed_format_name = exp29._route_split_format(
        routed_family_label,
        irregular_format_name=OPERATOR_AWARE_SPILL14_FORMAT,
    )
    current_format, page, started_compressed, note = _exp52_compress_underlying_format(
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
def _patched_exp52_model():
    original_compress = exp29._compress_underlying_format
    original_build = exp29._build_stack_start_state
    original_model = exp49.TIER_B_WRITE_COVERAGE_MODEL
    exp29._compress_underlying_format = _exp52_compress_underlying_format
    exp29._build_stack_start_state = _exp52_build_stack_start_state
    exp49.TIER_B_WRITE_COVERAGE_MODEL = OPERATOR_AWARE_FORMAT_REDESIGN_MODEL
    try:
        yield
    finally:
        exp29._compress_underlying_format = original_compress
        exp29._build_stack_start_state = original_build
        exp49.TIER_B_WRITE_COVERAGE_MODEL = original_model


def _build_initial_state(slot, *, guarded_predictions: dict[str, str], stack_name: str):
    with _patched_exp52_model():
        return exp49._build_initial_state(slot, guarded_predictions=guarded_predictions, stack_name=stack_name)


def _try_update_compressed_backing(state, *, query: object, access_index: int, preview_outcome=None):
    with _patched_exp52_model():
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
    with _patched_exp52_model():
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


def run_operator_aware_format_redesign_v1(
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
    with _patched_exp52_model():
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
                            "Spill14 uses an operator-aware irregular redesign: the bounded tail-local mode is disabled at startup and unlocked only by exact write-triggered compressed updates."
                        )
                if summary_row.stack_name == GUARDED_V6_STACK:
                    summary_row.note = (
                        "Spill14 keeps the old spill14 startup format but unlocks a bounded operator-aware tail-local mode only after exact compressed writes."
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
    exp51_rows: list[dict[str, str]],
    exp52_rows: list[exp49.WorkingSetSummaryRow],
) -> list[ComparisonRow]:
    exp42_by_key = _summary_row_map(exp42_rows)
    exp43_by_key = _summary_row_map(exp43_rows)
    exp44_by_key = _summary_row_map(exp44_rows)
    exp46_by_key = _summary_row_map(exp46_rows)
    exp48_by_key = _summary_row_map(exp48_rows)
    exp49_by_key = _summary_row_map(exp49_rows)
    exp50_by_key = _summary_row_map(exp50_rows)
    exp51_by_key = _summary_row_map(exp51_rows)
    exp52_by_key = {(row.pool_name, row.stack_name): row for row in exp52_rows}
    rows: list[ComparisonRow] = []
    for spec in STRESS_SPECS:
        exp49_guarded_v6 = exp49_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp49_guarded_v7 = exp49_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp50_guarded_v6 = exp50_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp50_guarded_v7 = exp50_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp51_guarded_v6 = exp51_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp51_guarded_v7 = exp51_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp52_guarded_v6 = exp52_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp52_guarded_v7 = exp52_by_key[(spec.pool_name, GUARDED_V7_STACK)]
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
                exp50_guarded_v6_capacity_multiplier=_coerce_float(exp50_guarded_v6["effective_capacity_multiplier"]),
                exp50_guarded_v7_capacity_multiplier=_coerce_float(exp50_guarded_v7["effective_capacity_multiplier"]),
                exp51_guarded_v6_capacity_multiplier=_coerce_float(exp51_guarded_v6["effective_capacity_multiplier"]),
                exp51_guarded_v7_capacity_multiplier=_coerce_float(exp51_guarded_v7["effective_capacity_multiplier"]),
                exp52_guarded_v6_capacity_multiplier=exp52_guarded_v6.effective_capacity_multiplier,
                exp52_guarded_v7_capacity_multiplier=exp52_guarded_v7.effective_capacity_multiplier,
                exp52_guarded_v6_minus_exp49_guarded_v6=round(
                    exp52_guarded_v6.effective_capacity_multiplier
                    - _coerce_float(exp49_guarded_v6["effective_capacity_multiplier"]),
                    3,
                ),
                exp52_guarded_v6_minus_exp51_guarded_v6=round(
                    exp52_guarded_v6.effective_capacity_multiplier
                    - _coerce_float(exp51_guarded_v6["effective_capacity_multiplier"]),
                    3,
                ),
                exp52_guarded_v7_minus_exp49_guarded_v7=round(
                    exp52_guarded_v7.effective_capacity_multiplier
                    - _coerce_float(exp49_guarded_v7["effective_capacity_multiplier"]),
                    3,
                ),
                exp51_guarded_v7_minus_exp51_guarded_v6=round(
                    _coerce_float(exp51_guarded_v7["effective_capacity_multiplier"])
                    - _coerce_float(exp51_guarded_v6["effective_capacity_multiplier"]),
                    3,
                ),
                exp52_guarded_v7_minus_exp52_guarded_v6=round(
                    exp52_guarded_v7.effective_capacity_multiplier
                    - exp52_guarded_v6.effective_capacity_multiplier,
                    3,
                ),
                exp50_guarded_v6_bytes_touched_proxy=_coerce_int(exp50_guarded_v6["cumulative_bytes_touched_proxy"]),
                exp51_guarded_v6_bytes_touched_proxy=_coerce_int(exp51_guarded_v6["cumulative_bytes_touched_proxy"]),
                exp52_guarded_v6_bytes_touched_proxy=exp52_guarded_v6.cumulative_bytes_touched_proxy,
                exp50_guarded_v7_bytes_touched_proxy=_coerce_int(exp50_guarded_v7["cumulative_bytes_touched_proxy"]),
                exp51_guarded_v7_bytes_touched_proxy=_coerce_int(exp51_guarded_v7["cumulative_bytes_touched_proxy"]),
                exp52_guarded_v7_bytes_touched_proxy=exp52_guarded_v7.cumulative_bytes_touched_proxy,
                exp50_guarded_v6_hot_materialization_count=_coerce_int(exp50_guarded_v6["hot_materialization_count"]),
                exp51_guarded_v6_hot_materialization_count=_coerce_int(exp51_guarded_v6["hot_materialization_count"]),
                exp52_guarded_v6_hot_materialization_count=exp52_guarded_v6.hot_materialization_count,
                exp52_guarded_v7_hot_materialization_count=exp52_guarded_v7.hot_materialization_count,
                exp50_guarded_v6_dirty_demotion_recovery_rate=_coerce_float(exp50_guarded_v6["recompress_success_rate"]),
                exp51_guarded_v6_dirty_demotion_recovery_rate=_coerce_float(exp51_guarded_v6["recompress_success_rate"]),
                exp52_guarded_v6_dirty_demotion_recovery_rate=exp52_guarded_v6.recompress_success_rate,
                exp49_guarded_v7_format_promotion_rate=_coerce_float(exp49_guarded_v7["format_promotion_rate"]),
                exp52_guarded_v7_format_promotion_rate=exp52_guarded_v7.format_promotion_rate,
                note=(
                    "Exp52 keeps spill16 on the control path and moves the spill14 tail-local rescue onto the operator-aware write path only."
                ),
            )
        )
    return rows


def _pool_meets_spill14_goal(row: ComparisonRow) -> bool:
    if row.pool_name == "controller_rotation_mix_72":
        return row.exp52_guarded_v6_minus_exp49_guarded_v6 >= 0.020
    if row.pool_name == "controller_crossfire_mix_96":
        return row.exp52_guarded_v6_minus_exp49_guarded_v6 >= 0.020
    return row.exp52_guarded_v6_minus_exp49_guarded_v6 >= 0.0


def _pick_next_missing_idea(
    *,
    rescue_met: bool,
    separation_met: bool,
) -> str:
    if rescue_met and not separation_met:
        return "a larger system-level redesign"
    return "a genuinely new operator-aware irregular family architecture"


def _build_candidate_rows(
    comparison_rows: list[ComparisonRow],
    exp52_rows: list[exp49.WorkingSetSummaryRow],
) -> list[CandidateRow]:
    exact_correct_all_pools = all(row.exact_correct for row in exp52_rows)
    spill16_within_tolerance = sum(1 for row in comparison_rows if row.exp52_guarded_v7_minus_exp49_guarded_v7 >= -0.005)
    spill16_positive = sum(1 for row in comparison_rows if row.exp52_guarded_v7_minus_exp52_guarded_v6 > 0.0)
    spill16_non_negative = sum(1 for row in comparison_rows if row.exp52_guarded_v7_minus_exp52_guarded_v6 >= 0.0)
    no_new_spill16_promotion_regression = all(
        row.exp52_guarded_v7_format_promotion_rate <= row.exp49_guarded_v7_format_promotion_rate
        for row in comparison_rows
    )
    spill14_lower_bytes = sum(
        1 for row in comparison_rows if row.exp52_guarded_v6_bytes_touched_proxy < row.exp51_guarded_v6_bytes_touched_proxy
    )
    by_pool = {row.pool_name: row for row in comparison_rows}
    rotation_met = _pool_meets_spill14_goal(by_pool["controller_rotation_mix_72"])
    crossfire_met = _pool_meets_spill14_goal(by_pool["controller_crossfire_mix_96"])
    full_stack_met = _pool_meets_spill14_goal(by_pool["controller_full_stack_mix_120"])
    rescue_met = rotation_met and crossfire_met and full_stack_met
    separation_met = spill16_positive >= 2 and spill16_non_negative == len(STRESS_SPECS)
    success = (
        exact_correct_all_pools
        and spill16_within_tolerance == len(STRESS_SPECS)
        and rescue_met
        and separation_met
        and no_new_spill16_promotion_regression
    )
    if success:
        verdict = "winner"
    elif exact_correct_all_pools and (rescue_met or separation_met or spill16_within_tolerance == len(STRESS_SPECS)):
        verdict = "partial_progress"
    else:
        verdict = "no_real_progress"
    next_missing_idea = (
        "keep the operator-aware irregular redesign"
        if verdict == "winner"
        else _pick_next_missing_idea(rescue_met=rescue_met, separation_met=separation_met)
    )
    return [
        CandidateRow(
            model_name=OPERATOR_AWARE_FORMAT_REDESIGN_MODEL,
            exact_correct_all_pools=exact_correct_all_pools,
            spill16_pool_count_within_negative_0_005_vs_exp49=spill16_within_tolerance,
            spill14_rotation_rescue_met=rotation_met,
            spill14_crossfire_rescue_met=crossfire_met,
            spill14_full_stack_non_worse_than_exp49=full_stack_met,
            spill16_same_model_positive_count=spill16_positive,
            spill16_same_model_non_negative_count=spill16_non_negative,
            no_new_spill16_promotion_regression=no_new_spill16_promotion_regression,
            min_spill16_delta_vs_exp49=min(row.exp52_guarded_v7_minus_exp49_guarded_v7 for row in comparison_rows),
            max_spill16_delta_vs_exp49=max(row.exp52_guarded_v7_minus_exp49_guarded_v7 for row in comparison_rows),
            min_spill14_delta_vs_exp49=min(row.exp52_guarded_v6_minus_exp49_guarded_v6 for row in comparison_rows),
            max_spill14_delta_vs_exp49=max(row.exp52_guarded_v6_minus_exp49_guarded_v6 for row in comparison_rows),
            min_same_model_guarded_v7_minus_guarded_v6=min(
                row.exp52_guarded_v7_minus_exp52_guarded_v6 for row in comparison_rows
            ),
            max_same_model_guarded_v7_minus_guarded_v6=max(
                row.exp52_guarded_v7_minus_exp52_guarded_v6 for row in comparison_rows
            ),
            spill14_lower_bytes_touched_than_exp51_pools=spill14_lower_bytes,
            next_missing_idea=next_missing_idea,
            verdict=verdict,
            note=(
                "Success requires spill16 to stay within -0.005x of Exp49 everywhere, spill14 to keep most of the Exp50 rescue in the two failing pools, and spill16 to keep a positive same-model lead in at least two pools."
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
        f"# Experiment 52 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        (
            "Exp50 and Exp51 showed the spill14 cliff is narrow and format-driven, but Exp51 also showed that enabling the tail-local rescue at startup gives spill14 too much free compression and flips the control-path ranking."
        ),
        (
            "Exp52 tests a broader operator-aware irregular redesign: keep spill14 startup compression on the old control-compatible path, but unlock the bounded tail-local mode only after exact compressed writes need it."
        ),
        "",
        "## Hypothesis",
        (
            "If spill14 only needs the tail-local escape on the actual late-line write shapes, then moving that mode from startup compression into the exact write path should keep most of the rescue while restoring a positive spill16 lead."
        ),
        "",
        "## Design",
        "- Keep exact-only evaluation, fixed taxonomy, fixed selector routing, Exp44 direct updates, Exp46 fused reads, and Exp48/Exp49 Tier B write-side behavior fixed.",
        "- Keep spill16 on the unchanged Exp49 control path.",
        f"- Replace only spill14’s irregular routed format with `{OPERATOR_AWARE_SPILL14_FORMAT}`.",
        f"- Spill14 keeps spill slack `{OPERATOR_AWARE_SPILL14_SPILL_SLACK_BYTES}`, spill budget `{OPERATOR_AWARE_SPILL14_MAX_SPILL_LINES}`, and inline raw budget `{OPERATOR_AWARE_SPILL14_MAX_INLINE_RAW_LINES}`.",
        "- The bounded tail-local mode is disabled during initial page compression.",
        "- The same bounded tail-local mode is enabled only for exact compressed write updates and exact recompresses that follow those writes.",
        "- One bounded inline raw escape line remains available when the operator-aware tail path still cannot keep the page exact and compressed.",
        "",
        "## Exp50/Exp51 Failure Signature Target",
        "- The redesign still targets the same narrow `append_hot_region` cluster from Exp49 and Exp50.",
        "- The first spill14 collapse is always a late-line `structure_shift_update` on line `31` or `32`.",
    ]
    lines.extend(spill14_failure_lines or ["- No spill14 failure signatures were found."])
    lines.extend(["", "## Guarded Comparison"])
    for row in comparison_rows:
        lines.append(
            f"- `{row.pool_name}` / spill14: Exp49 `{row.exp49_guarded_v6_capacity_multiplier}x`, Exp50 `{row.exp50_guarded_v6_capacity_multiplier}x`, Exp51 `{row.exp51_guarded_v6_capacity_multiplier}x`, Exp52 `{row.exp52_guarded_v6_capacity_multiplier}x`, delta vs Exp49 `{row.exp52_guarded_v6_minus_exp49_guarded_v6:+.3f}x`, delta vs Exp51 `{row.exp52_guarded_v6_minus_exp51_guarded_v6:+.3f}x`."
        )
        lines.append(
            f"- `{row.pool_name}` / spill16: Exp49 `{row.exp49_guarded_v7_capacity_multiplier}x`, Exp50 `{row.exp50_guarded_v7_capacity_multiplier}x`, Exp51 `{row.exp51_guarded_v7_capacity_multiplier}x`, Exp52 `{row.exp52_guarded_v7_capacity_multiplier}x`, delta vs Exp49 `{row.exp52_guarded_v7_minus_exp49_guarded_v7:+.3f}x`."
        )
        lines.append(
            f"- `{row.pool_name}`: same-model spill16 minus spill14 moved from Exp51 `{row.exp51_guarded_v7_minus_exp51_guarded_v6:+.3f}x` to Exp52 `{row.exp52_guarded_v7_minus_exp52_guarded_v6:+.3f}x`; spill14 bytes touched moved from Exp51 `{row.exp51_guarded_v6_bytes_touched_proxy}` to Exp52 `{row.exp52_guarded_v6_bytes_touched_proxy}`."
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
            "- spill14 gives back too much of the Exp50 rescue in the two originally failing pools",
            "- spill16 does not keep a positive same-model lead in at least two pools and non-negative in the third",
            "- any exactness regression or new spill16 promotion regression",
            "",
            "## Conservative Conclusion",
        ]
    )
    if candidate.verdict == "winner":
        lines.append(
            "Exp52 keeps the narrow spill14 rescue and restores spill16 as the control path. This is the first redesign in this line that improves the failed Exp51 separation result without going back to a broad spill-budget lift."
        )
    elif candidate.verdict == "partial_progress":
        lines.append(
            "Exp52 is useful evidence but not a clean new baseline: moving the tail-local rescue onto the operator-aware write path helped, but it still did not clear every control-path requirement."
        )
    else:
        lines.append(
            "Exp52 failed the hard stop. Another bounded family tweak is not enough to rescue spill14 while preserving spill16 separation."
        )
    if guarded_v7_failures:
        lines.append("- Spill16 showed a new failure mode, so the redesign is not isolated enough.")
    else:
        lines.append("- Spill16 stayed on the unchanged control path; no new spill16 failure mode appeared.")
    if candidate.verdict != "winner":
        lines.append(f"- Next missing idea: `{candidate.next_missing_idea}`.")
    lines.extend(
        [
            "",
            "**What did we learn that changes the next experiment?**",
            (
                "The operator-aware redesign should now be extended cautiously while keeping spill16 as control."
                if candidate.verdict == "winner"
                else (
                    "Rescuing spill14 while preserving spill16 separation is not going to come from another bounded local family tweak. "
                    f"The next missing idea is `{candidate.next_missing_idea}`."
                )
            ),
        ]
    )
    return "\n".join(lines) + "\n"


def _build_readme_text() -> str:
    return "\n".join(
        [
            "# Exp52 Operator-Aware Format Redesign V1",
            "",
            "## Goal",
            "Test a broader operator-aware irregular redesign that keeps most of the spill14 rescue while restoring a positive spill16 lead.",
            "",
            "## Design",
            f"- spill14 routed format becomes `{OPERATOR_AWARE_SPILL14_FORMAT}`",
            "- spill14 startup compression stays on the old path",
            "- spill14 unlocks the bounded tail-local mode only after exact compressed writes",
            "- spill14 keeps one bounded inline raw escape line",
            "- spill16 stays unchanged as the control path",
            "",
            "## How To Run",
            "- `make operator-aware-format-redesign-v1`",
            "- `make test`",
            "- `make realworld`",
            "- `make residency-policy`",
            "- `make lint`",
            "",
            "## Exit Criteria",
            "- spill16 stays within `-0.005x` of Exp49 in all `3` unchanged long pools",
            "- spill14 keeps a meaningful part of the Exp50 rescue in the two failing pools",
            "- spill16 keeps a positive same-model lead in at least `2` pools and is non-negative in the third",
            "- no exactness regression and no new spill16 promotion regression",
        ]
    ) + "\n"


def _build_decisions_text(candidate_rows: list[CandidateRow]) -> str:
    candidate = candidate_rows[0]
    lines = [
        "# Decisions",
        "",
        f"- {REPORT_DATE}: keep spill16 unchanged as the control path.",
        f"- {REPORT_DATE}: target spill14 with `{OPERATOR_AWARE_SPILL14_FORMAT}`.",
        f"- {REPORT_DATE}: redesign choice is operator-aware tail-local rescue on the write path only, not another startup compression lift and not an overlay.",
    ]
    if candidate.verdict == "winner":
        lines.append(
            f"- {REPORT_DATE}: `{OPERATOR_AWARE_FORMAT_REDESIGN_MODEL}` is the next kept operator-aware family result."
        )
    else:
        lines.append(
            f"- {REPORT_DATE}: this redesign is still not enough; next step should be `{candidate.next_missing_idea}`."
        )
    return "\n".join(lines) + "\n"


def _build_changelog_text(candidate_rows: list[CandidateRow]) -> str:
    candidate = candidate_rows[0]
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/operator_aware_format_redesign_v1.py`.",
            f"- {REPORT_DATE}: added `tests/test_operator_aware_format_redesign_v1.py`.",
            f"- {REPORT_DATE}: saved machine-readable outputs under `results/exp52_operator_aware_format_redesign_v1/`.",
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
    parser = argparse.ArgumentParser(description="Run Exp52 operator-aware format redesign study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        help="Real-world trace run directory or run id. Can be specified multiple times.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(DEFAULT_BROADER_RUNS)

    exp42_rows, slot_rows, summary_rows = run_operator_aware_format_redesign_v1(runs)
    exp43_rows = _load_model_summary_rows(EXP43_POOL_SUMMARY_PATH)
    exp44_rows = _load_model_summary_rows(EXP44_POOL_SUMMARY_PATH)
    exp46_rows = _load_model_summary_rows(EXP46_POOL_SUMMARY_PATH)
    exp48_rows = _load_model_summary_rows(EXP48_POOL_SUMMARY_PATH)
    exp49_rows = _load_model_summary_rows(EXP49_POOL_SUMMARY_PATH)
    exp50_rows = _load_model_summary_rows(EXP50_POOL_SUMMARY_PATH)
    exp51_rows = _load_model_summary_rows(EXP51_POOL_SUMMARY_PATH)
    comparison_rows = _build_comparison_rows(
        exp42_rows,
        exp43_rows,
        exp44_rows,
        exp46_rows,
        exp48_rows,
        exp49_rows,
        exp50_rows,
        exp51_rows,
        summary_rows,
    )
    candidate_rows = _build_candidate_rows(comparison_rows, summary_rows)
    failure_rows = exp49._build_failure_rows(slot_rows)
    failure_signature_rows = exp50._build_failure_signature_rows(runs)

    EXP52_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    write_json(
        EXP52_RESULTS_DIR / "operator_aware_format_redesign_v1_config.json",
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
                exp51.WRITE_LOCAL_IRREGULAR_LINEAGE_MODEL,
            ],
            "candidate_model": OPERATOR_AWARE_FORMAT_REDESIGN_MODEL,
            "spill14_operator_aware_format": {
                "format_name": OPERATOR_AWARE_SPILL14_FORMAT,
                "max_spill_lines": OPERATOR_AWARE_SPILL14_MAX_SPILL_LINES,
                "max_inline_raw_lines": OPERATOR_AWARE_SPILL14_MAX_INLINE_RAW_LINES,
                "spill_slack_bytes": OPERATOR_AWARE_SPILL14_SPILL_SLACK_BYTES,
                "allow_write_local_tail_mode": False,
                "allow_write_local_tail_update_mode": True,
            },
            "spill16_control_format": "IRREGULAR_LINE_V6_SPILL16",
            "hot_window_budgets": {
                spec.pool_name: exp49._derive_hot_window_budget(spec.compressed_slot_budget)
                for spec in STRESS_SPECS
            },
        },
    )
    write_csv(
        EXP52_RESULTS_DIR / "operator_aware_format_redesign_v1_byte_gain_baseline_summary.csv",
        exp42_rows,
        list(exp42_rows[0].keys()),
    )
    write_csv(
        EXP52_RESULTS_DIR / "operator_aware_format_redesign_v1_slot_rows.csv",
        slot_rows,
        list(exp49.WorkingSetSlotRow.__dataclass_fields__),
    )
    write_csv(
        EXP52_RESULTS_DIR / "operator_aware_format_redesign_v1_pool_summary.csv",
        summary_rows,
        list(exp49.WorkingSetSummaryRow.__dataclass_fields__),
    )
    write_csv(
        EXP52_RESULTS_DIR / "operator_aware_format_redesign_v1_model_comparison.csv",
        comparison_rows,
        list(ComparisonRow.__dataclass_fields__),
    )
    write_csv(
        EXP52_RESULTS_DIR / "operator_aware_format_redesign_v1_candidate_summary.csv",
        candidate_rows,
        list(CandidateRow.__dataclass_fields__),
    )
    write_csv(
        EXP52_RESULTS_DIR / "operator_aware_format_redesign_v1_failure_modes.csv",
        failure_rows,
        list(exp49.WorkingSetFailureModeRow.__dataclass_fields__),
    )
    write_csv(
        EXP52_RESULTS_DIR / "operator_aware_format_redesign_v1_failure_signatures.csv",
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
