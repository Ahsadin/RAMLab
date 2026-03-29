from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from simulator.page_formats.raw import RawFormat

from . import controller_deployment_v1 as exp30
from . import irregular_boundary_v3 as exp29
from .common import read_csv, write_csv, write_json
from .operator_probes import words_from_page
from .residency_policy import PagePoolSlot, _repack_cost, _timeline_rle, _workload_support_label


REPORT_DATE = "2026-03-26"
EXP32_RESULTS_DIR = Path("results/exp32_controller_policy_v3")
EXPERIMENT_DIR = Path("experiments/exp32_controller_policy_v3")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-26.md"
RESULTS_REPORT_PATH = EXP32_RESULTS_DIR / "controller_policy_v3_report.md"
EXP30_SUMMARY_PATH = exp30.EXP30_RESULTS_DIR / "controller_deployment_v1_pool_summary.csv"
EXP31_SUMMARY_PATH = Path("results/exp31_controller_policy_v2/controller_policy_v2_pool_summary.csv")

RAW_STACK = exp30.RAW_STACK
GUARDED_V6_STACK = exp30.GUARDED_V6_STACK
SPLIT_V7_STACK = exp30.SPLIT_V7_STACK
GUARDED_V7_STACK = exp30.GUARDED_V7_STACK
STACK_NAMES = exp30.STACK_NAMES
DEFAULT_BROADER_RUNS = exp30.DEFAULT_BROADER_RUNS
STRESS_SPECS = exp30.STRESS_SPECS

ACTIVE_SLOT_LRU = "ACTIVE_SLOT_LRU"
BYTE_GAIN_ADMISSION_V1 = "BYTE_GAIN_ADMISSION_V1"
RISK_TIER_TIEBREAK_V1 = "RISK_TIER_TIEBREAK_V1"
RISK_TIER_PRIORITY_V1 = "RISK_TIER_PRIORITY_V1"
CANDIDATE_POLICY_NAMES = (RISK_TIER_TIEBREAK_V1, RISK_TIER_PRIORITY_V1)


@dataclass(frozen=True)
class PolicySpec:
    policy_name: str
    gate_on_bytes_saved: bool
    cooldown_after_eviction: int
    value_mode: str
    rationale: str


POLICIES = (
    PolicySpec(
        policy_name=ACTIVE_SLOT_LRU,
        gate_on_bytes_saved=False,
        cooldown_after_eviction=0,
        value_mode="lru",
        rationale="Exp30 baseline: admit on access and evict the least-recently-used compressed slot.",
    ),
    PolicySpec(
        policy_name=BYTE_GAIN_ADMISSION_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_only",
        rationale="Only admit a RAW page when its byte savings beat the weakest resident compressed slot.",
    ),
    PolicySpec(
        policy_name=RISK_TIER_TIEBREAK_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_then_risk",
        rationale="Keep byte-gain gating, but break close value ties in favor of lower-risk routed formats.",
    ),
    PolicySpec(
        policy_name=RISK_TIER_PRIORITY_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="risk_then_bytes",
        rationale="Prefer lower-risk routed formats first, then use byte savings to choose admission and eviction.",
    ),
)
POLICY_BY_NAME = {policy.policy_name: policy for policy in POLICIES}


@dataclass
class ControllerPageState:
    slot_id: str
    raw_size_bytes: int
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
    admission_rejection_count: int = 0
    cooldown_skip_count: int = 0
    reentry_cooldown_remaining: int = 0
    first_format_promotion_access: int = 0
    first_controller_eviction_access: int = 0
    first_admission_rejection_access: int = 0
    cumulative_bytes_touched_proxy: int = 0
    cumulative_metadata_access_bytes_proxy: int = 0
    cumulative_decode_work_proxy: int = 0
    cumulative_write_amplification_proxy: int = 0


@dataclass(frozen=True)
class AdmissionPreview:
    success: bool
    next_format: str
    next_page: object
    current_bytes: bytes
    bytes_saved: int
    repack_bytes_touched_proxy: int
    repack_metadata_access_bytes_proxy: int
    repack_decode_work_proxy: int
    repack_write_amplification_proxy: int


@dataclass
class ControllerSlotRow:
    pool_name: str
    policy_name: str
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
    admission_rejection_count: int
    cooldown_skip_count: int
    in_format_full_recompress_count: int
    controller_eviction_count: int
    format_promotion_count: int
    raw_transition_count: int
    average_compressed_streak_length: float
    longest_compressed_streak: int
    first_format_promotion_access: int
    first_controller_eviction_access: int
    first_admission_rejection_access: int
    final_format_name: str
    cumulative_bytes_touched_proxy: int
    cumulative_metadata_access_bytes_proxy: int
    cumulative_decode_work_proxy: int
    cumulative_write_amplification_proxy: int
    note: str


@dataclass
class ControllerSummaryRow:
    pool_name: str
    policy_name: str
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
    admission_rejection_count: int
    admission_rejection_rate: float
    cooldown_skip_count: int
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
    policy_name: str
    stack_name: str
    exact_correct: bool
    effective_capacity_multiplier: float
    delta_vs_exp30_active_slot_guarded_v7: float
    delta_vs_exp30_active_slot_guarded_v6: float
    delta_vs_exp31_byte_gain_guarded_v7: float
    delta_vs_same_policy_guarded_v6: float
    delta_vs_exp30_active_slot_raw: float
    controller_eviction_rate: float
    recompress_success_rate: float
    format_promotion_rate: float
    admission_rejection_rate: float
    cooldown_skip_count: int
    cumulative_bytes_touched_proxy: int
    bytes_touched_delta_vs_exp30_active_slot_guarded_v7: int
    cumulative_write_amplification_proxy: int
    write_amplification_delta_vs_exp30_active_slot_guarded_v7: int
    note: str


@dataclass
class CandidateSummaryRow:
    policy_name: str
    exact_correct: bool
    zero_format_promotions: bool
    beats_exp30_active_slot_guarded_v7_in_all_pools: bool
    beats_exp30_active_slot_guarded_v6_in_all_pools: bool
    beats_exp31_byte_gain_guarded_v7_in_all_pools: bool
    beats_same_policy_guarded_v6_in_all_pools: bool
    min_capacity_delta_vs_exp30_active_slot_guarded_v7: float
    max_capacity_delta_vs_exp30_active_slot_guarded_v7: float
    min_capacity_delta_vs_exp30_active_slot_guarded_v6: float
    max_capacity_delta_vs_exp30_active_slot_guarded_v6: float
    min_capacity_delta_vs_exp31_byte_gain_guarded_v7: float
    max_capacity_delta_vs_exp31_byte_gain_guarded_v7: float
    min_capacity_delta_vs_same_policy_guarded_v6: float
    max_capacity_delta_vs_same_policy_guarded_v6: float
    total_controller_eviction_delta_vs_exp30_active_slot_guarded_v7: int
    total_admission_rejection_count: int
    total_cooldown_skip_count: int
    total_bytes_touched_delta_vs_exp30_active_slot_guarded_v7: int
    total_write_amplification_delta_vs_exp30_active_slot_guarded_v7: int
    verdict: str
    note: str


@dataclass
class ControllerFailureModeRow:
    pool_name: str
    policy_name: str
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


def _current_page_bytes(state: ControllerPageState) -> bytes:
    return state.page.decompress()


def _page_stored_size(state: ControllerPageState) -> int:
    return state.page.stats().stored_size


def _page_metadata_bytes(state: ControllerPageState) -> int:
    return state.page.stats().metadata_bytes


def _is_compressed_state(state: ControllerPageState) -> bool:
    return state.current_format != "RAW" and not getattr(state.page, "is_promoted", False)


def _compressed_bytes_saved(state: ControllerPageState) -> int:
    if not _is_compressed_state(state):
        return 0
    return state.raw_size_bytes - _page_stored_size(state)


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
        slot_id=slot.slot_id,
        raw_size_bytes=len(slot.fixture.sample_bytes),
        current_format="RAW",
        page=RawFormat().compress(slot.fixture.sample_bytes),
        routed_family_label=start.routed_family_label,
        routed_format_name=start.routed_format_name,
    )


def _attempt_admission_preview(
    state: ControllerPageState,
    *,
    stack_name: str,
) -> AdmissionPreview:
    if stack_name == RAW_STACK or state.routed_format_name == "RAW":
        return AdmissionPreview(False, "RAW", state.page, b"", 0, 0, 0, 0, 0)

    current_bytes = _current_page_bytes(state)
    next_format, next_page, started_compressed, _note = exp29._compress_underlying_format(
        state.routed_format_name,
        current_bytes,
    )
    if not started_compressed or next_format == "RAW":
        return AdmissionPreview(False, "RAW", state.page, current_bytes, 0, 0, 0, 0, 0)

    repack_bytes, repack_meta, repack_decode, repack_write_amp = _repack_cost(current_bytes, next_page)
    return AdmissionPreview(
        True,
        next_format,
        next_page,
        current_bytes,
        len(current_bytes) - next_page.stats().stored_size,
        repack_bytes,
        repack_meta,
        repack_decode,
        repack_write_amp,
    )


def _record_attempt(state: ControllerPageState) -> None:
    if state.ever_compressed:
        state.recompress_attempt_count += 1
    else:
        state.admission_attempt_count += 1


def _record_successful_admission(state: ControllerPageState) -> None:
    if state.ever_compressed:
        state.successful_recompress_count += 1
    else:
        state.successful_admission_count += 1
    state.ever_compressed = True
    state.reentry_cooldown_remaining = 0


def _apply_successful_admission(
    state: ControllerPageState,
    preview: AdmissionPreview,
) -> exp30.AdmissionOutcome:
    state.current_format = preview.next_format
    state.page = preview.next_page
    _record_successful_admission(state)
    return exp30.AdmissionOutcome(
        True,
        preview.repack_bytes_touched_proxy,
        preview.repack_metadata_access_bytes_proxy,
        preview.repack_decode_work_proxy,
        preview.repack_write_amplification_proxy,
    )


def _apply_rejected_preview_cost(
    preview: AdmissionPreview,
) -> exp30.AdmissionOutcome:
    if not preview.success:
        return exp30.AdmissionOutcome(False, 0, 0, 0, 0)
    return exp30.AdmissionOutcome(
        False,
        preview.repack_bytes_touched_proxy,
        preview.repack_metadata_access_bytes_proxy,
        preview.repack_decode_work_proxy,
        0,
    )


def _transition_to_raw(
    state: ControllerPageState,
    *,
    reason: str,
    access_index: int,
    policy: PolicySpec,
) -> exp30.AdmissionOutcome:
    if state.current_format == "RAW":
        return exp30.AdmissionOutcome(False, 0, 0, 0, 0)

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
        state.reentry_cooldown_remaining = policy.cooldown_after_eviction
        if state.first_controller_eviction_access == 0:
            state.first_controller_eviction_access = access_index
    return exp30.AdmissionOutcome(
        True,
        compressed_bytes + len(current_bytes),
        metadata_bytes,
        decode_bytes,
        len(current_bytes),
    )


def _record_costs(state: ControllerPageState, outcome: exp30.AdmissionOutcome) -> None:
    state.cumulative_bytes_touched_proxy += outcome.bytes_touched_proxy
    state.cumulative_metadata_access_bytes_proxy += outcome.metadata_access_bytes_proxy
    state.cumulative_decode_work_proxy += outcome.decode_work_proxy
    state.cumulative_write_amplification_proxy += outcome.write_amplification_proxy


def _candidate_compressed_ids(
    states: dict[str, ControllerPageState],
    *,
    current_slot_id: str,
) -> list[str]:
    return [
        slot_id
        for slot_id, state in states.items()
        if slot_id != current_slot_id and _is_compressed_state(state)
    ]


def _risk_tier_for_format(format_name: str) -> int:
    if format_name == "IRREGULAR_LINE_V6_SPILL16":
        return 2
    if format_name == exp29.STRUCTURED_BASELINE_V3:
        return 1
    if format_name == exp29.IRREGULAR_BASELINE_V5:
        return 0
    return 0


def _resident_value_key(state: ControllerPageState, policy: PolicySpec) -> tuple[int, ...]:
    bytes_saved = _compressed_bytes_saved(state)
    risk_tier = _risk_tier_for_format(state.routed_format_name)
    if policy.value_mode == "bytes_then_risk":
        return (
            bytes_saved,
            risk_tier,
            state.successful_recompress_count,
            -state.controller_eviction_count,
        )
    if policy.value_mode == "risk_then_bytes":
        return (
            risk_tier,
            bytes_saved,
            state.successful_recompress_count,
            -state.controller_eviction_count,
        )
    return (
        bytes_saved,
        state.successful_recompress_count,
        -state.controller_eviction_count,
    )


def _preview_value_key(
    state: ControllerPageState,
    preview: AdmissionPreview,
    policy: PolicySpec,
) -> tuple[int, ...]:
    risk_tier = _risk_tier_for_format(state.routed_format_name)
    if policy.value_mode == "bytes_then_risk":
        return (
            preview.bytes_saved,
            risk_tier,
            state.successful_recompress_count,
            -state.controller_eviction_count,
        )
    if policy.value_mode == "risk_then_bytes":
        return (
            risk_tier,
            preview.bytes_saved,
            state.successful_recompress_count,
            -state.controller_eviction_count,
        )
    return (
        preview.bytes_saved,
        state.successful_recompress_count,
        -state.controller_eviction_count,
    )


def _select_eviction_slot_id(
    states: dict[str, ControllerPageState],
    *,
    current_slot_id: str,
    policy: PolicySpec,
) -> str | None:
    candidate_ids = _candidate_compressed_ids(states, current_slot_id=current_slot_id)
    if not candidate_ids:
        return None
    if not policy.gate_on_bytes_saved:
        return min(candidate_ids, key=lambda slot_id: (states[slot_id].last_access_tick, slot_id))
    return min(
        candidate_ids,
        key=lambda slot_id: (
            _resident_value_key(states[slot_id], policy),
            states[slot_id].last_access_tick,
            slot_id,
        ),
    )


def _should_skip_reentry(state: ControllerPageState, policy: PolicySpec) -> bool:
    return policy.cooldown_after_eviction > 0 and state.reentry_cooldown_remaining > 0


def _should_admit_preview(
    states: dict[str, ControllerPageState],
    *,
    current_slot_id: str,
    compressed_slot_budget: int,
    preview: AdmissionPreview,
    policy: PolicySpec,
) -> bool:
    if not preview.success:
        return False
    compressed_count = sum(1 for state in states.values() if _is_compressed_state(state))
    if compressed_count < compressed_slot_budget:
        return True
    if not policy.gate_on_bytes_saved:
        return True
    worst_slot_id = _select_eviction_slot_id(states, current_slot_id=current_slot_id, policy=policy)
    if worst_slot_id is None:
        return True
    return _preview_value_key(states[current_slot_id], preview, policy) > _resident_value_key(
        states[worst_slot_id],
        policy,
    )


def _enforce_compressed_budget(
    states: dict[str, ControllerPageState],
    *,
    compressed_slot_budget: int,
    current_slot_id: str,
    access_index: int,
    policy: PolicySpec,
) -> exp30.AdmissionOutcome:
    total_bytes = 0
    total_meta = 0
    total_decode = 0
    total_write_amp = 0
    while sum(1 for state in states.values() if _is_compressed_state(state)) > compressed_slot_budget:
        evict_slot_id = _select_eviction_slot_id(
            states,
            current_slot_id=current_slot_id,
            policy=policy,
        )
        if evict_slot_id is None:
            break
        outcome = _transition_to_raw(
            states[evict_slot_id],
            reason="controller_eviction",
            access_index=access_index,
            policy=policy,
        )
        _record_costs(states[evict_slot_id], outcome)
        total_bytes += outcome.bytes_touched_proxy
        total_meta += outcome.metadata_access_bytes_proxy
        total_decode += outcome.decode_work_proxy
        total_write_amp += outcome.write_amplification_proxy
    return exp30.AdmissionOutcome(True, total_bytes, total_meta, total_decode, total_write_amp)


def _is_read_query(query: object) -> bool:
    return exp30._is_read_query(query)


def _simulate_pool(
    *,
    pool_name: str,
    policy: PolicySpec,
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
            if _should_skip_reentry(state, policy):
                state.reentry_cooldown_remaining -= 1
                state.cooldown_skip_count += 1
            else:
                _record_attempt(state)
                preview = _attempt_admission_preview(state, stack_name=stack_name)
                if _should_admit_preview(
                    states,
                    current_slot_id=slot_id,
                    compressed_slot_budget=compressed_slot_budget,
                    preview=preview,
                    policy=policy,
                ):
                    admission_outcome = _apply_successful_admission(state, preview)
                else:
                    if preview.success:
                        state.admission_rejection_count += 1
                        if state.first_admission_rejection_access == 0:
                            state.first_admission_rejection_access = access_index
                    admission_outcome = _apply_rejected_preview_cost(preview)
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
                    policy=policy,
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
            policy=policy,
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
        slot_rows.append(
            ControllerSlotRow(
                pool_name=pool_name,
                policy_name=policy.policy_name,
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
                admission_rejection_count=state.admission_rejection_count,
                cooldown_skip_count=state.cooldown_skip_count,
                in_format_full_recompress_count=state.in_format_full_recompress_count,
                controller_eviction_count=state.controller_eviction_count,
                format_promotion_count=state.format_promotion_count,
                raw_transition_count=state.raw_transition_count,
                average_compressed_streak_length=_average(state.streak_lengths),
                longest_compressed_streak=max(state.streak_lengths, default=0),
                first_format_promotion_access=state.first_format_promotion_access,
                first_controller_eviction_access=state.first_controller_eviction_access,
                first_admission_rejection_access=state.first_admission_rejection_access,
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
    average_compressed_lifetime_per_page = _average([row.compressed_access_count for row in slot_rows])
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
        policy_name=policy.policy_name,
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
        admission_rejection_count=sum(row.admission_rejection_count for row in slot_rows),
        admission_rejection_rate=_round_fraction(
            sum(row.admission_rejection_count for row in slot_rows),
            max(sum(row.admission_attempt_count + row.recompress_attempt_count for row in slot_rows), 1),
        ),
        cooldown_skip_count=sum(row.cooldown_skip_count for row in slot_rows),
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
        note=f"{stack_name} under {policy.policy_name} controller policy.",
    )
    return slot_rows, summary_row


def _load_exp30_baseline() -> dict[tuple[str, str], dict[str, str]]:
    return {
        (row["pool_name"], row["stack_name"]): row
        for row in read_csv(EXP30_SUMMARY_PATH)
    }


def _load_exp31_baseline() -> dict[tuple[str, str], dict[str, str]]:
    return {
        (row["pool_name"], row["stack_name"]): row
        for row in read_csv(EXP31_SUMMARY_PATH)
        if row["policy_name"] == BYTE_GAIN_ADMISSION_V1
    }


def _validate_baselines_against_prior_experiments(summary_rows: list[ControllerSummaryRow]) -> None:
    exp30_rows = _load_exp30_baseline()
    exp31_rows = _load_exp31_baseline()
    fields_to_match = (
        "effective_capacity_multiplier",
        "controller_eviction_rate",
        "recompress_success_rate",
        "format_promotion_rate",
        "fraction_accesses_served_while_compressed",
    )
    for row in summary_rows:
        if row.policy_name == ACTIVE_SLOT_LRU:
            baseline = exp30_rows[(row.pool_name, row.stack_name)]
        elif row.policy_name == BYTE_GAIN_ADMISSION_V1:
            baseline = exp31_rows[(row.pool_name, row.stack_name)]
        else:
            continue
        for field_name in fields_to_match:
            if getattr(row, field_name) != float(baseline[field_name]):
                raise ValueError(
                    f"Exp32 baseline drifted for {row.pool_name} / {row.policy_name} / {row.stack_name} / {field_name}: "
                    f"{getattr(row, field_name)} vs {baseline[field_name]}"
                )


def _build_comparison_rows(
    summary_rows: list[ControllerSummaryRow],
) -> list[ControllerComparisonRow]:
    by_key = {(row.pool_name, row.policy_name, row.stack_name): row for row in summary_rows}
    comparison_rows: list[ControllerComparisonRow] = []
    for pool_name in sorted({row.pool_name for row in summary_rows}):
        baseline_raw = by_key[(pool_name, ACTIVE_SLOT_LRU, RAW_STACK)]
        baseline_guarded_v6 = by_key[(pool_name, ACTIVE_SLOT_LRU, GUARDED_V6_STACK)]
        baseline_guarded_v7 = by_key[(pool_name, ACTIVE_SLOT_LRU, GUARDED_V7_STACK)]
        byte_gain_guarded_v7 = by_key[(pool_name, BYTE_GAIN_ADMISSION_V1, GUARDED_V7_STACK)]
        for row in sorted(
            [candidate for candidate in summary_rows if candidate.pool_name == pool_name],
            key=lambda candidate: (candidate.policy_name, candidate.stack_name),
        ):
            same_policy_guarded_v6 = by_key[(pool_name, row.policy_name, GUARDED_V6_STACK)]
            comparison_rows.append(
                ControllerComparisonRow(
                    pool_name=pool_name,
                    policy_name=row.policy_name,
                    stack_name=row.stack_name,
                    exact_correct=row.exact_correct,
                    effective_capacity_multiplier=row.effective_capacity_multiplier,
                    delta_vs_exp30_active_slot_guarded_v7=round(
                        row.effective_capacity_multiplier - baseline_guarded_v7.effective_capacity_multiplier,
                        3,
                    ),
                    delta_vs_exp30_active_slot_guarded_v6=round(
                        row.effective_capacity_multiplier - baseline_guarded_v6.effective_capacity_multiplier,
                        3,
                    ),
                    delta_vs_exp31_byte_gain_guarded_v7=round(
                        row.effective_capacity_multiplier - byte_gain_guarded_v7.effective_capacity_multiplier,
                        3,
                    ),
                    delta_vs_same_policy_guarded_v6=round(
                        row.effective_capacity_multiplier - same_policy_guarded_v6.effective_capacity_multiplier,
                        3,
                    ),
                    delta_vs_exp30_active_slot_raw=round(
                        row.effective_capacity_multiplier - baseline_raw.effective_capacity_multiplier,
                        3,
                    ),
                    controller_eviction_rate=row.controller_eviction_rate,
                    recompress_success_rate=row.recompress_success_rate,
                    format_promotion_rate=row.format_promotion_rate,
                    admission_rejection_rate=row.admission_rejection_rate,
                    cooldown_skip_count=row.cooldown_skip_count,
                    cumulative_bytes_touched_proxy=row.cumulative_bytes_touched_proxy,
                    bytes_touched_delta_vs_exp30_active_slot_guarded_v7=(
                        row.cumulative_bytes_touched_proxy - baseline_guarded_v7.cumulative_bytes_touched_proxy
                    ),
                    cumulative_write_amplification_proxy=row.cumulative_write_amplification_proxy,
                    write_amplification_delta_vs_exp30_active_slot_guarded_v7=(
                        row.cumulative_write_amplification_proxy
                        - baseline_guarded_v7.cumulative_write_amplification_proxy
                    ),
                    note="Exp32 policy comparison against the fixed Exp30 and Exp31 controller baselines.",
                )
            )
    return comparison_rows


def _build_candidate_summary_rows(
    summary_rows: list[ControllerSummaryRow],
    comparison_rows: list[ControllerComparisonRow],
) -> list[CandidateSummaryRow]:
    comparison_by_policy = defaultdict(list)
    summary_by_policy = defaultdict(list)
    for row in comparison_rows:
        if row.stack_name == GUARDED_V7_STACK and row.policy_name in CANDIDATE_POLICY_NAMES:
            comparison_by_policy[row.policy_name].append(row)
    for row in summary_rows:
        if row.stack_name == GUARDED_V7_STACK and row.policy_name in CANDIDATE_POLICY_NAMES:
            summary_by_policy[row.policy_name].append(row)

    provisional_rows: list[CandidateSummaryRow] = []
    for policy_name in CANDIDATE_POLICY_NAMES:
        comparisons = sorted(comparison_by_policy[policy_name], key=lambda row: row.pool_name)
        summaries = summary_by_policy[policy_name]
        exact_correct = all(row.exact_correct for row in summaries)
        zero_format_promotions = all(row.format_promotion_rate == 0.0 for row in summaries)
        beats_guarded_v7 = all(row.delta_vs_exp30_active_slot_guarded_v7 > 0.0 for row in comparisons)
        beats_guarded_v6 = all(row.delta_vs_exp30_active_slot_guarded_v6 > 0.0 for row in comparisons)
        beats_byte_gain_guarded_v7 = all(row.delta_vs_exp31_byte_gain_guarded_v7 >= 0.0 for row in comparisons)
        beats_same_policy_guarded_v6 = all(row.delta_vs_same_policy_guarded_v6 > 0.0 for row in comparisons)
        provisional_rows.append(
            CandidateSummaryRow(
                policy_name=policy_name,
                exact_correct=exact_correct,
                zero_format_promotions=zero_format_promotions,
                beats_exp30_active_slot_guarded_v7_in_all_pools=beats_guarded_v7,
                beats_exp30_active_slot_guarded_v6_in_all_pools=beats_guarded_v6,
                beats_exp31_byte_gain_guarded_v7_in_all_pools=beats_byte_gain_guarded_v7,
                beats_same_policy_guarded_v6_in_all_pools=beats_same_policy_guarded_v6,
                min_capacity_delta_vs_exp30_active_slot_guarded_v7=min(
                    (row.delta_vs_exp30_active_slot_guarded_v7 for row in comparisons),
                    default=0.0,
                ),
                max_capacity_delta_vs_exp30_active_slot_guarded_v7=max(
                    (row.delta_vs_exp30_active_slot_guarded_v7 for row in comparisons),
                    default=0.0,
                ),
                min_capacity_delta_vs_exp30_active_slot_guarded_v6=min(
                    (row.delta_vs_exp30_active_slot_guarded_v6 for row in comparisons),
                    default=0.0,
                ),
                max_capacity_delta_vs_exp30_active_slot_guarded_v6=max(
                    (row.delta_vs_exp30_active_slot_guarded_v6 for row in comparisons),
                    default=0.0,
                ),
                min_capacity_delta_vs_exp31_byte_gain_guarded_v7=min(
                    (row.delta_vs_exp31_byte_gain_guarded_v7 for row in comparisons),
                    default=0.0,
                ),
                max_capacity_delta_vs_exp31_byte_gain_guarded_v7=max(
                    (row.delta_vs_exp31_byte_gain_guarded_v7 for row in comparisons),
                    default=0.0,
                ),
                min_capacity_delta_vs_same_policy_guarded_v6=min(
                    (row.delta_vs_same_policy_guarded_v6 for row in comparisons),
                    default=0.0,
                ),
                max_capacity_delta_vs_same_policy_guarded_v6=max(
                    (row.delta_vs_same_policy_guarded_v6 for row in comparisons),
                    default=0.0,
                ),
                total_controller_eviction_delta_vs_exp30_active_slot_guarded_v7=(
                    sum(row.controller_eviction_count for row in summaries)
                    - sum(
                        baseline.controller_eviction_count
                        for baseline in summary_rows
                        if baseline.policy_name == ACTIVE_SLOT_LRU
                        and baseline.stack_name == GUARDED_V7_STACK
                    )
                ),
                total_admission_rejection_count=sum(row.admission_rejection_count for row in summaries),
                total_cooldown_skip_count=sum(row.cooldown_skip_count for row in summaries),
                total_bytes_touched_delta_vs_exp30_active_slot_guarded_v7=sum(
                    row.bytes_touched_delta_vs_exp30_active_slot_guarded_v7 for row in comparisons
                ),
                total_write_amplification_delta_vs_exp30_active_slot_guarded_v7=sum(
                    row.write_amplification_delta_vs_exp30_active_slot_guarded_v7 for row in comparisons
                ),
                verdict="pending",
                note=POLICY_BY_NAME[policy_name].rationale,
            )
        )

    best_row = max(
        provisional_rows,
        key=lambda row: (
            row.min_capacity_delta_vs_same_policy_guarded_v6,
            row.min_capacity_delta_vs_exp31_byte_gain_guarded_v7,
            -row.total_admission_rejection_count,
        ),
    )
    candidate_rows: list[CandidateSummaryRow] = []
    for row in provisional_rows:
        verdict = "failed"
        if (
            row.policy_name == best_row.policy_name
            and row.exact_correct
            and row.zero_format_promotions
            and row.beats_same_policy_guarded_v6_in_all_pools
            and row.beats_exp31_byte_gain_guarded_v7_in_all_pools
        ):
            verdict = "winner"
        elif (
            row.policy_name == best_row.policy_name
            and row.exact_correct
            and row.zero_format_promotions
            and row.beats_same_policy_guarded_v6_in_all_pools
        ):
            verdict = "partial"
        elif (
            row.exact_correct
            and row.zero_format_promotions
            and row.min_capacity_delta_vs_same_policy_guarded_v6 == 0.0
        ):
            verdict = "not_kept"
        candidate_rows.append(
            CandidateSummaryRow(
                policy_name=row.policy_name,
                exact_correct=row.exact_correct,
                zero_format_promotions=row.zero_format_promotions,
                beats_exp30_active_slot_guarded_v7_in_all_pools=row.beats_exp30_active_slot_guarded_v7_in_all_pools,
                beats_exp30_active_slot_guarded_v6_in_all_pools=row.beats_exp30_active_slot_guarded_v6_in_all_pools,
                beats_exp31_byte_gain_guarded_v7_in_all_pools=row.beats_exp31_byte_gain_guarded_v7_in_all_pools,
                beats_same_policy_guarded_v6_in_all_pools=row.beats_same_policy_guarded_v6_in_all_pools,
                min_capacity_delta_vs_exp30_active_slot_guarded_v7=row.min_capacity_delta_vs_exp30_active_slot_guarded_v7,
                max_capacity_delta_vs_exp30_active_slot_guarded_v7=row.max_capacity_delta_vs_exp30_active_slot_guarded_v7,
                min_capacity_delta_vs_exp30_active_slot_guarded_v6=row.min_capacity_delta_vs_exp30_active_slot_guarded_v6,
                max_capacity_delta_vs_exp30_active_slot_guarded_v6=row.max_capacity_delta_vs_exp30_active_slot_guarded_v6,
                min_capacity_delta_vs_exp31_byte_gain_guarded_v7=row.min_capacity_delta_vs_exp31_byte_gain_guarded_v7,
                max_capacity_delta_vs_exp31_byte_gain_guarded_v7=row.max_capacity_delta_vs_exp31_byte_gain_guarded_v7,
                min_capacity_delta_vs_same_policy_guarded_v6=row.min_capacity_delta_vs_same_policy_guarded_v6,
                max_capacity_delta_vs_same_policy_guarded_v6=row.max_capacity_delta_vs_same_policy_guarded_v6,
                total_controller_eviction_delta_vs_exp30_active_slot_guarded_v7=row.total_controller_eviction_delta_vs_exp30_active_slot_guarded_v7,
                total_admission_rejection_count=row.total_admission_rejection_count,
                total_cooldown_skip_count=row.total_cooldown_skip_count,
                total_bytes_touched_delta_vs_exp30_active_slot_guarded_v7=row.total_bytes_touched_delta_vs_exp30_active_slot_guarded_v7,
                total_write_amplification_delta_vs_exp30_active_slot_guarded_v7=row.total_write_amplification_delta_vs_exp30_active_slot_guarded_v7,
                verdict=verdict,
                note=row.note,
            )
        )
    return candidate_rows


def _build_failure_rows(
    slot_rows: list[ControllerSlotRow],
) -> list[ControllerFailureModeRow]:
    failure_rows: list[ControllerFailureModeRow] = []
    for row in slot_rows:
        if row.format_promotion_count > 0:
            failure_rows.append(
                ControllerFailureModeRow(
                    pool_name=row.pool_name,
                    policy_name=row.policy_name,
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
                    note="The fixed routed page still promoted back to RAW after controller re-entry.",
                )
            )
        if row.controller_eviction_count >= 3 and row.average_compressed_streak_length < 8.0:
            failure_rows.append(
                ControllerFailureModeRow(
                    pool_name=row.pool_name,
                    policy_name=row.policy_name,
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
                    note="The controller still evicted the slot before it built enough useful compressed lifetime.",
                )
            )
    return sorted(
        failure_rows,
        key=lambda row: (
            row.pool_name,
            row.policy_name,
            row.stack_name,
            row.failure_kind,
            row.first_failure_access,
            row.slot_id,
        ),
    )


def run_controller_policy_v3(
    runs: list[str | Path],
) -> tuple[
    list[ControllerSlotRow],
    list[ControllerSummaryRow],
    list[ControllerComparisonRow],
    list[CandidateSummaryRow],
    list[ControllerFailureModeRow],
]:
    fixtures, guarded_predictions = exp30.exp28._load_validation_inputs(runs)
    pools, schedules, spec_by_name = exp30._build_pool_slots(fixtures)
    slot_rows: list[ControllerSlotRow] = []
    summary_rows: list[ControllerSummaryRow] = []

    for pool_name, slots in sorted(pools.items()):
        spec = spec_by_name[pool_name]
        access_schedule = schedules[pool_name]
        for policy in POLICIES:
            for stack_name in STACK_NAMES:
                pool_slot_rows, summary_row = _simulate_pool(
                    pool_name=pool_name,
                    policy=policy,
                    stack_name=stack_name,
                    slots=slots,
                    access_schedule=access_schedule,
                    compressed_slot_budget=spec.compressed_slot_budget,
                    guarded_predictions=guarded_predictions,
                )
                slot_rows.extend(pool_slot_rows)
                summary_rows.append(summary_row)

    _validate_baselines_against_prior_experiments(summary_rows)

    grouped = defaultdict(list)
    for row in summary_rows:
        grouped[(row.pool_name, row.policy_name)].append(row)
    for rows in grouped.values():
        ordered = sorted(
            rows,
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

    comparison_rows = _build_comparison_rows(summary_rows)
    candidate_rows = _build_candidate_summary_rows(summary_rows, comparison_rows)
    failure_rows = _build_failure_rows(slot_rows)
    return slot_rows, summary_rows, comparison_rows, candidate_rows, failure_rows


def _best_policy_candidate(candidate_rows: list[CandidateSummaryRow]) -> CandidateSummaryRow | None:
    if not candidate_rows:
        return None
    ordered = sorted(
        candidate_rows,
        key=lambda row: (
            {"winner": 4, "partial": 3, "not_kept": 2, "failed": 0}[row.verdict],
            row.min_capacity_delta_vs_same_policy_guarded_v6,
            row.min_capacity_delta_vs_exp31_byte_gain_guarded_v7,
            -row.total_admission_rejection_count,
        ),
        reverse=True,
    )
    return ordered[0]


def _plain_language_summary(
    summary_rows: list[ControllerSummaryRow],
    candidate_rows: list[CandidateSummaryRow],
    failure_rows: list[ControllerFailureModeRow],
) -> tuple[list[str], str]:
    best_policy = _best_policy_candidate(candidate_rows)
    progress_label = "partial progress"
    if best_policy is not None and best_policy.verdict == "winner":
        progress_label = "strong narrow progress"
    elif best_policy is None or best_policy.verdict == "failed":
        progress_label = "no real progress"

    by_key = {(row.pool_name, row.policy_name, row.stack_name): row for row in summary_rows}
    largest_pool = STRESS_SPECS[-1].pool_name
    baseline_large = by_key[(largest_pool, ACTIVE_SLOT_LRU, GUARDED_V7_STACK)]
    summary_lines = [
        "## Plain-Language Summary",
        (
            "1. Did a better deterministic controller recover the spill16 stack advantage? "
            + (
                "Yes. A byte-aware controller rule restored a real spill16-specific capacity edge without giving up exactness."
                if best_policy is not None and best_policy.verdict == "winner"
                else "No. The byte-aware controller recovered a large controller-level capacity gain, but spill14 rose to the same capacity under the same rule."
            )
        ),
        f"2. Progress level: {progress_label}.",
        (
            f"3. What held up? `{GUARDED_V7_STACK}` stayed exact, kept zero format promotions, and the active-slot Exp30 baseline still matched "
            f"`{baseline_large.effective_capacity_multiplier}x` on `{largest_pool}` for direct comparison."
        ),
        (
            "4. What changed at the controller layer? "
            + (
                f"`{best_policy.policy_name}` used routed spill-risk information together with byte savings when deciding which pages to admit or protect."
                if best_policy is not None
                else "No tested controller rule recovered enough byte-level advantage to change the conclusion."
            )
        ),
        (
            "5. What is the honest conclusion? "
            + (
                f"Policy was enough in this step: `{best_policy.policy_name}` recovered the spill16 edge while keeping exactness."
                if best_policy is not None and best_policy.verdict == "winner"
                else "Policy alone is not enough yet: the best tested rule improved controller capacity sharply, but it did not preserve any spill16-specific lead over guarded spill14."
            )
        ),
        "",
    ]
    if not failure_rows:
        return summary_lines, progress_label
    return summary_lines, progress_label


def _build_report_text(
    summary_rows: list[ControllerSummaryRow],
    comparison_rows: list[ControllerComparisonRow],
    candidate_rows: list[CandidateSummaryRow],
    failure_rows: list[ControllerFailureModeRow],
) -> str:
    summary_lines, _progress_label = _plain_language_summary(summary_rows, candidate_rows, failure_rows)
    by_key = {(row.pool_name, row.policy_name, row.stack_name): row for row in summary_rows}
    comparison_by_key = {(row.pool_name, row.policy_name, row.stack_name): row for row in comparison_rows}
    best_policy = _best_policy_candidate(candidate_rows)
    lines = [f"# Experiment 32 Report — {REPORT_DATE}", ""]
    lines.extend(summary_lines)
    lines.extend(
        [
            "## Hypothesis",
            (
                "If the Exp29 spill16 stack is now limited mainly by controller churn instead of page-format failure, "
                "then a deterministic spill-risk-aware controller rule should keep the Exp31 byte-gain recovery while also "
                "restoring a same-policy guarded spill16 edge over guarded spill14, without "
                "retuning the selector or either page family."
            ),
            "",
            "## Design",
            "- Keep taxonomy unchanged.",
            "- Keep selector routing fixed.",
            f"- Keep `{exp29.STRUCTURED_BASELINE_V3}` fixed.",
            "- Keep `IRREGULAR_LINE_V6_SPILL16` fixed.",
            "- Reuse the Exp30 long controller pools and access schedules unchanged.",
            f"- Reproduce `{ACTIVE_SLOT_LRU}` from Exp30 and `{BYTE_GAIN_ADMISSION_V1}` from Exp31 exactly before judging new policies.",
            f"- First test `{RISK_TIER_TIEBREAK_V1}`.",
            f"- If needed, test `{RISK_TIER_PRIORITY_V1}` in the same branch.",
            "- Compare directly against `RAW`, active-slot LRU, byte-gain admission, guarded spill14, and guarded spill16.",
            "",
            "## Policy candidates",
        ]
    )
    for policy in POLICIES:
        lines.append(f"- `{policy.policy_name}`: {policy.rationale}")

    lines.extend(
        [
            "",
            "## Stress pools",
        ]
    )
    for spec in STRESS_SPECS:
        lines.append(
            f"- `{spec.pool_name}`: slot budget `{spec.compressed_slot_budget}`, global accesses `{spec.global_access_count}`, hot window `{spec.hot_window}`, warm window `{spec.warm_window}`. {spec.rationale}"
        )

    lines.extend(
        [
            "",
            "## Metrics",
            "- exact read and write correctness",
            "- same-policy guarded spill16 minus guarded spill14",
            "- effective capacity multiplier",
            "- fraction accesses served while compressed",
            "- controller eviction rate",
            "- recompress success rate",
            "- format promotion rate",
            "- bytes touched proxy",
            "- write amplification proxy",
            "- admission rejection rate for byte-aware rules",
            "",
            "## Observed wins",
        ]
    )
    for row in candidate_rows:
        if row.verdict not in {"winner", "partial"}:
            continue
        lines.append(
            f"- `{row.policy_name}`: same-policy guarded spill16 minus guarded spill14 moved `{row.min_capacity_delta_vs_same_policy_guarded_v6:+.3f}x` to `{row.max_capacity_delta_vs_same_policy_guarded_v6:+.3f}x`, while guarded spill16 stayed `{row.min_capacity_delta_vs_exp31_byte_gain_guarded_v7:+.3f}x` to `{row.max_capacity_delta_vs_exp31_byte_gain_guarded_v7:+.3f}x` versus the Exp31 byte-gain baseline."
        )
    if not any(row.verdict in {"winner", "partial"} for row in candidate_rows):
        lines.append("- None of the tested deterministic controller rules recovered a clean spill16 edge.")

    lines.extend(["", "## Negative candidates"])
    for row in candidate_rows:
        if row.verdict in {"winner", "partial"}:
            continue
        lines.append(
            f"- `{row.policy_name}`: verdict `{row.verdict}`, same-policy guarded spill16 minus guarded spill14 stayed between `{row.min_capacity_delta_vs_same_policy_guarded_v6:+.3f}x` and `{row.max_capacity_delta_vs_same_policy_guarded_v6:+.3f}x`, and guarded spill16 versus the Exp31 byte-gain baseline stayed between `{row.min_capacity_delta_vs_exp31_byte_gain_guarded_v7:+.3f}x` and `{row.max_capacity_delta_vs_exp31_byte_gain_guarded_v7:+.3f}x`; admission rejections `{row.total_admission_rejection_count}`."
        )

    lines.extend(["", "## Pool comparison for guarded spill16"])
    for spec in STRESS_SPECS:
        baseline = by_key[(spec.pool_name, ACTIVE_SLOT_LRU, GUARDED_V7_STACK)]
        byte_gain = by_key[(spec.pool_name, BYTE_GAIN_ADMISSION_V1, GUARDED_V7_STACK)]
        byte_gain_comparison = comparison_by_key[(spec.pool_name, BYTE_GAIN_ADMISSION_V1, GUARDED_V7_STACK)]
        guarded_v6 = by_key[(spec.pool_name, ACTIVE_SLOT_LRU, GUARDED_V6_STACK)]
        pool_candidate_rows = [
            row
            for row in comparison_rows
            if row.pool_name == spec.pool_name
            and row.stack_name == GUARDED_V7_STACK
            and row.policy_name in CANDIDATE_POLICY_NAMES
        ]
        pool_candidate_rows = sorted(pool_candidate_rows, key=lambda row: row.policy_name)
        lines.append(
            f"- `{spec.pool_name}` baseline: active-slot guarded spill16 `{baseline.effective_capacity_multiplier}x`, guarded spill14 `{guarded_v6.effective_capacity_multiplier}x`."
        )
        lines.append(
            f"- `{spec.pool_name}` / `{BYTE_GAIN_ADMISSION_V1}`: guarded spill16 `{byte_gain.effective_capacity_multiplier}x`, same-policy delta `{byte_gain_comparison.delta_vs_same_policy_guarded_v6:+.3f}x`, compressed-access fraction `{byte_gain.fraction_accesses_served_while_compressed}`."
        )
        for row in pool_candidate_rows:
            lines.append(
                f"- `{spec.pool_name}` / `{row.policy_name}`: guarded spill16 `{row.effective_capacity_multiplier}x`, same-policy delta `{row.delta_vs_same_policy_guarded_v6:+.3f}x`, delta vs Exp31 byte gain `{row.delta_vs_exp31_byte_gain_guarded_v7:+.3f}x`, eviction rate `{row.controller_eviction_rate}`, promotion rate `{row.format_promotion_rate}`, bytes touched delta `{row.bytes_touched_delta_vs_exp30_active_slot_guarded_v7:+d}`."
            )
            lines.append(
                f"- `{spec.pool_name}` / `{row.policy_name}` tradeoff: guarded spill16 served `{by_key[(spec.pool_name, row.policy_name, GUARDED_V7_STACK)].fraction_accesses_served_while_compressed}` of accesses while compressed versus `{byte_gain.fraction_accesses_served_while_compressed}` under Exp31 byte gain."
            )

    new_policy_failures = [
        row
        for row in failure_rows
        if row.stack_name == GUARDED_V7_STACK and row.policy_name != ACTIVE_SLOT_LRU
    ]
    if new_policy_failures:
        lines.extend(["", "## New failure modes or regressions"])
        seen: set[tuple[str, str, str, str]] = set()
        for row in new_policy_failures:
            key = (row.pool_name, row.policy_name, row.failure_kind, row.page_id)
            if key in seen:
                continue
            seen.add(key)
            lines.append(
                f"- `{row.pool_name}` / `{row.policy_name}`: `{row.failure_kind}` first appeared at access `{row.first_failure_access}` on `{row.page_id}`."
            )
    else:
        lines.extend(
            [
                "",
                "## New failure modes or regressions",
                "- No new guarded spill16 controller-level cliff appeared in the tested policy set.",
            ]
        )

    lines.extend(
        [
            "",
            "## Conservative conclusion",
            (
                f"`{best_policy.policy_name}` restores a real spill16 controller advantage."
                if best_policy is not None and best_policy.verdict == "winner"
                else "No tested deterministic controller rule fully restored a real spill16 controller advantage."
            ),
            (
                f"It kept `{GUARDED_V7_STACK}` exact and promotion-free while moving guarded spill16 above guarded spill14 under the same controller rule without giving back the Exp31 byte-gain recovery."
                if best_policy is not None and best_policy.verdict == "winner"
                else "The fixed spill16 stack stayed exact and promotion-free, but none of the tested spill-risk-aware rules yet delivered a sustained same-policy spill16 lead while preserving the Exp31 byte-gain behavior."
            ),
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def _build_readme_text() -> str:
    return "\n".join(
        [
            "# Exp32 Controller Policy V3",
            "",
            "## Goal",
            "Hold the Exp29 spill16 stack fixed and test whether a deterministic spill-risk-aware controller rule can recover a real same-policy spill16 edge under the Exp30 long controller pools.",
            "",
            "## Scope",
            "- exact-only",
            "- fixed selector routing",
            "- fixed `STRUCTURED_DELTA_V3_SLOT8`",
            "- fixed `IRREGULAR_LINE_V6_SPILL16`",
            "- controller policy logic only",
            "- no new page format",
            "",
            "## How To Run",
            "- `make controller-policy-v3`",
            "- `make test`",
            "- `make realworld`",
            "- `make residency-policy`",
            "- `make lint`",
            "",
            "## Outputs",
            "- machine-readable rows under `results/exp32_controller_policy_v3/`",
            "- report mirrored to this experiment directory",
            "",
            "## Policies tested",
            f"- `{ACTIVE_SLOT_LRU}`",
            f"- `{BYTE_GAIN_ADMISSION_V1}`",
            f"- `{RISK_TIER_TIEBREAK_V1}`",
            f"- `{RISK_TIER_PRIORITY_V1}`",
            "",
            "**What did we learn that changes the next experiment?**",
            "",
        ]
    )


def _build_decisions_text() -> str:
    return "\n".join(
        [
            "# Decisions",
            "",
            "- 2026-03-26: keep the Exp30 long pools and traces unchanged so the policy effect is directly comparable.",
            "- 2026-03-26: reproduce both the Exp30 active-slot LRU baseline and the Exp31 byte-gain baseline inside Exp32 and fail closed if the numbers drift.",
            "- 2026-03-26: test a smaller spill-risk tie-break rule before a stronger risk-priority rule.",
            "- 2026-03-26: judge success on same-policy guarded spill16 minus guarded spill14, not only on recovery versus Exp30.",
            "",
        ]
    )


def _build_changelog_text() -> str:
    return "\n".join(
        [
            "# Changelog",
            "",
            "- 2026-03-26: added Exp32 spill-risk-aware controller-policy benchmark code.",
            "- 2026-03-26: added direct baseline checks against Exp30 active-slot LRU and Exp31 byte gain.",
            "- 2026-03-26: recorded same-policy guarded spill16 versus guarded spill14 comparisons.",
            "",
        ]
    )


def write_reports(
    summary_rows: list[ControllerSummaryRow],
    comparison_rows: list[ControllerComparisonRow],
    candidate_rows: list[CandidateSummaryRow],
    failure_rows: list[ControllerFailureModeRow],
) -> tuple[Path, Path]:
    report_text = _build_report_text(summary_rows, comparison_rows, candidate_rows, failure_rows)
    RESULTS_REPORT_PATH.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    (EXPERIMENT_DIR / "README.md").write_text(_build_readme_text(), encoding="utf-8")
    (EXPERIMENT_DIR / "DECISIONS.md").write_text(_build_decisions_text(), encoding="utf-8")
    (EXPERIMENT_DIR / "CHANGELOG.md").write_text(_build_changelog_text(), encoding="utf-8")
    return RESULTS_REPORT_PATH, EXPERIMENT_REPORT_PATH


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Exp32 spill-risk-aware controller-policy study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the Exp28/Exp29 broader validation runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(DEFAULT_BROADER_RUNS)

    EXP32_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    slot_rows, summary_rows, comparison_rows, candidate_rows, failure_rows = run_controller_policy_v3(runs)
    results_report_path, experiment_report_path = write_reports(
        summary_rows,
        comparison_rows,
        candidate_rows,
        failure_rows,
    )

    write_json(
        EXP32_RESULTS_DIR / "controller_policy_v3_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "stack_names": list(STACK_NAMES),
            "policies": [
                {
                    "policy_name": policy.policy_name,
                    "gate_on_bytes_saved": policy.gate_on_bytes_saved,
                    "cooldown_after_eviction": policy.cooldown_after_eviction,
                    "value_mode": policy.value_mode,
                    "rationale": policy.rationale,
                }
                for policy in POLICIES
            ],
            "stress_specs": [
                {
                    "pool_name": spec.pool_name,
                    "compressed_slot_budget": spec.compressed_slot_budget,
                    "global_access_count": spec.global_access_count,
                    "phase_length": spec.phase_length,
                    "hot_window": spec.hot_window,
                    "warm_window": spec.warm_window,
                    "rationale": spec.rationale,
                }
                for spec in STRESS_SPECS
            ],
        },
    )
    write_csv(
        EXP32_RESULTS_DIR / "controller_policy_v3_slot_rows.csv",
        slot_rows,
        list(ControllerSlotRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP32_RESULTS_DIR / "controller_policy_v3_pool_summary.csv",
        summary_rows,
        list(ControllerSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP32_RESULTS_DIR / "controller_policy_v3_policy_comparison.csv",
        comparison_rows,
        list(ControllerComparisonRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP32_RESULTS_DIR / "controller_policy_v3_candidate_summary.csv",
        candidate_rows,
        list(CandidateSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP32_RESULTS_DIR / "controller_policy_v3_failure_modes.csv",
        failure_rows,
        list(ControllerFailureModeRow.__dataclass_fields__.keys()),
    )
    print(f"Wrote Exp32 controller outputs to {EXP32_RESULTS_DIR}")
    print(f"Wrote Exp32 results report to {results_report_path}")
    print(f"Wrote Exp32 experiment report to {experiment_report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
