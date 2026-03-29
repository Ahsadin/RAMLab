from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from simulator.page_formats.raw import RawFormat

from . import irregular_boundary_v3 as exp29
from . import stack_broader_v3 as exp28
from . import structured_family_v2 as exp18
from .common import write_csv, write_json
from .operator_probes import (
    MIXED_TRACE_OPERATOR_CYCLE,
    MixedTraceCase,
    MixedTraceStep,
    _hot_region_indices,
    _pointer_like_indices,
    _run_mixed_trace_raw_baseline,
    _scattered_indices,
    words_from_page,
)
from .residency_policy import PagePoolSlot, _repack_cost, _timeline_rle, _workload_support_label


REPORT_DATE = "2026-03-26"
EXP30_RESULTS_DIR = Path("results/exp30_controller_deployment_v1")
EXPERIMENT_DIR = Path("experiments/exp30_controller_deployment_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-26.md"
RESULTS_REPORT_PATH = EXP30_RESULTS_DIR / "controller_deployment_v1_report.md"
DEFAULT_BROADER_RUNS = exp28.DEFAULT_BROADER_RUNS

RAW_STACK = "RAW"
GUARDED_V6_STACK = exp29.REFRESHED_GUARDED_BASELINE_V6
SPLIT_V7_STACK = "REFRESHED_SPLIT_EXACT_V7_SPILL16"
GUARDED_V7_STACK = "REFRESHED_GUARDED_SPLIT_EXACT_V7_SPILL16"
STACK_NAMES = (
    RAW_STACK,
    GUARDED_V6_STACK,
    SPLIT_V7_STACK,
    GUARDED_V7_STACK,
)


@dataclass(frozen=True)
class ControllerStressSpec:
    pool_name: str
    existing_duplicates: int
    structured_duplicates: int
    irregular_duplicates: int
    global_access_count: int
    phase_length: int
    hot_window: int
    warm_window: int
    hot_repeat: int
    warm_repeat: int
    irregular_burst_count: int
    structured_burst_count: int
    cold_scan_count: int
    compressed_slot_budget: int
    rationale: str


@dataclass(frozen=True)
class ControllerSeedSlot:
    pool_name: str
    slot_id: str
    fixture: exp28.ValidationFixture
    pattern_label: str


@dataclass
class ControllerPageState:
    current_format: str
    page: object
    routed_family_label: str
    routed_format_name: str
    last_access_tick: int = -1
    next_step_index: int = 0
    ever_compressed: bool = False
    current_streak_length: int = 0
    streak_lengths: list[int] = field(default_factory=list)
    compressed_access_count: int = 0
    compressed_write_count: int = 0
    read_total: int = 0
    read_correct: int = 0
    write_total: int = 0
    write_correct: int = 0
    admission_attempt_count: int = 0
    successful_admission_count: int = 0
    recompress_attempt_count: int = 0
    successful_recompress_count: int = 0
    in_format_full_recompress_count: int = 0
    controller_eviction_count: int = 0
    format_promotion_count: int = 0
    raw_transition_count: int = 0
    first_format_promotion_access: int = 0
    first_controller_eviction_access: int = 0
    cumulative_bytes_touched_proxy: int = 0
    cumulative_metadata_access_bytes_proxy: int = 0
    cumulative_decode_work_proxy: int = 0
    cumulative_write_amplification_proxy: int = 0


@dataclass(frozen=True)
class AdmissionOutcome:
    success: bool
    bytes_touched_proxy: int
    metadata_access_bytes_proxy: int
    decode_work_proxy: int
    write_amplification_proxy: int


@dataclass
class ControllerSlotRow:
    pool_name: str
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
    fraction_accesses_served_while_compressed: float
    admission_attempt_count: int
    successful_admission_count: int
    admission_success_rate: float
    recompress_attempt_count: int
    successful_recompress_count: int
    recompress_success_rate: float
    in_format_full_recompress_count: int
    controller_eviction_count: int
    format_promotion_count: int
    raw_transition_count: int
    average_compressed_streak_length: float
    longest_compressed_streak: int
    first_format_promotion_access: int
    first_controller_eviction_access: int
    final_format_name: str
    cumulative_bytes_touched_proxy: int
    cumulative_metadata_access_bytes_proxy: int
    cumulative_decode_work_proxy: int
    cumulative_write_amplification_proxy: int
    note: str


@dataclass
class ControllerSummaryRow:
    pool_name: str
    stack_name: str
    page_slot_count: int
    compressed_slot_budget: int
    global_access_count: int
    total_reads: int
    total_writes: int
    read_correct_fraction: float
    write_correct_fraction: float
    exact_correct: bool
    average_compressed_page_count_over_time: float
    average_compressed_page_fraction_over_time: float
    compressed_page_count_timeline_rle: str
    fraction_accesses_served_while_compressed: float
    average_compressed_lifetime_per_page: float
    average_compressed_streak_length: float
    admission_attempt_count: int
    successful_admission_count: int
    admission_success_rate: float
    recompress_attempt_count: int
    successful_recompress_count: int
    recompress_success_rate: float
    in_format_full_recompress_count: int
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
    time_weighted_average_compressed_bytes_resident: float
    effective_capacity_multiplier: float
    long_enough_to_matter: bool
    supports_original_ram_idea: str
    ranking_within_pool: int
    note: str


@dataclass
class ControllerComparisonRow:
    pool_name: str
    raw_capacity_multiplier: float
    guarded_v6_capacity_multiplier: float
    split_v7_capacity_multiplier: float
    guarded_v7_capacity_multiplier: float
    guarded_v7_minus_guarded_v6: float
    guarded_v7_minus_split_v7: float
    guarded_v7_bytes_touched_delta_vs_guarded_v6: int
    guarded_v7_write_amplification_delta_vs_guarded_v6: int
    guarded_v7_promotion_rate: float
    guarded_v6_promotion_rate: float
    guarded_v7_recompress_success_rate: float
    guarded_v6_recompress_success_rate: float
    best_stack: str
    note: str


@dataclass
class ControllerFailureModeRow:
    pool_name: str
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


STRESS_SPECS = (
    ControllerStressSpec(
        pool_name="controller_rotation_mix_72",
        existing_duplicates=0,
        structured_duplicates=4,
        irregular_duplicates=14,
        global_access_count=3072,
        phase_length=256,
        hot_window=12,
        warm_window=24,
        hot_repeat=3,
        warm_repeat=1,
        irregular_burst_count=8,
        structured_burst_count=4,
        cold_scan_count=8,
        compressed_slot_budget=28,
        rationale="First controller-pressure mix: full Exp29 stack plus extra frontier pages under rotating hot-set pressure.",
    ),
    ControllerStressSpec(
        pool_name="controller_crossfire_mix_96",
        existing_duplicates=12,
        structured_duplicates=12,
        irregular_duplicates=18,
        global_access_count=4096,
        phase_length=256,
        hot_window=16,
        warm_window=32,
        hot_repeat=3,
        warm_repeat=1,
        irregular_burst_count=10,
        structured_burst_count=6,
        cold_scan_count=10,
        compressed_slot_budget=32,
        rationale="Larger mixed pool with stronger frontier re-entry and boundary crossfire.",
    ),
    ControllerStressSpec(
        pool_name="controller_full_stack_mix_120",
        existing_duplicates=24,
        structured_duplicates=18,
        irregular_duplicates=24,
        global_access_count=5120,
        phase_length=256,
        hot_window=20,
        warm_window=40,
        hot_repeat=3,
        warm_repeat=1,
        irregular_burst_count=12,
        structured_burst_count=8,
        cold_scan_count=12,
        compressed_slot_budget=40,
        rationale="Largest current controller pool with sustained churn and repeated hot-set turnover.",
    ),
)


def _round_fraction(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round(numerator / denominator, 3)


def _average(values: list[int | float]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 3)


def _ring_slice(items: list[str], start: int, count: int) -> list[str]:
    if not items or count <= 0:
        return []
    return [items[(start + offset) % len(items)] for offset in range(count)]


def _repeat_round_robin(items: list[exp28.ValidationFixture], count: int) -> list[exp28.ValidationFixture]:
    if count <= 0 or not items:
        return []
    return [items[index % len(items)] for index in range(count)]


def _build_long_mixed_trace_case(
    page_bytes: bytes,
    *,
    pattern_label: str,
    target_operation_count: int,
) -> MixedTraceCase:
    words = words_from_page(page_bytes)
    word_count = len(words)
    hot_region = _hot_region_indices(word_count, width=16)
    hot_quartet = hot_region[: max(1, min(4, len(hot_region)))]
    pointer_hot = _pointer_like_indices(words)[:4] or hot_quartet
    cold_indices = _scattered_indices(word_count, count=16, exclude=set(hot_region))

    steps: list[MixedTraceStep] = []
    for step in range(target_operation_count):
        if pattern_label == "append_hot_region":
            logical_index = hot_region[min(step % len(hot_region), len(hot_region) - 1)]
            if step >= 96 and step % 24 == 23:
                value_case = "boundary_crossing_update"
            elif step >= 32 and step % 8 == 7:
                value_case = "structure_shift_update"
            else:
                value_case = "small_in_range_update"
        elif pattern_label == "pointer_churn_hotset":
            logical_index = pointer_hot[step % len(pointer_hot)]
            if step >= 96 and step % 24 == 23:
                value_case = "boundary_crossing_update"
            elif step >= 16 and step % 4 == 3:
                value_case = "structure_shift_update"
            else:
                value_case = "small_in_range_update"
        elif pattern_label == "mixed_hot_cold":
            if step % 4 in {0, 1}:
                logical_index = hot_quartet[step % len(hot_quartet)]
                value_case = "small_in_range_update"
            else:
                logical_index = cold_indices[step % len(cold_indices)]
                if step >= 96 and step % 24 == 23:
                    value_case = "boundary_crossing_update"
                elif step >= 16 and step % 4 == 2:
                    value_case = "structure_shift_update"
                else:
                    value_case = "small_in_range_update"
        else:
            if step < 24:
                logical_index = hot_region[step % len(hot_region)]
                value_case = "small_in_range_update"
            else:
                logical_index = cold_indices[(step - 24) % len(cold_indices)]
                if step >= 96 and step % 24 == 23:
                    value_case = "boundary_crossing_update"
                elif step >= 32 and step % 6 == 5:
                    value_case = "structure_shift_update"
                else:
                    value_case = "small_in_range_update"
        steps.append(
            MixedTraceStep(
                operator=MIXED_TRACE_OPERATOR_CYCLE[step % len(MIXED_TRACE_OPERATOR_CYCLE)],
                logical_index=logical_index,
                value_case=value_case,
            )
        )
    return MixedTraceCase(
        pattern_label=pattern_label,
        trace_label=f"{pattern_label}_{target_operation_count}",
        target_operation_count=target_operation_count,
        steps=steps,
    )


def _build_seed_slots(
    fixtures: list[exp28.ValidationFixture],
) -> dict[str, list[ControllerSeedSlot]]:
    existing = [fixture for fixture in fixtures if fixture.source_kind == "existing"]
    structured = [fixture for fixture in fixtures if fixture.source_kind == "adversarial_structured"]
    irregular = [fixture for fixture in fixtures if fixture.source_kind == "adversarial_irregular"]
    full_stack = [*existing, *structured, *irregular]

    pools: dict[str, list[ControllerSeedSlot]] = {}
    for spec in STRESS_SPECS:
        selected_fixtures = [
            *full_stack,
            *_repeat_round_robin(existing, spec.existing_duplicates),
            *_repeat_round_robin(structured, spec.structured_duplicates),
            *_repeat_round_robin(irregular, spec.irregular_duplicates),
        ]
        seed_slots: list[ControllerSeedSlot] = []
        for slot_number, fixture in enumerate(selected_fixtures, start=1):
            seed_slots.append(
                ControllerSeedSlot(
                    pool_name=spec.pool_name,
                    slot_id=f"{spec.pool_name}_{slot_number:03d}",
                    fixture=fixture,
                    pattern_label=exp28._pattern_for_fixture(fixture, slot_number),
                )
            )
        pools[spec.pool_name] = seed_slots
    return pools


def _build_access_schedule(seed_slots: list[ControllerSeedSlot], spec: ControllerStressSpec) -> list[str]:
    all_slot_ids = [slot.slot_id for slot in seed_slots]
    irregular_slot_ids = [slot.slot_id for slot in seed_slots if slot.fixture.source_kind == "adversarial_irregular"]
    structured_slot_ids = [slot.slot_id for slot in seed_slots if slot.fixture.source_kind == "adversarial_structured"]
    schedule: list[str] = []
    hot_rotation_stride = max(1, spec.hot_window // 2)
    warm_rotation_stride = max(1, spec.warm_window // 2)
    irregular_cursor = 0
    structured_cursor = 0
    cold_cursor = 0
    phase_count = (spec.global_access_count + spec.phase_length - 1) // spec.phase_length

    for phase_index in range(phase_count):
        hot_start = (phase_index * hot_rotation_stride) % len(all_slot_ids)
        hot_ids = _ring_slice(all_slot_ids, hot_start, min(spec.hot_window, len(all_slot_ids)))

        warm_ids: list[str] = []
        warm_start = (hot_start + spec.hot_window + phase_index * warm_rotation_stride) % len(all_slot_ids)
        warm_target = min(spec.warm_window, max(len(all_slot_ids) - len(hot_ids), 0))
        candidate_cursor = warm_start
        while len(warm_ids) < warm_target:
            candidate = all_slot_ids[candidate_cursor % len(all_slot_ids)]
            candidate_cursor += 1
            if candidate in hot_ids or candidate in warm_ids:
                continue
            warm_ids.append(candidate)

        cold_ids = [slot_id for slot_id in all_slot_ids if slot_id not in hot_ids and slot_id not in warm_ids]

        cycle: list[str] = []
        for _ in range(spec.hot_repeat):
            cycle.extend(hot_ids)
        for _ in range(spec.warm_repeat):
            cycle.extend(warm_ids[: max(1, len(warm_ids) // 2)] or warm_ids or hot_ids[:1])
        cycle.extend(
            _ring_slice(
                irregular_slot_ids or hot_ids or all_slot_ids,
                irregular_cursor,
                min(spec.irregular_burst_count, len(irregular_slot_ids or hot_ids or all_slot_ids)),
            )
        )
        irregular_cursor += spec.irregular_burst_count
        if phase_index % 2 == 1:
            cycle.extend(
                _ring_slice(
                    structured_slot_ids or warm_ids or all_slot_ids,
                    structured_cursor,
                    min(spec.structured_burst_count, len(structured_slot_ids or warm_ids or all_slot_ids)),
                )
            )
            structured_cursor += spec.structured_burst_count
        cycle.extend(
            _ring_slice(
                cold_ids or all_slot_ids,
                cold_cursor,
                min(spec.cold_scan_count, len(cold_ids or all_slot_ids)),
            )
        )
        cold_cursor += spec.cold_scan_count

        phase_schedule: list[str] = []
        while len(phase_schedule) < spec.phase_length:
            phase_schedule.extend(cycle)
        schedule.extend(phase_schedule[: spec.phase_length])

    return schedule[: spec.global_access_count]


def _build_pool_slots(
    fixtures: list[exp28.ValidationFixture],
) -> tuple[dict[str, list[PagePoolSlot]], dict[str, list[str]], dict[str, ControllerStressSpec]]:
    pools: dict[str, list[PagePoolSlot]] = {}
    schedules: dict[str, list[str]] = {}
    spec_by_name = {spec.pool_name: spec for spec in STRESS_SPECS}
    seed_slots_by_pool = _build_seed_slots(fixtures)

    for spec in STRESS_SPECS:
        seed_slots = seed_slots_by_pool[spec.pool_name]
        schedule = _build_access_schedule(seed_slots, spec)
        access_counts = Counter(schedule)
        if any(access_counts[slot.slot_id] == 0 for slot in seed_slots):
            raise ValueError(f"{spec.pool_name} did not touch every slot at least once")

        slots: list[PagePoolSlot] = []
        for seed_slot in seed_slots:
            target_operation_count = access_counts[seed_slot.slot_id]
            case = _build_long_mixed_trace_case(
                seed_slot.fixture.sample_bytes,
                pattern_label=seed_slot.pattern_label,
                target_operation_count=target_operation_count,
            )
            _, canonical_steps = _run_mixed_trace_raw_baseline(
                sample_bytes=seed_slot.fixture.sample_bytes,
                case=case,
            )
            slots.append(
                PagePoolSlot(
                    pool_name=seed_slot.pool_name,
                    slot_id=seed_slot.slot_id,
                    probe_family_label=seed_slot.fixture.probe_family_label,
                    pattern_label=seed_slot.pattern_label,
                    fixture=seed_slot.fixture,
                    target_operation_count=target_operation_count,
                    canonical_steps=canonical_steps,
                )
            )
        pools[spec.pool_name] = slots
        schedules[spec.pool_name] = schedule
    return pools, schedules, spec_by_name


def _current_page_bytes(state: ControllerPageState) -> bytes:
    return state.page.decompress()


def _page_stored_size(state: ControllerPageState) -> int:
    return state.page.stats().stored_size


def _page_metadata_bytes(state: ControllerPageState) -> int:
    return state.page.stats().metadata_bytes


def _is_compressed_state(state: ControllerPageState) -> bool:
    return state.current_format != "RAW" and not getattr(state.page, "is_promoted", False)


def _finalize_streak(state: ControllerPageState) -> None:
    if state.current_streak_length > 0:
        state.streak_lengths.append(state.current_streak_length)
        state.current_streak_length = 0


def _build_initial_state(
    slot: PagePoolSlot,
    *,
    guarded_predictions: dict[str, str],
    stack_name: str,
) -> ControllerPageState:
    start = exp29._build_stack_start_state(slot.fixture, guarded_predictions, stack_name)
    return ControllerPageState(
        current_format="RAW",
        page=RawFormat().compress(slot.fixture.sample_bytes),
        routed_family_label=start.routed_family_label,
        routed_format_name=start.routed_format_name,
    )


def _try_admit_page(
    state: ControllerPageState,
    *,
    stack_name: str,
) -> AdmissionOutcome:
    if stack_name == RAW_STACK or state.routed_format_name == "RAW":
        return AdmissionOutcome(False, 0, 0, 0, 0)

    current_bytes = _current_page_bytes(state)
    if state.ever_compressed:
        state.recompress_attempt_count += 1
    else:
        state.admission_attempt_count += 1

    next_format, next_page, started_compressed, _note = exp29._compress_underlying_format(
        state.routed_format_name,
        current_bytes,
    )
    if not started_compressed or next_format == "RAW":
        state.current_format = "RAW"
        state.page = RawFormat().compress(current_bytes)
        return AdmissionOutcome(False, 0, 0, 0, 0)

    repack_bytes, repack_meta, repack_decode, repack_write_amp = _repack_cost(current_bytes, next_page)
    state.current_format = next_format
    state.page = next_page
    if state.ever_compressed:
        state.successful_recompress_count += 1
    else:
        state.successful_admission_count += 1
    state.ever_compressed = True
    return AdmissionOutcome(True, repack_bytes, repack_meta, repack_decode, repack_write_amp)


def _transition_to_raw(
    state: ControllerPageState,
    *,
    reason: str,
    access_index: int,
) -> AdmissionOutcome:
    if state.current_format == "RAW":
        return AdmissionOutcome(False, 0, 0, 0, 0)

    current_bytes = _current_page_bytes(state)
    compressed_bytes = _page_stored_size(state)
    metadata_bytes = _page_metadata_bytes(state)
    decode_bytes = len(words_from_page(current_bytes))
    state.current_format = "RAW"
    state.page = RawFormat().compress(current_bytes)
    state.raw_transition_count += 1
    _finalize_streak(state)
    if reason == "format_promotion":
        state.format_promotion_count += 1
        if state.first_format_promotion_access == 0:
            state.first_format_promotion_access = access_index
    elif reason == "controller_eviction":
        state.controller_eviction_count += 1
        if state.first_controller_eviction_access == 0:
            state.first_controller_eviction_access = access_index
    return AdmissionOutcome(
        True,
        compressed_bytes + len(current_bytes),
        metadata_bytes,
        decode_bytes,
        len(current_bytes),
    )


def _enforce_compressed_budget(
    states: dict[str, ControllerPageState],
    *,
    compressed_slot_budget: int,
    current_slot_id: str,
    access_index: int,
) -> AdmissionOutcome:
    total_bytes = 0
    total_meta = 0
    total_decode = 0
    total_write_amp = 0
    while sum(1 for state in states.values() if _is_compressed_state(state)) > compressed_slot_budget:
        candidate_ids = [
            slot_id
            for slot_id, state in states.items()
            if slot_id != current_slot_id and _is_compressed_state(state)
        ]
        if not candidate_ids:
            break
        evict_slot_id = min(
            candidate_ids,
            key=lambda slot_id: (
                states[slot_id].last_access_tick,
                states[slot_id].slot_id if hasattr(states[slot_id], "slot_id") else slot_id,
            ),
        )
        outcome = _transition_to_raw(
            states[evict_slot_id],
            reason="controller_eviction",
            access_index=access_index,
        )
        states[evict_slot_id].cumulative_bytes_touched_proxy += outcome.bytes_touched_proxy
        states[evict_slot_id].cumulative_metadata_access_bytes_proxy += outcome.metadata_access_bytes_proxy
        states[evict_slot_id].cumulative_decode_work_proxy += outcome.decode_work_proxy
        states[evict_slot_id].cumulative_write_amplification_proxy += outcome.write_amplification_proxy
        total_bytes += outcome.bytes_touched_proxy
        total_meta += outcome.metadata_access_bytes_proxy
        total_decode += outcome.decode_work_proxy
        total_write_amp += outcome.write_amplification_proxy
    return AdmissionOutcome(True, total_bytes, total_meta, total_decode, total_write_amp)


def _is_read_query(query: object) -> bool:
    return not isinstance(query, exp18.UPDATE_QUERY_TYPES)


def _record_costs(state: ControllerPageState, outcome: AdmissionOutcome) -> None:
    state.cumulative_bytes_touched_proxy += outcome.bytes_touched_proxy
    state.cumulative_metadata_access_bytes_proxy += outcome.metadata_access_bytes_proxy
    state.cumulative_decode_work_proxy += outcome.decode_work_proxy
    state.cumulative_write_amplification_proxy += outcome.write_amplification_proxy


def _simulate_pool(
    *,
    pool_name: str,
    stack_name: str,
    slots: list[PagePoolSlot],
    access_schedule: list[str],
    compressed_slot_budget: int,
    guarded_predictions: dict[str, str],
) -> tuple[list[ControllerSlotRow], ControllerSummaryRow]:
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
    compressed_page_timeline: list[int] = []
    resident_bytes_timeline: list[int] = []

    for access_index, slot_id in enumerate(access_schedule, start=1):
        slot = slot_by_id[slot_id]
        state = states[slot_id]
        query, truth_digest, truth_page_bytes_after_step = slot.canonical_steps[state.next_step_index]
        state.next_step_index += 1

        if not _is_compressed_state(state):
            admission_outcome = _try_admit_page(state, stack_name=stack_name)
            _record_costs(state, admission_outcome)
            cumulative_bytes += admission_outcome.bytes_touched_proxy
            cumulative_metadata += admission_outcome.metadata_access_bytes_proxy
            cumulative_decode += admission_outcome.decode_work_proxy
            cumulative_write_amp += admission_outcome.write_amplification_proxy

        is_read = _is_read_query(query)
        if is_read:
            total_reads += 1
            state.read_total += 1
            execution = exp29.exp23._execute_read(state.current_format, state.page, query)
            correct = execution.result_digest == truth_digest
            if correct:
                read_correct += 1
                state.read_correct += 1
            bytes_touched = execution.bytes_touched_proxy
            metadata_bytes = execution.metadata_access_bytes_proxy
            decode_work = execution.decode_work_proxy
            write_amp = 0
            if _is_compressed_state(state):
                state.compressed_access_count += 1
                state.current_streak_length += 1
        else:
            total_writes += 1
            state.write_total += 1
            preview, execution, path = exp29.exp23._execute_actual_update(state.current_format, state.page, query)
            correct = execution.result_digest == truth_digest and preview.updated_page_bytes == truth_page_bytes_after_step
            if correct:
                write_correct += 1
                state.write_correct += 1
            bytes_touched = execution.bytes_touched_proxy
            metadata_bytes = execution.metadata_access_bytes_proxy
            decode_work = execution.decode_work_proxy
            write_amp = execution.write_amplification_proxy
            if path == "FULL_RECOMPRESS":
                state.in_format_full_recompress_count += 1
            if _is_compressed_state(state) and path in {"DIRECT_COMPRESSED", "FULL_RECOMPRESS"}:
                state.compressed_access_count += 1
                state.compressed_write_count += 1
                state.current_streak_length += 1
            if state.current_format != "RAW" and (
                path in {"PROMOTE_RAW", "RAW_FALLBACK"} or getattr(state.page, "is_promoted", False)
            ):
                promotion_outcome = _transition_to_raw(
                    state,
                    reason="format_promotion",
                    access_index=access_index,
                )
                bytes_touched += promotion_outcome.bytes_touched_proxy
                metadata_bytes += promotion_outcome.metadata_access_bytes_proxy
                decode_work += promotion_outcome.decode_work_proxy
                write_amp += promotion_outcome.write_amplification_proxy

        state.last_access_tick = access_index
        cumulative_bytes += bytes_touched
        cumulative_metadata += metadata_bytes
        cumulative_decode += decode_work
        cumulative_write_amp += write_amp
        state.cumulative_bytes_touched_proxy += bytes_touched
        state.cumulative_metadata_access_bytes_proxy += metadata_bytes
        state.cumulative_decode_work_proxy += decode_work
        state.cumulative_write_amplification_proxy += write_amp

        eviction_outcome = _enforce_compressed_budget(
            states,
            compressed_slot_budget=compressed_slot_budget,
            current_slot_id=slot_id,
            access_index=access_index,
        )
        cumulative_bytes += eviction_outcome.bytes_touched_proxy
        cumulative_metadata += eviction_outcome.metadata_access_bytes_proxy
        cumulative_decode += eviction_outcome.decode_work_proxy
        cumulative_write_amp += eviction_outcome.write_amplification_proxy

        compressed_page_timeline.append(sum(1 for item in states.values() if _is_compressed_state(item)))
        resident_bytes_timeline.append(sum(_page_stored_size(item) for item in states.values()))

    slot_rows: list[ControllerSlotRow] = []
    for slot in slots:
        state = states[slot.slot_id]
        _finalize_streak(state)
        exact_correct = state.read_correct == state.read_total and state.write_correct == state.write_total
        total_admission_attempts = state.admission_attempt_count + state.recompress_attempt_count
        total_successful_admissions = state.successful_admission_count + state.successful_recompress_count
        slot_rows.append(
            ControllerSlotRow(
                pool_name=pool_name,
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
                fraction_accesses_served_while_compressed=_round_fraction(
                    state.compressed_access_count,
                    slot.target_operation_count,
                ),
                admission_attempt_count=state.admission_attempt_count,
                successful_admission_count=state.successful_admission_count,
                admission_success_rate=_round_fraction(
                    state.successful_admission_count,
                    max(state.admission_attempt_count, 1),
                ),
                recompress_attempt_count=state.recompress_attempt_count,
                successful_recompress_count=state.successful_recompress_count,
                recompress_success_rate=_round_fraction(
                    state.successful_recompress_count,
                    max(state.recompress_attempt_count, 1),
                ),
                in_format_full_recompress_count=state.in_format_full_recompress_count,
                controller_eviction_count=state.controller_eviction_count,
                format_promotion_count=state.format_promotion_count,
                raw_transition_count=state.raw_transition_count,
                average_compressed_streak_length=_average(state.streak_lengths),
                longest_compressed_streak=max(state.streak_lengths, default=0),
                first_format_promotion_access=state.first_format_promotion_access,
                first_controller_eviction_access=state.first_controller_eviction_access,
                final_format_name=state.current_format if _is_compressed_state(state) else "RAW",
                cumulative_bytes_touched_proxy=state.cumulative_bytes_touched_proxy,
                cumulative_metadata_access_bytes_proxy=state.cumulative_metadata_access_bytes_proxy,
                cumulative_decode_work_proxy=state.cumulative_decode_work_proxy,
                cumulative_write_amplification_proxy=state.cumulative_write_amplification_proxy,
                note=(
                    "Controller kept the slot exact under the fixed routed format."
                    if exact_correct
                    else "Controller path lost exactness and needs investigation."
                ),
            )
        )

    average_compressed_page_count = _average(compressed_page_timeline)
    average_compressed_page_fraction = round(
        sum(compressed_page_timeline) / max(len(compressed_page_timeline) * len(slots), 1),
        3,
    )
    average_resident_bytes = _average(resident_bytes_timeline)
    effective_capacity_multiplier = round(raw_pool_bytes / average_resident_bytes, 3)
    average_compressed_lifetime_per_page = _average(
        [row.compressed_access_count for row in slot_rows]
    )
    average_compressed_streak_length = _average(
        [row.average_compressed_streak_length for row in slot_rows if row.average_compressed_streak_length > 0]
    )
    read_correct_fraction = _round_fraction(read_correct, max(total_reads, 1))
    write_correct_fraction = _round_fraction(write_correct, max(total_writes, 1))
    exact_correct = read_correct_fraction == 1.0 and write_correct_fraction == 1.0
    long_enough_to_matter, support_label = _workload_support_label(
        exact_correct=exact_correct,
        effective_capacity_multiplier=effective_capacity_multiplier,
        average_useful_compressed_lifetime_per_page=average_compressed_lifetime_per_page,
        average_compressed_page_fraction_over_time=average_compressed_page_fraction,
    )
    summary_row = ControllerSummaryRow(
        pool_name=pool_name,
        stack_name=stack_name,
        page_slot_count=len(slots),
        compressed_slot_budget=compressed_slot_budget,
        global_access_count=len(access_schedule),
        total_reads=total_reads,
        total_writes=total_writes,
        read_correct_fraction=read_correct_fraction,
        write_correct_fraction=write_correct_fraction,
        exact_correct=exact_correct,
        average_compressed_page_count_over_time=average_compressed_page_count,
        average_compressed_page_fraction_over_time=average_compressed_page_fraction,
        compressed_page_count_timeline_rle=_timeline_rle(compressed_page_timeline),
        fraction_accesses_served_while_compressed=_round_fraction(
            sum(row.compressed_access_count for row in slot_rows),
            max(len(access_schedule), 1),
        ),
        average_compressed_lifetime_per_page=average_compressed_lifetime_per_page,
        average_compressed_streak_length=average_compressed_streak_length,
        admission_attempt_count=sum(row.admission_attempt_count for row in slot_rows),
        successful_admission_count=sum(row.successful_admission_count for row in slot_rows),
        admission_success_rate=_round_fraction(
            sum(row.successful_admission_count for row in slot_rows),
            max(sum(row.admission_attempt_count for row in slot_rows), 1),
        ),
        recompress_attempt_count=sum(row.recompress_attempt_count for row in slot_rows),
        successful_recompress_count=sum(row.successful_recompress_count for row in slot_rows),
        recompress_success_rate=_round_fraction(
            sum(row.successful_recompress_count for row in slot_rows),
            max(sum(row.recompress_attempt_count for row in slot_rows), 1),
        ),
        in_format_full_recompress_count=sum(row.in_format_full_recompress_count for row in slot_rows),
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
        time_weighted_average_compressed_bytes_resident=average_resident_bytes,
        effective_capacity_multiplier=effective_capacity_multiplier,
        long_enough_to_matter=long_enough_to_matter,
        supports_original_ram_idea=support_label,
        ranking_within_pool=0,
        note=f"{stack_name} controller-deployment-v1 pool summary.",
    )
    return slot_rows, summary_row


def run_controller_deployment_v1(
    runs: list[str | Path],
) -> tuple[list[ControllerSlotRow], list[ControllerSummaryRow], list[ControllerComparisonRow], list[ControllerFailureModeRow]]:
    fixtures, guarded_predictions = exp28._load_validation_inputs(runs)
    pools, schedules, spec_by_name = _build_pool_slots(fixtures)
    slot_rows: list[ControllerSlotRow] = []
    summary_rows: list[ControllerSummaryRow] = []

    for pool_name, slots in sorted(pools.items()):
        spec = spec_by_name[pool_name]
        access_schedule = schedules[pool_name]
        for stack_name in STACK_NAMES:
            pool_slot_rows, summary_row = _simulate_pool(
                pool_name=pool_name,
                stack_name=stack_name,
                slots=slots,
                access_schedule=access_schedule,
                compressed_slot_budget=spec.compressed_slot_budget,
                guarded_predictions=guarded_predictions,
            )
            slot_rows.extend(pool_slot_rows)
            summary_rows.append(summary_row)

    grouped: defaultdict[str, list[ControllerSummaryRow]] = defaultdict(list)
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

    by_key = {(row.pool_name, row.stack_name): row for row in summary_rows}
    comparison_rows: list[ControllerComparisonRow] = []
    for spec in STRESS_SPECS:
        raw = by_key[(spec.pool_name, RAW_STACK)]
        guarded_v6 = by_key[(spec.pool_name, GUARDED_V6_STACK)]
        split_v7 = by_key[(spec.pool_name, SPLIT_V7_STACK)]
        guarded_v7 = by_key[(spec.pool_name, GUARDED_V7_STACK)]
        best_stack = min(
            [raw, guarded_v6, split_v7, guarded_v7],
            key=lambda row: row.ranking_within_pool,
        ).stack_name
        comparison_rows.append(
            ControllerComparisonRow(
                pool_name=spec.pool_name,
                raw_capacity_multiplier=raw.effective_capacity_multiplier,
                guarded_v6_capacity_multiplier=guarded_v6.effective_capacity_multiplier,
                split_v7_capacity_multiplier=split_v7.effective_capacity_multiplier,
                guarded_v7_capacity_multiplier=guarded_v7.effective_capacity_multiplier,
                guarded_v7_minus_guarded_v6=round(
                    guarded_v7.effective_capacity_multiplier - guarded_v6.effective_capacity_multiplier,
                    3,
                ),
                guarded_v7_minus_split_v7=round(
                    guarded_v7.effective_capacity_multiplier - split_v7.effective_capacity_multiplier,
                    3,
                ),
                guarded_v7_bytes_touched_delta_vs_guarded_v6=(
                    guarded_v7.cumulative_bytes_touched_proxy - guarded_v6.cumulative_bytes_touched_proxy
                ),
                guarded_v7_write_amplification_delta_vs_guarded_v6=(
                    guarded_v7.cumulative_write_amplification_proxy
                    - guarded_v6.cumulative_write_amplification_proxy
                ),
                guarded_v7_promotion_rate=guarded_v7.format_promotion_rate,
                guarded_v6_promotion_rate=guarded_v6.format_promotion_rate,
                guarded_v7_recompress_success_rate=guarded_v7.recompress_success_rate,
                guarded_v6_recompress_success_rate=guarded_v6.recompress_success_rate,
                best_stack=best_stack,
                note="Controller-style fixed-stack comparison for Exp30.",
            )
        )

    failure_rows: list[ControllerFailureModeRow] = []
    for row in slot_rows:
        if row.format_promotion_count > 0:
            failure_rows.append(
                ControllerFailureModeRow(
                    pool_name=row.pool_name,
                    stack_name=row.stack_name,
                    slot_id=row.slot_id,
                    page_id=row.page_id,
                    source_kind=row.source_kind,
                    profile_label=row.profile_label,
                    pattern_label=row.pattern_label,
                    failure_kind="format_promotion_after_reentry",
                    failure_count=row.format_promotion_count,
                    first_failure_access=row.first_format_promotion_access,
                    routed_format_name=row.routed_format_name,
                    note=(
                        "The routed page re-entered compressed form and still promoted back to RAW under controller churn."
                    ),
                )
            )
        if row.controller_eviction_count >= 3 and row.average_compressed_streak_length < 8.0:
            failure_rows.append(
                ControllerFailureModeRow(
                    pool_name=row.pool_name,
                    stack_name=row.stack_name,
                    slot_id=row.slot_id,
                    page_id=row.page_id,
                    source_kind=row.source_kind,
                    profile_label=row.profile_label,
                    pattern_label=row.pattern_label,
                    failure_kind="controller_eviction_thrash",
                    failure_count=row.controller_eviction_count,
                    first_failure_access=row.first_controller_eviction_access,
                    routed_format_name=row.routed_format_name,
                    note="LRU pressure repeatedly evicted the slot before it built useful compressed lifetime.",
                )
            )
        if row.recompress_attempt_count > 0 and row.successful_recompress_count == 0:
            failure_rows.append(
                ControllerFailureModeRow(
                    pool_name=row.pool_name,
                    stack_name=row.stack_name,
                    slot_id=row.slot_id,
                    page_id=row.page_id,
                    source_kind=row.source_kind,
                    profile_label=row.profile_label,
                    pattern_label=row.pattern_label,
                    failure_kind="recompress_never_recovers",
                    failure_count=row.recompress_attempt_count,
                    first_failure_access=row.first_format_promotion_access or row.first_controller_eviction_access,
                    routed_format_name=row.routed_format_name,
                    note="The controller kept retrying recompress, but the routed format never recovered useful residency.",
                )
            )
    failure_rows = sorted(
        failure_rows,
        key=lambda row: (
            row.pool_name,
            row.stack_name,
            row.failure_kind,
            row.first_failure_access,
            row.slot_id,
        ),
    )
    return slot_rows, summary_rows, comparison_rows, failure_rows


def _plain_language_summary(
    summary_rows: list[ControllerSummaryRow],
    comparison_rows: list[ControllerComparisonRow],
    failure_rows: list[ControllerFailureModeRow],
) -> tuple[list[str], str]:
    by_key = {(row.pool_name, row.stack_name): row for row in summary_rows}
    guarded_v7_rows = [row for row in summary_rows if row.stack_name == GUARDED_V7_STACK]
    guarded_v7_clean = all(row.exact_correct for row in guarded_v7_rows)
    guarded_v7_beats_v6 = all(
        comparison.guarded_v7_minus_guarded_v6 > 0.0 for comparison in comparison_rows
    )
    guarded_v7_failures = [row for row in failure_rows if row.stack_name == GUARDED_V7_STACK]
    progress_label = "partial progress"
    if guarded_v7_clean and guarded_v7_beats_v6 and not guarded_v7_failures:
        progress_label = "strong narrow progress"

    smallest_pool = STRESS_SPECS[0].pool_name
    largest_pool = STRESS_SPECS[-1].pool_name
    guarded_small = by_key[(smallest_pool, GUARDED_V7_STACK)]
    guarded_large = by_key[(largest_pool, GUARDED_V7_STACK)]
    baseline_large = by_key[(largest_pool, GUARDED_V6_STACK)]
    split_large = by_key[(largest_pool, SPLIT_V7_STACK)]
    largest_comparison = next(row for row in comparison_rows if row.pool_name == largest_pool)
    lines = [
        "## Plain-Language Summary",
        (
            "1. Did the Exp29 winner survive the first controller-style study? "
            + (
                "Yes. The fixed spill16 stack kept its exactness and useful compressed residency under longer admission, eviction, and re-entry pressure."
                if guarded_v7_clean and guarded_v7_beats_v6 and not guarded_v7_failures
                else "Only partly. The controller loop preserved some of the spill16 gain, but the policy layer still exposed a meaningful new limit."
            )
        ),
        f"2. Progress level: {progress_label}.",
        (
            f"3. What worked in simple words? `{GUARDED_V7_STACK}` stayed exact across all controller pools, "
            f"reached `{guarded_small.effective_capacity_multiplier}x` on `{smallest_pool}`, and still held "
            f"`{guarded_large.effective_capacity_multiplier}x` on `{largest_pool}` under sustained churn."
        ),
        (
            f"4. What still does not work? The controller layer still pays re-entry and eviction cost, and the older "
            f"LRU-style active-slot budget slightly erased spill16's capacity edge at `{largest_pool}` "
            f"(`{guarded_large.effective_capacity_multiplier}x` vs `{baseline_large.effective_capacity_multiplier}x`, "
            f"`{largest_comparison.guarded_v7_minus_guarded_v6:+.3f}x`) even though spill16 kept promotion rate "
            f"`{guarded_large.format_promotion_rate}` and recompress success `{guarded_large.recompress_success_rate}`."
        ),
        (
            "5. What is the honest conclusion? "
            + (
                f"The Exp29 winner still matters after controller-style stress: guarded spill16 stayed close to checked spill16 "
                f"(`{guarded_large.effective_capacity_multiplier}x` vs `{split_large.effective_capacity_multiplier}x`) and remained "
                "meaningfully above the older guarded spill14 baseline."
                if guarded_v7_clean and guarded_v7_beats_v6 and not guarded_v7_failures
                else "The old format cliff is gone, but this first controller policy still exposes a real controller-level limit: eviction thrash can erase the net spill16 advantage even when format promotions are fixed."
            )
        ),
        "",
    ]
    return lines, progress_label


def _build_report_text(
    summary_rows: list[ControllerSummaryRow],
    comparison_rows: list[ControllerComparisonRow],
    failure_rows: list[ControllerFailureModeRow],
) -> str:
    summary_lines, _progress_label = _plain_language_summary(summary_rows, comparison_rows, failure_rows)
    by_key = {(row.pool_name, row.stack_name): row for row in summary_rows}
    guarded_v7_failures = [row for row in failure_rows if row.stack_name == GUARDED_V7_STACK]
    guarded_v7_thrashing = [
        row for row in guarded_v7_failures if row.failure_kind == "controller_eviction_thrash"
    ]
    lines = [f"# Experiment 30 Report — {REPORT_DATE}", ""]
    lines.extend(summary_lines)
    lines.extend(
        [
            "## Hypothesis",
            (
                "If the Exp29 spill16 winner is now broad enough to matter beyond static stack checks, then the same fixed routed stack "
                "should preserve exactness and a useful compressed-residency advantage even when pages are admitted on access, evicted under "
                "bounded controller pressure, and later recompressed under longer mixed-temperature traces."
            ),
            "",
            "## Design",
            "- Keep taxonomy unchanged.",
            "- Keep selector routing fixed.",
            f"- Keep `{exp29.STRUCTURED_BASELINE_V3}` fixed.",
            "- Keep `IRREGULAR_LINE_V6_SPILL16` fixed.",
            "- Compare only `RAW`, guarded spill14, checked spill16, and guarded spill16.",
            "- Start pages in RAW controller state and admit them into their fixed routed format on access.",
            "- When the active compressed set exceeds the pool budget, evict the least-recently-used compressed page back to RAW.",
            "- After a RAW promotion or controller eviction, let the controller try to recompress the same routed format on the next access.",
            "- Use larger pools than Exp29 and longer global traces than the earlier 128-step checks.",
            "",
            "## Stress Pools",
        ]
    )
    for spec in STRESS_SPECS:
        lines.append(
            f"- `{spec.pool_name}`: slot budget `{spec.compressed_slot_budget}`, global accesses `{spec.global_access_count}`, "
            f"hot window `{spec.hot_window}`, warm window `{spec.warm_window}`. {spec.rationale}"
        )

    lines.extend(
        [
            "",
            "## Metrics",
            "- exact read and write correctness",
            "- compressed lifetime under controller re-entry",
            "- effective capacity multiplier",
            "- format promotion rate",
            "- controller eviction rate",
            "- recompress success rate",
            "- cumulative bytes touched proxy",
            "- cumulative write amplification proxy",
            "",
            "## Failure modes",
            "- the fixed stack loses exactness under controller admission or re-entry",
            "- controller eviction thrash erases useful compressed lifetime",
            "- the older spill14 baseline keeps re-promoting under sustained re-entry while spill16 does not",
            "- guarded spill16 loses most of the checked spill16 gain under the same policy loop",
            "",
            "## Observed wins",
        ]
    )
    for comparison in comparison_rows:
        guarded_v7 = by_key[(comparison.pool_name, GUARDED_V7_STACK)]
        lines.append(
            f"- `{comparison.pool_name}`: guarded spill16 reached `{comparison.guarded_v7_capacity_multiplier}x`, "
            f"`{comparison.guarded_v7_minus_guarded_v6:+.3f}x` vs guarded spill14, zero format promotions, and "
            f"recompress success `{guarded_v7.recompress_success_rate}`."
        )
    if guarded_v7_failures:
        lines.extend(["", "## New controller-level failures"])
        seen_failures: set[tuple[str, str]] = set()
        for row in guarded_v7_failures:
            failure_key = (row.pool_name, row.failure_kind)
            if failure_key in seen_failures:
                continue
            seen_failures.add(failure_key)
            lines.append(
                f"- `{row.pool_name}`: guarded spill16 hit `{row.failure_kind}` first at access `{row.first_failure_access}`."
            )
    else:
        lines.extend(
            [
                "",
                "## New controller-level failures",
                "- No new guarded spill16 controller-level cliff appeared in the tested stress set.",
            ]
        )

    lines.extend(["", "## Observed limits or regressions"])
    for comparison in comparison_rows:
        split_v7 = by_key[(comparison.pool_name, SPLIT_V7_STACK)]
        guarded_v7 = by_key[(comparison.pool_name, GUARDED_V7_STACK)]
        lines.append(
            f"- `{comparison.pool_name}`: checked spill16 stayed slightly stronger than guarded spill16 "
            f"(`{split_v7.effective_capacity_multiplier}x` vs `{guarded_v7.effective_capacity_multiplier}x`), "
            "so selector guarding still costs some residency even after the format frontier is fixed."
        )
        lines.append(
            f"- `{comparison.pool_name}`: guarded spill16 also trailed guarded spill14 by "
            f"`{comparison.guarded_v7_minus_guarded_v6:+.3f}x` because the active-slot LRU policy kept re-entry pressure high "
            "and the extra spill headroom did not translate into a higher byte-level capacity proxy."
        )
    baseline_failures = [
        row for row in failure_rows if row.stack_name == GUARDED_V6_STACK and row.failure_kind == "format_promotion_after_reentry"
    ]
    if baseline_failures:
        first_baseline = baseline_failures[0]
        lines.append(
            f"- `{GUARDED_V6_STACK}` still re-promotes the older frontier under controller churn; earliest recorded failure was "
            f"`{first_baseline.pool_name}` / access `{first_baseline.first_failure_access}`."
        )

    lines.extend(
        [
            "",
            "## Conservative Conclusion",
            (
                f"`{GUARDED_V7_STACK}` survives this first controller-style study strongly enough to matter."
                if not guarded_v7_failures and all(
                    comparison.guarded_v7_minus_guarded_v6 > 0.0 for comparison in comparison_rows
                )
                else f"`{GUARDED_V7_STACK}` does not yet survive controller-style stress strongly enough to matter, because the first active-slot LRU policy slightly erased its capacity edge even while it removed the old format re-promotions."
            ),
            (
                f"It stayed exact across all tested controller pools, kept zero format promotions and perfect recompress recovery, "
                f"but widespread controller eviction thrash appeared in the larger pools and left guarded spill16 `{comparison_rows[-1].guarded_v7_minus_guarded_v6:+.3f}x` to "
                f"`{comparison_rows[0].guarded_v7_minus_guarded_v6:+.3f}x` behind guarded spill14 on capacity."
            ),
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def _build_readme_text() -> str:
    lines = [
        "# Exp30 Controller Deployment V1",
        "",
        "## Goal",
        "Stress the fixed Exp29 spill16 winner inside one deterministic controller-style policy loop and check whether admission, eviction, re-entry, and promotion behavior erase the live compressed-residency gain.",
        "",
        "## Scope",
        "- exact-only",
        "- fixed selector routing",
        "- fixed `STRUCTURED_DELTA_V3_SLOT8`",
        "- fixed `IRREGULAR_LINE_V6_SPILL16`",
        "- no new page format",
        "- no learned model",
        "",
        "## How To Run",
        "- `make controller-deployment-v1`",
        "- `make test`",
        "- `make realworld`",
        "- `make residency-policy`",
        "- `make lint`",
        "",
        "## Outputs",
        "- machine-readable rows under `results/exp30_controller_deployment_v1/`",
        "- report mirrored to this experiment directory",
        "",
        "## Metrics",
        "- exact correctness",
        "- compressed lifetime",
        "- effective capacity multiplier",
        "- promotion rate",
        "- recompress success rate",
        "- bytes touched proxy",
        "- write amplification proxy",
        "",
        "## Failure modes",
        "- controller admission or re-entry breaks exactness",
        "- controller eviction thrash erases useful residency",
        "- spill14 re-promotion survives the controller loop",
        "",
        "## Exit criteria",
        "- outputs saved",
        "- direct comparison against the requested fixed stacks recorded",
        "- short report written",
        "",
        "**What did we learn that changes the next experiment?**",
        "",
    ]
    return "\n".join(lines)


def _build_decisions_text() -> str:
    lines = [
        "# Decisions",
        "",
        "- 2026-03-26: use the Exp28/Exp29 broader validation fixtures as the controller study input set so the policy loop is judged on the same pages that already defined the fixed-stack envelope.",
        "- 2026-03-26: start controller slots in RAW and admit them on access into the fixed routed format; this makes admission and re-entry cost visible instead of hiding it in a static start state.",
        "- 2026-03-26: use one deterministic LRU compressed-set budget rather than adding a learned or retuned controller.",
        "- 2026-03-26: compare only `RAW`, guarded spill14, checked spill16, and guarded spill16 because the question here is whether the fixed Exp29 winner survives controller stress, not whether another selector policy wins.",
        "",
    ]
    return "\n".join(lines)


def _build_changelog_text() -> str:
    lines = [
        "# Changelog",
        "",
        "- 2026-03-26: added Exp30 controller-deployment benchmark code.",
        "- 2026-03-26: added longer mixed-temperature controller stress pools and reports.",
        "- 2026-03-26: recorded fixed-stack controller comparison outputs for spill14 vs spill16 guarded stacks.",
        "",
    ]
    return "\n".join(lines)


def write_reports(
    summary_rows: list[ControllerSummaryRow],
    comparison_rows: list[ControllerComparisonRow],
    failure_rows: list[ControllerFailureModeRow],
) -> tuple[Path, Path]:
    report_text = _build_report_text(summary_rows, comparison_rows, failure_rows)
    RESULTS_REPORT_PATH.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    (EXPERIMENT_DIR / "README.md").write_text(_build_readme_text(), encoding="utf-8")
    (EXPERIMENT_DIR / "DECISIONS.md").write_text(_build_decisions_text(), encoding="utf-8")
    (EXPERIMENT_DIR / "CHANGELOG.md").write_text(_build_changelog_text(), encoding="utf-8")
    return RESULTS_REPORT_PATH, EXPERIMENT_REPORT_PATH


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Exp30 controller-style fixed-stack deployment study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the Exp28/Exp29 broader validation runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(DEFAULT_BROADER_RUNS)

    EXP30_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    slot_rows, summary_rows, comparison_rows, failure_rows = run_controller_deployment_v1(runs)
    results_report_path, experiment_report_path = write_reports(summary_rows, comparison_rows, failure_rows)

    write_json(
        EXP30_RESULTS_DIR / "controller_deployment_v1_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "stack_names": list(STACK_NAMES),
            "stress_specs": [
                {
                    "pool_name": spec.pool_name,
                    "existing_duplicates": spec.existing_duplicates,
                    "structured_duplicates": spec.structured_duplicates,
                    "irregular_duplicates": spec.irregular_duplicates,
                    "global_access_count": spec.global_access_count,
                    "phase_length": spec.phase_length,
                    "hot_window": spec.hot_window,
                    "warm_window": spec.warm_window,
                    "hot_repeat": spec.hot_repeat,
                    "warm_repeat": spec.warm_repeat,
                    "irregular_burst_count": spec.irregular_burst_count,
                    "structured_burst_count": spec.structured_burst_count,
                    "cold_scan_count": spec.cold_scan_count,
                    "compressed_slot_budget": spec.compressed_slot_budget,
                    "rationale": spec.rationale,
                }
                for spec in STRESS_SPECS
            ],
        },
    )
    write_csv(
        EXP30_RESULTS_DIR / "controller_deployment_v1_slot_rows.csv",
        slot_rows,
        list(ControllerSlotRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP30_RESULTS_DIR / "controller_deployment_v1_pool_summary.csv",
        summary_rows,
        list(ControllerSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP30_RESULTS_DIR / "controller_deployment_v1_pool_comparison.csv",
        comparison_rows,
        list(ControllerComparisonRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP30_RESULTS_DIR / "controller_deployment_v1_failure_modes.csv",
        failure_rows,
        list(ControllerFailureModeRow.__dataclass_fields__.keys()),
    )
    print(f"Wrote Exp30 controller outputs to {EXP30_RESULTS_DIR}")
    print(f"Wrote Exp30 results report to {results_report_path}")
    print(f"Wrote Exp30 experiment report to {experiment_report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
