from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from simulator.operators.word64 import (
    CompareAndSwapWordQuery,
    EqualityFirstMatchQuery,
    PointWriteWordQuery,
    PointIncrementWordQuery,
    PointReadWordQuery,
    TierBRmwPreview,
    build_update_execution,
    execute_irregular_line_v3_tier_b_equality_first_match,
    execute_irregular_line_v3_tier_b_fused_write_commit,
    execute_irregular_line_v3_tier_b_point_read_word,
    execute_irregular_line_v3_tier_b_write_preview,
    execute_structured_delta_v3_tier_b_equality_first_match,
    execute_structured_delta_v3_tier_b_fused_write_commit,
    execute_structured_delta_v3_tier_b_point_read_word,
    execute_structured_delta_v3_tier_b_write_preview,
)
from simulator.page_formats.irregular_line_v3 import IrregularLineV3Page
from simulator.page_formats.raw import RawFormat
from simulator.page_formats.structured_delta_v3 import StructuredDeltaV3Page

from . import backing_direct_update_v1 as exp44
from . import backing_compressed_working_set_v1 as exp43
from . import controller_deployment_v1 as exp30
from . import irregular_boundary_v3 as exp29
from . import stack_broader_v3 as exp28
from . import stack_frontier_interface_v1 as exp42
from . import tier_b_fused_decode_op_v1 as exp46
from . import tier_b_rmw_preview_v1 as exp47
from . import tier_b_write_fused_commit_v1 as exp48
from .common import read_csv, write_csv, write_json
from .operator_probes import words_from_page
from .residency_policy import PagePoolSlot, _repack_cost, _timeline_rle, _workload_support_label


REPORT_DATE = "2026-03-27"
EXP49_RESULTS_DIR = Path("results/exp49_tier_b_write_coverage_v1")
EXPERIMENT_DIR = Path("experiments/exp49_tier_b_write_coverage_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-27.md"
RESULTS_REPORT_PATH = EXP49_RESULTS_DIR / "tier_b_write_coverage_v1_report.md"
EXP42_POOL_SUMMARY_PATH = (
    Path("results/exp42_stack_frontier_interface_v1/stack_frontier_interface_v1_pool_summary.csv")
)

CURRENT_BYTE_GAIN_MODEL = exp42.BYTE_GAIN_ADMISSION_V1
EXP43_WORKING_SET_MODEL = exp43.BACKING_WORKING_SET_MODEL
EXP44_DIRECT_UPDATE_MODEL = exp44.BACKING_DIRECT_UPDATE_MODEL
EXP46_TIER_B_MODEL = exp46.TIER_B_FUSED_DECODE_OP_MODEL
TIER_B_WRITE_COVERAGE_MODEL = "TIER_B_WRITE_COVERAGE_V1"

RAW_STACK = exp30.RAW_STACK
GUARDED_V6_STACK = exp30.GUARDED_V6_STACK
SPLIT_V7_STACK = exp30.SPLIT_V7_STACK
GUARDED_V7_STACK = exp30.GUARDED_V7_STACK
STACK_NAMES = exp30.STACK_NAMES
DEFAULT_BROADER_RUNS = exp30.DEFAULT_BROADER_RUNS
STRESS_SPECS = exp30.STRESS_SPECS


@dataclass
class CostOutcome:
    success: bool
    bytes_touched_proxy: int
    metadata_access_bytes_proxy: int
    decode_work_proxy: int
    write_amplification_proxy: int


@dataclass
class BackingUpdateOutcome:
    success: bool
    preview: object | None
    execution: object | None
    path: str
    used_tier_b_write_fused: bool = False
    note: str = ""


@dataclass
class WorkingSetPageState:
    slot_id: str
    raw_size_bytes: int
    backing_format: str
    backing_page: object
    routed_family_label: str
    routed_format_name: str
    next_step_index: int = 0
    last_access_tick: int = -1
    hot_page: object | None = None
    hot_dirty: bool = False
    hot_last_access_tick: int = -1
    ever_backed_compressed: bool = False
    current_hot_streak_length: int = 0
    hot_streak_lengths: list[int] = field(default_factory=list)
    compressed_access_count: int = 0
    compressed_write_count: int = 0
    hot_access_count: int = 0
    hot_write_count: int = 0
    tier_b_hit_count: int = 0
    tier_b_write_fused_hit_count: int = 0
    read_total: int = 0
    read_correct: int = 0
    write_total: int = 0
    write_correct: int = 0
    hot_materialization_count: int = 0
    hot_materialization_rejection_count: int = 0
    hot_materialization_after_backing_fail_count: int = 0
    backing_update_attempt_count: int = 0
    backing_update_success_count: int = 0
    backing_direct_success_count: int = 0
    backing_recompress_success_count: int = 0
    backing_update_fallback_count: int = 0
    demotion_attempt_count: int = 0
    successful_demotion_recompress_count: int = 0
    controller_eviction_count: int = 0
    format_promotion_count: int = 0
    raw_transition_count: int = 0
    first_controller_eviction_access: int = 0
    first_backing_update_fallback_access: int = 0
    first_format_promotion_access: int = 0
    cumulative_bytes_touched_proxy: int = 0
    cumulative_metadata_access_bytes_proxy: int = 0
    cumulative_decode_work_proxy: int = 0
    cumulative_write_amplification_proxy: int = 0


@dataclass
class WorkingSetSlotRow:
    pool_name: str
    model_name: str
    stack_name: str
    slot_id: str
    page_id: str
    probe_family_label: str
    source_kind: str
    profile_label: str
    pattern_label: str
    routed_family_label: str
    routed_format_name: str
    target_operation_count: int
    exact_correct: bool
    compressed_access_count: int
    compressed_write_count: int
    hot_access_count: int
    hot_write_count: int
    fraction_accesses_served_while_compressed: float
    fraction_accesses_served_from_hot_window: float
    tier_b_hit_count: int
    tier_b_hit_rate: float
    tier_b_write_fused_hit_count: int
    tier_b_write_fused_hit_rate: float
    hot_materialization_count: int
    hot_materialization_rejection_count: int
    hot_materialization_after_backing_fail_count: int
    admission_success_rate: float
    backing_update_attempt_count: int
    backing_update_success_count: int
    backing_direct_success_count: int
    backing_recompress_success_count: int
    backing_update_fallback_count: int
    backing_update_success_rate: float
    backing_direct_success_rate: float
    backing_recompress_success_rate: float
    demotion_attempt_count: int
    successful_demotion_recompress_count: int
    recompress_success_rate: float
    hot_window_demotion_count: int
    hot_window_demotion_rate: float
    controller_eviction_count: int
    format_promotion_count: int
    raw_transition_count: int
    average_hot_window_streak_length: float
    longest_hot_window_streak: int
    first_controller_eviction_access: int
    first_backing_update_fallback_access: int
    first_format_promotion_access: int
    final_backing_format_name: str
    hot_copy_active_at_end: bool
    cumulative_bytes_touched_proxy: int
    cumulative_metadata_access_bytes_proxy: int
    cumulative_decode_work_proxy: int
    cumulative_write_amplification_proxy: int
    note: str


@dataclass
class WorkingSetSummaryRow:
    pool_name: str
    model_name: str
    stack_name: str
    page_slot_count: int
    compressed_slot_budget_reference: int
    hot_window_budget: int
    global_access_count: int
    total_reads: int
    total_writes: int
    read_correct_fraction: float
    write_correct_fraction: float
    exact_correct: bool
    average_compressed_backing_page_count_over_time: float
    average_compressed_backing_fraction_over_time: float
    compressed_backing_page_count_timeline_rle: str
    average_hot_window_page_count_over_time: float
    average_hot_window_page_fraction_over_time: float
    hot_window_page_count_timeline_rle: str
    fraction_accesses_served_while_compressed: float
    fraction_accesses_served_from_hot_window: float
    tier_b_hit_count: int
    tier_b_hit_rate: float
    tier_b_write_fused_hit_count: int
    tier_b_write_fused_hit_rate: float
    average_compressed_backing_accesses_per_page: float
    average_hot_window_streak_length: float
    hot_materialization_count: int
    admission_rejection_count: int
    admission_rejection_rate: float
    hot_materialization_after_backing_fail_count: int
    backing_update_attempt_count: int
    backing_update_success_count: int
    backing_direct_success_count: int
    backing_recompress_success_count: int
    backing_update_fallback_count: int
    backing_update_success_rate: float
    backing_direct_success_rate: float
    backing_recompress_success_rate: float
    demotion_attempt_count: int
    successful_demotion_recompress_count: int
    recompress_success_rate: float
    hot_window_demotion_count: int
    hot_window_demotion_rate: float
    controller_eviction_count: int
    controller_eviction_rate: float
    format_promotion_count: int
    format_promotion_rate: float
    raw_transition_count: int
    raw_transition_rate: float
    cumulative_bytes_touched_proxy: int
    cumulative_metadata_access_bytes_proxy: int
    cumulative_decode_work_proxy: int
    cumulative_write_amplification_proxy: int
    time_weighted_average_compressed_backing_bytes_resident: float
    time_weighted_average_total_bytes_resident: float
    time_weighted_average_hot_window_bytes_resident: float
    effective_capacity_multiplier: float
    long_enough_to_matter: bool
    supports_original_ram_idea: str
    ranking_within_pool: int
    note: str


@dataclass
class WorkingSetComparisonRow:
    pool_name: str
    exp42_guarded_v6_capacity_multiplier: float
    exp42_guarded_v7_capacity_multiplier: float
    exp43_guarded_v6_capacity_multiplier: float
    exp43_guarded_v7_capacity_multiplier: float
    exp44_guarded_v6_capacity_multiplier: float
    exp44_guarded_v7_capacity_multiplier: float
    exp46_guarded_v6_capacity_multiplier: float
    exp46_guarded_v7_capacity_multiplier: float
    exp47_guarded_v6_capacity_multiplier: float
    exp47_guarded_v7_capacity_multiplier: float
    exp48_guarded_v6_capacity_multiplier: float
    exp48_guarded_v7_capacity_multiplier: float
    exp49_guarded_v6_capacity_multiplier: float
    exp49_guarded_v7_capacity_multiplier: float
    exp49_guarded_v7_minus_exp42_guarded_v7: float
    exp49_guarded_v7_minus_exp43_guarded_v7: float
    exp49_guarded_v7_minus_exp44_guarded_v7: float
    exp49_guarded_v7_minus_exp46_guarded_v7: float
    exp49_guarded_v7_minus_exp47_guarded_v7: float
    exp49_guarded_v7_minus_exp48_guarded_v7: float
    exp49_guarded_v7_minus_exp49_guarded_v6: float
    exp46_guarded_v7_fraction_accesses_served_while_compressed: float
    exp47_guarded_v7_fraction_accesses_served_while_compressed: float
    exp48_guarded_v7_fraction_accesses_served_while_compressed: float
    exp49_guarded_v7_fraction_accesses_served_while_compressed: float
    exp46_guarded_v7_tier_b_hit_rate: float
    exp47_guarded_v7_tier_b_hit_rate: float
    exp48_guarded_v7_tier_b_hit_rate: float
    exp49_guarded_v7_tier_b_hit_rate: float
    exp46_guarded_v7_tier_b_write_fused_hit_rate: float
    exp47_guarded_v7_tier_b_rmw_preview_hit_rate: float
    exp48_guarded_v7_tier_b_write_fused_hit_rate: float
    exp49_guarded_v7_tier_b_write_fused_hit_rate: float
    exp46_guarded_v7_hot_materialization_count: int
    exp47_guarded_v7_hot_materialization_count: int
    exp48_guarded_v7_hot_materialization_count: int
    exp49_guarded_v7_hot_materialization_count: int
    exp46_guarded_v7_hot_window_demotion_rate: float
    exp47_guarded_v7_hot_window_demotion_rate: float
    exp48_guarded_v7_hot_window_demotion_rate: float
    exp49_guarded_v7_hot_window_demotion_rate: float
    exp46_guarded_v7_bytes_touched_proxy: int
    exp47_guarded_v7_bytes_touched_proxy: int
    exp48_guarded_v7_bytes_touched_proxy: int
    exp49_guarded_v7_bytes_touched_proxy: int
    exp49_guarded_v7_backing_update_success_rate: float
    exp49_guarded_v7_backing_direct_success_rate: float
    exp49_guarded_v7_backing_recompress_success_rate: float
    exp49_guarded_v7_format_promotion_rate: float
    best_guarded_v7_model: str
    note: str


@dataclass
class WorkingSetCandidateRow:
    model_name: str
    exact_correct_all_pools: bool
    no_new_spill16_promotion_regression: bool
    spill16_pool_count_match_or_beat_exp48: int
    spill16_pool_count_lower_bytes_touched_than_exp48: int
    spill16_pool_count_match_or_beat_exp46: int
    spill16_pool_count_lower_bytes_touched_than_exp46: int
    spill16_pool_count_lower_bytes_touched_than_exp47: int
    spill16_same_policy_positive_count: int
    min_spill16_delta_vs_exp48: float
    max_spill16_delta_vs_exp48: float
    min_spill16_bytes_delta_vs_exp48: int
    max_spill16_bytes_delta_vs_exp48: int
    min_spill16_delta_vs_exp46: float
    max_spill16_delta_vs_exp46: float
    min_spill16_bytes_delta_vs_exp46: int
    max_spill16_bytes_delta_vs_exp46: int
    min_spill16_bytes_delta_vs_exp47: int
    max_spill16_bytes_delta_vs_exp47: int
    min_same_model_guarded_v7_minus_guarded_v6: float
    max_same_model_guarded_v7_minus_guarded_v6: float
    average_spill16_tier_b_hit_rate: float
    average_spill16_tier_b_write_fused_hit_rate: float
    next_missing_idea: str
    verdict: str
    note: str


@dataclass
class WorkingSetFailureModeRow:
    pool_name: str
    model_name: str
    stack_name: str
    slot_id: str
    page_id: str
    source_kind: str
    profile_label: str
    pattern_label: str
    failure_kind: str
    failure_count: int
    first_failure_access: int
    routed_format_name: str
    note: str


def _round_fraction(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round(numerator / denominator, 3)


def _average(values: list[int | float]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 3)


def _derive_hot_window_budget(compressed_slot_budget: int) -> int:
    return max(4, compressed_slot_budget // 4)


def _coerce_float(value: str) -> float:
    return round(float(value), 3)


def _backing_is_compressed(state: WorkingSetPageState) -> bool:
    return state.backing_format != "RAW" and not getattr(state.backing_page, "is_promoted", False)


def _hot_copy_active(state: WorkingSetPageState) -> bool:
    return state.hot_page is not None


def _backing_stored_size(state: WorkingSetPageState) -> int:
    return state.backing_page.stats().stored_size


def _backing_metadata_bytes(state: WorkingSetPageState) -> int:
    return state.backing_page.stats().metadata_bytes


def _finalize_hot_streak(state: WorkingSetPageState) -> None:
    if state.current_hot_streak_length > 0:
        state.hot_streak_lengths.append(state.current_hot_streak_length)
        state.current_hot_streak_length = 0


def _record_costs(state: WorkingSetPageState, outcome: CostOutcome) -> None:
    state.cumulative_bytes_touched_proxy += outcome.bytes_touched_proxy
    state.cumulative_metadata_access_bytes_proxy += outcome.metadata_access_bytes_proxy
    state.cumulative_decode_work_proxy += outcome.decode_work_proxy
    state.cumulative_write_amplification_proxy += outcome.write_amplification_proxy


def _build_initial_state(
    slot: PagePoolSlot,
    *,
    guarded_predictions: dict[str, str],
    stack_name: str,
) -> WorkingSetPageState:
    start = exp29._build_stack_start_state(slot.fixture, guarded_predictions, stack_name)
    if stack_name == RAW_STACK or start.routed_format_name == "RAW" or not start.started_compressed:
        backing_format = "RAW"
        backing_page = RawFormat().compress(slot.fixture.sample_bytes)
        ever_backed_compressed = False
    else:
        backing_format = start.current_format
        backing_page = start.page
        ever_backed_compressed = True
    return WorkingSetPageState(
        slot_id=slot.slot_id,
        raw_size_bytes=len(slot.fixture.sample_bytes),
        backing_format=backing_format,
        backing_page=backing_page,
        routed_family_label=start.routed_family_label,
        routed_format_name=start.routed_format_name,
        ever_backed_compressed=ever_backed_compressed,
    )


def _execution_cost(execution: object) -> CostOutcome:
    return CostOutcome(
        True,
        execution.bytes_touched_proxy,
        execution.metadata_access_bytes_proxy,
        execution.decode_work_proxy,
        execution.write_amplification_proxy,
    )


def _execute_read_with_tier_b(
    current_format: str,
    current_page: object,
    query: object,
) -> tuple[object, bool]:
    if isinstance(query, EqualityFirstMatchQuery):
        if isinstance(current_page, StructuredDeltaV3Page):
            return execute_structured_delta_v3_tier_b_equality_first_match(current_page, query), True
        if isinstance(current_page, IrregularLineV3Page):
            return execute_irregular_line_v3_tier_b_equality_first_match(current_page, query), True
    if isinstance(query, PointReadWordQuery):
        if isinstance(current_page, StructuredDeltaV3Page):
            return execute_structured_delta_v3_tier_b_point_read_word(current_page, query), True
        if isinstance(current_page, IrregularLineV3Page):
            return execute_irregular_line_v3_tier_b_point_read_word(current_page, query), True
    return exp29.exp23._execute_read(current_format, current_page, query), False


def _is_tier_b_write_query(query: object) -> bool:
    return isinstance(query, (PointWriteWordQuery, PointIncrementWordQuery, CompareAndSwapWordQuery))


def _execute_write_preview_with_tier_b(
    current_page: object,
    query: object,
) -> tuple[TierBRmwPreview | None, bool]:
    if not _is_tier_b_write_query(query):
        return None, False
    if isinstance(current_page, StructuredDeltaV3Page):
        return execute_structured_delta_v3_tier_b_write_preview(current_page, query), True
    if isinstance(current_page, IrregularLineV3Page):
        return execute_irregular_line_v3_tier_b_write_preview(current_page, query), True
    return None, False


def _build_tier_b_noop_update_execution(
    query: PointWriteWordQuery | PointIncrementWordQuery | CompareAndSwapWordQuery,
    preview_outcome: TierBRmwPreview,
):
    return build_update_execution(
        query=query,
        preview=preview_outcome.preview,
        bytes_touched_proxy=preview_outcome.bytes_touched_proxy,
        metadata_access_bytes_proxy=preview_outcome.metadata_access_bytes_proxy,
        decode_work_proxy=preview_outcome.decode_work_proxy,
        write_amplification_proxy=0,
    )


def _execute_write_fused_commit_with_tier_b(
    current_page: object,
    query: PointWriteWordQuery | PointIncrementWordQuery | CompareAndSwapWordQuery,
    preview_outcome: TierBRmwPreview,
) -> tuple[object | None, object | None, bool]:
    if isinstance(current_page, StructuredDeltaV3Page):
        execution, next_page = execute_structured_delta_v3_tier_b_fused_write_commit(
            current_page,
            query,
            preview_outcome,
        )
        return execution, next_page, execution is not None
    if isinstance(current_page, IrregularLineV3Page):
        execution, next_page = execute_irregular_line_v3_tier_b_fused_write_commit(
            current_page,
            query,
            preview_outcome,
        )
        return execution, next_page, execution is not None
    return None, None, False


def _try_update_compressed_backing(
    state: WorkingSetPageState,
    *,
    query: object,
    access_index: int,
    preview_outcome: TierBRmwPreview | None = None,
) -> BackingUpdateOutcome:
    if not _backing_is_compressed(state):
        return BackingUpdateOutcome(False, None, None, "", note="Backing is already RAW.")

    state.backing_update_attempt_count += 1
    current_bytes = state.backing_page.decompress()
    cloned_format, cloned_page, started_compressed, note = exp29._compress_underlying_format(
        state.backing_format,
        current_bytes,
    )
    if not started_compressed or cloned_format == "RAW":
        state.backing_update_fallback_count += 1
        if state.first_backing_update_fallback_access == 0:
            state.first_backing_update_fallback_access = access_index
        return BackingUpdateOutcome(
            False,
            None,
            None,
            "REBUILD_FAILED",
            note=note or "Failed to rebuild the current compressed backing state.",
        )

    if preview_outcome is not None and preview_outcome.preview.changed and _is_tier_b_write_query(query):
        fused_execution, fused_page, used_fused_commit = _execute_write_fused_commit_with_tier_b(
            cloned_page,
            query,
            preview_outcome,
        )
        if used_fused_commit and fused_execution is not None and fused_page is not None:
            state.backing_format = cloned_format
            state.backing_page = fused_page
            state.ever_backed_compressed = True
            state.backing_update_success_count += 1
            state.backing_direct_success_count += 1
            return BackingUpdateOutcome(
                True,
                preview_outcome.preview,
                fused_execution,
                "DIRECT_COMPRESSED",
                used_tier_b_write_fused=True,
            )

    preview, execution, path = exp29.exp23._execute_actual_update(cloned_format, cloned_page, query)
    remained_compressed = not getattr(cloned_page, "is_promoted", False)
    if remained_compressed and path in {"DIRECT_COMPRESSED", "FULL_RECOMPRESS"}:
        state.backing_format = cloned_format
        state.backing_page = cloned_page
        state.ever_backed_compressed = True
        state.backing_update_success_count += 1
        if path == "DIRECT_COMPRESSED":
            state.backing_direct_success_count += 1
        else:
            state.backing_recompress_success_count += 1
        return BackingUpdateOutcome(True, preview, execution, path)

    state.backing_update_fallback_count += 1
    if state.first_backing_update_fallback_access == 0:
        state.first_backing_update_fallback_access = access_index
    return BackingUpdateOutcome(
        False,
        preview,
        execution,
        path,
        note="Compressed backing update would stop being a safe bounded compressed path.",
    )


def _materialize_hot_copy(state: WorkingSetPageState) -> CostOutcome:
    if _hot_copy_active(state):
        return CostOutcome(False, 0, 0, 0, 0)
    if state.routed_format_name == "RAW":
        state.hot_materialization_rejection_count += 1
        return CostOutcome(False, 0, 0, 0, 0)

    current_bytes = state.backing_page.decompress()
    was_compressed_backing = _backing_is_compressed(state)
    state.hot_page = RawFormat().compress(current_bytes)
    state.hot_dirty = False
    state.hot_materialization_count += 1
    return CostOutcome(
        True,
        _backing_stored_size(state) + len(current_bytes),
        _backing_metadata_bytes(state) if was_compressed_backing else 0,
        len(words_from_page(current_bytes)) if was_compressed_backing else 0,
        len(current_bytes),
    )


def _demote_hot_copy(
    state: WorkingSetPageState,
    *,
    reason: str,
    access_index: int,
) -> CostOutcome:
    if not _hot_copy_active(state):
        return CostOutcome(False, 0, 0, 0, 0)

    current_bytes = state.hot_page.decompress()
    was_compressed_backing = _backing_is_compressed(state)
    previous_backing_bytes = _backing_stored_size(state)
    previous_backing_meta = _backing_metadata_bytes(state) if was_compressed_backing else 0
    previous_decode_work = len(words_from_page(current_bytes)) if was_compressed_backing else 0
    bytes_touched = 0
    metadata_bytes = 0
    decode_work = 0
    write_amp = 0

    if reason == "hot_window_eviction":
        state.controller_eviction_count += 1
        if state.first_controller_eviction_access == 0:
            state.first_controller_eviction_access = access_index

    if state.hot_dirty:
        if state.routed_format_name != "RAW":
            state.demotion_attempt_count += 1
            next_format, next_page, started_compressed, _note = exp29._compress_underlying_format(
                state.routed_format_name,
                current_bytes,
            )
            if started_compressed and next_format != "RAW":
                repack_bytes, repack_meta, repack_decode, repack_write_amp = _repack_cost(
                    current_bytes,
                    next_page,
                )
                state.backing_format = next_format
                state.backing_page = next_page
                state.successful_demotion_recompress_count += 1
                state.ever_backed_compressed = True
                bytes_touched += repack_bytes
                metadata_bytes += repack_meta
                decode_work += repack_decode
                write_amp += repack_write_amp
            else:
                state.backing_format = "RAW"
                state.backing_page = RawFormat().compress(current_bytes)
                state.raw_transition_count += 1
                if was_compressed_backing:
                    state.format_promotion_count += 1
                    if state.first_format_promotion_access == 0:
                        state.first_format_promotion_access = access_index
                bytes_touched += previous_backing_bytes + len(current_bytes)
                metadata_bytes += previous_backing_meta
                decode_work += previous_decode_work
                write_amp += len(current_bytes)
        else:
            state.backing_format = "RAW"
            state.backing_page = RawFormat().compress(current_bytes)
            bytes_touched += previous_backing_bytes + len(current_bytes)
            metadata_bytes += previous_backing_meta
            decode_work += previous_decode_work
            write_amp += len(current_bytes)

    _finalize_hot_streak(state)
    state.hot_page = None
    state.hot_dirty = False
    state.hot_last_access_tick = -1
    return CostOutcome(True, bytes_touched, metadata_bytes, decode_work, write_amp)


def _enforce_hot_window_budget(
    states: dict[str, WorkingSetPageState],
    *,
    hot_window_budget: int,
    current_slot_id: str,
    access_index: int,
) -> CostOutcome:
    total_bytes = 0
    total_meta = 0
    total_decode = 0
    total_write_amp = 0
    while sum(1 for state in states.values() if _hot_copy_active(state)) > hot_window_budget:
        candidate_ids = [
            slot_id
            for slot_id, state in states.items()
            if slot_id != current_slot_id and _hot_copy_active(state)
        ]
        if not candidate_ids:
            break
        evict_slot_id = min(
            candidate_ids,
            key=lambda slot_id: (
                states[slot_id].hot_last_access_tick,
                slot_id,
            ),
        )
        outcome = _demote_hot_copy(
            states[evict_slot_id],
            reason="hot_window_eviction",
            access_index=access_index,
        )
        _record_costs(states[evict_slot_id], outcome)
        total_bytes += outcome.bytes_touched_proxy
        total_meta += outcome.metadata_access_bytes_proxy
        total_decode += outcome.decode_work_proxy
        total_write_amp += outcome.write_amplification_proxy
    return CostOutcome(True, total_bytes, total_meta, total_decode, total_write_amp)


def _simulate_backing_pool(
    *,
    pool_name: str,
    stack_name: str,
    slots: list[PagePoolSlot],
    access_schedule: list[str],
    hot_window_budget: int,
    compressed_slot_budget_reference: int,
    guarded_predictions: dict[str, str],
) -> tuple[list[WorkingSetSlotRow], WorkingSetSummaryRow]:
    slot_by_id = {slot.slot_id: slot for slot in slots}
    states = {
        slot.slot_id: _build_initial_state(slot, guarded_predictions=guarded_predictions, stack_name=stack_name)
        for slot in slots
    }
    raw_pool_bytes = sum(len(slot.fixture.sample_bytes) for slot in slots)
    total_reads = 0
    total_writes = 0
    read_correct = 0
    write_correct = 0
    cumulative_bytes = 0
    cumulative_metadata = 0
    cumulative_decode = 0
    cumulative_write_amp = 0
    compressed_backing_page_timeline: list[int] = []
    hot_window_page_timeline: list[int] = []
    compressed_backing_bytes_timeline: list[int] = []
    hot_window_bytes_timeline: list[int] = []
    resident_bytes_timeline: list[int] = []

    for access_index, slot_id in enumerate(access_schedule, start=1):
        slot = slot_by_id[slot_id]
        state = states[slot_id]
        query, truth_digest, truth_page_bytes_after_step = slot.canonical_steps[state.next_step_index]
        state.next_step_index += 1

        is_read = exp30._is_read_query(query)
        served_from = "raw_backing"
        current_format = "RAW"
        current_page = state.backing_page
        backing_update_outcome: BackingUpdateOutcome | None = None
        prepared_write_preview = None
        prepared_write_execution = None

        if _hot_copy_active(state):
            served_from = "hot_window"
            current_page = state.hot_page
        elif _backing_is_compressed(state) and is_read:
            served_from = "compressed_backing"
            current_format = state.backing_format
            current_page = state.backing_page
        elif _backing_is_compressed(state) and not is_read:
            write_preview_outcome, used_write_preview = _execute_write_preview_with_tier_b(
                state.backing_page,
                query,
            )
            if used_write_preview and not write_preview_outcome.preview.changed:
                served_from = "compressed_backing"
                current_format = state.backing_format
                current_page = state.backing_page
                prepared_write_preview = write_preview_outcome.preview
                prepared_write_execution = _build_tier_b_noop_update_execution(query, write_preview_outcome)
                state.tier_b_hit_count += 1
            else:
                backing_update_outcome = _try_update_compressed_backing(
                    state,
                    query=query,
                    access_index=access_index,
                    preview_outcome=write_preview_outcome if used_write_preview else None,
                )
                if backing_update_outcome.success:
                    served_from = "compressed_backing"
                    current_format = state.backing_format
                    current_page = state.backing_page
                    if backing_update_outcome.used_tier_b_write_fused:
                        state.tier_b_hit_count += 1
                        state.tier_b_write_fused_hit_count += 1
                else:
                    if backing_update_outcome.execution is not None:
                        failed_attempt_cost = _execution_cost(backing_update_outcome.execution)
                        _record_costs(state, failed_attempt_cost)
                        cumulative_bytes += failed_attempt_cost.bytes_touched_proxy
                        cumulative_metadata += failed_attempt_cost.metadata_access_bytes_proxy
                        cumulative_decode += failed_attempt_cost.decode_work_proxy
                        cumulative_write_amp += failed_attempt_cost.write_amplification_proxy
                    materialize_outcome = _materialize_hot_copy(state)
                    if materialize_outcome.success:
                        state.hot_materialization_after_backing_fail_count += 1
                    _record_costs(state, materialize_outcome)
                    cumulative_bytes += materialize_outcome.bytes_touched_proxy
                    cumulative_metadata += materialize_outcome.metadata_access_bytes_proxy
                    cumulative_decode += materialize_outcome.decode_work_proxy
                    cumulative_write_amp += materialize_outcome.write_amplification_proxy
                    if _hot_copy_active(state):
                        served_from = "hot_window"
                        current_page = state.hot_page
                    else:
                        current_page = state.backing_page
        elif not is_read and state.routed_format_name != "RAW":
            materialize_outcome = _materialize_hot_copy(state)
            _record_costs(state, materialize_outcome)
            cumulative_bytes += materialize_outcome.bytes_touched_proxy
            cumulative_metadata += materialize_outcome.metadata_access_bytes_proxy
            cumulative_decode += materialize_outcome.decode_work_proxy
            cumulative_write_amp += materialize_outcome.write_amplification_proxy
            if _hot_copy_active(state):
                served_from = "hot_window"
                current_page = state.hot_page
            else:
                current_page = state.backing_page

        if is_read:
            total_reads += 1
            state.read_total += 1
            execution, used_tier_b = _execute_read_with_tier_b(current_format, current_page, query)
            correct = execution.result_digest == truth_digest
            if correct:
                read_correct += 1
                state.read_correct += 1
            bytes_touched = execution.bytes_touched_proxy
            metadata_bytes = execution.metadata_access_bytes_proxy
            decode_work = execution.decode_work_proxy
            write_amp = 0
            if served_from == "compressed_backing":
                state.compressed_access_count += 1
                if used_tier_b:
                    state.tier_b_hit_count += 1
            elif served_from == "hot_window":
                state.hot_access_count += 1
                state.current_hot_streak_length += 1
        else:
            total_writes += 1
            state.write_total += 1
            if prepared_write_execution is not None:
                preview = prepared_write_preview
                execution = prepared_write_execution
            elif backing_update_outcome is not None and backing_update_outcome.success:
                preview = backing_update_outcome.preview
                execution = backing_update_outcome.execution
            else:
                preview, execution, _path = exp29.exp23._execute_actual_update(current_format, current_page, query)
            correct = execution.result_digest == truth_digest and preview.updated_page_bytes == truth_page_bytes_after_step
            if correct:
                write_correct += 1
                state.write_correct += 1
            bytes_touched = execution.bytes_touched_proxy
            metadata_bytes = execution.metadata_access_bytes_proxy
            decode_work = execution.decode_work_proxy
            write_amp = execution.write_amplification_proxy
            if served_from == "compressed_backing":
                state.compressed_access_count += 1
                state.compressed_write_count += 1
            elif served_from == "hot_window":
                state.hot_access_count += 1
                state.hot_write_count += 1
                state.hot_dirty = True
                state.current_hot_streak_length += 1

        state.last_access_tick = access_index
        if served_from == "hot_window":
            state.hot_last_access_tick = access_index
        cumulative_bytes += bytes_touched
        cumulative_metadata += metadata_bytes
        cumulative_decode += decode_work
        cumulative_write_amp += write_amp
        state.cumulative_bytes_touched_proxy += bytes_touched
        state.cumulative_metadata_access_bytes_proxy += metadata_bytes
        state.cumulative_decode_work_proxy += decode_work
        state.cumulative_write_amplification_proxy += write_amp

        eviction_outcome = _enforce_hot_window_budget(
            states,
            hot_window_budget=hot_window_budget,
            current_slot_id=slot_id,
            access_index=access_index,
        )
        cumulative_bytes += eviction_outcome.bytes_touched_proxy
        cumulative_metadata += eviction_outcome.metadata_access_bytes_proxy
        cumulative_decode += eviction_outcome.decode_work_proxy
        cumulative_write_amp += eviction_outcome.write_amplification_proxy

        compressed_backing_page_timeline.append(sum(1 for item in states.values() if _backing_is_compressed(item)))
        hot_window_page_timeline.append(sum(1 for item in states.values() if _hot_copy_active(item)))
        compressed_backing_bytes_timeline.append(
            sum(_backing_stored_size(item) for item in states.values() if _backing_is_compressed(item))
        )
        hot_window_bytes_timeline.append(sum(item.raw_size_bytes for item in states.values() if _hot_copy_active(item)))
        resident_bytes_timeline.append(
            sum(_backing_stored_size(item) for item in states.values())
            + sum(item.raw_size_bytes for item in states.values() if _hot_copy_active(item))
        )

    slot_rows: list[WorkingSetSlotRow] = []
    for slot in slots:
        state = states[slot.slot_id]
        _finalize_hot_streak(state)
        exact_correct = state.read_correct == state.read_total and state.write_correct == state.write_total
        hot_total_accesses = state.hot_access_count
        slot_rows.append(
            WorkingSetSlotRow(
                pool_name=pool_name,
                model_name=TIER_B_WRITE_COVERAGE_MODEL,
                stack_name=stack_name,
                slot_id=slot.slot_id,
                page_id=slot.fixture.page_id,
                probe_family_label=slot.probe_family_label,
                source_kind=slot.fixture.source_kind,
                profile_label=slot.fixture.profile_label,
                pattern_label=slot.pattern_label,
                routed_family_label=state.routed_family_label,
                routed_format_name=state.routed_format_name,
                target_operation_count=slot.target_operation_count,
                exact_correct=exact_correct,
                compressed_access_count=state.compressed_access_count,
                compressed_write_count=state.compressed_write_count,
                hot_access_count=hot_total_accesses,
                hot_write_count=state.hot_write_count,
                fraction_accesses_served_while_compressed=_round_fraction(
                    state.compressed_access_count,
                    slot.target_operation_count,
                ),
                fraction_accesses_served_from_hot_window=_round_fraction(
                    hot_total_accesses,
                    slot.target_operation_count,
                ),
                tier_b_hit_count=state.tier_b_hit_count,
                tier_b_hit_rate=_round_fraction(
                    state.tier_b_hit_count,
                    slot.target_operation_count,
                ),
                tier_b_write_fused_hit_count=state.tier_b_write_fused_hit_count,
                tier_b_write_fused_hit_rate=_round_fraction(
                    state.tier_b_write_fused_hit_count,
                    slot.target_operation_count,
                ),
                hot_materialization_count=state.hot_materialization_count,
                hot_materialization_rejection_count=state.hot_materialization_rejection_count,
                hot_materialization_after_backing_fail_count=state.hot_materialization_after_backing_fail_count,
                admission_success_rate=_round_fraction(
                    state.hot_materialization_count,
                    max(state.hot_materialization_count + state.hot_materialization_rejection_count, 1),
                ),
                backing_update_attempt_count=state.backing_update_attempt_count,
                backing_update_success_count=state.backing_update_success_count,
                backing_direct_success_count=state.backing_direct_success_count,
                backing_recompress_success_count=state.backing_recompress_success_count,
                backing_update_fallback_count=state.backing_update_fallback_count,
                backing_update_success_rate=_round_fraction(
                    state.backing_update_success_count,
                    max(state.backing_update_attempt_count, 1),
                ),
                backing_direct_success_rate=_round_fraction(
                    state.backing_direct_success_count,
                    max(state.backing_update_attempt_count, 1),
                ),
                backing_recompress_success_rate=_round_fraction(
                    state.backing_recompress_success_count,
                    max(state.backing_update_attempt_count, 1),
                ),
                demotion_attempt_count=state.demotion_attempt_count,
                successful_demotion_recompress_count=state.successful_demotion_recompress_count,
                recompress_success_rate=_round_fraction(
                    state.successful_demotion_recompress_count,
                    max(state.demotion_attempt_count, 1),
                ),
                hot_window_demotion_count=state.controller_eviction_count,
                hot_window_demotion_rate=_round_fraction(
                    state.controller_eviction_count,
                    slot.target_operation_count,
                ),
                controller_eviction_count=state.controller_eviction_count,
                format_promotion_count=state.format_promotion_count,
                raw_transition_count=state.raw_transition_count,
                average_hot_window_streak_length=_average(state.hot_streak_lengths),
                longest_hot_window_streak=max(state.hot_streak_lengths, default=0),
                first_controller_eviction_access=state.first_controller_eviction_access,
                first_backing_update_fallback_access=state.first_backing_update_fallback_access,
                first_format_promotion_access=state.first_format_promotion_access,
                final_backing_format_name=state.backing_format if _backing_is_compressed(state) else "RAW",
                hot_copy_active_at_end=_hot_copy_active(state),
                cumulative_bytes_touched_proxy=state.cumulative_bytes_touched_proxy,
                cumulative_metadata_access_bytes_proxy=state.cumulative_metadata_access_bytes_proxy,
                cumulative_decode_work_proxy=state.cumulative_decode_work_proxy,
                cumulative_write_amplification_proxy=state.cumulative_write_amplification_proxy,
                note=(
                    "Compressed backing stayed exact, Tier B fused reads cut backing-read cost, and widened Tier B write coverage reused bounded preview work for point writes and the existing changed-write operators before the unchanged Exp44 fallback path."
                    if exact_correct
                    else "Tier B fused read or widened write-side Tier B path lost exactness and needs investigation."
                ),
            )
        )

    average_compressed_backing_page_count = _average(compressed_backing_page_timeline)
    average_compressed_backing_fraction = round(
        sum(compressed_backing_page_timeline) / max(len(compressed_backing_page_timeline) * len(slots), 1),
        3,
    )
    average_hot_window_page_count = _average(hot_window_page_timeline)
    average_hot_window_page_fraction = round(
        sum(hot_window_page_timeline) / max(len(hot_window_page_timeline) * len(slots), 1),
        3,
    )
    average_total_resident_bytes = _average(resident_bytes_timeline)
    effective_capacity_multiplier = round(raw_pool_bytes / max(average_total_resident_bytes, 1), 3)
    average_compressed_backing_accesses_per_page = _average(
        [row.compressed_access_count for row in slot_rows]
    )
    average_useful_resident_accesses_per_page = _average(
        [row.compressed_access_count + row.hot_access_count for row in slot_rows]
    )
    average_useful_resident_page_fraction = min(
        1.0,
        round(average_compressed_backing_fraction + average_hot_window_page_fraction, 3),
    )
    average_hot_window_streak_length = _average(
        [row.average_hot_window_streak_length for row in slot_rows if row.average_hot_window_streak_length > 0]
    )
    read_correct_fraction = _round_fraction(read_correct, max(total_reads, 1))
    write_correct_fraction = _round_fraction(write_correct, max(total_writes, 1))
    exact_correct = read_correct_fraction == 1.0 and write_correct_fraction == 1.0
    long_enough_to_matter, support_label = _workload_support_label(
        exact_correct=exact_correct,
        effective_capacity_multiplier=effective_capacity_multiplier,
        average_useful_compressed_lifetime_per_page=average_useful_resident_accesses_per_page,
        average_compressed_page_fraction_over_time=average_useful_resident_page_fraction,
    )
    summary_row = WorkingSetSummaryRow(
        pool_name=pool_name,
        model_name=TIER_B_WRITE_COVERAGE_MODEL,
        stack_name=stack_name,
        page_slot_count=len(slots),
        compressed_slot_budget_reference=compressed_slot_budget_reference,
        hot_window_budget=hot_window_budget,
        global_access_count=len(access_schedule),
        total_reads=total_reads,
        total_writes=total_writes,
        read_correct_fraction=read_correct_fraction,
        write_correct_fraction=write_correct_fraction,
        exact_correct=exact_correct,
        average_compressed_backing_page_count_over_time=average_compressed_backing_page_count,
        average_compressed_backing_fraction_over_time=average_compressed_backing_fraction,
        compressed_backing_page_count_timeline_rle=_timeline_rle(compressed_backing_page_timeline),
        average_hot_window_page_count_over_time=average_hot_window_page_count,
        average_hot_window_page_fraction_over_time=average_hot_window_page_fraction,
        hot_window_page_count_timeline_rle=_timeline_rle(hot_window_page_timeline),
        fraction_accesses_served_while_compressed=_round_fraction(
            sum(row.compressed_access_count for row in slot_rows),
            max(len(access_schedule), 1),
        ),
        fraction_accesses_served_from_hot_window=_round_fraction(
            sum(row.hot_access_count for row in slot_rows),
            max(len(access_schedule), 1),
        ),
        tier_b_hit_count=sum(row.tier_b_hit_count for row in slot_rows),
        tier_b_hit_rate=_round_fraction(
            sum(row.tier_b_hit_count for row in slot_rows),
            max(len(access_schedule), 1),
        ),
        tier_b_write_fused_hit_count=sum(row.tier_b_write_fused_hit_count for row in slot_rows),
        tier_b_write_fused_hit_rate=_round_fraction(
            sum(row.tier_b_write_fused_hit_count for row in slot_rows),
            max(len(access_schedule), 1),
        ),
        average_compressed_backing_accesses_per_page=average_compressed_backing_accesses_per_page,
        average_hot_window_streak_length=average_hot_window_streak_length,
        hot_materialization_count=sum(row.hot_materialization_count for row in slot_rows),
        admission_rejection_count=sum(row.hot_materialization_rejection_count for row in slot_rows),
        admission_rejection_rate=_round_fraction(
            sum(row.hot_materialization_rejection_count for row in slot_rows),
            max(
                sum(row.hot_materialization_count for row in slot_rows)
                + sum(row.hot_materialization_rejection_count for row in slot_rows),
                1,
            ),
        ),
        hot_materialization_after_backing_fail_count=sum(
            row.hot_materialization_after_backing_fail_count for row in slot_rows
        ),
        backing_update_attempt_count=sum(row.backing_update_attempt_count for row in slot_rows),
        backing_update_success_count=sum(row.backing_update_success_count for row in slot_rows),
        backing_direct_success_count=sum(row.backing_direct_success_count for row in slot_rows),
        backing_recompress_success_count=sum(row.backing_recompress_success_count for row in slot_rows),
        backing_update_fallback_count=sum(row.backing_update_fallback_count for row in slot_rows),
        backing_update_success_rate=_round_fraction(
            sum(row.backing_update_success_count for row in slot_rows),
            max(sum(row.backing_update_attempt_count for row in slot_rows), 1),
        ),
        backing_direct_success_rate=_round_fraction(
            sum(row.backing_direct_success_count for row in slot_rows),
            max(sum(row.backing_update_attempt_count for row in slot_rows), 1),
        ),
        backing_recompress_success_rate=_round_fraction(
            sum(row.backing_recompress_success_count for row in slot_rows),
            max(sum(row.backing_update_attempt_count for row in slot_rows), 1),
        ),
        demotion_attempt_count=sum(row.demotion_attempt_count for row in slot_rows),
        successful_demotion_recompress_count=sum(
            row.successful_demotion_recompress_count for row in slot_rows
        ),
        recompress_success_rate=_round_fraction(
            sum(row.successful_demotion_recompress_count for row in slot_rows),
            max(sum(row.demotion_attempt_count for row in slot_rows), 1),
        ),
        hot_window_demotion_count=sum(row.hot_window_demotion_count for row in slot_rows),
        hot_window_demotion_rate=_round_fraction(
            sum(row.hot_window_demotion_count for row in slot_rows),
            max(len(access_schedule), 1),
        ),
        controller_eviction_count=sum(row.controller_eviction_count for row in slot_rows),
        controller_eviction_rate=_round_fraction(
            sum(row.controller_eviction_count for row in slot_rows),
            max(len(access_schedule), 1),
        ),
        format_promotion_count=sum(row.format_promotion_count for row in slot_rows),
        format_promotion_rate=_round_fraction(
            sum(row.format_promotion_count for row in slot_rows),
            max(total_writes, 1),
        ),
        raw_transition_count=sum(row.raw_transition_count for row in slot_rows),
        raw_transition_rate=_round_fraction(
            sum(row.raw_transition_count for row in slot_rows),
            max(len(access_schedule), 1),
        ),
        cumulative_bytes_touched_proxy=cumulative_bytes,
        cumulative_metadata_access_bytes_proxy=cumulative_metadata,
        cumulative_decode_work_proxy=cumulative_decode,
        cumulative_write_amplification_proxy=cumulative_write_amp,
        time_weighted_average_compressed_backing_bytes_resident=_average(compressed_backing_bytes_timeline),
        time_weighted_average_total_bytes_resident=average_total_resident_bytes,
        time_weighted_average_hot_window_bytes_resident=_average(hot_window_bytes_timeline),
        effective_capacity_multiplier=effective_capacity_multiplier,
        long_enough_to_matter=long_enough_to_matter,
        supports_original_ram_idea=support_label,
        ranking_within_pool=0,
        note=f"{stack_name} Tier B write coverage summary.",
    )
    return slot_rows, summary_row


def _load_exp42_byte_gain_baseline() -> dict[tuple[str, str], dict[str, str]]:
    rows = read_csv(EXP42_POOL_SUMMARY_PATH)
    return {
        (row["pool_name"], row["stack_name"]): row
        for row in rows
        if row["policy_name"] == exp42.BYTE_GAIN_ADMISSION_V1
    }


def _validate_byte_gain_baseline(reproduced_rows: list[exp42.ControllerSummaryRow]) -> None:
    stored_rows = _load_exp42_byte_gain_baseline()
    required_fields = (
        "effective_capacity_multiplier",
        "fraction_accesses_served_while_compressed",
        "controller_eviction_rate",
        "format_promotion_rate",
        "recompress_success_rate",
    )
    for row in reproduced_rows:
        key = (row.pool_name, row.stack_name)
        if key not in stored_rows:
            raise ValueError(f"Missing Exp42 byte-gain baseline for {key}")
        stored = stored_rows[key]
        for field_name in required_fields:
            reproduced_value = round(getattr(row, field_name), 3)
            stored_value = _coerce_float(stored[field_name])
            if reproduced_value != stored_value:
                raise ValueError(
                    f"Exp42 byte-gain drift for {key} field {field_name}: "
                    f"{reproduced_value} != {stored_value}"
                )


def _build_comparison_rows(
    baseline_rows: list[exp42.ControllerSummaryRow],
    exp43_rows: list[exp43.WorkingSetSummaryRow],
    exp44_rows: list[exp44.WorkingSetSummaryRow],
    exp46_rows: list[exp46.WorkingSetSummaryRow],
    exp47_rows: list[exp47.WorkingSetSummaryRow],
    exp48_rows: list[exp48.WorkingSetSummaryRow],
    exp49_rows: list[WorkingSetSummaryRow],
) -> list[WorkingSetComparisonRow]:
    baseline_by_key = {(row.pool_name, row.stack_name): row for row in baseline_rows}
    exp43_by_key = {(row.pool_name, row.stack_name): row for row in exp43_rows}
    exp44_by_key = {(row.pool_name, row.stack_name): row for row in exp44_rows}
    exp46_by_key = {(row.pool_name, row.stack_name): row for row in exp46_rows}
    exp47_by_key = {(row.pool_name, row.stack_name): row for row in exp47_rows}
    exp48_by_key = {(row.pool_name, row.stack_name): row for row in exp48_rows}
    exp49_by_key = {(row.pool_name, row.stack_name): row for row in exp49_rows}
    rows: list[WorkingSetComparisonRow] = []
    for spec in STRESS_SPECS:
        exp42_guarded_v6 = baseline_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp42_guarded_v7 = baseline_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp43_guarded_v6 = exp43_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp43_guarded_v7 = exp43_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp44_guarded_v6 = exp44_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp44_guarded_v7 = exp44_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp46_guarded_v6 = exp46_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp46_guarded_v7 = exp46_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp47_guarded_v6 = exp47_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp47_guarded_v7 = exp47_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp48_guarded_v6 = exp48_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp48_guarded_v7 = exp48_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp49_guarded_v6 = exp49_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp49_guarded_v7 = exp49_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        guarded_v7_models = [
            (CURRENT_BYTE_GAIN_MODEL, exp42_guarded_v7.effective_capacity_multiplier),
            (EXP43_WORKING_SET_MODEL, exp43_guarded_v7.effective_capacity_multiplier),
            (EXP44_DIRECT_UPDATE_MODEL, exp44_guarded_v7.effective_capacity_multiplier),
            (EXP46_TIER_B_MODEL, exp46_guarded_v7.effective_capacity_multiplier),
            (exp47.TIER_B_RMW_PREVIEW_MODEL, exp47_guarded_v7.effective_capacity_multiplier),
            (exp48.TIER_B_WRITE_FUSED_COMMIT_MODEL, exp48_guarded_v7.effective_capacity_multiplier),
            (TIER_B_WRITE_COVERAGE_MODEL, exp49_guarded_v7.effective_capacity_multiplier),
        ]
        best_capacity = max(value for _name, value in guarded_v7_models)
        best_names = [name for name, value in guarded_v7_models if value == best_capacity]
        best_model = best_names[0] if len(best_names) == 1 else "tie"
        rows.append(
            WorkingSetComparisonRow(
                pool_name=spec.pool_name,
                exp42_guarded_v6_capacity_multiplier=exp42_guarded_v6.effective_capacity_multiplier,
                exp42_guarded_v7_capacity_multiplier=exp42_guarded_v7.effective_capacity_multiplier,
                exp43_guarded_v6_capacity_multiplier=exp43_guarded_v6.effective_capacity_multiplier,
                exp43_guarded_v7_capacity_multiplier=exp43_guarded_v7.effective_capacity_multiplier,
                exp44_guarded_v6_capacity_multiplier=exp44_guarded_v6.effective_capacity_multiplier,
                exp44_guarded_v7_capacity_multiplier=exp44_guarded_v7.effective_capacity_multiplier,
                exp46_guarded_v6_capacity_multiplier=exp46_guarded_v6.effective_capacity_multiplier,
                exp46_guarded_v7_capacity_multiplier=exp46_guarded_v7.effective_capacity_multiplier,
                exp47_guarded_v6_capacity_multiplier=exp47_guarded_v6.effective_capacity_multiplier,
                exp47_guarded_v7_capacity_multiplier=exp47_guarded_v7.effective_capacity_multiplier,
                exp48_guarded_v6_capacity_multiplier=exp48_guarded_v6.effective_capacity_multiplier,
                exp48_guarded_v7_capacity_multiplier=exp48_guarded_v7.effective_capacity_multiplier,
                exp49_guarded_v6_capacity_multiplier=exp49_guarded_v6.effective_capacity_multiplier,
                exp49_guarded_v7_capacity_multiplier=exp49_guarded_v7.effective_capacity_multiplier,
                exp49_guarded_v7_minus_exp42_guarded_v7=round(
                    exp49_guarded_v7.effective_capacity_multiplier
                    - exp42_guarded_v7.effective_capacity_multiplier,
                    3,
                ),
                exp49_guarded_v7_minus_exp43_guarded_v7=round(
                    exp49_guarded_v7.effective_capacity_multiplier
                    - exp43_guarded_v7.effective_capacity_multiplier,
                    3,
                ),
                exp49_guarded_v7_minus_exp44_guarded_v7=round(
                    exp49_guarded_v7.effective_capacity_multiplier
                    - exp44_guarded_v7.effective_capacity_multiplier,
                    3,
                ),
                exp49_guarded_v7_minus_exp46_guarded_v7=round(
                    exp49_guarded_v7.effective_capacity_multiplier
                    - exp46_guarded_v7.effective_capacity_multiplier,
                    3,
                ),
                exp49_guarded_v7_minus_exp47_guarded_v7=round(
                    exp49_guarded_v7.effective_capacity_multiplier
                    - exp47_guarded_v7.effective_capacity_multiplier,
                    3,
                ),
                exp49_guarded_v7_minus_exp48_guarded_v7=round(
                    exp49_guarded_v7.effective_capacity_multiplier
                    - exp48_guarded_v7.effective_capacity_multiplier,
                    3,
                ),
                exp49_guarded_v7_minus_exp49_guarded_v6=round(
                    exp49_guarded_v7.effective_capacity_multiplier
                    - exp49_guarded_v6.effective_capacity_multiplier,
                    3,
                ),
                exp46_guarded_v7_fraction_accesses_served_while_compressed=(
                    exp46_guarded_v7.fraction_accesses_served_while_compressed
                ),
                exp47_guarded_v7_fraction_accesses_served_while_compressed=(
                    exp47_guarded_v7.fraction_accesses_served_while_compressed
                ),
                exp48_guarded_v7_fraction_accesses_served_while_compressed=(
                    exp48_guarded_v7.fraction_accesses_served_while_compressed
                ),
                exp49_guarded_v7_fraction_accesses_served_while_compressed=(
                    exp49_guarded_v7.fraction_accesses_served_while_compressed
                ),
                exp46_guarded_v7_tier_b_hit_rate=exp46_guarded_v7.tier_b_hit_rate,
                exp47_guarded_v7_tier_b_hit_rate=exp47_guarded_v7.tier_b_hit_rate,
                exp48_guarded_v7_tier_b_hit_rate=exp48_guarded_v7.tier_b_hit_rate,
                exp49_guarded_v7_tier_b_hit_rate=exp49_guarded_v7.tier_b_hit_rate,
                exp46_guarded_v7_tier_b_write_fused_hit_rate=0.0,
                exp47_guarded_v7_tier_b_rmw_preview_hit_rate=exp47_guarded_v7.tier_b_rmw_preview_hit_rate,
                exp48_guarded_v7_tier_b_write_fused_hit_rate=exp48_guarded_v7.tier_b_write_fused_hit_rate,
                exp49_guarded_v7_tier_b_write_fused_hit_rate=exp49_guarded_v7.tier_b_write_fused_hit_rate,
                exp46_guarded_v7_hot_materialization_count=exp46_guarded_v7.hot_materialization_count,
                exp47_guarded_v7_hot_materialization_count=exp47_guarded_v7.hot_materialization_count,
                exp48_guarded_v7_hot_materialization_count=exp48_guarded_v7.hot_materialization_count,
                exp49_guarded_v7_hot_materialization_count=exp49_guarded_v7.hot_materialization_count,
                exp46_guarded_v7_hot_window_demotion_rate=exp46_guarded_v7.hot_window_demotion_rate,
                exp47_guarded_v7_hot_window_demotion_rate=exp47_guarded_v7.hot_window_demotion_rate,
                exp48_guarded_v7_hot_window_demotion_rate=exp48_guarded_v7.hot_window_demotion_rate,
                exp49_guarded_v7_hot_window_demotion_rate=exp49_guarded_v7.hot_window_demotion_rate,
                exp46_guarded_v7_bytes_touched_proxy=exp46_guarded_v7.cumulative_bytes_touched_proxy,
                exp47_guarded_v7_bytes_touched_proxy=exp47_guarded_v7.cumulative_bytes_touched_proxy,
                exp48_guarded_v7_bytes_touched_proxy=exp48_guarded_v7.cumulative_bytes_touched_proxy,
                exp49_guarded_v7_bytes_touched_proxy=exp49_guarded_v7.cumulative_bytes_touched_proxy,
                exp49_guarded_v7_backing_update_success_rate=exp49_guarded_v7.backing_update_success_rate,
                exp49_guarded_v7_backing_direct_success_rate=exp49_guarded_v7.backing_direct_success_rate,
                exp49_guarded_v7_backing_recompress_success_rate=exp49_guarded_v7.backing_recompress_success_rate,
                exp49_guarded_v7_format_promotion_rate=exp49_guarded_v7.format_promotion_rate,
                best_guarded_v7_model=best_model,
                note="Compare Exp42, Exp43, Exp44, Exp46, Exp47, Exp48, and Exp49 on the unchanged long pools after widening bounded exact Tier B write coverage before the unchanged direct commit path.",
            )
        )
    return rows


def _build_candidate_rows(
    exp48_rows: list[exp48.WorkingSetSummaryRow],
    exp46_rows: list[exp46.WorkingSetSummaryRow],
    exp47_rows: list[exp47.WorkingSetSummaryRow],
    exp49_rows: list[WorkingSetSummaryRow],
    comparison_rows: list[WorkingSetComparisonRow],
) -> list[WorkingSetCandidateRow]:
    exp48_guarded_by_pool = {
        row.pool_name: row for row in exp48_rows if row.stack_name == GUARDED_V7_STACK
    }
    exp49_guarded_rows = [row for row in exp49_rows if row.stack_name == GUARDED_V7_STACK]
    exact_correct_all = all(row.exact_correct for row in exp49_guarded_rows)
    no_new_promotion_regression = all(
        row.format_promotion_count <= exp48_guarded_by_pool[row.pool_name].format_promotion_count
        for row in exp49_guarded_rows
    )
    match_or_beat_exp48_count = sum(
        1 for row in comparison_rows if row.exp49_guarded_v7_minus_exp48_guarded_v7 >= 0.0
    )
    lower_bytes_touched_than_exp48_count = sum(
        1 for row in comparison_rows if row.exp49_guarded_v7_bytes_touched_proxy < row.exp48_guarded_v7_bytes_touched_proxy
    )
    match_or_beat_exp46_count = sum(
        1 for row in comparison_rows if row.exp49_guarded_v7_minus_exp46_guarded_v7 >= 0.0
    )
    lower_bytes_touched_than_exp46_count = sum(
        1 for row in comparison_rows if row.exp49_guarded_v7_bytes_touched_proxy < row.exp46_guarded_v7_bytes_touched_proxy
    )
    lower_bytes_touched_than_exp47_count = sum(
        1 for row in comparison_rows if row.exp49_guarded_v7_bytes_touched_proxy < row.exp47_guarded_v7_bytes_touched_proxy
    )
    same_policy_positive_count = sum(
        1 for row in comparison_rows if row.exp49_guarded_v7_minus_exp49_guarded_v6 > 0.0
    )
    min_delta_vs_exp48 = min(row.exp49_guarded_v7_minus_exp48_guarded_v7 for row in comparison_rows)
    max_delta_vs_exp48 = max(row.exp49_guarded_v7_minus_exp48_guarded_v7 for row in comparison_rows)
    min_bytes_delta_vs_exp48 = min(
        row.exp49_guarded_v7_bytes_touched_proxy - row.exp48_guarded_v7_bytes_touched_proxy
        for row in comparison_rows
    )
    max_bytes_delta_vs_exp48 = max(
        row.exp49_guarded_v7_bytes_touched_proxy - row.exp48_guarded_v7_bytes_touched_proxy
        for row in comparison_rows
    )
    min_delta_vs_exp46 = min(row.exp49_guarded_v7_minus_exp46_guarded_v7 for row in comparison_rows)
    max_delta_vs_exp46 = max(row.exp49_guarded_v7_minus_exp46_guarded_v7 for row in comparison_rows)
    min_bytes_delta_vs_exp46 = min(
        row.exp49_guarded_v7_bytes_touched_proxy - row.exp46_guarded_v7_bytes_touched_proxy
        for row in comparison_rows
    )
    max_bytes_delta_vs_exp46 = max(
        row.exp49_guarded_v7_bytes_touched_proxy - row.exp46_guarded_v7_bytes_touched_proxy
        for row in comparison_rows
    )
    min_bytes_delta_vs_exp47 = min(
        row.exp49_guarded_v7_bytes_touched_proxy - row.exp47_guarded_v7_bytes_touched_proxy
        for row in comparison_rows
    )
    max_bytes_delta_vs_exp47 = max(
        row.exp49_guarded_v7_bytes_touched_proxy - row.exp47_guarded_v7_bytes_touched_proxy
        for row in comparison_rows
    )
    min_same_policy_delta = min(row.exp49_guarded_v7_minus_exp49_guarded_v6 for row in comparison_rows)
    max_same_policy_delta = max(row.exp49_guarded_v7_minus_exp49_guarded_v6 for row in comparison_rows)
    average_tier_b_hit_rate = _average([row.exp49_guarded_v7_tier_b_hit_rate for row in comparison_rows])
    average_write_fused_hit_rate = _average(
        [row.exp49_guarded_v7_tier_b_write_fused_hit_rate for row in comparison_rows]
    )

    if (
        exact_correct_all
        and no_new_promotion_regression
        and match_or_beat_exp48_count == len(comparison_rows)
        and lower_bytes_touched_than_exp48_count >= 2
        and same_policy_positive_count == len(comparison_rows)
    ):
        verdict = "winner"
        note = (
            "Wider Tier B write coverage cut more bytes touched on compressed backing without giving back the Exp48 spill16 capacity win."
        )
        next_missing_idea = "none"
    elif exact_correct_all and no_new_promotion_regression and (
        lower_bytes_touched_than_exp48_count > 0
        or lower_bytes_touched_than_exp46_count > 0
        or lower_bytes_touched_than_exp47_count > 0
        or average_write_fused_hit_rate > 0.0
        or max_delta_vs_exp48 >= 0.0
    ):
        verdict = "partial_progress"
        if lower_bytes_touched_than_exp48_count > 0:
            note = (
                "Wider Tier B write coverage stayed exact and reduced some additional compressed-backing write cost beyond Exp48, but the savings were too small to justify another small operator extension."
            )
        else:
            note = (
                "Wider Tier B write coverage stayed exact and exercised the intended compressed-backing path, but it did not lower bytes touched meaningfully beyond Exp48."
            )
        next_missing_idea = "larger write-aware page-family redesign"
    else:
        verdict = "not_kept"
        note = (
            "Wider Tier B write coverage stayed exact, but current page-family Tier B write coverage is close to exhausted and the remaining gap needs a larger write-aware page-family redesign."
        )
        next_missing_idea = "larger write-aware page-family redesign"

    return [
        WorkingSetCandidateRow(
            model_name=TIER_B_WRITE_COVERAGE_MODEL,
            exact_correct_all_pools=exact_correct_all,
            no_new_spill16_promotion_regression=no_new_promotion_regression,
            spill16_pool_count_match_or_beat_exp48=match_or_beat_exp48_count,
            spill16_pool_count_lower_bytes_touched_than_exp48=lower_bytes_touched_than_exp48_count,
            spill16_pool_count_match_or_beat_exp46=match_or_beat_exp46_count,
            spill16_pool_count_lower_bytes_touched_than_exp46=lower_bytes_touched_than_exp46_count,
            spill16_pool_count_lower_bytes_touched_than_exp47=lower_bytes_touched_than_exp47_count,
            spill16_same_policy_positive_count=same_policy_positive_count,
            min_spill16_delta_vs_exp48=min_delta_vs_exp48,
            max_spill16_delta_vs_exp48=max_delta_vs_exp48,
            min_spill16_bytes_delta_vs_exp48=min_bytes_delta_vs_exp48,
            max_spill16_bytes_delta_vs_exp48=max_bytes_delta_vs_exp48,
            min_spill16_delta_vs_exp46=min_delta_vs_exp46,
            max_spill16_delta_vs_exp46=max_delta_vs_exp46,
            min_spill16_bytes_delta_vs_exp46=min_bytes_delta_vs_exp46,
            max_spill16_bytes_delta_vs_exp46=max_bytes_delta_vs_exp46,
            min_spill16_bytes_delta_vs_exp47=min_bytes_delta_vs_exp47,
            max_spill16_bytes_delta_vs_exp47=max_bytes_delta_vs_exp47,
            min_same_model_guarded_v7_minus_guarded_v6=min_same_policy_delta,
            max_same_model_guarded_v7_minus_guarded_v6=max_same_policy_delta,
            average_spill16_tier_b_hit_rate=average_tier_b_hit_rate,
            average_spill16_tier_b_write_fused_hit_rate=average_write_fused_hit_rate,
            next_missing_idea=next_missing_idea,
            verdict=verdict,
            note=note,
        )
    ]


def _build_failure_rows(slot_rows: list[WorkingSetSlotRow]) -> list[WorkingSetFailureModeRow]:
    rows: list[WorkingSetFailureModeRow] = []
    for row in slot_rows:
        if row.backing_update_attempt_count > 0 and row.backing_update_success_count == 0:
            rows.append(
                WorkingSetFailureModeRow(
                    pool_name=row.pool_name,
                    model_name=row.model_name,
                    stack_name=row.stack_name,
                    slot_id=row.slot_id,
                    page_id=row.page_id,
                    source_kind=row.source_kind,
                    profile_label=row.profile_label,
                    pattern_label=row.pattern_label,
                    failure_kind="backing_update_never_sticks",
                    failure_count=row.backing_update_attempt_count,
                    first_failure_access=row.first_backing_update_fallback_access,
                    routed_format_name=row.routed_format_name,
                    note="Every compressed-backing write attempt fell through to RAW hot-copy materialization.",
                )
            )
        if row.format_promotion_count > 0:
            rows.append(
                WorkingSetFailureModeRow(
                    pool_name=row.pool_name,
                    model_name=row.model_name,
                    stack_name=row.stack_name,
                    slot_id=row.slot_id,
                    page_id=row.page_id,
                    source_kind=row.source_kind,
                    profile_label=row.profile_label,
                    pattern_label=row.pattern_label,
                    failure_kind="backing_demotion_promotion",
                    failure_count=row.format_promotion_count,
                    first_failure_access=row.first_format_promotion_access,
                    routed_format_name=row.routed_format_name,
                    note="A dirty hot copy could not recompress back into the routed backing format.",
                )
            )
        if row.controller_eviction_count >= 3 and row.average_hot_window_streak_length < 6.0:
            rows.append(
                WorkingSetFailureModeRow(
                    pool_name=row.pool_name,
                    model_name=row.model_name,
                    stack_name=row.stack_name,
                    slot_id=row.slot_id,
                    page_id=row.page_id,
                    source_kind=row.source_kind,
                    profile_label=row.profile_label,
                    pattern_label=row.pattern_label,
                    failure_kind="hot_window_eviction_thrash",
                    failure_count=row.controller_eviction_count,
                    first_failure_access=row.first_controller_eviction_access,
                    routed_format_name=row.routed_format_name,
                    note="The hot working set demoted the slot repeatedly before it built enough useful raw lifetime.",
                )
            )
        if row.backing_update_fallback_count >= 3 and row.hot_materialization_after_backing_fail_count >= 3:
            rows.append(
                WorkingSetFailureModeRow(
                    pool_name=row.pool_name,
                    model_name=row.model_name,
                    stack_name=row.stack_name,
                    slot_id=row.slot_id,
                    page_id=row.page_id,
                    source_kind=row.source_kind,
                    profile_label=row.profile_label,
                    pattern_label=row.pattern_label,
                    failure_kind="backing_update_fallback_thrash",
                    failure_count=row.backing_update_fallback_count,
                    first_failure_access=row.first_backing_update_fallback_access,
                    routed_format_name=row.routed_format_name,
                    note="Compressed-backing writes repeatedly paid the failed bounded update attempt and still had to materialize a RAW hot copy.",
                )
            )
        if row.demotion_attempt_count > 0 and row.successful_demotion_recompress_count == 0:
            rows.append(
                WorkingSetFailureModeRow(
                    pool_name=row.pool_name,
                    model_name=row.model_name,
                    stack_name=row.stack_name,
                    slot_id=row.slot_id,
                    page_id=row.page_id,
                    source_kind=row.source_kind,
                    profile_label=row.profile_label,
                    pattern_label=row.pattern_label,
                    failure_kind="dirty_demotion_never_recovers",
                    failure_count=row.demotion_attempt_count,
                    first_failure_access=row.first_controller_eviction_access or row.first_format_promotion_access,
                    routed_format_name=row.routed_format_name,
                    note="Every dirty demotion fell back to RAW instead of recovering compressed backing.",
                )
            )
    return sorted(
        rows,
        key=lambda row: (
            row.pool_name,
            row.stack_name,
            row.failure_kind,
            row.first_failure_access,
            row.slot_id,
        ),
    )


def run_tier_b_write_coverage_v1(
    runs: list[str | Path],
) -> tuple[
    list[exp42.ControllerSummaryRow],
    list[WorkingSetSlotRow],
    list[WorkingSetSummaryRow],
    list[WorkingSetComparisonRow],
    list[WorkingSetCandidateRow],
    list[WorkingSetFailureModeRow],
]:
    (
        baseline_summary_rows,
        _exp43_slot_rows,
        exp43_summary_rows,
        _exp43_comparison_rows,
        _exp43_candidate_rows,
        _exp43_failure_rows,
    ) = exp43.run_backing_compressed_working_set_v1(runs)
    (
        _exp44_baseline_rows,
        _exp44_slot_rows,
        exp44_summary_rows,
        _exp44_comparison_rows,
        _exp44_candidate_rows,
        _exp44_failure_rows,
    ) = exp44.run_backing_direct_update_v1(runs)
    (
        _exp46_baseline_rows,
        _exp46_slot_rows,
        exp46_summary_rows,
        _exp46_comparison_rows,
        _exp46_candidate_rows,
        _exp46_failure_rows,
    ) = exp46.run_tier_b_fused_decode_op_v1(runs)
    (
        _exp47_baseline_rows,
        _exp47_slot_rows,
        exp47_summary_rows,
        _exp47_comparison_rows,
        _exp47_candidate_rows,
        _exp47_failure_rows,
    ) = exp47.run_tier_b_rmw_preview_v1(runs)
    (
        _exp48_baseline_rows,
        _exp48_slot_rows,
        exp48_summary_rows,
        _exp48_comparison_rows,
        _exp48_candidate_rows,
        _exp48_failure_rows,
    ) = exp48.run_tier_b_write_fused_commit_v1(runs)
    fixtures, guarded_predictions = exp28._load_validation_inputs(runs)
    pools, schedules, spec_by_name = exp30._build_pool_slots(fixtures)
    backing_slot_rows: list[WorkingSetSlotRow] = []
    backing_summary_rows: list[WorkingSetSummaryRow] = []

    for pool_name, slots in sorted(pools.items()):
        spec = spec_by_name[pool_name]
        access_schedule = schedules[pool_name]
        hot_window_budget = _derive_hot_window_budget(spec.compressed_slot_budget)
        for stack_name in STACK_NAMES:
            pool_slot_rows, summary_row = _simulate_backing_pool(
                pool_name=pool_name,
                stack_name=stack_name,
                slots=slots,
                access_schedule=access_schedule,
                hot_window_budget=hot_window_budget,
                compressed_slot_budget_reference=spec.compressed_slot_budget,
                guarded_predictions=guarded_predictions,
            )
            backing_slot_rows.extend(pool_slot_rows)
            backing_summary_rows.append(summary_row)

    grouped: defaultdict[str, list[WorkingSetSummaryRow]] = defaultdict(list)
    for row in backing_summary_rows:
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

    comparison_rows = _build_comparison_rows(
        baseline_summary_rows,
        exp43_summary_rows,
        exp44_summary_rows,
        exp46_summary_rows,
        exp47_summary_rows,
        exp48_summary_rows,
        backing_summary_rows,
    )
    candidate_rows = _build_candidate_rows(
        exp48_summary_rows,
        exp46_summary_rows,
        exp47_summary_rows,
        backing_summary_rows,
        comparison_rows,
    )
    failure_rows = _build_failure_rows(backing_slot_rows)
    return (
        baseline_summary_rows,
        backing_slot_rows,
        backing_summary_rows,
        comparison_rows,
        candidate_rows,
        failure_rows,
    )


def _plain_language_summary(
    backing_rows: list[WorkingSetSummaryRow],
    comparison_rows: list[WorkingSetComparisonRow],
    candidate_rows: list[WorkingSetCandidateRow],
) -> tuple[list[str], str]:
    verdict = candidate_rows[0].verdict
    if verdict == "winner":
        progress_label = "strong narrow progress"
    elif verdict == "partial_progress":
        progress_label = "partial progress"
    else:
        progress_label = "no real progress"

    by_key = {(row.pool_name, row.stack_name): row for row in backing_rows}
    smallest_pool = STRESS_SPECS[0].pool_name
    largest_pool = STRESS_SPECS[-1].pool_name
    guarded_small = by_key[(smallest_pool, GUARDED_V7_STACK)]
    guarded_large = by_key[(largest_pool, GUARDED_V7_STACK)]
    helpful_pool_count = sum(
        1 for row in comparison_rows if row.exp49_guarded_v7_tier_b_write_fused_hit_rate > 0.0
    )

    lines = [
        "## Plain-Language Summary",
        (
            "1. Did widened Tier B write coverage improve on Exp48? "
            + (
                "Yes. The Exp48 capacity win stayed intact and wider write coverage cut real compressed-backing write cost beyond Exp48."
                if verdict == "winner"
                else (
                    (
                        "Partly. Wider write coverage exercised the intended compressed-backing path and stayed exact, but bytes touched did not move enough beyond Exp48."
                        if candidate_rows[0].spill16_pool_count_lower_bytes_touched_than_exp48 == 0
                        else "Partly. Wider write coverage lowered some bytes touched beyond Exp48, but the gain was too small to justify another small operator extension."
                    )
                    if verdict == "partial_progress"
                    else "No. Wider write coverage stayed exact, but it did not beat Exp48 clearly enough to keep."
                )
            )
        ),
        f"2. Progress level: {progress_label}.",
        (
            f"3. What worked in simple words? `{GUARDED_V7_STACK}` stayed exact in the new model, reached "
            f"`{guarded_small.effective_capacity_multiplier}x` on `{smallest_pool}`, reached "
            f"`{guarded_large.effective_capacity_multiplier}x` on `{largest_pool}`, and hit the widened Tier B write path in "
            f"`{helpful_pool_count}` of `3` long pools."
        ),
        (
            "4. Why does this matter? Point writes can now join increment and compare-and-swap on the exact bounded fused commit path, so this tests the main remaining small write-side Tier B extension without changing the winning architecture."
        ),
        (
            "5. What is still broken? "
            + (
                "Spill14 dirty demotion fallback still remains on adversarial irregular pages, so this is a real write-side efficiency win, not a spill14 rescue."
                if verdict == "winner"
                else (
                    f"Bytes touched only improved in `{candidate_rows[0].spill16_pool_count_lower_bytes_touched_than_exp48}` of `3` pools beyond Exp48, "
                    "so current page-family Tier B write coverage looks close to exhausted, and spill14 dirty demotion fallback still remains."
                )
            )
        ),
        "",
    ]
    return lines, progress_label


def _build_report_text(
    baseline_rows: list[exp42.ControllerSummaryRow],
    backing_rows: list[WorkingSetSummaryRow],
    comparison_rows: list[WorkingSetComparisonRow],
    candidate_rows: list[WorkingSetCandidateRow],
    failure_rows: list[WorkingSetFailureModeRow],
) -> str:
    summary_lines, _progress_label = _plain_language_summary(backing_rows, comparison_rows, candidate_rows)
    guarded_failures = [row for row in failure_rows if row.stack_name == GUARDED_V7_STACK]
    spill14_failures = [row for row in failure_rows if row.stack_name == GUARDED_V6_STACK]
    lines = [f"# Experiment 49 Report — {REPORT_DATE}", ""]
    lines.extend(summary_lines)
    lines.extend(
        [
            "## Hypothesis",
            (
                "If Exp46 proved that Tier B read-side work can lower bytes touched without losing the Exp44 capacity win, and Exp48 proved fused write-side commit can help, then the main remaining small Tier B write-side test should be wider operator coverage: "
                "keep the Exp44 direct backing-update commit path, the Exp46 fused read path, and the Exp48 fused write path fixed, then add `point write word` to the bounded exact fused commit coverage so the remaining long-pool write operator can avoid duplicated compressed-backing work when it stays exact and bounded."
            ),
            "",
            "## Design",
            "- Keep the Exp48 deployment model fixed.",
            "- Keep taxonomy unchanged.",
            "- Keep selector routing fixed.",
            "- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.",
            "- Keep `IRREGULAR_LINE_V6_SPILL14` and `IRREGULAR_LINE_V6_SPILL16` fixed.",
            "- Compare directly against Exp42 `BYTE_GAIN_ADMISSION_V1`, Exp43 `BACKING_COMPRESSED_WORKING_SET_V1`, Exp44 `BACKING_DIRECT_UPDATE_V1`, Exp46 `TIER_B_FUSED_DECODE_OP_V1`, Exp47 `TIER_B_RMW_PREVIEW_V1`, and Exp48 `TIER_B_WRITE_FUSED_COMMIT_V1`.",
            "- Reuse the Exp30 long pools and schedules unchanged.",
            "- Keep the Exp44 direct-backing-update write path as the only commit path.",
            "- Keep the Exp46 fused read paths unchanged and the Exp48 fused write path unchanged where it already applies.",
            "- Do not add a new overlay, a new page format, or controller-local retry metadata.",
            "- Use Tier B only for bounded exact fused write-side work on compressed backing before and during commit.",
            "- Widen the covered write set to `point write word` while preserving `point increment word` and `compare-and-swap`.",
            "- If the Tier B preview shows no exact page change, keep the page on compressed backing and skip the commit attempt.",
            "- If the preview shows a real change and the routed direct update path stays bounded, reuse the preview during direct compressed commit.",
            "- If the fused direct path cannot stay exact and bounded, fail closed to the unchanged Exp44 direct update path.",
            "",
            "## Model budgets",
        ]
    )
    for spec in STRESS_SPECS:
        hot_window_budget = _derive_hot_window_budget(spec.compressed_slot_budget)
        lines.append(
            f"- `{spec.pool_name}`: reuse Exp30 slot budget `{spec.compressed_slot_budget}` and derive hot window budget `{hot_window_budget}`."
        )

    lines.extend(
        [
            "",
            "## Metrics",
            "- exact read and write correctness",
            "- effective capacity multiplier",
            "- time-weighted compressed-backing bytes resident",
            "- time-weighted total resident bytes",
            "- fraction accesses served while compressed backing",
            "- Tier B fused-op hit fraction",
            "- Tier B write-fused hit fraction",
            "- bytes touched proxy",
            "- write amplification proxy",
            "- hot-materialization count",
            "- hot-window demotion count and rate",
            "- compressed-backing update success rate",
            "- compressed-backing direct-update success rate",
            "- compressed-backing recompress success rate",
            "- format promotion rate",
            "",
            "## Guarded Comparison",
        ]
    )
    for comparison in comparison_rows:
        lines.append(
            f"- `{comparison.pool_name}` / spill14: Exp42 `{comparison.exp42_guarded_v6_capacity_multiplier}x`, "
            f"Exp43 `{comparison.exp43_guarded_v6_capacity_multiplier}x`, Exp44 `{comparison.exp44_guarded_v6_capacity_multiplier}x`, "
            f"Exp46 `{comparison.exp46_guarded_v6_capacity_multiplier}x`, Exp47 `{comparison.exp47_guarded_v6_capacity_multiplier}x`, "
            f"Exp48 `{comparison.exp48_guarded_v6_capacity_multiplier}x`, "
            f"Exp49 `{comparison.exp49_guarded_v6_capacity_multiplier}x`."
        )
        lines.append(
            f"- `{comparison.pool_name}` / spill16: Exp42 `{comparison.exp42_guarded_v7_capacity_multiplier}x`, "
            f"Exp43 `{comparison.exp43_guarded_v7_capacity_multiplier}x`, Exp44 `{comparison.exp44_guarded_v7_capacity_multiplier}x`, "
            f"Exp46 `{comparison.exp46_guarded_v7_capacity_multiplier}x`, Exp47 `{comparison.exp47_guarded_v7_capacity_multiplier}x`, "
            f"Exp48 `{comparison.exp48_guarded_v7_capacity_multiplier}x`, "
            f"Exp49 `{comparison.exp49_guarded_v7_capacity_multiplier}x`, "
            f"Exp49 minus Exp48 `{comparison.exp49_guarded_v7_minus_exp48_guarded_v7:+.3f}x`, same-model spill16 minus spill14 "
            f"`{comparison.exp49_guarded_v7_minus_exp49_guarded_v6:+.3f}x`."
        )

    lines.extend(["", "## What Changed Versus Exp48"])
    for comparison in comparison_rows:
        lines.append(
            f"- `{comparison.pool_name}`: compressed-backing served fraction moved from Exp48 `{comparison.exp48_guarded_v7_fraction_accesses_served_while_compressed}` "
            f"to Exp49 `{comparison.exp49_guarded_v7_fraction_accesses_served_while_compressed}`."
        )
        lines.append(
            f"- `{comparison.pool_name}`: Tier B hit fraction moved from Exp48 `{comparison.exp48_guarded_v7_tier_b_hit_rate}` "
            f"to Exp49 `{comparison.exp49_guarded_v7_tier_b_hit_rate}`, while write-side Tier B moved from Exp48 `{comparison.exp48_guarded_v7_tier_b_write_fused_hit_rate}` "
            f"to Exp49 `{comparison.exp49_guarded_v7_tier_b_write_fused_hit_rate}`."
        )
        lines.append(
            f"- `{comparison.pool_name}`: hot-materializations moved from Exp48 `{comparison.exp48_guarded_v7_hot_materialization_count}` "
            f"to Exp49 `{comparison.exp49_guarded_v7_hot_materialization_count}`, while hot-window demotion rate moved from Exp46 `{comparison.exp46_guarded_v7_hot_window_demotion_rate}` and Exp47 `{comparison.exp47_guarded_v7_hot_window_demotion_rate}` "
            f"and Exp48 `{comparison.exp48_guarded_v7_hot_window_demotion_rate}` to Exp49 `{comparison.exp49_guarded_v7_hot_window_demotion_rate}`."
        )
        lines.append(
            f"- `{comparison.pool_name}`: bytes touched moved from Exp46 `{comparison.exp46_guarded_v7_bytes_touched_proxy}`, Exp47 `{comparison.exp47_guarded_v7_bytes_touched_proxy}`, and Exp48 `{comparison.exp48_guarded_v7_bytes_touched_proxy}` "
            f"to Exp49 `{comparison.exp49_guarded_v7_bytes_touched_proxy}`, with Exp49 backing-update success `{comparison.exp49_guarded_v7_backing_update_success_rate}`, "
            f"direct `{comparison.exp49_guarded_v7_backing_direct_success_rate}`, recompress `{comparison.exp49_guarded_v7_backing_recompress_success_rate}`."
        )

    lines.extend(["", "## Observed limits or regressions"])
    for failure in guarded_failures[:6]:
        lines.append(
            f"- `{failure.pool_name}` / `{failure.page_id}`: `{failure.failure_kind}` first appeared at access `{failure.first_failure_access}`."
        )
    if not guarded_failures:
        lines.append("- No new guarded spill16 failure mode appeared in the widened Tier B write coverage model.")
    spill14_failure_kinds = sorted({row.failure_kind for row in spill14_failures})
    if spill14_failure_kinds:
        lines.append(
            "- Spill14 still shows the old adversarial irregular write-side failures: "
            + ", ".join(f"`{kind}`" for kind in spill14_failure_kinds[:4])
            + "."
        )

    lines.extend(
        [
            "",
            "## Conservative Conclusion",
            (
                "Tier B write coverage is the next kept write-side efficiency improvement on top of Exp48."
                if candidate_rows[0].verdict == "winner"
                else (
                    "Exp49 is useful evidence, but current page-family Tier B write coverage is close to exhausted. "
                    "The next missing idea is a larger write-aware page-family redesign, not another small operator extension."
                )
            ),
            (
                "The new model kept the Exp48 deployment shape, page families, and commit path fixed, so any gain or failure here is a clean architecture signal about whether wider write-side Tier B coverage is enough inside the current page families."
            ),
            "",
            "**What did we learn that changes the next experiment?**",
            (
                "Wider write-side Tier B coverage still has some headroom inside the current page families, but the remaining spill14 failures are still page-family write-path failures, not controller failures."
                if candidate_rows[0].verdict == "winner"
                else (
                    "Current page-family Tier B write coverage is close to exhausted. "
                    "The next missing idea is a larger write-aware page-family redesign, not another small operator extension."
                )
            ),
        ]
    )
    return "\n".join(lines) + "\n"


def _build_readme_text() -> str:
    return "\n".join(
        [
            "# Exp49 Tier B Write Coverage V1",
            "",
            "## Goal",
            "Test whether Exp48's compressed-backing plus bounded hot-window model can cut more write-side bytes touched by widening bounded exact fused commit coverage to the remaining long-pool write operator, starting with point write word, before falling back to the unchanged Exp44 path.",
            "",
            "## Scope",
            "- exact-only",
            "- Exp48 deployment model kept fixed",
            "- fixed taxonomy",
            "- fixed selector routing",
            "- fixed page families",
            "- keep Exp44 direct-backing-update writes",
            "- keep Exp46 fused reads and Exp48 fused write commit",
            "- no overlay",
            "- no new page format",
            "- no return to controller-local retry metadata",
            "",
            "## How To Run",
            "- `make tier-b-write-coverage-v1`",
            "- `make test`",
            "- `make realworld`",
            "- `make residency-policy`",
            "- `make lint`",
            "",
            "## Metrics",
            "- exact correctness",
            "- effective capacity multiplier",
            "- fraction served from compressed backing",
            "- Tier B fused-op hit fraction",
            "- Tier B write-fused hit fraction",
            "- bytes touched proxy",
            "- write amplification proxy",
            "- hot-materialization count",
            "- hot-window demotion count and rate",
            "- backing-update success, direct, and recompress rates",
            "",
            "## Failure modes",
            "- widened write-side Tier B barely helps",
            "- bytes touched do not fall enough to matter beyond Exp48",
            "- spill16 loses or fails to keep its lead over spill14",
            "",
            "## Exit criteria",
            "- guarded spill16 matches or beats Exp48 capacity in all `3` unchanged long pools",
            "- guarded spill16 lowers bytes touched than Exp48 in at least `2` of `3` pools",
            "- guarded spill16 keeps a positive same-model lead over spill14",
            "- no exactness regression and no new guarded spill16 promotion regression",
        ]
    ) + "\n"


def _build_decisions_text(candidate_rows: list[WorkingSetCandidateRow]) -> str:
    candidate = candidate_rows[0]
    lines = [
        "# Decisions",
        "",
        f"- {REPORT_DATE}: Keep the Exp48 deployment model, taxonomy, selector routing, and page families fixed.",
        f"- {REPORT_DATE}: Keep Exp44 direct backing updates unchanged as the only commit path.",
        f"- {REPORT_DATE}: Keep Exp46 fused reads and Exp48 fused write commit unchanged, then widen write-side Tier B coverage to `point write word`.",
        f"- {REPORT_DATE}: Keep the unchanged Exp30 long pools as the first comparison line.",
    ]
    if candidate.verdict == "winner":
        lines.append(
            f"- {REPORT_DATE}: Keep `{TIER_B_WRITE_COVERAGE_MODEL}` as the next write-side baseline on top of `{exp48.TIER_B_WRITE_FUSED_COMMIT_MODEL}`."
        )
    else:
        lines.append(
            f"- {REPORT_DATE}: `{TIER_B_WRITE_COVERAGE_MODEL}` only delivered small additional savings; current page-family Tier B write coverage is close to exhausted and the next missing idea is `{candidate.next_missing_idea}`."
        )
    return "\n".join(lines) + "\n"


def _build_changelog_text(candidate_rows: list[WorkingSetCandidateRow]) -> str:
    candidate = candidate_rows[0]
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/tier_b_write_coverage_v1.py` to widen bounded exact Tier B write coverage on top of Exp48.",
            f"- {REPORT_DATE}: added `tests/test_tier_b_write_coverage_v1.py` for point-write fused-commit savings, existing write-path safety, and spill16 fast-path safety.",
            f"- {REPORT_DATE}: saved machine-readable outputs under `results/exp49_tier_b_write_coverage_v1/`.",
            f"- {REPORT_DATE}: experiment verdict recorded as `{candidate.verdict}`.",
        ]
    ) + "\n"


def write_reports(
    baseline_rows: list[exp42.ControllerSummaryRow],
    backing_rows: list[WorkingSetSummaryRow],
    comparison_rows: list[WorkingSetComparisonRow],
    candidate_rows: list[WorkingSetCandidateRow],
    failure_rows: list[WorkingSetFailureModeRow],
) -> None:
    report_text = _build_report_text(
        baseline_rows,
        backing_rows,
        comparison_rows,
        candidate_rows,
        failure_rows,
    )
    RESULTS_REPORT_PATH.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    (EXPERIMENT_DIR / "README.md").write_text(_build_readme_text(), encoding="utf-8")
    (EXPERIMENT_DIR / "DECISIONS.md").write_text(_build_decisions_text(candidate_rows), encoding="utf-8")
    (EXPERIMENT_DIR / "CHANGELOG.md").write_text(_build_changelog_text(candidate_rows), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Exp49 Tier B write coverage study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        help="Real-world trace run directory or run id. Can be specified multiple times.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(DEFAULT_BROADER_RUNS)

    (
        baseline_rows,
        slot_rows,
        summary_rows,
        comparison_rows,
        candidate_rows,
        failure_rows,
    ) = run_tier_b_write_coverage_v1(runs)

    EXP49_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    write_json(
        EXP49_RESULTS_DIR / "tier_b_write_coverage_v1_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "baseline_model": CURRENT_BYTE_GAIN_MODEL,
            "kept_commit_family_model": EXP44_DIRECT_UPDATE_MODEL,
            "kept_read_baseline_model": EXP46_TIER_B_MODEL,
            "kept_write_tier_b_baseline_model": exp48.TIER_B_WRITE_FUSED_COMMIT_MODEL,
            "candidate_model": TIER_B_WRITE_COVERAGE_MODEL,
            "hot_window_budgets": {
                spec.pool_name: _derive_hot_window_budget(spec.compressed_slot_budget)
                for spec in STRESS_SPECS
            },
            "tier_b_operations": [
                "point_write_word",
                "point_increment_word",
                "compare_and_swap_word",
            ],
        },
    )
    write_csv(
        EXP49_RESULTS_DIR / "tier_b_write_coverage_v1_byte_gain_baseline_summary.csv",
        baseline_rows,
        list(exp42.ControllerSummaryRow.__dataclass_fields__),
    )
    write_csv(
        EXP49_RESULTS_DIR / "tier_b_write_coverage_v1_slot_rows.csv",
        slot_rows,
        list(WorkingSetSlotRow.__dataclass_fields__),
    )
    write_csv(
        EXP49_RESULTS_DIR / "tier_b_write_coverage_v1_pool_summary.csv",
        summary_rows,
        list(WorkingSetSummaryRow.__dataclass_fields__),
    )
    write_csv(
        EXP49_RESULTS_DIR / "tier_b_write_coverage_v1_model_comparison.csv",
        comparison_rows,
        list(WorkingSetComparisonRow.__dataclass_fields__),
    )
    write_csv(
        EXP49_RESULTS_DIR / "tier_b_write_coverage_v1_candidate_summary.csv",
        candidate_rows,
        list(WorkingSetCandidateRow.__dataclass_fields__),
    )
    write_csv(
        EXP49_RESULTS_DIR / "tier_b_write_coverage_v1_failure_modes.csv",
        failure_rows,
        list(WorkingSetFailureModeRow.__dataclass_fields__),
    )
    write_reports(baseline_rows, summary_rows, comparison_rows, candidate_rows, failure_rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
