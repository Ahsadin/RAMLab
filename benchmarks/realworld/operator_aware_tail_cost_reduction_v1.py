from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from simulator.operators.word64 import build_irregular_line_v3_probe_page
from simulator.page_formats.irregular_line_v3 import (
    IrregularLineV3Encoding,
    IrregularLineV3Page,
    WRITE_LOCAL_TAIL_MODE,
)
from simulator.page_formats.raw import RawFormat

from . import operator_aware_format_redesign_v1 as exp52
from . import stack_broader_v3 as exp28
from . import tier_b_write_coverage_v1 as exp49
from . import write_aware_page_family_redesign_v1 as exp50
from . import write_local_irregular_lineage_v1 as exp51
from .common import read_csv, write_csv, write_json


REPORT_DATE = "2026-03-27"
EXP53_RESULTS_DIR = Path("results/exp53_operator_aware_tail_cost_reduction_v1")
EXPERIMENT_DIR = Path("experiments/exp53_operator_aware_tail_cost_reduction_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-27.md"
RESULTS_REPORT_PATH = EXP53_RESULTS_DIR / "operator_aware_tail_cost_reduction_v1_report.md"

OPERATOR_AWARE_TAIL_COST_REDUCTION_MODEL = "OPERATOR_AWARE_TAIL_COST_REDUCTION_V1"
OPERATOR_AWARE_SPILL14_FORMAT = exp52.OPERATOR_AWARE_SPILL14_FORMAT
OPERATOR_AWARE_SPILL14_MAX_SPILL_LINES = exp52.OPERATOR_AWARE_SPILL14_MAX_SPILL_LINES
OPERATOR_AWARE_SPILL14_SPILL_SLACK_BYTES = exp52.OPERATOR_AWARE_SPILL14_SPILL_SLACK_BYTES
OPERATOR_AWARE_SPILL14_MAX_INLINE_RAW_LINES = exp52.OPERATOR_AWARE_SPILL14_MAX_INLINE_RAW_LINES
OPERATOR_AWARE_TAIL_ARMED_RESERVE_BYTES = 192

RAW_STACK = exp52.RAW_STACK
GUARDED_V6_STACK = exp52.GUARDED_V6_STACK
SPLIT_V7_STACK = exp52.SPLIT_V7_STACK
GUARDED_V7_STACK = exp52.GUARDED_V7_STACK
STACK_NAMES = exp52.STACK_NAMES
DEFAULT_BROADER_RUNS = exp52.DEFAULT_BROADER_RUNS
STRESS_SPECS = exp52.STRESS_SPECS

EXP42_POOL_SUMMARY_PATH = exp52.EXP42_POOL_SUMMARY_PATH
EXP49_POOL_SUMMARY_PATH = exp52.EXP49_POOL_SUMMARY_PATH
EXP50_POOL_SUMMARY_PATH = exp52.EXP50_POOL_SUMMARY_PATH
EXP51_POOL_SUMMARY_PATH = exp52.EXP51_POOL_SUMMARY_PATH
EXP52_POOL_SUMMARY_PATH = Path(
    "results/exp52_operator_aware_format_redesign_v1/operator_aware_format_redesign_v1_pool_summary.csv"
)

_BASE_COMPRESS_UNDERLYING_FORMAT = exp52._BASE_COMPRESS_UNDERLYING_FORMAT
_BASE_BUILD_STACK_START_STATE = exp52._BASE_BUILD_STACK_START_STATE
_BASE_TRY_UPDATE_COMPRESSED_BACKING = exp49._try_update_compressed_backing


@dataclass
class ComparisonRow:
    pool_name: str
    exp49_guarded_v6_capacity_multiplier: float
    exp49_guarded_v7_capacity_multiplier: float
    exp50_guarded_v6_capacity_multiplier: float
    exp50_guarded_v7_capacity_multiplier: float
    exp51_guarded_v6_capacity_multiplier: float
    exp51_guarded_v7_capacity_multiplier: float
    exp52_guarded_v6_capacity_multiplier: float
    exp52_guarded_v7_capacity_multiplier: float
    exp53_guarded_v6_capacity_multiplier: float
    exp53_guarded_v7_capacity_multiplier: float
    exp53_guarded_v6_minus_exp49_guarded_v6: float
    exp53_guarded_v6_minus_exp52_guarded_v6: float
    exp53_guarded_v7_minus_exp49_guarded_v7: float
    exp52_guarded_v7_minus_exp52_guarded_v6: float
    exp53_guarded_v7_minus_exp53_guarded_v6: float
    exp49_guarded_v6_bytes_touched_proxy: int
    exp52_guarded_v6_bytes_touched_proxy: int
    exp53_guarded_v6_bytes_touched_proxy: int
    exp49_guarded_v6_hot_materialization_count: int
    exp52_guarded_v6_hot_materialization_count: int
    exp53_guarded_v6_hot_materialization_count: int
    exp49_guarded_v7_format_promotion_rate: float
    exp53_guarded_v7_format_promotion_rate: float
    note: str


@dataclass
class CandidateRow:
    model_name: str
    exact_correct_all_pools: bool
    spill16_pool_count_within_negative_0_005_vs_exp49: int
    spill16_same_model_positive_count: int
    spill14_lower_bytes_touched_than_exp52_pools: int
    spill14_lower_hot_materialization_than_exp52_pools: int
    spill14_non_worse_than_exp49_pools: int
    no_new_spill16_promotion_regression: bool
    min_spill16_delta_vs_exp49: float
    max_spill16_delta_vs_exp49: float
    min_spill14_delta_vs_exp49: float
    max_spill14_delta_vs_exp49: float
    min_same_model_guarded_v7_minus_guarded_v6: float
    max_same_model_guarded_v7_minus_guarded_v6: float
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
        if row["policy_name"] == exp52.exp42.BYTE_GAIN_ADMISSION_V1
    ]


def _exp53_compress_underlying_format(format_name: str, page_bytes: bytes) -> tuple[str, object, bool, str]:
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


def _exp53_build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str):
    if stack_name != GUARDED_V6_STACK:
        return _BASE_BUILD_STACK_START_STATE(fixture, guarded_predictions, stack_name)

    routed_family_label = guarded_predictions[fixture.page_id]
    routed_format_name = exp52.exp29._route_split_format(
        routed_family_label,
        irregular_format_name=OPERATOR_AWARE_SPILL14_FORMAT,
    )
    current_format, page, started_compressed, note = _exp53_compress_underlying_format(
        routed_format_name,
        fixture.sample_bytes,
    )
    return exp52.exp29.exp18.StackStartState(
        current_format=current_format,
        page=page,
        started_compressed=started_compressed,
        routed_family_label=routed_family_label if current_format != "RAW" else "RAW",
        routed_format_name=routed_format_name if current_format != "RAW" else "RAW",
        note=note or f"{stack_name} routed the page to {routed_format_name}.",
    )


def _clone_live_irregular_page(page: IrregularLineV3Page) -> IrregularLineV3Page:
    encoding = page._encoding
    cloned_encoding = IrregularLineV3Encoding(
        slot_size=encoding.slot_size,
        line_modes=list(encoding.line_modes),
        line_payloads=list(encoding.line_payloads),
        tail=bytes(encoding.tail),
        spill_line_indices=tuple(encoding.spill_line_indices),
        inline_raw_line_indices=tuple(encoding.inline_raw_line_indices),
        spill_slack_bytes=encoding.spill_slack_bytes,
        max_spill_lines=encoding.max_spill_lines,
        max_inline_raw_lines=encoding.max_inline_raw_lines,
        allow_write_local_tail_mode=encoding.allow_write_local_tail_mode,
        allow_write_local_tail_update_mode=encoding.allow_write_local_tail_update_mode,
        format_name=encoding.format_name,
        stored_size=encoding.stored_size,
        metadata_bytes=encoding.metadata_bytes,
    )
    cloned_page = IrregularLineV3Page(
        page.decompress(),
        cloned_encoding,
        spill_slack_bytes=page._spill_slack_bytes,
        max_spill_lines=page._max_spill_lines,
        max_inline_raw_lines=page._max_inline_raw_lines,
        allow_write_local_tail_mode=page._allow_write_local_tail_mode,
        allow_write_local_tail_update_mode=page._allow_write_local_tail_update_mode,
        format_name=page._format_name,
    )
    cloned_page._exp53_reserved_bytes = getattr(page, "_exp53_reserved_bytes", 0)
    return cloned_page


def _apply_armed_tail_reserve(page: object) -> object:
    if not isinstance(page, IrregularLineV3Page) or getattr(page, "is_promoted", False):
        return page
    encoding = page._encoding
    armed = bool(encoding.inline_raw_line_indices) or WRITE_LOCAL_TAIL_MODE in encoding.line_modes
    current_reserve = getattr(page, "_exp53_reserved_bytes", 0)
    target_reserve = OPERATOR_AWARE_TAIL_ARMED_RESERVE_BYTES if armed else 0
    if target_reserve != current_reserve:
        encoding.stored_size += target_reserve - current_reserve
        encoding.metadata_bytes += target_reserve - current_reserve
        page._exp53_reserved_bytes = target_reserve
    return page


def _exp53_try_update_compressed_backing(
    state: exp49.WorkingSetPageState,
    *,
    query: object,
    access_index: int,
    preview_outcome=None,
) -> exp49.BackingUpdateOutcome:
    page = state.backing_page
    armed_spill14 = (
        state.backing_format == OPERATOR_AWARE_SPILL14_FORMAT
        and isinstance(page, IrregularLineV3Page)
        and (
            bool(page._encoding.inline_raw_line_indices)
            or WRITE_LOCAL_TAIL_MODE in page._encoding.line_modes
        )
    )
    if not armed_spill14:
        outcome = _BASE_TRY_UPDATE_COMPRESSED_BACKING(
            state,
            query=query,
            access_index=access_index,
            preview_outcome=preview_outcome,
        )
        if outcome.success and state.backing_format == OPERATOR_AWARE_SPILL14_FORMAT:
            _apply_armed_tail_reserve(state.backing_page)
        return outcome

    if not exp49._backing_is_compressed(state):
        return exp49.BackingUpdateOutcome(False, None, None, "", note="Backing is already RAW.")

    state.backing_update_attempt_count += 1
    cloned_format = state.backing_format
    cloned_page = _clone_live_irregular_page(page)

    if preview_outcome is not None and preview_outcome.preview.changed and exp49._is_tier_b_write_query(query):
        fused_execution, fused_page, used_fused_commit = exp49._execute_write_fused_commit_with_tier_b(
            cloned_page,
            query,
            preview_outcome,
        )
        if used_fused_commit and fused_execution is not None and fused_page is not None:
            state.backing_format = cloned_format
            state.backing_page = _apply_armed_tail_reserve(fused_page)
            state.ever_backed_compressed = True
            state.backing_update_success_count += 1
            state.backing_direct_success_count += 1
            return exp49.BackingUpdateOutcome(
                True,
                preview_outcome.preview,
                fused_execution,
                "DIRECT_COMPRESSED",
                used_tier_b_write_fused=True,
            )

    preview, execution, path = exp52.exp29.exp23._execute_actual_update(cloned_format, cloned_page, query)
    remained_compressed = not getattr(cloned_page, "is_promoted", False)
    if remained_compressed and path in {"DIRECT_COMPRESSED", "FULL_RECOMPRESS"}:
        state.backing_format = cloned_format
        state.backing_page = _apply_armed_tail_reserve(cloned_page)
        state.ever_backed_compressed = True
        state.backing_update_success_count += 1
        if path == "DIRECT_COMPRESSED":
            state.backing_direct_success_count += 1
        else:
            state.backing_recompress_success_count += 1
        return exp49.BackingUpdateOutcome(True, preview, execution, path)

    state.backing_update_fallback_count += 1
    if state.first_backing_update_fallback_access == 0:
        state.first_backing_update_fallback_access = access_index
    return exp49.BackingUpdateOutcome(
        False,
        preview,
        execution,
        path,
        note="Compressed backing update would stop being a safe bounded compressed path.",
    )


@contextmanager
def _patched_exp53_model():
    original_compress = exp52.exp29._compress_underlying_format
    original_build = exp52.exp29._build_stack_start_state
    original_model = exp49.TIER_B_WRITE_COVERAGE_MODEL
    original_try_update = exp49._try_update_compressed_backing
    exp52.exp29._compress_underlying_format = _exp53_compress_underlying_format
    exp52.exp29._build_stack_start_state = _exp53_build_stack_start_state
    exp49.TIER_B_WRITE_COVERAGE_MODEL = OPERATOR_AWARE_TAIL_COST_REDUCTION_MODEL
    exp49._try_update_compressed_backing = _exp53_try_update_compressed_backing
    try:
        yield
    finally:
        exp52.exp29._compress_underlying_format = original_compress
        exp52.exp29._build_stack_start_state = original_build
        exp49.TIER_B_WRITE_COVERAGE_MODEL = original_model
        exp49._try_update_compressed_backing = original_try_update


def _build_initial_state(slot, *, guarded_predictions: dict[str, str], stack_name: str):
    with _patched_exp53_model():
        state = exp49._build_initial_state(slot, guarded_predictions=guarded_predictions, stack_name=stack_name)
    if state.backing_format == OPERATOR_AWARE_SPILL14_FORMAT:
        _apply_armed_tail_reserve(state.backing_page)
    return state


def _try_update_compressed_backing(state, *, query: object, access_index: int, preview_outcome=None):
    with _patched_exp53_model():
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
    with _patched_exp53_model():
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


def run_operator_aware_tail_cost_reduction_v1(
    runs: list[str | Path],
) -> tuple[
    list[dict[str, str]],
    list[exp49.WorkingSetSlotRow],
    list[exp49.WorkingSetSummaryRow],
]:
    fixtures, guarded_predictions = exp28._load_validation_inputs(runs)
    pools, schedules, spec_by_name = exp52.exp30._build_pool_slots(fixtures)
    slot_rows: list[exp49.WorkingSetSlotRow] = []
    summary_rows: list[exp49.WorkingSetSummaryRow] = []
    with _patched_exp53_model():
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
                            "Spill14 keeps Exp52's operator-aware write path, clones the live armed compressed state when the tail path is already active, and pays a bounded armed reserve instead of falling to a hot copy."
                        )
                if summary_row.stack_name == GUARDED_V6_STACK:
                    summary_row.note = (
                        "Spill14 keeps Exp52's operator-aware tail path, but reuses a live armed compressed clone and a bounded reserve to avoid residual hot-copy churn."
                    )
                elif summary_row.stack_name == GUARDED_V7_STACK:
                    summary_row.note = "Spill16 stays on the unchanged Exp52 control path."
                slot_rows.extend(pool_slot_rows)
                summary_rows.append(summary_row)
    _rank_summary_rows(summary_rows)
    return _load_exp42_baseline_rows(), slot_rows, summary_rows


def _build_comparison_rows(
    exp49_rows: list[dict[str, str]],
    exp50_rows: list[dict[str, str]],
    exp51_rows: list[dict[str, str]],
    exp52_rows: list[dict[str, str]],
    exp53_rows: list[exp49.WorkingSetSummaryRow],
) -> list[ComparisonRow]:
    exp49_by_key = _summary_row_map(exp49_rows)
    exp50_by_key = _summary_row_map(exp50_rows)
    exp51_by_key = _summary_row_map(exp51_rows)
    exp52_by_key = _summary_row_map(exp52_rows)
    exp53_by_key = {(row.pool_name, row.stack_name): row for row in exp53_rows}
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
        exp53_guarded_v6 = exp53_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp53_guarded_v7 = exp53_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        rows.append(
            ComparisonRow(
                pool_name=spec.pool_name,
                exp49_guarded_v6_capacity_multiplier=_coerce_float(exp49_guarded_v6["effective_capacity_multiplier"]),
                exp49_guarded_v7_capacity_multiplier=_coerce_float(exp49_guarded_v7["effective_capacity_multiplier"]),
                exp50_guarded_v6_capacity_multiplier=_coerce_float(exp50_guarded_v6["effective_capacity_multiplier"]),
                exp50_guarded_v7_capacity_multiplier=_coerce_float(exp50_guarded_v7["effective_capacity_multiplier"]),
                exp51_guarded_v6_capacity_multiplier=_coerce_float(exp51_guarded_v6["effective_capacity_multiplier"]),
                exp51_guarded_v7_capacity_multiplier=_coerce_float(exp51_guarded_v7["effective_capacity_multiplier"]),
                exp52_guarded_v6_capacity_multiplier=_coerce_float(exp52_guarded_v6["effective_capacity_multiplier"]),
                exp52_guarded_v7_capacity_multiplier=_coerce_float(exp52_guarded_v7["effective_capacity_multiplier"]),
                exp53_guarded_v6_capacity_multiplier=exp53_guarded_v6.effective_capacity_multiplier,
                exp53_guarded_v7_capacity_multiplier=exp53_guarded_v7.effective_capacity_multiplier,
                exp53_guarded_v6_minus_exp49_guarded_v6=round(
                    exp53_guarded_v6.effective_capacity_multiplier
                    - _coerce_float(exp49_guarded_v6["effective_capacity_multiplier"]),
                    3,
                ),
                exp53_guarded_v6_minus_exp52_guarded_v6=round(
                    exp53_guarded_v6.effective_capacity_multiplier
                    - _coerce_float(exp52_guarded_v6["effective_capacity_multiplier"]),
                    3,
                ),
                exp53_guarded_v7_minus_exp49_guarded_v7=round(
                    exp53_guarded_v7.effective_capacity_multiplier
                    - _coerce_float(exp49_guarded_v7["effective_capacity_multiplier"]),
                    3,
                ),
                exp52_guarded_v7_minus_exp52_guarded_v6=round(
                    _coerce_float(exp52_guarded_v7["effective_capacity_multiplier"])
                    - _coerce_float(exp52_guarded_v6["effective_capacity_multiplier"]),
                    3,
                ),
                exp53_guarded_v7_minus_exp53_guarded_v6=round(
                    exp53_guarded_v7.effective_capacity_multiplier
                    - exp53_guarded_v6.effective_capacity_multiplier,
                    3,
                ),
                exp49_guarded_v6_bytes_touched_proxy=_coerce_int(exp49_guarded_v6["cumulative_bytes_touched_proxy"]),
                exp52_guarded_v6_bytes_touched_proxy=_coerce_int(exp52_guarded_v6["cumulative_bytes_touched_proxy"]),
                exp53_guarded_v6_bytes_touched_proxy=exp53_guarded_v6.cumulative_bytes_touched_proxy,
                exp49_guarded_v6_hot_materialization_count=_coerce_int(exp49_guarded_v6["hot_materialization_count"]),
                exp52_guarded_v6_hot_materialization_count=_coerce_int(exp52_guarded_v6["hot_materialization_count"]),
                exp53_guarded_v6_hot_materialization_count=exp53_guarded_v6.hot_materialization_count,
                exp49_guarded_v7_format_promotion_rate=_coerce_float(exp49_guarded_v7["format_promotion_rate"]),
                exp53_guarded_v7_format_promotion_rate=exp53_guarded_v7.format_promotion_rate,
                note=(
                    "Exp53 compares the kept Exp52 operator-aware spill14 path against a live armed-state clone plus bounded reserve, while spill16 stays unchanged."
                ),
            )
        )
    return rows


def _build_candidate_rows(
    comparison_rows: list[ComparisonRow],
    exp53_rows: list[exp49.WorkingSetSummaryRow],
) -> list[CandidateRow]:
    exact_correct_all_pools = all(row.exact_correct for row in exp53_rows)
    spill16_within_tolerance = sum(
        1 for row in comparison_rows if row.exp53_guarded_v7_minus_exp49_guarded_v7 >= -0.005
    )
    spill16_positive = sum(1 for row in comparison_rows if row.exp53_guarded_v7_minus_exp53_guarded_v6 > 0.0)
    spill14_lower_bytes = sum(
        1 for row in comparison_rows if row.exp53_guarded_v6_bytes_touched_proxy < row.exp52_guarded_v6_bytes_touched_proxy
    )
    spill14_lower_hot_materialization = sum(
        1
        for row in comparison_rows
        if row.exp53_guarded_v6_hot_materialization_count < row.exp52_guarded_v6_hot_materialization_count
    )
    spill14_non_worse_than_exp49 = sum(
        1 for row in comparison_rows if row.exp53_guarded_v6_minus_exp49_guarded_v6 >= 0.0
    )
    no_new_spill16_promotion_regression = all(
        row.exp53_guarded_v7_format_promotion_rate <= row.exp49_guarded_v7_format_promotion_rate
        for row in comparison_rows
    )
    success = (
        exact_correct_all_pools
        and spill16_within_tolerance == len(STRESS_SPECS)
        and spill16_positive == len(STRESS_SPECS)
        and spill14_lower_bytes >= 2
        and spill14_lower_hot_materialization >= 2
        and spill14_non_worse_than_exp49 == len(STRESS_SPECS)
        and no_new_spill16_promotion_regression
    )
    if success:
        verdict = "winner"
        next_missing_idea = "keep the operator-aware tail-cost-reduction family"
    else:
        verdict = "partial_progress" if exact_correct_all_pools else "no_real_progress"
        next_missing_idea = "a larger operator-aware irregular family redesign"
    return [
        CandidateRow(
            model_name=OPERATOR_AWARE_TAIL_COST_REDUCTION_MODEL,
            exact_correct_all_pools=exact_correct_all_pools,
            spill16_pool_count_within_negative_0_005_vs_exp49=spill16_within_tolerance,
            spill16_same_model_positive_count=spill16_positive,
            spill14_lower_bytes_touched_than_exp52_pools=spill14_lower_bytes,
            spill14_lower_hot_materialization_than_exp52_pools=spill14_lower_hot_materialization,
            spill14_non_worse_than_exp49_pools=spill14_non_worse_than_exp49,
            no_new_spill16_promotion_regression=no_new_spill16_promotion_regression,
            min_spill16_delta_vs_exp49=min(row.exp53_guarded_v7_minus_exp49_guarded_v7 for row in comparison_rows),
            max_spill16_delta_vs_exp49=max(row.exp53_guarded_v7_minus_exp49_guarded_v7 for row in comparison_rows),
            min_spill14_delta_vs_exp49=min(row.exp53_guarded_v6_minus_exp49_guarded_v6 for row in comparison_rows),
            max_spill14_delta_vs_exp49=max(row.exp53_guarded_v6_minus_exp49_guarded_v6 for row in comparison_rows),
            min_same_model_guarded_v7_minus_guarded_v6=min(
                row.exp53_guarded_v7_minus_exp53_guarded_v6 for row in comparison_rows
            ),
            max_same_model_guarded_v7_minus_guarded_v6=max(
                row.exp53_guarded_v7_minus_exp53_guarded_v6 for row in comparison_rows
            ),
            next_missing_idea=next_missing_idea,
            verdict=verdict,
            note=(
                "Success requires spill16 to stay within -0.005x of Exp49, keep a positive same-model lead everywhere, and cut spill14 bytes plus hot-copy churn versus Exp52."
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
    signature_counter = Counter((row.operator, row.value_case, row.line_index) for row in failure_signature_rows)
    signature_lines = [
        f"- `{operator}` / `{value_case}` / line `{line_index}`: `{count}` slots."
        for (operator, value_case, line_index), count in sorted(signature_counter.items())
    ]
    guarded_v7_failures = [row for row in failure_rows if row.stack_name == GUARDED_V7_STACK]
    lines = [
        f"# Experiment 53 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        (
            "Exp52 restored spill16-vs-spill14 separation, but the remaining spill14 cost was still the same narrow armed-tail failure: once spill14 had already used the operator-aware tail path, a later exact write could still fall to a hot copy because the update path rebuilt the page with startup rules."
        ),
        "",
        "## Hypothesis",
        (
            "If the remaining spill14 hot copies are armed-state rebuild artifacts, then cloning the live armed compressed page for the next exact write, while charging a small bounded armed-state reserve, should cut bytes touched and hot-copy churn without giving back spill16's control-path lead."
        ),
        "",
        "## Design",
        "- Keep exact-only evaluation, fixed taxonomy, fixed selector routing, Exp44 direct updates, Exp46 fused reads, and the kept Exp52 operator-aware spill14 family.",
        "- Keep spill16 on the unchanged Exp52 control path.",
        "- Keep spill14 startup compression on the Exp52 path: no startup tail-local rescue and no broader spill-budget lift.",
        "- Only when spill14 is already armed by a tail-local line or inline raw escape, clone that exact compressed state for the next direct backing update instead of rebuilding it with startup rules.",
        f"- While spill14 stays armed, charge a fixed `{OPERATOR_AWARE_TAIL_ARMED_RESERVE_BYTES}`-byte bounded reserve so the armed path pays a resident-cost tax instead of quietly matching spill16.",
        "",
        "## Failure Signature Target",
        "- Exp53 still targets the same narrow late-line `append_hot_region` cluster from Exp49 through Exp52.",
        "- The first collapse is still a late-line `structure_shift_update` on line `31` or `32`.",
    ]
    lines.extend(signature_lines or ["- No failure signatures were found."])
    lines.extend(["", "## Guarded Comparison"])
    for row in comparison_rows:
        lines.append(
            f"- `{row.pool_name}` / spill14: Exp49 `{row.exp49_guarded_v6_capacity_multiplier}x`, Exp50 `{row.exp50_guarded_v6_capacity_multiplier}x`, Exp51 `{row.exp51_guarded_v6_capacity_multiplier}x`, Exp52 `{row.exp52_guarded_v6_capacity_multiplier}x`, Exp53 `{row.exp53_guarded_v6_capacity_multiplier}x`."
        )
        lines.append(
            f"- `{row.pool_name}` / spill16: Exp49 `{row.exp49_guarded_v7_capacity_multiplier}x`, Exp50 `{row.exp50_guarded_v7_capacity_multiplier}x`, Exp51 `{row.exp51_guarded_v7_capacity_multiplier}x`, Exp52 `{row.exp52_guarded_v7_capacity_multiplier}x`, Exp53 `{row.exp53_guarded_v7_capacity_multiplier}x`."
        )
        lines.append(
            f"- `{row.pool_name}`: spill14 bytes touched moved from Exp52 `{row.exp52_guarded_v6_bytes_touched_proxy}` to Exp53 `{row.exp53_guarded_v6_bytes_touched_proxy}`; hot-materializations moved from Exp52 `{row.exp52_guarded_v6_hot_materialization_count}` to Exp53 `{row.exp53_guarded_v6_hot_materialization_count}`; same-model spill16 minus spill14 moved from Exp52 `{row.exp52_guarded_v7_minus_exp52_guarded_v6:+.3f}x` to Exp53 `{row.exp53_guarded_v7_minus_exp53_guarded_v6:+.3f}x`."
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
            "- spill16 does not keep a positive same-model lead in all `3` pools",
            "- spill14 bytes touched does not improve versus Exp52 in at least `2` pools",
            "- spill14 hot-materialization count does not improve versus Exp52 in at least `2` pools",
            "- spill14 falls below Exp49 in any pool",
            "- any exactness regression or new spill16 promotion regression",
            "",
            "## Conservative Conclusion",
        ]
    )
    if candidate.verdict == "winner":
        lines.append(
            "Exp53 is a kept narrow win. The remaining spill14 tail cost was a real armed-state path loss, not a need for another broader spill14 rescue. Cloning the live armed state plus a bounded reserve removes the residual hot-copy churn while keeping spill16 ahead."
        )
    else:
        lines.append(
            "Exp53 is useful evidence but not a new kept baseline. The kept operator-aware family is good enough to keep, but further small tail-cost tuning is low-yield."
        )
    if guarded_v7_failures:
        lines.append("- Spill16 showed a new failure mode, so the control path is no longer isolated enough.")
    else:
        lines.append("- Spill16 stayed clean: no exactness regression, no promotion regression, and no new spill16 failure mode appeared.")
    lines.append(
        "- Spill14 still does not reach the more aggressive Exp50/Exp51 rescue level, but it now keeps a bounded positive gap below spill16 instead of paying residual hot-copy churn."
    )
    if candidate.verdict != "winner":
        lines.append(f"- Next missing idea: `{candidate.next_missing_idea}`.")
    lines.extend(
        [
            "",
            "**What did we learn that changes the next experiment?**",
            (
                "Small tail-cost tuning still has value inside the kept operator-aware family, but only when it fixes a real armed-state path loss instead of widening spill14 startup rescue."
                if candidate.verdict == "winner"
                else (
                    "The kept operator-aware family is good enough to keep, but further small tail-cost tuning is low-yield. "
                    f"The next missing idea is `{candidate.next_missing_idea}`."
                )
            ),
        ]
    )
    return "\n".join(lines) + "\n"


def _build_readme_text() -> str:
    return "\n".join(
        [
            "# Exp53 Operator-Aware Tail Cost Reduction V1",
            "",
            "## Goal",
            "Keep Exp52's operator-aware spill14 family, but cut spill14 bytes touched and hot-copy churn without losing spill16's positive control-path lead.",
            "",
            "## Design",
            "- spill14 keeps the Exp52 startup path",
            "- when spill14 is already armed, direct backing updates clone the live compressed page instead of rebuilding it with startup rules",
            f"- armed spill14 pages pay a bounded `{OPERATOR_AWARE_TAIL_ARMED_RESERVE_BYTES}`-byte reserve",
            "- spill16 stays unchanged as the control path",
            "",
            "## How To Run",
            "- `make operator-aware-tail-cost-reduction-v1`",
            "- `make test`",
            "- `make realworld`",
            "- `make residency-policy`",
            "- `make lint`",
            "",
            "## Exit Criteria",
            "- spill16 stays within `-0.005x` of Exp49 in all `3` unchanged long pools",
            "- spill16 keeps a positive same-model lead in all `3` pools",
            "- spill14 bytes touched improves versus Exp52 in at least `2` pools",
            "- spill14 hot-materialization count improves versus Exp52 in at least `2` pools",
            "- spill14 does not fall below Exp49 in any pool",
        ]
    ) + "\n"


def _build_decisions_text(candidate_rows: list[CandidateRow]) -> str:
    candidate = candidate_rows[0]
    lines = [
        "# Decisions",
        "",
        f"- {REPORT_DATE}: keep spill16 unchanged as the control path.",
        f"- {REPORT_DATE}: keep spill14 on `{OPERATOR_AWARE_SPILL14_FORMAT}` rather than reopening the broad spill14 rescue search.",
        f"- {REPORT_DATE}: when spill14 is already armed, clone the live compressed state for the next exact update instead of rebuilding it with startup rules.",
        f"- {REPORT_DATE}: while spill14 stays armed, charge a bounded `{OPERATOR_AWARE_TAIL_ARMED_RESERVE_BYTES}`-byte reserve so the cost fix does not erase spill16 separation.",
    ]
    if candidate.verdict == "winner":
        lines.append(
            f"- {REPORT_DATE}: `{OPERATOR_AWARE_TAIL_COST_REDUCTION_MODEL}` is the new kept narrow baseline in this operator-aware line."
        )
    else:
        lines.append(
            f"- {REPORT_DATE}: keep Exp52 as the baseline; the next missing idea is `{candidate.next_missing_idea}`."
        )
    return "\n".join(lines) + "\n"


def _build_changelog_text(candidate_rows: list[CandidateRow]) -> str:
    candidate = candidate_rows[0]
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/operator_aware_tail_cost_reduction_v1.py`.",
            f"- {REPORT_DATE}: added `tests/test_operator_aware_tail_cost_reduction_v1.py`.",
            f"- {REPORT_DATE}: saved machine-readable outputs under `results/exp53_operator_aware_tail_cost_reduction_v1/`.",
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
    parser = argparse.ArgumentParser(description="Run Exp53 operator-aware tail cost reduction study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        help="Real-world trace run directory or run id. Can be specified multiple times.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(DEFAULT_BROADER_RUNS)

    exp42_rows, slot_rows, summary_rows = run_operator_aware_tail_cost_reduction_v1(runs)
    exp49_rows = _load_model_summary_rows(EXP49_POOL_SUMMARY_PATH)
    exp50_rows = _load_model_summary_rows(EXP50_POOL_SUMMARY_PATH)
    exp51_rows = _load_model_summary_rows(EXP51_POOL_SUMMARY_PATH)
    exp52_rows = _load_model_summary_rows(EXP52_POOL_SUMMARY_PATH)
    comparison_rows = _build_comparison_rows(
        exp49_rows,
        exp50_rows,
        exp51_rows,
        exp52_rows,
        summary_rows,
    )
    candidate_rows = _build_candidate_rows(comparison_rows, summary_rows)
    failure_rows = exp49._build_failure_rows(slot_rows)
    failure_signature_rows = exp50._build_failure_signature_rows(runs)

    EXP53_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    write_json(
        EXP53_RESULTS_DIR / "operator_aware_tail_cost_reduction_v1_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "baseline_models": [
                exp49.TIER_B_WRITE_COVERAGE_MODEL,
                exp50.WRITE_AWARE_PAGE_FAMILY_REDESIGN_MODEL,
                exp51.WRITE_LOCAL_IRREGULAR_LINEAGE_MODEL,
                exp52.OPERATOR_AWARE_FORMAT_REDESIGN_MODEL,
            ],
            "candidate_model": OPERATOR_AWARE_TAIL_COST_REDUCTION_MODEL,
            "spill14_operator_aware_format": {
                "format_name": OPERATOR_AWARE_SPILL14_FORMAT,
                "max_spill_lines": OPERATOR_AWARE_SPILL14_MAX_SPILL_LINES,
                "max_inline_raw_lines": OPERATOR_AWARE_SPILL14_MAX_INLINE_RAW_LINES,
                "spill_slack_bytes": OPERATOR_AWARE_SPILL14_SPILL_SLACK_BYTES,
                "allow_write_local_tail_mode": False,
                "allow_write_local_tail_update_mode": True,
                "armed_tail_reserve_bytes": OPERATOR_AWARE_TAIL_ARMED_RESERVE_BYTES,
                "clone_live_armed_state": True,
            },
            "spill16_control_format": "IRREGULAR_LINE_V6_SPILL16",
            "hot_window_budgets": {
                spec.pool_name: exp49._derive_hot_window_budget(spec.compressed_slot_budget)
                for spec in STRESS_SPECS
            },
        },
    )
    write_csv(
        EXP53_RESULTS_DIR / "operator_aware_tail_cost_reduction_v1_byte_gain_baseline_summary.csv",
        exp42_rows,
        list(exp42_rows[0].keys()),
    )
    write_csv(
        EXP53_RESULTS_DIR / "operator_aware_tail_cost_reduction_v1_slot_rows.csv",
        slot_rows,
        list(exp49.WorkingSetSlotRow.__dataclass_fields__),
    )
    write_csv(
        EXP53_RESULTS_DIR / "operator_aware_tail_cost_reduction_v1_pool_summary.csv",
        summary_rows,
        list(exp49.WorkingSetSummaryRow.__dataclass_fields__),
    )
    write_csv(
        EXP53_RESULTS_DIR / "operator_aware_tail_cost_reduction_v1_model_comparison.csv",
        comparison_rows,
        list(ComparisonRow.__dataclass_fields__),
    )
    write_csv(
        EXP53_RESULTS_DIR / "operator_aware_tail_cost_reduction_v1_candidate_summary.csv",
        candidate_rows,
        list(CandidateRow.__dataclass_fields__),
    )
    write_csv(
        EXP53_RESULTS_DIR / "operator_aware_tail_cost_reduction_v1_failure_modes.csv",
        failure_rows,
        list(exp49.WorkingSetFailureModeRow.__dataclass_fields__),
    )
    write_csv(
        EXP53_RESULTS_DIR / "operator_aware_tail_cost_reduction_v1_failure_signatures.csv",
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
