from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from simulator.operators.word64 import (
    CompareAndSwapWordQuery,
    EqualityFirstMatchQuery,
    OperatorExecution,
    PointIncrementWordQuery,
    PointReadWordQuery,
    PointWriteWordQuery,
    UpdateExecution,
    UpdatePreview,
    WORD_SIZE,
    build_update_execution,
    execute_raw_equality_first_match,
    execute_raw_point_read_word,
    preview_update,
    read_latency_proxy,
)
from simulator.page_formats.fixed_size_line import LINE_SIZE, WORDS_PER_LINE
from simulator.page_formats.raw import RawFormat

from . import backing_direct_update_v1 as exp44
from . import backing_compressed_working_set_v1 as exp43
from . import controller_deployment_v1 as exp30
from . import irregular_boundary_v3 as exp29
from . import stack_broader_v3 as exp28
from . import stack_frontier_interface_v1 as exp42
from .common import read_csv, write_csv, write_json
from .operator_probes import words_from_page
from .residency_policy import PagePoolSlot, _repack_cost, _timeline_rle, _workload_support_label


REPORT_DATE = "2026-03-26"
EXP45_RESULTS_DIR = Path("results/exp45_bounded_exact_patch_overlay_v1")
EXPERIMENT_DIR = Path("experiments/exp45_bounded_exact_patch_overlay_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-26.md"
RESULTS_REPORT_PATH = EXP45_RESULTS_DIR / "bounded_exact_patch_overlay_v1_report.md"
EXP42_POOL_SUMMARY_PATH = (
    Path("results/exp42_stack_frontier_interface_v1/stack_frontier_interface_v1_pool_summary.csv")
)

CURRENT_BYTE_GAIN_MODEL = "BYTE_GAIN_CONTROLLER_V1"
EXP43_WORKING_SET_MODEL = exp43.BACKING_WORKING_SET_MODEL
EXP44_DIRECT_UPDATE_MODEL = exp44.BACKING_DIRECT_UPDATE_MODEL
PATCH_OVERLAY_MODEL = "BOUNDED_EXACT_PATCH_OVERLAY_V1"
OVERLAY_MAX_LINES = 2
OVERLAY_HEADER_BYTES = 4
OVERLAY_LINE_INDEX_BYTES = 2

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
    overlay_lines: dict[int, bytes] = field(default_factory=dict)
    ever_backed_compressed: bool = False
    current_hot_streak_length: int = 0
    hot_streak_lengths: list[int] = field(default_factory=list)
    compressed_access_count: int = 0
    compressed_write_count: int = 0
    hot_access_count: int = 0
    hot_write_count: int = 0
    overlay_hit_count: int = 0
    overlay_allocation_count: int = 0
    overlay_overflow_count: int = 0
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
    first_overlay_overflow_access: int = 0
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
    overlay_hit_count: int
    overlay_hit_rate: float
    overlay_allocation_count: int
    overlay_allocation_rate: float
    overlay_overflow_count: int
    overlay_overflow_rate: float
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
    first_overlay_overflow_access: int
    final_backing_format_name: str
    final_overlay_entry_count: int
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
    overlay_hit_count: int
    overlay_hit_rate: float
    overlay_allocation_count: int
    overlay_allocation_rate: float
    overlay_overflow_count: int
    overlay_overflow_rate: float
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
    time_weighted_average_overlay_bytes_resident: float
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
    exp45_guarded_v6_capacity_multiplier: float
    exp45_guarded_v7_capacity_multiplier: float
    exp45_guarded_v6_minus_exp44_guarded_v6: float
    exp45_guarded_v7_minus_exp44_guarded_v7: float
    exp45_guarded_v7_minus_exp43_guarded_v7: float
    exp45_guarded_v7_minus_exp45_guarded_v6: float
    exp44_guarded_v6_hot_materialization_count: int
    exp45_guarded_v6_hot_materialization_count: int
    exp44_guarded_v6_hot_window_demotion_rate: float
    exp45_guarded_v6_hot_window_demotion_rate: float
    exp44_guarded_v6_bytes_touched_proxy: int
    exp45_guarded_v6_bytes_touched_proxy: int
    exp45_guarded_v6_overlay_hit_rate: float
    exp45_guarded_v6_overlay_allocation_rate: float
    exp45_guarded_v6_overlay_overflow_rate: float
    exp44_guarded_v7_fraction_accesses_served_while_compressed: float
    exp45_guarded_v7_fraction_accesses_served_while_compressed: float
    exp44_guarded_v7_hot_materialization_count: int
    exp45_guarded_v7_hot_materialization_count: int
    exp44_guarded_v7_hot_window_demotion_rate: float
    exp45_guarded_v7_hot_window_demotion_rate: float
    exp44_guarded_v7_bytes_touched_proxy: int
    exp45_guarded_v7_bytes_touched_proxy: int
    exp45_guarded_v7_backing_update_success_rate: float
    exp45_guarded_v7_backing_direct_success_rate: float
    exp45_guarded_v7_overlay_hit_rate: float
    exp45_guarded_v7_overlay_allocation_rate: float
    exp45_guarded_v7_overlay_overflow_rate: float
    exp45_guarded_v7_format_promotion_rate: float
    best_guarded_v7_model: str
    note: str


@dataclass
class WorkingSetCandidateRow:
    model_name: str
    exact_correct_all_pools: bool
    no_new_spill16_promotion_regression: bool
    spill16_pool_count_within_exp44_tolerance: int
    spill14_pool_count_better_capacity_than_exp44: int
    spill14_pool_count_lower_hot_materializations_than_exp44: int
    spill14_pool_count_lower_demotion_rate_than_exp44: int
    spill16_pool_count_lower_bytes_touched_than_exp44: int
    spill16_same_policy_positive_count: int
    min_spill16_delta_vs_exp44: float
    max_spill16_delta_vs_exp44: float
    min_spill14_delta_vs_exp44: float
    max_spill14_delta_vs_exp44: float
    min_same_model_guarded_v7_minus_guarded_v6: float
    max_same_model_guarded_v7_minus_guarded_v6: float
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


def _overlay_active(state: WorkingSetPageState) -> bool:
    return bool(state.overlay_lines)


def _overlay_metadata_bytes_for_count(entry_count: int) -> int:
    if entry_count <= 0:
        return 0
    return OVERLAY_HEADER_BYTES + (entry_count * OVERLAY_LINE_INDEX_BYTES)


def _overlay_metadata_bytes(state: WorkingSetPageState) -> int:
    return _overlay_metadata_bytes_for_count(len(state.overlay_lines))


def _overlay_resident_bytes(state: WorkingSetPageState) -> int:
    if not state.overlay_lines:
        return 0
    return _overlay_metadata_bytes(state) + sum(len(line_bytes) for line_bytes in state.overlay_lines.values())


def _compressed_resident_bytes(state: WorkingSetPageState) -> int:
    return _backing_stored_size(state) + _overlay_resident_bytes(state)


def _query_line_index(query: object) -> int | None:
    if not isinstance(
        query,
        (
            PointReadWordQuery,
            PointWriteWordQuery,
            PointIncrementWordQuery,
            CompareAndSwapWordQuery,
        ),
    ):
        return None
    return query.logical_index // WORDS_PER_LINE


def _line_bounds(raw_size_bytes: int, line_index: int) -> tuple[int, int]:
    start = line_index * LINE_SIZE
    return start, min(start + LINE_SIZE, raw_size_bytes)


def _apply_overlay_to_page_bytes(page_bytes: bytes, overlay_lines: dict[int, bytes]) -> bytes:
    if not overlay_lines:
        return page_bytes
    patched = bytearray(page_bytes)
    for line_index, line_bytes in overlay_lines.items():
        start, end = _line_bounds(len(page_bytes), line_index)
        patched[start:end] = line_bytes[: end - start]
    return bytes(patched)


def _effective_page_bytes(state: WorkingSetPageState) -> bytes:
    return _apply_overlay_to_page_bytes(state.backing_page.decompress(), state.overlay_lines)


def _build_overlay_point_read_execution(
    state: WorkingSetPageState,
    query: PointReadWordQuery,
) -> OperatorExecution:
    line_index = query.logical_index // WORDS_PER_LINE
    line_bytes = state.overlay_lines[line_index]
    local_query = PointReadWordQuery(logical_index=query.logical_index % WORDS_PER_LINE)
    local_execution = execute_raw_point_read_word(line_bytes, local_query)
    return OperatorExecution(
        operator=local_execution.operator,
        query_spec=local_execution.query_spec,
        result_value=local_execution.result_value,
        result_digest=local_execution.result_digest,
        result_cardinality=local_execution.result_cardinality,
        bytes_touched_proxy=local_execution.bytes_touched_proxy,
        metadata_access_bytes_proxy=_overlay_metadata_bytes(state),
        decode_work_proxy=local_execution.decode_work_proxy,
        read_latency_proxy=read_latency_proxy(
            local_execution.bytes_touched_proxy,
            local_execution.decode_work_proxy,
        ),
    )


def _build_overlay_equality_execution(
    state: WorkingSetPageState,
    query: EqualityFirstMatchQuery,
) -> OperatorExecution:
    effective_bytes = _effective_page_bytes(state)
    raw_execution = execute_raw_equality_first_match(effective_bytes, query)
    bytes_touched = _compressed_resident_bytes(state) + raw_execution.bytes_touched_proxy
    metadata_bytes = (_backing_metadata_bytes(state) if _backing_is_compressed(state) else 0) + _overlay_metadata_bytes(
        state
    )
    decode_work = len(words_from_page(effective_bytes))
    return OperatorExecution(
        operator=raw_execution.operator,
        query_spec=raw_execution.query_spec,
        result_value=raw_execution.result_value,
        result_digest=raw_execution.result_digest,
        result_cardinality=raw_execution.result_cardinality,
        bytes_touched_proxy=bytes_touched,
        metadata_access_bytes_proxy=metadata_bytes,
        decode_work_proxy=decode_work,
        read_latency_proxy=read_latency_proxy(bytes_touched, decode_work),
    )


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


def _try_update_compressed_backing(
    state: WorkingSetPageState,
    *,
    query: object,
    access_index: int,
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


def _build_overlay_write_result(
    state: WorkingSetPageState,
    *,
    query: PointWriteWordQuery | PointIncrementWordQuery | CompareAndSwapWordQuery,
    line_index: int,
    allocating: bool,
) -> tuple[object, UpdateExecution]:
    effective_before = _effective_page_bytes(state)
    full_preview = preview_update(effective_before, query)
    line_start, line_end = _line_bounds(state.raw_size_bytes, line_index)
    updated_line_bytes = full_preview.updated_page_bytes[line_start:line_end]
    if allocating and full_preview.changed:
        state.overlay_lines[line_index] = updated_line_bytes
        state.overlay_allocation_count += 1
    elif not allocating:
        state.overlay_lines[line_index] = updated_line_bytes
    bytes_touched = (line_end - line_start) if allocating else WORD_SIZE
    metadata_bytes = _overlay_metadata_bytes(state)
    decode_work = 0 if allocating else 1
    write_amp = 0 if not full_preview.changed else ((line_end - line_start) if allocating else WORD_SIZE)
    execution = build_update_execution(
        query=query,
        preview=full_preview,
        bytes_touched_proxy=bytes_touched,
        metadata_access_bytes_proxy=metadata_bytes,
        decode_work_proxy=decode_work,
        write_amplification_proxy=write_amp,
    )
    return full_preview, execution


def _correct_backing_update_for_overlay(
    state: WorkingSetPageState,
    *,
    query: PointWriteWordQuery | PointIncrementWordQuery | CompareAndSwapWordQuery,
    preview: UpdatePreview,
    execution: UpdateExecution,
) -> tuple[UpdatePreview, UpdateExecution]:
    if not _overlay_active(state):
        return preview, execution
    corrected_preview = UpdatePreview(
        operator=preview.operator,
        logical_index=preview.logical_index,
        changed=preview.changed,
        compare_and_swap_success=preview.compare_and_swap_success,
        read_back_word=preview.read_back_word,
        updated_page_bytes=_effective_page_bytes(state),
    )
    corrected_execution = build_update_execution(
        query=query,
        preview=corrected_preview,
        bytes_touched_proxy=execution.bytes_touched_proxy,
        metadata_access_bytes_proxy=execution.metadata_access_bytes_proxy,
        decode_work_proxy=execution.decode_work_proxy,
        write_amplification_proxy=execution.write_amplification_proxy,
    )
    return corrected_preview, corrected_execution


def _materialize_hot_copy(state: WorkingSetPageState) -> CostOutcome:
    if _hot_copy_active(state):
        return CostOutcome(False, 0, 0, 0, 0)
    if state.routed_format_name == "RAW":
        state.hot_materialization_rejection_count += 1
        return CostOutcome(False, 0, 0, 0, 0)

    current_bytes = _effective_page_bytes(state)
    was_compressed_backing = _backing_is_compressed(state)
    backing_bytes = _backing_stored_size(state)
    backing_meta = _backing_metadata_bytes(state) if was_compressed_backing else 0
    overlay_bytes = _overlay_resident_bytes(state)
    overlay_meta = _overlay_metadata_bytes(state)
    state.hot_page = RawFormat().compress(current_bytes)
    state.hot_dirty = False
    state.overlay_lines.clear()
    state.hot_materialization_count += 1
    return CostOutcome(
        True,
        backing_bytes + overlay_bytes + len(current_bytes),
        backing_meta + overlay_meta,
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
    previous_overlay_bytes = _overlay_resident_bytes(state)
    previous_overlay_meta = _overlay_metadata_bytes(state)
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
                bytes_touched += previous_backing_bytes + previous_overlay_bytes + len(current_bytes)
                metadata_bytes += previous_backing_meta + previous_overlay_meta
                decode_work += previous_decode_work
                write_amp += len(current_bytes)
        else:
            state.backing_format = "RAW"
            state.backing_page = RawFormat().compress(current_bytes)
            bytes_touched += previous_backing_bytes + previous_overlay_bytes + len(current_bytes)
            metadata_bytes += previous_backing_meta + previous_overlay_meta
            decode_work += previous_decode_work
            write_amp += len(current_bytes)

    _finalize_hot_streak(state)
    state.hot_page = None
    state.hot_dirty = False
    state.hot_last_access_tick = -1
    state.overlay_lines.clear()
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
    overlay_bytes_timeline: list[int] = []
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
        prepared_read_execution: OperatorExecution | None = None
        prepared_write_preview: UpdatePreview | None = None
        prepared_write_execution: UpdateExecution | None = None
        line_index = _query_line_index(query)

        if _hot_copy_active(state):
            served_from = "hot_window"
            current_page = state.hot_page
        elif _backing_is_compressed(state) and is_read:
            served_from = "compressed_backing"
            current_format = state.backing_format
            current_page = state.backing_page
            if _overlay_active(state):
                if isinstance(query, PointReadWordQuery) and line_index in state.overlay_lines:
                    prepared_read_execution = _build_overlay_point_read_execution(state, query)
                    state.overlay_hit_count += 1
                elif isinstance(query, EqualityFirstMatchQuery):
                    prepared_read_execution = _build_overlay_equality_execution(state, query)
                    state.overlay_hit_count += 1
        elif _backing_is_compressed(state) and not is_read:
            if line_index is not None and line_index in state.overlay_lines:
                served_from = "compressed_backing"
                current_format = state.backing_format
                current_page = state.backing_page
                prepared_write_preview, prepared_write_execution = _build_overlay_write_result(
                    state,
                    query=query,
                    line_index=line_index,
                    allocating=False,
                )
                state.overlay_hit_count += 1
            else:
                backing_update_outcome = _try_update_compressed_backing(
                    state,
                    query=query,
                    access_index=access_index,
                )
                if backing_update_outcome.success:
                    served_from = "compressed_backing"
                    current_format = state.backing_format
                    current_page = state.backing_page
                    prepared_write_preview, prepared_write_execution = _correct_backing_update_for_overlay(
                        state,
                        query=query,
                        preview=backing_update_outcome.preview,
                        execution=backing_update_outcome.execution,
                    )
                else:
                    if backing_update_outcome.execution is not None:
                        failed_attempt_cost = _execution_cost(backing_update_outcome.execution)
                        _record_costs(state, failed_attempt_cost)
                        cumulative_bytes += failed_attempt_cost.bytes_touched_proxy
                        cumulative_metadata += failed_attempt_cost.metadata_access_bytes_proxy
                        cumulative_decode += failed_attempt_cost.decode_work_proxy
                        cumulative_write_amp += failed_attempt_cost.write_amplification_proxy
                    if (
                        line_index is not None
                        and len(state.overlay_lines) < OVERLAY_MAX_LINES
                        and state.routed_format_name != "RAW"
                    ):
                        served_from = "compressed_backing"
                        current_format = state.backing_format
                        current_page = state.backing_page
                        prepared_write_preview, prepared_write_execution = _build_overlay_write_result(
                            state,
                            query=query,
                            line_index=line_index,
                            allocating=True,
                        )
                        if line_index in state.overlay_lines:
                            state.overlay_hit_count += 1
                    else:
                        if line_index is not None and len(state.overlay_lines) >= OVERLAY_MAX_LINES:
                            state.overlay_overflow_count += 1
                            if state.first_overlay_overflow_access == 0:
                                state.first_overlay_overflow_access = access_index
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
            execution = prepared_read_execution or exp29.exp23._execute_read(current_format, current_page, query)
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
            elif served_from == "hot_window":
                state.hot_access_count += 1
                state.current_hot_streak_length += 1
        else:
            total_writes += 1
            state.write_total += 1
            if prepared_write_execution is not None and prepared_write_preview is not None:
                preview = prepared_write_preview
                execution = prepared_write_execution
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
            sum(_compressed_resident_bytes(item) for item in states.values() if _backing_is_compressed(item))
        )
        overlay_bytes_timeline.append(sum(_overlay_resident_bytes(item) for item in states.values()))
        hot_window_bytes_timeline.append(sum(item.raw_size_bytes for item in states.values() if _hot_copy_active(item)))
        resident_bytes_timeline.append(
            sum(_backing_stored_size(item) for item in states.values())
            + sum(_overlay_resident_bytes(item) for item in states.values())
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
                model_name=PATCH_OVERLAY_MODEL,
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
                overlay_hit_count=state.overlay_hit_count,
                overlay_hit_rate=_round_fraction(
                    state.overlay_hit_count,
                    slot.target_operation_count,
                ),
                overlay_allocation_count=state.overlay_allocation_count,
                overlay_allocation_rate=_round_fraction(
                    state.overlay_allocation_count,
                    max(state.write_total, 1),
                ),
                overlay_overflow_count=state.overlay_overflow_count,
                overlay_overflow_rate=_round_fraction(
                    state.overlay_overflow_count,
                    max(state.write_total, 1),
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
                first_overlay_overflow_access=state.first_overlay_overflow_access,
                final_backing_format_name=state.backing_format if _backing_is_compressed(state) else "RAW",
                final_overlay_entry_count=len(state.overlay_lines),
                hot_copy_active_at_end=_hot_copy_active(state),
                cumulative_bytes_touched_proxy=state.cumulative_bytes_touched_proxy,
                cumulative_metadata_access_bytes_proxy=state.cumulative_metadata_access_bytes_proxy,
                cumulative_decode_work_proxy=state.cumulative_decode_work_proxy,
                cumulative_write_amplification_proxy=state.cumulative_write_amplification_proxy,
                note=(
                    "Compressed backing stayed exact, used a tiny bounded overlay after direct-backing failures, and only fell into the hot window when both bounded paths failed closed."
                    if exact_correct
                    else "Backing-direct-update plus overlay path lost exactness and needs investigation."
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
        model_name=PATCH_OVERLAY_MODEL,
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
        overlay_hit_count=sum(row.overlay_hit_count for row in slot_rows),
        overlay_hit_rate=_round_fraction(
            sum(row.overlay_hit_count for row in slot_rows),
            max(len(access_schedule), 1),
        ),
        overlay_allocation_count=sum(row.overlay_allocation_count for row in slot_rows),
        overlay_allocation_rate=_round_fraction(
            sum(row.overlay_allocation_count for row in slot_rows),
            max(total_writes, 1),
        ),
        overlay_overflow_count=sum(row.overlay_overflow_count for row in slot_rows),
        overlay_overflow_rate=_round_fraction(
            sum(row.overlay_overflow_count for row in slot_rows),
            max(total_writes, 1),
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
        time_weighted_average_overlay_bytes_resident=_average(overlay_bytes_timeline),
        time_weighted_average_total_bytes_resident=average_total_resident_bytes,
        time_weighted_average_hot_window_bytes_resident=_average(hot_window_bytes_timeline),
        effective_capacity_multiplier=effective_capacity_multiplier,
        long_enough_to_matter=long_enough_to_matter,
        supports_original_ram_idea=support_label,
        ranking_within_pool=0,
        note=f"{stack_name} bounded-exact-patch-overlay summary.",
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
    exp45_rows: list[WorkingSetSummaryRow],
) -> list[WorkingSetComparisonRow]:
    baseline_by_key = {(row.pool_name, row.stack_name): row for row in baseline_rows}
    exp43_by_key = {(row.pool_name, row.stack_name): row for row in exp43_rows}
    exp44_by_key = {(row.pool_name, row.stack_name): row for row in exp44_rows}
    exp45_by_key = {(row.pool_name, row.stack_name): row for row in exp45_rows}
    rows: list[WorkingSetComparisonRow] = []
    for spec in STRESS_SPECS:
        exp42_guarded_v6 = baseline_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp42_guarded_v7 = baseline_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp43_guarded_v6 = exp43_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp43_guarded_v7 = exp43_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp44_guarded_v6 = exp44_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp44_guarded_v7 = exp44_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp45_guarded_v6 = exp45_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp45_guarded_v7 = exp45_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        spill16_models = {
            CURRENT_BYTE_GAIN_MODEL: exp42_guarded_v7.effective_capacity_multiplier,
            EXP43_WORKING_SET_MODEL: exp43_guarded_v7.effective_capacity_multiplier,
            EXP44_DIRECT_UPDATE_MODEL: exp44_guarded_v7.effective_capacity_multiplier,
            PATCH_OVERLAY_MODEL: exp45_guarded_v7.effective_capacity_multiplier,
        }
        best_value = max(spill16_models.values())
        best_names = [name for name, value in spill16_models.items() if value == best_value]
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
                exp45_guarded_v6_capacity_multiplier=exp45_guarded_v6.effective_capacity_multiplier,
                exp45_guarded_v7_capacity_multiplier=exp45_guarded_v7.effective_capacity_multiplier,
                exp45_guarded_v6_minus_exp44_guarded_v6=round(
                    exp45_guarded_v6.effective_capacity_multiplier
                    - exp44_guarded_v6.effective_capacity_multiplier,
                    3,
                ),
                exp45_guarded_v7_minus_exp44_guarded_v7=round(
                    exp45_guarded_v7.effective_capacity_multiplier
                    - exp44_guarded_v7.effective_capacity_multiplier,
                    3,
                ),
                exp45_guarded_v7_minus_exp43_guarded_v7=round(
                    exp45_guarded_v7.effective_capacity_multiplier
                    - exp43_guarded_v7.effective_capacity_multiplier,
                    3,
                ),
                exp45_guarded_v7_minus_exp45_guarded_v6=round(
                    exp45_guarded_v7.effective_capacity_multiplier
                    - exp45_guarded_v6.effective_capacity_multiplier,
                    3,
                ),
                exp44_guarded_v6_hot_materialization_count=exp44_guarded_v6.hot_materialization_count,
                exp45_guarded_v6_hot_materialization_count=exp45_guarded_v6.hot_materialization_count,
                exp44_guarded_v6_hot_window_demotion_rate=exp44_guarded_v6.hot_window_demotion_rate,
                exp45_guarded_v6_hot_window_demotion_rate=exp45_guarded_v6.hot_window_demotion_rate,
                exp44_guarded_v6_bytes_touched_proxy=exp44_guarded_v6.cumulative_bytes_touched_proxy,
                exp45_guarded_v6_bytes_touched_proxy=exp45_guarded_v6.cumulative_bytes_touched_proxy,
                exp45_guarded_v6_overlay_hit_rate=exp45_guarded_v6.overlay_hit_rate,
                exp45_guarded_v6_overlay_allocation_rate=exp45_guarded_v6.overlay_allocation_rate,
                exp45_guarded_v6_overlay_overflow_rate=exp45_guarded_v6.overlay_overflow_rate,
                exp44_guarded_v7_fraction_accesses_served_while_compressed=(
                    exp44_guarded_v7.fraction_accesses_served_while_compressed
                ),
                exp45_guarded_v7_fraction_accesses_served_while_compressed=(
                    exp45_guarded_v7.fraction_accesses_served_while_compressed
                ),
                exp44_guarded_v7_hot_materialization_count=exp44_guarded_v7.hot_materialization_count,
                exp45_guarded_v7_hot_materialization_count=exp45_guarded_v7.hot_materialization_count,
                exp44_guarded_v7_hot_window_demotion_rate=exp44_guarded_v7.hot_window_demotion_rate,
                exp45_guarded_v7_hot_window_demotion_rate=exp45_guarded_v7.hot_window_demotion_rate,
                exp44_guarded_v7_bytes_touched_proxy=exp44_guarded_v7.cumulative_bytes_touched_proxy,
                exp45_guarded_v7_bytes_touched_proxy=exp45_guarded_v7.cumulative_bytes_touched_proxy,
                exp45_guarded_v7_backing_update_success_rate=exp45_guarded_v7.backing_update_success_rate,
                exp45_guarded_v7_backing_direct_success_rate=exp45_guarded_v7.backing_direct_success_rate,
                exp45_guarded_v7_overlay_hit_rate=exp45_guarded_v7.overlay_hit_rate,
                exp45_guarded_v7_overlay_allocation_rate=exp45_guarded_v7.overlay_allocation_rate,
                exp45_guarded_v7_overlay_overflow_rate=exp45_guarded_v7.overlay_overflow_rate,
                exp45_guarded_v7_format_promotion_rate=exp45_guarded_v7.format_promotion_rate,
                best_guarded_v7_model=best_model,
                note="Compare Exp42, Exp43, Exp44, and Exp45 on the unchanged long pools with the overlay only after Exp44 fails closed.",
            )
        )
    return rows


def _build_candidate_rows(
    exp44_rows: list[exp44.WorkingSetSummaryRow],
    exp45_rows: list[WorkingSetSummaryRow],
    comparison_rows: list[WorkingSetComparisonRow],
) -> list[WorkingSetCandidateRow]:
    exp44_guarded_v7_by_pool = {row.pool_name: row for row in exp44_rows if row.stack_name == GUARDED_V7_STACK}
    exp45_guarded_v7_rows = [row for row in exp45_rows if row.stack_name == GUARDED_V7_STACK]
    exact_correct_all = all(row.exact_correct for row in exp45_guarded_v7_rows)
    no_new_spill16_promotion_regression = all(
        row.format_promotion_count <= exp44_guarded_v7_by_pool[row.pool_name].format_promotion_count
        for row in exp45_guarded_v7_rows
    )
    spill16_within_exp44_tolerance_count = sum(
        1 for row in comparison_rows if row.exp45_guarded_v7_minus_exp44_guarded_v7 >= -0.005
    )
    spill14_better_capacity_count = sum(
        1 for row in comparison_rows if row.exp45_guarded_v6_minus_exp44_guarded_v6 > 0.0
    )
    spill14_lower_hot_materialization_count = sum(
        1
        for row in comparison_rows
        if row.exp45_guarded_v6_hot_materialization_count < row.exp44_guarded_v6_hot_materialization_count
    )
    spill14_lower_demotion_rate_count = sum(
        1
        for row in comparison_rows
        if row.exp45_guarded_v6_hot_window_demotion_rate < row.exp44_guarded_v6_hot_window_demotion_rate
    )
    spill16_lower_bytes_touched_count = sum(
        1 for row in comparison_rows if row.exp45_guarded_v7_bytes_touched_proxy < row.exp44_guarded_v7_bytes_touched_proxy
    )
    spill16_same_policy_positive_count = sum(
        1 for row in comparison_rows if row.exp45_guarded_v7_minus_exp45_guarded_v6 > 0.0
    )
    min_spill16_delta_vs_exp44 = min(row.exp45_guarded_v7_minus_exp44_guarded_v7 for row in comparison_rows)
    max_spill16_delta_vs_exp44 = max(row.exp45_guarded_v7_minus_exp44_guarded_v7 for row in comparison_rows)
    min_spill14_delta_vs_exp44 = min(row.exp45_guarded_v6_minus_exp44_guarded_v6 for row in comparison_rows)
    max_spill14_delta_vs_exp44 = max(row.exp45_guarded_v6_minus_exp44_guarded_v6 for row in comparison_rows)
    min_same_policy_delta = min(row.exp45_guarded_v7_minus_exp45_guarded_v6 for row in comparison_rows)
    max_same_policy_delta = max(row.exp45_guarded_v7_minus_exp45_guarded_v6 for row in comparison_rows)

    if (
        exact_correct_all
        and no_new_spill16_promotion_regression
        and spill16_within_exp44_tolerance_count == len(comparison_rows)
        and spill14_better_capacity_count >= 2
        and spill14_lower_demotion_rate_count >= 2
        and spill16_same_policy_positive_count == len(comparison_rows)
    ):
        verdict = "winner"
        note = (
            "The bounded overlay rescued the remaining spill14 cases in enough pools without giving back the Exp44 spill16 fast path."
        )
        next_missing_idea = "none"
    elif (
        exact_correct_all
        and no_new_spill16_promotion_regression
        and spill16_within_exp44_tolerance_count == len(comparison_rows)
        and (
            spill14_better_capacity_count > 0
            or spill14_lower_hot_materialization_count > 0
            or spill14_lower_demotion_rate_count > 0
        )
    ):
        verdict = "partial_progress"
        note = (
            "The bounded overlay rescued spill14 cleanly, but spill16 no longer kept a meaningful same-model lead over spill14."
        )
        next_missing_idea = "Tier B fused decode+op work"
    else:
        verdict = "not_kept"
        note = (
            "The bounded overlay stayed exact, but it did not improve spill14 enough to justify the added bounded mechanism."
        )
        next_missing_idea = "Tier B fused decode+op work"

    return [
        WorkingSetCandidateRow(
            model_name=PATCH_OVERLAY_MODEL,
            exact_correct_all_pools=exact_correct_all,
            no_new_spill16_promotion_regression=no_new_spill16_promotion_regression,
            spill16_pool_count_within_exp44_tolerance=spill16_within_exp44_tolerance_count,
            spill14_pool_count_better_capacity_than_exp44=spill14_better_capacity_count,
            spill14_pool_count_lower_hot_materializations_than_exp44=spill14_lower_hot_materialization_count,
            spill14_pool_count_lower_demotion_rate_than_exp44=spill14_lower_demotion_rate_count,
            spill16_pool_count_lower_bytes_touched_than_exp44=spill16_lower_bytes_touched_count,
            spill16_same_policy_positive_count=spill16_same_policy_positive_count,
            min_spill16_delta_vs_exp44=min_spill16_delta_vs_exp44,
            max_spill16_delta_vs_exp44=max_spill16_delta_vs_exp44,
            min_spill14_delta_vs_exp44=min_spill14_delta_vs_exp44,
            max_spill14_delta_vs_exp44=max_spill14_delta_vs_exp44,
            min_same_model_guarded_v7_minus_guarded_v6=min_same_policy_delta,
            max_same_model_guarded_v7_minus_guarded_v6=max_same_policy_delta,
            next_missing_idea=next_missing_idea,
            verdict=verdict,
            note=note,
        )
    ]


def _build_failure_rows(slot_rows: list[WorkingSetSlotRow]) -> list[WorkingSetFailureModeRow]:
    rows: list[WorkingSetFailureModeRow] = []
    for row in slot_rows:
        if (
            row.backing_update_attempt_count > 0
            and row.backing_update_success_count == 0
            and row.overlay_allocation_count == 0
        ):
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
                    note="Every compressed-backing write attempt fell through to RAW hot-copy materialization without the overlay rescuing the page.",
                )
            )
        if row.overlay_overflow_count > 0:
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
                    failure_kind="overlay_overflow_fallback",
                    failure_count=row.overlay_overflow_count,
                    first_failure_access=row.first_overlay_overflow_access,
                    routed_format_name=row.routed_format_name,
                    note="The bounded overlay filled up and the page had to fall back to RAW hot-copy materialization.",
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


def run_bounded_exact_patch_overlay_v1(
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
        backing_summary_rows,
    )
    candidate_rows = _build_candidate_rows(
        exp44_summary_rows,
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
    smallest_comparison = next(row for row in comparison_rows if row.pool_name == smallest_pool)
    largest_comparison = next(row for row in comparison_rows if row.pool_name == largest_pool)
    guarded_small = by_key[(smallest_pool, GUARDED_V7_STACK)]
    guarded_large = by_key[(largest_pool, GUARDED_V7_STACK)]
    spill14_helpful_pools = candidate_rows[0].spill14_pool_count_better_capacity_than_exp44
    spill16_safe_pools = candidate_rows[0].spill16_pool_count_within_exp44_tolerance

    lines = [
        "## Plain-Language Summary",
        (
            "1. Did the bounded overlay improve spill14 without hurting spill16? "
            + (
                "Yes. Spill14 improved in enough long pools and spill16 stayed on the Exp44 fast path."
                if verdict == "winner"
                else (
                    "Partly. The overlay rescued some spill14 writes, but the gain was too narrow to call a new kept step."
                    if verdict == "partial_progress"
                    else "No. The overlay stayed exact, but it did not help spill14 enough to justify keeping it."
                )
            )
        ),
        f"2. Progress level: {progress_label}.",
        (
            f"3. What worked in simple words? `{GUARDED_V7_STACK}` stayed exact in the new model, reached "
            f"`{guarded_small.effective_capacity_multiplier}x` on `{smallest_pool}`, reached "
            f"`{guarded_large.effective_capacity_multiplier}x` on `{largest_pool}`, kept spill16 within the Exp44 tolerance in "
            f"`{spill16_safe_pools}` of `3` long pools, and improved spill14 capacity in `{spill14_helpful_pools}` of `3` pools."
        ),
        (
            "4. Why does this matter? The overlay only appears after the Exp44 direct path fails closed, so any win here is a clean signal about whether a tiny bounded exact buffer can rescue the remaining spill14 writes."
        ),
        (
            "5. What is still broken? "
            + (
                f"Spill16 still only beat spill14 by `{largest_comparison.exp45_guarded_v7_minus_exp45_guarded_v6:+.3f}x` "
                f"to `{smallest_comparison.exp45_guarded_v7_minus_exp45_guarded_v6:+.3f}x`, so the family gap is still narrower than we want."
                if candidate_rows[0].spill16_same_policy_positive_count > 0
                else (
                    f"Spill14 still did not recover broadly enough, even after the overlay, and the same-model spill16 minus spill14 delta stayed weak."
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
    spill14_failures = [row for row in failure_rows if row.stack_name == GUARDED_V6_STACK]
    spill16_failures = [row for row in failure_rows if row.stack_name == GUARDED_V7_STACK]
    lines = [f"# Experiment 45 Report — {REPORT_DATE}", ""]
    lines.extend(summary_lines)
    lines.extend(
        [
            "## Hypothesis",
            (
                "If Exp44 found the right exact write path, then the next smallest honest step is a tiny bounded exact overlay: "
                "keep the Exp44 direct backing-update path first, and only allocate a bounded line overlay when that direct compressed path fails closed."
            ),
            "",
            "## Design",
            "- Keep taxonomy unchanged.",
            "- Keep selector routing fixed.",
            "- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.",
            "- Keep `IRREGULAR_LINE_V6_SPILL16` fixed and `IRREGULAR_LINE_V6_SPILL14` fixed.",
            "- Compare against Exp42 `BYTE_GAIN_ADMISSION_V1`, Exp43 `BACKING_COMPRESSED_WORKING_SET_V1`, and Exp44 `BACKING_DIRECT_UPDATE_V1` directly.",
            "- Reuse the Exp30 long pools and schedules unchanged.",
            "- Keep the Exp44 compressed-backing plus bounded hot-window deployment model.",
            "- Keep the Exp44 direct-backing update path as the first write attempt.",
            "- Add a two-line bounded exact overlay on compressed backing only after the Exp44 direct path fails closed.",
            "- Reads consult the overlay first when it exists; point reads can hit the overlay directly, and equality reads rebuild the exact effective page view.",
            "- Overlay overflow or unsafe cases fail closed to the existing RAW hot-copy path.",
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
            "- time-weighted overlay bytes resident",
            "- time-weighted total resident bytes",
            "- fraction accesses served while compressed backing",
            "- direct backing-update success rate",
            "- overlay hit, allocation, and overflow rates",
            "- hot-materialization count and hot-window demotion rate",
            "- bytes touched proxy",
            "- write amplification proxy",
            "- format promotion rate",
            "",
            "## Guarded Comparison",
        ]
    )
    for comparison in comparison_rows:
        lines.append(
            f"- `{comparison.pool_name}` / spill14: Exp42 `{comparison.exp42_guarded_v6_capacity_multiplier}x`, "
            f"Exp43 `{comparison.exp43_guarded_v6_capacity_multiplier}x`, Exp44 `{comparison.exp44_guarded_v6_capacity_multiplier}x`, "
            f"Exp45 `{comparison.exp45_guarded_v6_capacity_multiplier}x`, Exp45 minus Exp44 `{comparison.exp45_guarded_v6_minus_exp44_guarded_v6:+.3f}x`."
        )
        lines.append(
            f"- `{comparison.pool_name}` / spill16: Exp42 `{comparison.exp42_guarded_v7_capacity_multiplier}x`, "
            f"Exp43 `{comparison.exp43_guarded_v7_capacity_multiplier}x`, Exp44 `{comparison.exp44_guarded_v7_capacity_multiplier}x`, "
            f"Exp45 `{comparison.exp45_guarded_v7_capacity_multiplier}x`, Exp45 minus Exp44 `{comparison.exp45_guarded_v7_minus_exp44_guarded_v7:+.3f}x`, "
            f"same-model spill16 minus spill14 `{comparison.exp45_guarded_v7_minus_exp45_guarded_v6:+.3f}x`."
        )

    lines.extend(["", "## Spill14 Rescue Path"])
    for comparison in comparison_rows:
        lines.append(
            f"- `{comparison.pool_name}`: spill14 hot-materializations moved from `{comparison.exp44_guarded_v6_hot_materialization_count}` to "
            f"`{comparison.exp45_guarded_v6_hot_materialization_count}`, demotion rate moved from "
            f"`{comparison.exp44_guarded_v6_hot_window_demotion_rate}` to `{comparison.exp45_guarded_v6_hot_window_demotion_rate}`, and bytes touched moved from "
            f"`{comparison.exp44_guarded_v6_bytes_touched_proxy}` to `{comparison.exp45_guarded_v6_bytes_touched_proxy}`."
        )
        lines.append(
            f"- `{comparison.pool_name}`: spill14 overlay hit `{comparison.exp45_guarded_v6_overlay_hit_rate}`, allocation "
            f"`{comparison.exp45_guarded_v6_overlay_allocation_rate}`, overflow `{comparison.exp45_guarded_v6_overlay_overflow_rate}`."
        )

    lines.extend(["", "## Spill16 Fast Path Check"])
    for comparison in comparison_rows:
        lines.append(
            f"- `{comparison.pool_name}`: spill16 compressed-served fraction moved from `{comparison.exp44_guarded_v7_fraction_accesses_served_while_compressed}` "
            f"to `{comparison.exp45_guarded_v7_fraction_accesses_served_while_compressed}`, hot-materializations moved from "
            f"`{comparison.exp44_guarded_v7_hot_materialization_count}` to `{comparison.exp45_guarded_v7_hot_materialization_count}`, and hot-window demotion rate moved from "
            f"`{comparison.exp44_guarded_v7_hot_window_demotion_rate}` to `{comparison.exp45_guarded_v7_hot_window_demotion_rate}`."
        )
        lines.append(
            f"- `{comparison.pool_name}`: spill16 bytes touched moved from `{comparison.exp44_guarded_v7_bytes_touched_proxy}` to "
            f"`{comparison.exp45_guarded_v7_bytes_touched_proxy}`, direct-backing success stayed at `{comparison.exp45_guarded_v7_backing_direct_success_rate}`, "
            f"overall backing-update success `{comparison.exp45_guarded_v7_backing_update_success_rate}`, overlay hit `{comparison.exp45_guarded_v7_overlay_hit_rate}`, "
            f"allocation `{comparison.exp45_guarded_v7_overlay_allocation_rate}`, overflow `{comparison.exp45_guarded_v7_overlay_overflow_rate}`."
        )

    lines.extend(["", "## Observed limits or regressions"])
    for failure in spill14_failures[:6]:
        lines.append(
            f"- `{failure.pool_name}` / `{failure.page_id}`: `{failure.failure_kind}` first appeared at access `{failure.first_failure_access}`."
        )
    if spill16_failures:
        for failure in spill16_failures[:3]:
            lines.append(
                f"- spill16 regression warning: `{failure.pool_name}` / `{failure.page_id}` hit `{failure.failure_kind}` at access `{failure.first_failure_access}`."
            )
    else:
        lines.append("- No new guarded spill16 failure mode appeared in the overlay model.")

    lines.extend(
        [
            "",
            "## Conservative Conclusion",
            (
                "A tiny bounded exact overlay is the next kept write-path improvement on top of Exp44."
                if candidate_rows[0].verdict == "winner"
                else "A tiny bounded exact overlay is an honest next test on top of Exp44, but it did not clear the bar to become the next kept step."
            ),
            (
                "Exp45 kept the Exp44 deployment shape, routing, and page families fixed, so any gain or failure here is a clean architecture signal about whether a bounded exact overlay is enough."
            ),
            "",
            "**What did we learn that changes the next experiment?**",
            (
                "The bounded exact overlay was enough to justify staying on the same deployment model and pushing the exact write path one more step."
                if candidate_rows[0].verdict == "winner"
                else f"The next missing idea is `{candidate_rows[0].next_missing_idea}`."
            ),
        ]
    )
    return "\n".join(lines) + "\n"


def _build_readme_text() -> str:
    return "\n".join(
        [
            "# Exp45 Bounded Exact Patch Overlay V1",
            "",
            "## Goal",
            "Test whether Exp44's compressed-backing plus bounded hot-window model can rescue the remaining spill14 write failures with a tiny bounded exact overlay after the direct backing-update path fails closed.",
            "",
            "## Scope",
            "- exact-only",
            "- fixed taxonomy",
            "- fixed selector routing",
            "- fixed page families",
            "- overlay only after Exp44 direct backing update fails closed",
            "- no new page format and no return to controller-local retry metadata",
            "",
            "## How To Run",
            "- `make bounded-exact-patch-overlay-v1`",
            "- `make test`",
            "- `make realworld`",
            "- `make residency-policy`",
            "- `make lint`",
            "",
            "## Metrics",
            "- exact correctness",
            "- effective capacity multiplier",
            "- fraction served from compressed backing",
            "- direct backing-update success rate",
            "- overlay hit, allocation, and overflow rates",
            "- hot-materialization count and hot-window demotion rate",
            "- bytes touched proxy",
            "- write amplification proxy",
            "",
            "## Failure modes",
            "- overlay rarely triggers usefully",
            "- overlay adds cost without rescuing spill14 enough",
            "- spill16 loses the Exp44 fast path",
            "",
            "## Exit criteria",
            "- guarded spill16 stays within `-0.005x` of Exp44 in every unchanged long pool",
            "- guarded spill14 improves meaningfully on Exp44 in at least `2` of `3` pools",
            "- same-model spill16 minus spill14 stays positive",
            "- no exactness regression and no new guarded spill16 promotion regression",
        ]
    ) + "\n"


def _build_decisions_text(candidate_rows: list[WorkingSetCandidateRow]) -> str:
    candidate = candidate_rows[0]
    lines = [
        "# Decisions",
        "",
        f"- {REPORT_DATE}: Keep the Exp44 deployment model, taxonomy, selector routing, and page families fixed.",
        f"- {REPORT_DATE}: Keep Exp44 direct backing updates as the first write path and only add a bounded overlay after that path fails closed.",
        f"- {REPORT_DATE}: Keep the unchanged Exp30 long pools as the first comparison line.",
    ]
    if candidate.verdict == "winner":
        lines.append(
            f"- {REPORT_DATE}: Keep `{PATCH_OVERLAY_MODEL}` as the next write-path baseline on top of the Exp44 deployment model."
        )
    else:
        lines.append(
            f"- {REPORT_DATE}: `{PATCH_OVERLAY_MODEL}` did not win strongly enough; the next missing idea is `{candidate.next_missing_idea}`."
        )
    return "\n".join(lines) + "\n"


def _build_changelog_text(candidate_rows: list[WorkingSetCandidateRow]) -> str:
    candidate = candidate_rows[0]
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/bounded_exact_patch_overlay_v1.py` for the bounded overlay on top of Exp44's direct backing-update path.",
            f"- {REPORT_DATE}: added `tests/test_bounded_exact_patch_overlay_v1.py` for overlay allocation, overflow, and spill16 fast-path coverage.",
            f"- {REPORT_DATE}: saved machine-readable outputs under `results/exp45_bounded_exact_patch_overlay_v1/`.",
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
    parser = argparse.ArgumentParser(description="Run Exp45 bounded exact patch overlay study.")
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
    ) = run_bounded_exact_patch_overlay_v1(runs)

    EXP45_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    write_json(
        EXP45_RESULTS_DIR / "bounded_exact_patch_overlay_v1_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "baseline_model": CURRENT_BYTE_GAIN_MODEL,
            "candidate_model": PATCH_OVERLAY_MODEL,
            "overlay_max_lines": OVERLAY_MAX_LINES,
            "hot_window_budgets": {
                spec.pool_name: _derive_hot_window_budget(spec.compressed_slot_budget)
                for spec in STRESS_SPECS
            },
        },
    )
    write_csv(
        EXP45_RESULTS_DIR / "bounded_exact_patch_overlay_v1_byte_gain_baseline_summary.csv",
        baseline_rows,
        list(exp42.ControllerSummaryRow.__dataclass_fields__),
    )
    write_csv(
        EXP45_RESULTS_DIR / "bounded_exact_patch_overlay_v1_slot_rows.csv",
        slot_rows,
        list(WorkingSetSlotRow.__dataclass_fields__),
    )
    write_csv(
        EXP45_RESULTS_DIR / "bounded_exact_patch_overlay_v1_pool_summary.csv",
        summary_rows,
        list(WorkingSetSummaryRow.__dataclass_fields__),
    )
    write_csv(
        EXP45_RESULTS_DIR / "bounded_exact_patch_overlay_v1_model_comparison.csv",
        comparison_rows,
        list(WorkingSetComparisonRow.__dataclass_fields__),
    )
    write_csv(
        EXP45_RESULTS_DIR / "bounded_exact_patch_overlay_v1_candidate_summary.csv",
        candidate_rows,
        list(WorkingSetCandidateRow.__dataclass_fields__),
    )
    write_csv(
        EXP45_RESULTS_DIR / "bounded_exact_patch_overlay_v1_failure_modes.csv",
        failure_rows,
        list(WorkingSetFailureModeRow.__dataclass_fields__),
    )
    write_reports(baseline_rows, summary_rows, comparison_rows, candidate_rows, failure_rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
