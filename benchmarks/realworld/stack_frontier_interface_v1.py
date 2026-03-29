from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from simulator.page_formats.raw import RawFormat

from . import controller_deployment_v1 as exp30
from . import irregular_boundary_v3 as exp29
from .common import read_csv, write_csv, write_json
from .operator_probes import words_from_page
from .residency_policy import PagePoolSlot, _repack_cost, _timeline_rle, _workload_support_label


REPORT_DATE = "2026-03-26"
EXP42_RESULTS_DIR = Path("results/exp42_stack_frontier_interface_v1")
EXPERIMENT_DIR = Path("experiments/exp42_stack_frontier_interface_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-26.md"
RESULTS_REPORT_PATH = EXP42_RESULTS_DIR / "stack_frontier_interface_v1_report.md"
EXP41_SUMMARY_PATH = Path("results/exp41_controller_frontier_depth_v1/controller_frontier_depth_v1_pool_summary.csv")

RAW_STACK = exp30.RAW_STACK
GUARDED_V6_STACK = exp30.GUARDED_V6_STACK
SPLIT_V7_STACK = exp30.SPLIT_V7_STACK
GUARDED_V7_STACK = exp30.GUARDED_V7_STACK
STACK_NAMES = exp30.STACK_NAMES
DEFAULT_BROADER_RUNS = exp30.DEFAULT_BROADER_RUNS
STRESS_SPECS = exp30.STRESS_SPECS

ACTIVE_SLOT_LRU = "ACTIVE_SLOT_LRU"
BYTE_GAIN_ADMISSION_V1 = "BYTE_GAIN_ADMISSION_V1"
TOP2_FRONTIER_GAIN_V1 = "TOP2_FRONTIER_GAIN_V1"
FRONTIER_VALUE_DENSITY_V1 = "FRONTIER_VALUE_DENSITY_V1"
CANDIDATE_POLICY_NAMES = (TOP2_FRONTIER_GAIN_V1, FRONTIER_VALUE_DENSITY_V1)
PREVIEW_CLASS_NONE = "none"
PREVIEW_CLASS_GENERIC_MARGIN_MISS = "generic_byte_margin_miss"
PREVIEW_CLASS_SPILL16_ONLY = "spill16_only_preview_success"
BLOCKER_TIER_NONE = "none"
BLOCKER_TIER_SMALL_BYTES = "small_blocker_bytes"
BLOCKER_TIER_LARGE_BYTES = "large_blocker_bytes"
BLOCKER_SIGNATURE_NONE = "none"
BLOCKER_SLOT_NONE = "none"


@dataclass(frozen=True)
class PolicySpec:
    policy_name: str
    gate_on_bytes_saved: bool
    cooldown_after_eviction: int
    value_mode: str
    rationale: str
    retained_reentry_rejection_threshold: int = 0
    use_retained_margin_memory: bool = False
    use_retained_preview_class: bool = False
    use_retained_blocker_tier: bool = False
    use_retained_blocker_signature: bool = False
    use_retained_blocker_continuity: bool = False
    use_retained_blocker_identity: bool = False
    use_retained_frontier_depth: bool = False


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
        policy_name=TOP2_FRONTIER_GAIN_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="top2_frontier",
        rationale=(
            "Only admit a RAW page when its byte savings beat the second-weakest resident frontier slot, "
            "not just the weakest one."
        ),
    ),
    PolicySpec(
        policy_name=FRONTIER_VALUE_DENSITY_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="frontier_value_density",
        rationale=(
            "Rank admissions by byte-time value using the two weakest frontier residents and one bounded per-page reuse bucket, "
            "instead of only using instant byte gain against the weakest resident."
        ),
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
    last_visible_headroom_kind: str = "none"
    last_visible_headroom_used: int = 0
    last_visible_headroom_remaining: int = 0
    last_visible_headroom_limit: int = 0
    last_successful_bytes_saved: int = 0
    last_eviction_reason: str = ""
    last_eviction_access: int = 0
    reuse_bucket: int = 0
    last_rejected_byte_margin: int = 0
    last_rejected_preview_class: str = PREVIEW_CLASS_NONE
    last_rejected_blocker_tier: str = BLOCKER_TIER_NONE
    last_rejected_blocker_signature: str = BLOCKER_SIGNATURE_NONE
    last_rejected_blocker_slot_id: str = BLOCKER_SLOT_NONE
    last_rejected_second_blocker_still_ahead: bool = False
    recent_reentry_rejection_count: int = 0
    recent_blocker_continuity_count: int = 0
    history_override_admission_count: int = 0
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
    visible_headroom_kind: str
    visible_headroom_used: int
    visible_headroom_remaining: int
    visible_headroom_limit: int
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
    history_override_admission_count: int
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
    history_override_admission_count: int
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
    delta_vs_byte_gain_guarded_v7: float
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
    beats_byte_gain_guarded_v7_in_all_pools: bool
    beats_same_policy_guarded_v6_in_all_pools: bool
    min_capacity_delta_vs_exp30_active_slot_guarded_v7: float
    max_capacity_delta_vs_exp30_active_slot_guarded_v7: float
    min_capacity_delta_vs_exp30_active_slot_guarded_v6: float
    max_capacity_delta_vs_exp30_active_slot_guarded_v6: float
    min_capacity_delta_vs_byte_gain_guarded_v7: float
    max_capacity_delta_vs_byte_gain_guarded_v7: float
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


@dataclass
class ControllerDecisionRow:
    pool_name: str
    policy_name: str
    stack_name: str
    access_index: int
    event_kind: str
    decision_outcome: str
    slot_id: str
    page_id: str
    source_kind: str
    profile_label: str
    pattern_label: str
    routed_family_label: str
    routed_format_name: str
    is_reentry_attempt: bool
    accesses_since_last_eviction: int
    last_eviction_reason: str
    current_streak_length_before_decision: int
    last_visible_headroom_kind: str
    last_visible_headroom_used: int
    last_visible_headroom_remaining: int
    last_visible_headroom_limit: int
    candidate_preview_success: bool
    candidate_bytes_saved: int
    candidate_visible_headroom_kind: str
    candidate_visible_headroom_used: int
    candidate_visible_headroom_remaining: int
    candidate_visible_headroom_limit: int
    last_rejected_byte_margin: int
    last_rejected_preview_class: str
    last_rejected_blocker_tier: str
    last_rejected_blocker_signature: str
    last_rejected_blocker_slot_id: str
    last_rejected_second_blocker_still_ahead: bool
    recent_reentry_rejection_count: int
    recent_blocker_continuity_count: int
    retained_history_signal_active: bool
    retained_history_override_used: bool
    margin_memory_signal_active: bool
    margin_memory_override_used: bool
    preview_class_signal_active: bool
    preview_class_override_used: bool
    blocker_tier_signal_active: bool
    blocker_tier_override_used: bool
    blocker_signature_signal_active: bool
    blocker_signature_override_used: bool
    blocker_continuity_match_now: bool
    blocker_continuity_signal_active: bool
    blocker_continuity_override_used: bool
    blocker_identity_match_now: bool
    blocker_identity_signal_active: bool
    blocker_identity_override_used: bool
    frontier_depth_signal_active: bool
    frontier_depth_override_used: bool
    weakest_resident_slot_id: str
    weakest_resident_page_id: str
    weakest_resident_routed_format_name: str
    weakest_resident_family_class: str
    weakest_resident_bytes_saved: int
    weakest_resident_blocker_tier: str
    weakest_resident_blocker_signature: str
    weakest_resident_visible_headroom_kind: str
    weakest_resident_visible_headroom_used: int
    weakest_resident_visible_headroom_remaining: int
    weakest_resident_visible_headroom_limit: int
    second_weakest_resident_slot_id: str
    second_weakest_resident_page_id: str
    second_weakest_resident_routed_format_name: str
    second_weakest_resident_bytes_saved: int
    second_blocker_still_ahead_now: bool
    frontier_top2_family_mix: str
    candidate_reuse_bucket: int
    weakest_resident_reuse_bucket: int
    second_weakest_resident_reuse_bucket: int
    candidate_value_score: int
    weakest_resident_value_score: int
    second_weakest_resident_value_score: int
    byte_margin_vs_weakest_resident: int
    byte_margin_vs_second_weakest_resident: int
    residual_frontier_slack_after_weakest: int
    preview_beats_weakest_by_bytes: bool
    preview_beats_second_weakest_by_bytes: bool
    compressed_count_before_decision: int
    note: str


@dataclass
class ObservabilityPairRow:
    pool_name: str
    policy_name: str
    access_index: int
    slot_id: str
    page_id: str
    source_kind: str
    profile_label: str
    pattern_label: str
    routed_family_label_v6: str
    routed_family_label_v7: str
    routed_format_name_v6: str
    routed_format_name_v7: str
    decision_outcome_v6: str
    decision_outcome_v7: str
    preview_success_v6: bool
    preview_success_v7: bool
    bytes_saved_v6: int
    bytes_saved_v7: int
    headroom_kind_v6: str
    headroom_kind_v7: str
    headroom_remaining_v6: int
    headroom_remaining_v7: int
    byte_margin_v6: int
    byte_margin_v7: int
    last_eviction_reason_v6: str
    last_eviction_reason_v7: str
    accesses_since_last_eviction_v6: int
    accesses_since_last_eviction_v7: int
    current_visible_signature_equal: bool
    v7_headroom_advantage_visible: bool
    v7_only_preview_success: bool
    v7_only_admit: bool
    v6_only_admit: bool
    note: str


@dataclass
class ObservabilitySummaryRow:
    pool_name: str
    policy_name: str
    paired_decision_count: int
    identical_decision_count: int
    identical_decision_fraction: float
    current_visible_signature_equal_count: int
    current_visible_signature_equal_fraction: float
    v7_only_preview_success_count: int
    v7_headroom_advantage_visible_count: int
    v7_headroom_advantage_with_same_bytes_count: int
    v7_headroom_advantage_rejected_in_both_count: int
    v7_only_admit_count: int
    v6_only_admit_count: int
    note: str


@dataclass
class BlockerContinuityRow:
    pool_name: str
    policy_name: str
    stack_name: str
    slot_id: str
    page_id: str
    reject_access_index: int
    next_retry_access_index: int
    reject_blocker_slot_id: str
    next_retry_blocker_slot_id: str
    reject_blocker_signature: str
    next_retry_blocker_signature: str
    reject_blocker_tier: str
    next_retry_blocker_tier: str
    same_blocker_slot_on_next_retry: bool
    same_blocker_signature_on_next_retry: bool
    same_blocker_tier_on_next_retry: bool
    reject_second_blocker_still_ahead: bool
    next_retry_second_blocker_still_ahead: bool
    next_retry_decision_outcome: str
    next_retry_override_used: bool
    note: str


@dataclass
class BlockerContinuitySummaryRow:
    pool_name: str
    policy_name: str
    stack_name: str
    candidate_near_miss_reject_count: int
    next_retry_count: int
    same_blocker_slot_next_retry_count: int
    same_blocker_slot_next_retry_fraction: float
    same_blocker_signature_next_retry_count: int
    same_blocker_signature_next_retry_fraction: float
    same_blocker_tier_next_retry_count: int
    same_blocker_tier_next_retry_fraction: float
    reject_second_blocker_still_ahead_count: int
    reject_second_blocker_still_ahead_fraction: float
    next_retry_second_blocker_still_ahead_count: int
    next_retry_second_blocker_still_ahead_fraction: float
    next_retry_override_count: int
    next_retry_override_after_single_blocker_count: int
    next_retry_override_with_same_slot_count: int
    next_retry_override_with_same_signature_count: int
    note: str


@dataclass
class FrontierSummaryRow:
    pool_name: str
    policy_name: str
    stack_name: str
    admission_decision_count: int
    preview_success_count: int
    beat_weakest_by_bytes_count: int
    beat_second_weakest_by_bytes_count: int
    positive_residual_frontier_slack_count: int
    average_residual_frontier_slack: float
    average_candidate_reuse_bucket: float
    average_candidate_value_score: float
    average_weakest_resident_value_score: float
    average_second_weakest_resident_value_score: float
    top2_same_irregular_count: int
    top2_same_structured_count: int
    top2_mixed_family_count: int
    top2_missing_second_count: int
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


def _visible_headroom_from_stats(format_name: str, stats: object) -> tuple[str, int, int, int]:
    notes = getattr(stats, "notes", {}) or {}
    if format_name.startswith("IRREGULAR_LINE"):
        used = int(notes.get("spill_line_used_count", 0))
        limit = int(notes.get("max_spill_lines", 0))
        return ("spill_lines", used, max(0, limit - used), limit)
    if format_name.startswith("STRUCTURED_DELTA_V3"):
        used = int(notes.get("wide_delta_used_count", 0)) + int(notes.get("base_exception_used", 0))
        limit = int(notes.get("max_wide_delta_slots", 0)) + 1
        return ("structured_slots", used, max(0, limit - used), limit)
    return ("none", 0, 0, 0)


def _state_visible_headroom(state: ControllerPageState) -> tuple[str, int, int, int]:
    if not _is_compressed_state(state):
        return ("none", 0, 0, 0)
    return _visible_headroom_from_stats(state.current_format, state.page.stats())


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
        return AdmissionPreview(False, "RAW", state.page, b"", 0, "none", 0, 0, 0, 0, 0, 0, 0)

    current_bytes = _current_page_bytes(state)
    next_format, next_page, started_compressed, _note = exp29._compress_underlying_format(
        state.routed_format_name,
        current_bytes,
    )
    if not started_compressed or next_format == "RAW":
        return AdmissionPreview(False, "RAW", state.page, current_bytes, 0, "none", 0, 0, 0, 0, 0, 0, 0)

    next_stats = next_page.stats()
    headroom_kind, headroom_used, headroom_remaining, headroom_limit = _visible_headroom_from_stats(
        next_format,
        next_stats,
    )
    repack_bytes, repack_meta, repack_decode, repack_write_amp = _repack_cost(current_bytes, next_page)
    return AdmissionPreview(
        True,
        next_format,
        next_page,
        current_bytes,
        len(current_bytes) - next_stats.stored_size,
        headroom_kind,
        headroom_used,
        headroom_remaining,
        headroom_limit,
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
    state.last_rejected_byte_margin = 0
    state.last_rejected_preview_class = PREVIEW_CLASS_NONE
    state.last_rejected_blocker_tier = BLOCKER_TIER_NONE
    state.last_rejected_blocker_signature = BLOCKER_SIGNATURE_NONE
    state.last_rejected_blocker_slot_id = BLOCKER_SLOT_NONE
    state.last_rejected_second_blocker_still_ahead = False
    state.recent_reentry_rejection_count = 0
    state.recent_blocker_continuity_count = 0


def _apply_successful_admission(
    state: ControllerPageState,
    preview: AdmissionPreview,
) -> exp30.AdmissionOutcome:
    state.current_format = preview.next_format
    state.page = preview.next_page
    state.last_visible_headroom_kind = preview.visible_headroom_kind
    state.last_visible_headroom_used = preview.visible_headroom_used
    state.last_visible_headroom_remaining = preview.visible_headroom_remaining
    state.last_visible_headroom_limit = preview.visible_headroom_limit
    state.last_successful_bytes_saved = preview.bytes_saved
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
    headroom_kind, headroom_used, headroom_remaining, headroom_limit = _state_visible_headroom(state)
    state.current_format = "RAW"
    state.page = RawFormat().compress(current_bytes)
    state.raw_transition_count += 1
    state.last_visible_headroom_kind = headroom_kind
    state.last_visible_headroom_used = headroom_used
    state.last_visible_headroom_remaining = headroom_remaining
    state.last_visible_headroom_limit = headroom_limit
    state.last_eviction_reason = reason
    state.last_eviction_access = access_index
    _finalize_streak(state)
    if reason == "format_promotion":
        state.format_promotion_count += 1
        if state.first_format_promotion_access == 0:
            state.first_format_promotion_access = access_index
    elif reason == "controller_eviction":
        state.controller_eviction_count += 1
        state.reentry_cooldown_remaining = policy.cooldown_after_eviction
        state.reuse_bucket = max(0, state.reuse_bucket - 1)
        state.last_rejected_preview_class = PREVIEW_CLASS_NONE
        state.last_rejected_blocker_tier = BLOCKER_TIER_NONE
        state.last_rejected_blocker_signature = BLOCKER_SIGNATURE_NONE
        state.last_rejected_blocker_slot_id = BLOCKER_SLOT_NONE
        state.last_rejected_second_blocker_still_ahead = False
        state.recent_reentry_rejection_count = 0
        state.recent_blocker_continuity_count = 0
        if state.first_controller_eviction_access == 0:
            state.first_controller_eviction_access = access_index
    else:
        state.last_rejected_byte_margin = 0
        state.last_rejected_preview_class = PREVIEW_CLASS_NONE
        state.last_rejected_blocker_tier = BLOCKER_TIER_NONE
        state.last_rejected_blocker_signature = BLOCKER_SIGNATURE_NONE
        state.last_rejected_blocker_slot_id = BLOCKER_SLOT_NONE
        state.last_rejected_second_blocker_still_ahead = False
        state.recent_reentry_rejection_count = 0
        state.recent_blocker_continuity_count = 0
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


def _ordered_frontier_slot_ids(
    states: dict[str, ControllerPageState],
    *,
    current_slot_id: str,
    policy: PolicySpec,
) -> list[str]:
    candidate_ids = _candidate_compressed_ids(states, current_slot_id=current_slot_id)
    if not candidate_ids:
        return []
    if not policy.gate_on_bytes_saved:
        return sorted(candidate_ids, key=lambda slot_id: (states[slot_id].last_access_tick, slot_id))
    return sorted(
        candidate_ids,
        key=lambda slot_id: (
            _resident_value_key(states[slot_id], policy),
            states[slot_id].last_access_tick,
            slot_id,
        ),
    )


def _risk_tier_for_format(format_name: str) -> int:
    if format_name == "IRREGULAR_LINE_V6_SPILL16":
        return 2
    if format_name == exp29.STRUCTURED_BASELINE_V3:
        return 1
    if format_name == exp29.IRREGULAR_BASELINE_V5:
        return 0
    return 0


def _reuse_weight_from_bucket(reuse_bucket: int) -> int:
    return max(1, min(reuse_bucket, 3) + 1)


def _value_score(bytes_saved: int, reuse_bucket: int) -> int:
    return bytes_saved * _reuse_weight_from_bucket(reuse_bucket)


def _top2_family_mix(
    weakest_state: ControllerPageState | None,
    second_weakest_state: ControllerPageState | None,
) -> str:
    weakest_family = _family_class_from_format(weakest_state.routed_format_name) if weakest_state is not None else "none"
    second_family = (
        _family_class_from_format(second_weakest_state.routed_format_name)
        if second_weakest_state is not None
        else "none"
    )
    return f"{weakest_family}+{second_family}"


def _resident_value_key(state: ControllerPageState, policy: PolicySpec) -> tuple[int, ...]:
    bytes_saved = _compressed_bytes_saved(state)
    risk_tier = _risk_tier_for_format(state.routed_format_name)
    _headroom_kind, headroom_used, headroom_remaining, headroom_limit = _state_visible_headroom(state)
    value_score = _value_score(bytes_saved, state.reuse_bucket)
    if policy.value_mode == "bytes_then_risk":
        return (
            bytes_saved,
            risk_tier,
            state.successful_recompress_count,
            -state.controller_eviction_count,
        )
    if policy.value_mode == "bytes_then_headroom":
        return (
            bytes_saved,
            headroom_remaining,
            -headroom_used,
            headroom_limit,
            state.successful_recompress_count,
            -state.controller_eviction_count,
        )
    if policy.value_mode == "frontier_value_density":
        return (
            value_score,
            bytes_saved,
            state.reuse_bucket,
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
    value_score = _value_score(preview.bytes_saved, state.reuse_bucket)
    if policy.value_mode == "bytes_then_risk":
        return (
            preview.bytes_saved,
            risk_tier,
            state.successful_recompress_count,
            -state.controller_eviction_count,
        )
    if policy.value_mode == "bytes_then_headroom":
        return (
            preview.bytes_saved,
            preview.visible_headroom_remaining,
            -preview.visible_headroom_used,
            preview.visible_headroom_limit,
            state.successful_recompress_count,
            -state.controller_eviction_count,
        )
    if policy.value_mode == "frontier_value_density":
        return (
            value_score,
            preview.bytes_saved,
            state.reuse_bucket,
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
    frontier_ids = _ordered_frontier_slot_ids(states, current_slot_id=current_slot_id, policy=policy)
    if not frontier_ids:
        return None
    return frontier_ids[0]


def _should_skip_reentry(state: ControllerPageState, policy: PolicySpec) -> bool:
    return policy.cooldown_after_eviction > 0 and state.reentry_cooldown_remaining > 0


def _retained_history_signal_active(
    state: ControllerPageState,
    preview: AdmissionPreview,
    policy: PolicySpec,
) -> bool:
    threshold = policy.retained_reentry_rejection_threshold
    return (
        threshold > 0
        and preview.success
        and state.ever_compressed
        and state.last_eviction_reason == "controller_eviction"
        and state.last_visible_headroom_remaining > 0
        and state.recent_reentry_rejection_count >= threshold
    )


def _retained_margin_signal_active(
    state: ControllerPageState,
    preview: AdmissionPreview,
    policy: PolicySpec,
    byte_margin: int,
) -> bool:
    return (
        policy.use_retained_margin_memory
        and preview.success
        and state.ever_compressed
        and state.last_eviction_reason == "controller_eviction"
        and state.last_visible_headroom_remaining > 0
        and state.recent_reentry_rejection_count >= policy.retained_reentry_rejection_threshold
        and state.last_rejected_byte_margin < 0
        and state.last_rejected_byte_margin >= -preview.repack_metadata_access_bytes_proxy
        and byte_margin < 0
        and byte_margin >= state.last_rejected_byte_margin
    )


def _rejected_preview_class(
    state: ControllerPageState,
    preview: AdmissionPreview,
    byte_margin: int,
) -> str:
    if (
        preview.success
        and state.routed_format_name == "IRREGULAR_LINE_V6_SPILL16"
        and preview.visible_headroom_kind == "spill_lines"
        and preview.visible_headroom_remaining > 0
        and byte_margin < 0
        and byte_margin >= -preview.repack_metadata_access_bytes_proxy
    ):
        return PREVIEW_CLASS_SPILL16_ONLY
    return PREVIEW_CLASS_GENERIC_MARGIN_MISS


def _blocker_tier_from_bytes_saved(bytes_saved: int) -> str:
    if bytes_saved <= 0:
        return BLOCKER_TIER_NONE
    if bytes_saved <= 1536:
        return BLOCKER_TIER_SMALL_BYTES
    return BLOCKER_TIER_LARGE_BYTES


def _family_class_from_format(format_name: str) -> str:
    if format_name.startswith("STRUCTURED_DELTA"):
        return "structured"
    if format_name.startswith("IRREGULAR_LINE"):
        return "irregular"
    if format_name == "RAW":
        return "raw"
    return "other"


def _blocker_signature_from_resident(format_name: str, bytes_saved: int) -> str:
    if bytes_saved <= 0 or not format_name:
        return BLOCKER_SIGNATURE_NONE
    return f"{_family_class_from_format(format_name)}:{bytes_saved}"


def _blocker_continuity_match(
    state: ControllerPageState,
    weakest_format_name: str,
    weakest_bytes_saved: int,
) -> bool:
    current_signature = _blocker_signature_from_resident(weakest_format_name, weakest_bytes_saved)
    return (
        state.last_rejected_blocker_signature != BLOCKER_SIGNATURE_NONE
        and current_signature == state.last_rejected_blocker_signature
    )


def _blocker_identity_match(
    state: ControllerPageState,
    weakest_slot_id: str,
) -> bool:
    return (
        state.last_rejected_blocker_slot_id != BLOCKER_SLOT_NONE
        and bool(weakest_slot_id)
        and weakest_slot_id == state.last_rejected_blocker_slot_id
    )


def _second_blocker_still_ahead(
    current_state: ControllerPageState,
    preview: AdmissionPreview,
    second_weakest_state: ControllerPageState | None,
    policy: PolicySpec,
) -> bool:
    if second_weakest_state is None:
        return False
    return _preview_value_key(current_state, preview, policy) <= _resident_value_key(second_weakest_state, policy)


def _retained_preview_class_signal_active(
    state: ControllerPageState,
    preview: AdmissionPreview,
    policy: PolicySpec,
    byte_margin: int,
) -> bool:
    return (
        policy.use_retained_preview_class
        and _retained_margin_signal_active(state, preview, policy, byte_margin)
        and state.last_rejected_preview_class == PREVIEW_CLASS_SPILL16_ONLY
    )


def _retained_blocker_tier_signal_active(
    state: ControllerPageState,
    preview: AdmissionPreview,
    policy: PolicySpec,
    byte_margin: int,
    weakest_bytes_saved: int,
) -> bool:
    current_blocker_tier = _blocker_tier_from_bytes_saved(weakest_bytes_saved)
    return (
        policy.use_retained_blocker_tier
        and _retained_preview_class_signal_active(state, preview, policy, byte_margin)
        and state.last_rejected_blocker_tier != BLOCKER_TIER_NONE
        and current_blocker_tier == state.last_rejected_blocker_tier
    )


def _retained_blocker_signature_signal_active(
    state: ControllerPageState,
    preview: AdmissionPreview,
    policy: PolicySpec,
    byte_margin: int,
    weakest_format_name: str,
    weakest_bytes_saved: int,
) -> bool:
    current_signature = _blocker_signature_from_resident(weakest_format_name, weakest_bytes_saved)
    return (
        policy.use_retained_blocker_signature
        and _retained_blocker_tier_signal_active(state, preview, policy, byte_margin, weakest_bytes_saved)
        and _blocker_continuity_match(state, weakest_format_name, weakest_bytes_saved)
    )


def _retained_blocker_continuity_signal_active(
    state: ControllerPageState,
    preview: AdmissionPreview,
    policy: PolicySpec,
    byte_margin: int,
    weakest_format_name: str,
    weakest_bytes_saved: int,
) -> bool:
    return (
        policy.use_retained_blocker_continuity
        and _retained_blocker_signature_signal_active(
            state,
            preview,
            policy,
            byte_margin,
            weakest_format_name,
            weakest_bytes_saved,
        )
        and state.recent_blocker_continuity_count >= policy.retained_reentry_rejection_threshold
    )


def _retained_blocker_identity_signal_active(
    state: ControllerPageState,
    preview: AdmissionPreview,
    policy: PolicySpec,
    byte_margin: int,
    weakest_slot_id: str,
    weakest_format_name: str,
    weakest_bytes_saved: int,
) -> bool:
    return (
        policy.use_retained_blocker_identity
        and _retained_blocker_continuity_signal_active(
            state,
            preview,
            policy,
            byte_margin,
            weakest_format_name,
            weakest_bytes_saved,
        )
        and _blocker_identity_match(state, weakest_slot_id)
    )


def _retained_frontier_depth_signal_active(
    state: ControllerPageState,
    preview: AdmissionPreview,
    policy: PolicySpec,
    byte_margin: int,
    weakest_slot_id: str,
    weakest_format_name: str,
    weakest_bytes_saved: int,
) -> bool:
    return (
        policy.use_retained_frontier_depth
        and _retained_blocker_identity_signal_active(
            state,
            preview,
            policy,
            byte_margin,
            weakest_slot_id,
            weakest_format_name,
            weakest_bytes_saved,
        )
        and not state.last_rejected_second_blocker_still_ahead
    )


def _should_admit_preview(
    states: dict[str, ControllerPageState],
    *,
    current_slot_id: str,
    compressed_slot_budget: int,
    preview: AdmissionPreview,
    policy: PolicySpec,
) -> tuple[bool, bool]:
    if not preview.success:
        return (False, False)
    compressed_count = sum(1 for state in states.values() if _is_compressed_state(state))
    if compressed_count < compressed_slot_budget:
        return (True, False)
    if not policy.gate_on_bytes_saved:
        return (True, False)
    frontier_ids = _ordered_frontier_slot_ids(states, current_slot_id=current_slot_id, policy=policy)
    if not frontier_ids:
        return (True, False)
    weakest_state = states[frontier_ids[0]]
    comparison_state = states[frontier_ids[1]] if len(frontier_ids) > 1 else weakest_state
    if policy.value_mode == "top2_frontier":
        return (preview.bytes_saved > _compressed_bytes_saved(comparison_state), False)
    if policy.value_mode == "frontier_value_density":
        preview_wins = _preview_value_key(states[current_slot_id], preview, policy) > _resident_value_key(
            comparison_state,
            policy,
        )
        return (preview_wins, False)
    preview_wins = _preview_value_key(states[current_slot_id], preview, policy) > _resident_value_key(
        weakest_state,
        policy,
    )
    return (preview_wins, False)


def _enforce_compressed_budget(
    states: dict[str, ControllerPageState],
    *,
    pool_name: str,
    stack_name: str,
    slot_by_id: dict[str, PagePoolSlot],
    decision_rows: list[ControllerDecisionRow],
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
        evicted_state = states[evict_slot_id]
        evicted_slot = slot_by_id[evict_slot_id]
        compressed_count_before_decision = sum(1 for state in states.values() if _is_compressed_state(state))
        outcome = _transition_to_raw(
            evicted_state,
            reason="controller_eviction",
            access_index=access_index,
            policy=policy,
        )
        _append_decision_row(
            decision_rows,
            pool_name=pool_name,
            policy_name=policy.policy_name,
            stack_name=stack_name,
            access_index=access_index,
            event_kind="transition",
            decision_outcome="controller_eviction",
            slot=evicted_slot,
            state=evicted_state,
            compressed_count_before_decision=compressed_count_before_decision,
            preview=None,
            retained_history_signal_active=False,
            retained_history_override_used=False,
            margin_memory_signal_active=False,
            margin_memory_override_used=False,
            preview_class_signal_active=False,
            preview_class_override_used=False,
            blocker_tier_signal_active=False,
            blocker_tier_override_used=False,
            blocker_signature_signal_active=False,
            blocker_signature_override_used=False,
            blocker_continuity_signal_active=False,
            blocker_continuity_override_used=False,
            blocker_identity_signal_active=False,
            blocker_identity_override_used=False,
            frontier_depth_signal_active=False,
            frontier_depth_override_used=False,
            weakest_slot=None,
            weakest_state=None,
            second_weakest_slot=None,
            second_weakest_state=None,
            second_blocker_still_ahead_now=False,
            byte_margin_vs_weakest_resident=0,
            note="Controller evicted the slot to stay within the compressed-slot budget.",
        )
        _record_costs(evicted_state, outcome)
        total_bytes += outcome.bytes_touched_proxy
        total_meta += outcome.metadata_access_bytes_proxy
        total_decode += outcome.decode_work_proxy
        total_write_amp += outcome.write_amplification_proxy
    return exp30.AdmissionOutcome(True, total_bytes, total_meta, total_decode, total_write_amp)


def _is_read_query(query: object) -> bool:
    return exp30._is_read_query(query)


def _accesses_since_last_eviction(state: ControllerPageState, access_index: int) -> int:
    if state.last_eviction_access == 0:
        return 0
    return access_index - state.last_eviction_access


def _append_decision_row(
    decision_rows: list[ControllerDecisionRow],
    *,
    pool_name: str,
    policy_name: str,
    stack_name: str,
    access_index: int,
    event_kind: str,
    decision_outcome: str,
    slot: PagePoolSlot,
    state: ControllerPageState,
    compressed_count_before_decision: int,
    preview: AdmissionPreview | None,
    retained_history_signal_active: bool,
    retained_history_override_used: bool,
    margin_memory_signal_active: bool,
    margin_memory_override_used: bool,
    preview_class_signal_active: bool,
    preview_class_override_used: bool,
    blocker_tier_signal_active: bool,
    blocker_tier_override_used: bool,
    blocker_signature_signal_active: bool,
    blocker_signature_override_used: bool,
    blocker_continuity_signal_active: bool,
    blocker_continuity_override_used: bool,
    blocker_identity_signal_active: bool,
    blocker_identity_override_used: bool,
    frontier_depth_signal_active: bool,
    frontier_depth_override_used: bool,
    weakest_slot: PagePoolSlot | None,
    weakest_state: ControllerPageState | None,
    second_weakest_slot: PagePoolSlot | None,
    second_weakest_state: ControllerPageState | None,
    second_blocker_still_ahead_now: bool,
    byte_margin_vs_weakest_resident: int,
    note: str,
) -> None:
    candidate_preview_success = preview.success if preview is not None else False
    candidate_bytes_saved = preview.bytes_saved if preview is not None else 0
    candidate_headroom_kind = preview.visible_headroom_kind if preview is not None else "none"
    candidate_headroom_used = preview.visible_headroom_used if preview is not None else 0
    candidate_headroom_remaining = preview.visible_headroom_remaining if preview is not None else 0
    candidate_headroom_limit = preview.visible_headroom_limit if preview is not None else 0
    resident_headroom_kind = "none"
    resident_headroom_used = 0
    resident_headroom_remaining = 0
    resident_headroom_limit = 0
    resident_bytes_saved = 0
    resident_family_class = ""
    resident_blocker_tier = BLOCKER_TIER_NONE
    resident_blocker_signature = BLOCKER_SIGNATURE_NONE
    blocker_continuity_match_now = False
    blocker_identity_match_now = False
    second_resident_bytes_saved = 0
    weakest_reuse_bucket = 0
    second_reuse_bucket = 0
    weakest_value_score = 0
    second_value_score = 0
    if weakest_state is not None:
        resident_headroom_kind, resident_headroom_used, resident_headroom_remaining, resident_headroom_limit = (
            _state_visible_headroom(weakest_state)
        )
        resident_bytes_saved = _compressed_bytes_saved(weakest_state)
        resident_family_class = _family_class_from_format(weakest_state.routed_format_name)
        resident_blocker_tier = _blocker_tier_from_bytes_saved(resident_bytes_saved)
        resident_blocker_signature = _blocker_signature_from_resident(
            weakest_state.routed_format_name,
            resident_bytes_saved,
        )
        blocker_continuity_match_now = _blocker_continuity_match(
            state,
            weakest_state.routed_format_name,
            resident_bytes_saved,
        )
        blocker_identity_match_now = _blocker_identity_match(
            state,
            weakest_slot.slot_id if weakest_slot is not None else "",
        )
        weakest_reuse_bucket = weakest_state.reuse_bucket
        weakest_value_score = _value_score(resident_bytes_saved, weakest_state.reuse_bucket)
    second_resident_slot_id = ""
    second_resident_page_id = ""
    second_resident_format_name = ""
    if second_weakest_state is not None and second_weakest_slot is not None:
        second_resident_slot_id = second_weakest_slot.slot_id
        second_resident_page_id = second_weakest_slot.fixture.page_id
        second_resident_format_name = second_weakest_state.routed_format_name
        second_resident_bytes_saved = _compressed_bytes_saved(second_weakest_state)
        second_reuse_bucket = second_weakest_state.reuse_bucket
        second_value_score = _value_score(second_resident_bytes_saved, second_weakest_state.reuse_bucket)
    candidate_value_score = _value_score(candidate_bytes_saved, state.reuse_bucket) if candidate_preview_success else 0
    byte_margin_vs_second = candidate_bytes_saved - second_resident_bytes_saved
    residual_frontier_slack = byte_margin_vs_second
    frontier_top2_family_mix = _top2_family_mix(weakest_state, second_weakest_state)
    decision_rows.append(
        ControllerDecisionRow(
            pool_name=pool_name,
            policy_name=policy_name,
            stack_name=stack_name,
            access_index=access_index,
            event_kind=event_kind,
            decision_outcome=decision_outcome,
            slot_id=slot.slot_id,
            page_id=slot.fixture.page_id,
            source_kind=slot.fixture.source_kind,
            profile_label=slot.fixture.profile_label,
            pattern_label=slot.pattern_label,
            routed_family_label=state.routed_family_label,
            routed_format_name=state.routed_format_name,
            is_reentry_attempt=state.ever_compressed,
            accesses_since_last_eviction=_accesses_since_last_eviction(state, access_index),
            last_eviction_reason=state.last_eviction_reason,
            current_streak_length_before_decision=state.current_streak_length,
            last_visible_headroom_kind=state.last_visible_headroom_kind,
            last_visible_headroom_used=state.last_visible_headroom_used,
            last_visible_headroom_remaining=state.last_visible_headroom_remaining,
            last_visible_headroom_limit=state.last_visible_headroom_limit,
            candidate_preview_success=candidate_preview_success,
            candidate_bytes_saved=candidate_bytes_saved,
            candidate_visible_headroom_kind=candidate_headroom_kind,
            candidate_visible_headroom_used=candidate_headroom_used,
            candidate_visible_headroom_remaining=candidate_headroom_remaining,
            candidate_visible_headroom_limit=candidate_headroom_limit,
            last_rejected_byte_margin=state.last_rejected_byte_margin,
            last_rejected_preview_class=state.last_rejected_preview_class,
            last_rejected_blocker_tier=state.last_rejected_blocker_tier,
            last_rejected_blocker_signature=state.last_rejected_blocker_signature,
            last_rejected_blocker_slot_id=state.last_rejected_blocker_slot_id,
            last_rejected_second_blocker_still_ahead=state.last_rejected_second_blocker_still_ahead,
            recent_reentry_rejection_count=state.recent_reentry_rejection_count,
            recent_blocker_continuity_count=state.recent_blocker_continuity_count,
            retained_history_signal_active=retained_history_signal_active,
            retained_history_override_used=retained_history_override_used,
            margin_memory_signal_active=margin_memory_signal_active,
            margin_memory_override_used=margin_memory_override_used,
            preview_class_signal_active=preview_class_signal_active,
            preview_class_override_used=preview_class_override_used,
            blocker_tier_signal_active=blocker_tier_signal_active,
            blocker_tier_override_used=blocker_tier_override_used,
            blocker_signature_signal_active=blocker_signature_signal_active,
            blocker_signature_override_used=blocker_signature_override_used,
            blocker_continuity_match_now=blocker_continuity_match_now,
            blocker_continuity_signal_active=blocker_continuity_signal_active,
            blocker_continuity_override_used=blocker_continuity_override_used,
            blocker_identity_match_now=blocker_identity_match_now,
            blocker_identity_signal_active=blocker_identity_signal_active,
            blocker_identity_override_used=blocker_identity_override_used,
            frontier_depth_signal_active=frontier_depth_signal_active,
            frontier_depth_override_used=frontier_depth_override_used,
            weakest_resident_slot_id=weakest_slot.slot_id if weakest_slot is not None else "",
            weakest_resident_page_id=weakest_slot.fixture.page_id if weakest_slot is not None else "",
            weakest_resident_routed_format_name=weakest_state.routed_format_name if weakest_state is not None else "",
            weakest_resident_family_class=resident_family_class,
            weakest_resident_bytes_saved=resident_bytes_saved,
            weakest_resident_blocker_tier=resident_blocker_tier,
            weakest_resident_blocker_signature=resident_blocker_signature,
            weakest_resident_visible_headroom_kind=resident_headroom_kind,
            weakest_resident_visible_headroom_used=resident_headroom_used,
            weakest_resident_visible_headroom_remaining=resident_headroom_remaining,
            weakest_resident_visible_headroom_limit=resident_headroom_limit,
            second_weakest_resident_slot_id=second_resident_slot_id,
            second_weakest_resident_page_id=second_resident_page_id,
            second_weakest_resident_routed_format_name=second_resident_format_name,
            second_weakest_resident_bytes_saved=second_resident_bytes_saved,
            second_blocker_still_ahead_now=second_blocker_still_ahead_now,
            frontier_top2_family_mix=frontier_top2_family_mix,
            candidate_reuse_bucket=state.reuse_bucket,
            weakest_resident_reuse_bucket=weakest_reuse_bucket,
            second_weakest_resident_reuse_bucket=second_reuse_bucket,
            candidate_value_score=candidate_value_score,
            weakest_resident_value_score=weakest_value_score,
            second_weakest_resident_value_score=second_value_score,
            byte_margin_vs_weakest_resident=byte_margin_vs_weakest_resident,
            byte_margin_vs_second_weakest_resident=byte_margin_vs_second,
            residual_frontier_slack_after_weakest=residual_frontier_slack,
            preview_beats_weakest_by_bytes=candidate_bytes_saved > resident_bytes_saved,
            preview_beats_second_weakest_by_bytes=(
                candidate_bytes_saved > second_resident_bytes_saved
                if second_weakest_state is not None
                else candidate_bytes_saved > resident_bytes_saved
            ),
            compressed_count_before_decision=compressed_count_before_decision,
            note=note,
        )
    )


def _simulate_pool(
    *,
    pool_name: str,
    policy: PolicySpec,
    stack_name: str,
    slots: list[PagePoolSlot],
    access_schedule: list[str],
    compressed_slot_budget: int,
    guarded_predictions: dict[str, str],
) -> tuple[list[ControllerDecisionRow], list[ControllerSlotRow], ControllerSummaryRow]:
    slot_by_id = {slot.slot_id: slot for slot in slots}
    states = {
        slot.slot_id: _build_initial_state(slot, guarded_predictions=guarded_predictions, stack_name=stack_name)
        for slot in slots
    }
    decision_rows: list[ControllerDecisionRow] = []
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
            compressed_count_before_decision = sum(1 for item in states.values() if _is_compressed_state(item))
            if _should_skip_reentry(state, policy):
                state.reentry_cooldown_remaining -= 1
                state.cooldown_skip_count += 1
                _append_decision_row(
                    decision_rows,
                    pool_name=pool_name,
                    policy_name=policy.policy_name,
                    stack_name=stack_name,
                    access_index=access_index,
                    event_kind="admission_attempt",
                    decision_outcome="skip_cooldown",
                    slot=slot,
                    state=state,
                    compressed_count_before_decision=compressed_count_before_decision,
                    preview=None,
                    retained_history_signal_active=False,
                    retained_history_override_used=False,
                    margin_memory_signal_active=False,
                    margin_memory_override_used=False,
                    preview_class_signal_active=False,
                    preview_class_override_used=False,
                    blocker_tier_signal_active=False,
                    blocker_tier_override_used=False,
                    blocker_signature_signal_active=False,
                    blocker_signature_override_used=False,
                    blocker_continuity_signal_active=False,
                    blocker_continuity_override_used=False,
                    blocker_identity_signal_active=False,
                    blocker_identity_override_used=False,
                    frontier_depth_signal_active=False,
                    frontier_depth_override_used=False,
                    weakest_slot=None,
                    weakest_state=None,
                    second_weakest_slot=None,
                    second_weakest_state=None,
                    second_blocker_still_ahead_now=False,
                    byte_margin_vs_weakest_resident=0,
                    note="Controller skipped re-entry because the cooldown window is still open.",
                )
            else:
                _record_attempt(state)
                preview = _attempt_admission_preview(state, stack_name=stack_name)
                frontier_slot_ids: list[str] = []
                weakest_slot_id = None
                weakest_slot = None
                weakest_state = None
                second_weakest_slot = None
                second_weakest_state = None
                if compressed_count_before_decision >= compressed_slot_budget:
                    frontier_slot_ids = _ordered_frontier_slot_ids(
                        states,
                        current_slot_id=slot_id,
                        policy=policy,
                    )
                    if frontier_slot_ids:
                        weakest_slot_id = frontier_slot_ids[0]
                        weakest_slot = slot_by_id[weakest_slot_id]
                        weakest_state = states[weakest_slot_id]
                    if len(frontier_slot_ids) > 1:
                        second_weakest_slot = slot_by_id[frontier_slot_ids[1]]
                        second_weakest_state = states[frontier_slot_ids[1]]
                weakest_bytes_saved = _compressed_bytes_saved(weakest_state) if weakest_state is not None else 0
                byte_margin = preview.bytes_saved - weakest_bytes_saved
                second_blocker_still_ahead_now = _second_blocker_still_ahead(
                    state,
                    preview,
                    second_weakest_state,
                    policy,
                )
                retained_history_signal_active = False
                margin_memory_signal_active = False
                preview_class_signal_active = False
                blocker_tier_signal_active = False
                blocker_signature_signal_active = False
                blocker_continuity_signal_active = False
                blocker_identity_signal_active = False
                frontier_depth_signal_active = False
                admitted, override_used = _should_admit_preview(
                    states,
                    current_slot_id=slot_id,
                    compressed_slot_budget=compressed_slot_budget,
                    preview=preview,
                    policy=policy,
                )
                decision_outcome = "preview_fail"
                decision_note = "Controller could not produce a bounded compressed preview for this RAW page."
                if admitted:
                    decision_outcome = "admit"
                    if policy.policy_name == TOP2_FRONTIER_GAIN_V1:
                        decision_note = "Controller admitted the page because it beat the second-weakest frontier slot by bytes saved."
                    elif policy.policy_name == FRONTIER_VALUE_DENSITY_V1:
                        decision_note = "Controller admitted the page because its byte-time value beat the top-2 frontier score."
                    else:
                        decision_note = "Controller admitted the page into compressed residency."
                elif preview.success:
                    decision_outcome = "reject"
                    if policy.policy_name == TOP2_FRONTIER_GAIN_V1:
                        decision_note = "Controller rejected re-entry because the preview did not beat the second-weakest frontier slot."
                    elif policy.policy_name == FRONTIER_VALUE_DENSITY_V1:
                        decision_note = "Controller rejected re-entry because the preview did not beat the top-2 byte-time value frontier."
                    else:
                        decision_note = "Controller rejected re-entry because the preview did not beat the weakest resident slot."
                _append_decision_row(
                    decision_rows,
                    pool_name=pool_name,
                    policy_name=policy.policy_name,
                    stack_name=stack_name,
                    access_index=access_index,
                    event_kind="admission_attempt",
                    decision_outcome=decision_outcome,
                    slot=slot,
                    state=state,
                    compressed_count_before_decision=compressed_count_before_decision,
                    preview=preview,
                    retained_history_signal_active=retained_history_signal_active,
                    retained_history_override_used=override_used,
                    margin_memory_signal_active=margin_memory_signal_active,
                    margin_memory_override_used=override_used and policy.use_retained_margin_memory,
                    preview_class_signal_active=preview_class_signal_active,
                    preview_class_override_used=override_used and policy.use_retained_preview_class,
                    blocker_tier_signal_active=blocker_tier_signal_active,
                    blocker_tier_override_used=override_used and policy.use_retained_blocker_tier,
                    blocker_signature_signal_active=blocker_signature_signal_active,
                    blocker_signature_override_used=override_used and policy.use_retained_blocker_signature,
                    blocker_continuity_signal_active=blocker_continuity_signal_active,
                    blocker_continuity_override_used=override_used and policy.use_retained_blocker_continuity,
                    blocker_identity_signal_active=blocker_identity_signal_active,
                    blocker_identity_override_used=override_used and policy.use_retained_blocker_identity,
                    frontier_depth_signal_active=frontier_depth_signal_active,
                    frontier_depth_override_used=override_used and policy.use_retained_frontier_depth,
                    weakest_slot=weakest_slot,
                    weakest_state=weakest_state,
                    second_weakest_slot=second_weakest_slot,
                    second_weakest_state=second_weakest_state,
                    second_blocker_still_ahead_now=second_blocker_still_ahead_now,
                    byte_margin_vs_weakest_resident=byte_margin,
                    note=decision_note,
                )
                if admitted:
                    if override_used:
                        state.history_override_admission_count += 1
                    admission_outcome = _apply_successful_admission(state, preview)
                else:
                    if preview.success:
                        state.admission_rejection_count += 1
                        state.last_rejected_byte_margin = byte_margin
                        current_preview_class = _rejected_preview_class(state, preview, byte_margin)
                        current_blocker_signature = _blocker_signature_from_resident(
                            weakest_state.routed_format_name if weakest_state is not None else "",
                            weakest_bytes_saved,
                        )
                        if (
                            current_preview_class == PREVIEW_CLASS_SPILL16_ONLY
                            and current_blocker_signature != BLOCKER_SIGNATURE_NONE
                            and state.last_rejected_preview_class == PREVIEW_CLASS_SPILL16_ONLY
                            and state.last_rejected_blocker_signature == current_blocker_signature
                        ):
                            state.recent_blocker_continuity_count = min(
                                2,
                                state.recent_blocker_continuity_count + 1,
                            )
                        elif current_preview_class == PREVIEW_CLASS_SPILL16_ONLY:
                            state.recent_blocker_continuity_count = 0
                        else:
                            state.recent_blocker_continuity_count = 0
                        state.last_rejected_preview_class = current_preview_class
                        state.last_rejected_blocker_tier = _blocker_tier_from_bytes_saved(weakest_bytes_saved)
                        state.last_rejected_blocker_signature = current_blocker_signature
                        state.last_rejected_blocker_slot_id = weakest_slot_id or BLOCKER_SLOT_NONE
                        state.last_rejected_second_blocker_still_ahead = second_blocker_still_ahead_now
                        if state.ever_compressed:
                            state.recent_reentry_rejection_count = min(
                                2,
                                state.recent_reentry_rejection_count + 1,
                            )
                        if state.first_admission_rejection_access == 0:
                            state.first_admission_rejection_access = access_index
                    else:
                        state.last_rejected_byte_margin = 0
                        state.last_rejected_preview_class = PREVIEW_CLASS_NONE
                        state.last_rejected_blocker_tier = BLOCKER_TIER_NONE
                        state.last_rejected_blocker_signature = BLOCKER_SIGNATURE_NONE
                        state.last_rejected_blocker_slot_id = BLOCKER_SLOT_NONE
                        state.last_rejected_second_blocker_still_ahead = False
                        state.recent_reentry_rejection_count = 0
                        state.recent_blocker_continuity_count = 0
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
                state.reuse_bucket = min(3, state.reuse_bucket + 1)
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
                state.reuse_bucket = min(3, state.reuse_bucket + 1)
            if state.current_format != "RAW" and (
                path in {"PROMOTE_RAW", "RAW_FALLBACK"} or getattr(state.page, "is_promoted", False)
            ):
                promotion_outcome = _transition_to_raw(
                    state,
                    reason="format_promotion",
                    access_index=access_index,
                    policy=policy,
                )
                _append_decision_row(
                    decision_rows,
                    pool_name=pool_name,
                    policy_name=policy.policy_name,
                    stack_name=stack_name,
                    access_index=access_index,
                    event_kind="transition",
                    decision_outcome="format_promotion",
                    slot=slot,
                    state=state,
                    compressed_count_before_decision=sum(1 for item in states.values() if _is_compressed_state(item)),
                    preview=None,
                    retained_history_signal_active=False,
                    retained_history_override_used=False,
                    margin_memory_signal_active=False,
                    margin_memory_override_used=False,
                    preview_class_signal_active=False,
                    preview_class_override_used=False,
                    blocker_tier_signal_active=False,
                    blocker_tier_override_used=False,
                    blocker_signature_signal_active=False,
                    blocker_signature_override_used=False,
                    blocker_continuity_signal_active=False,
                    blocker_continuity_override_used=False,
                    blocker_identity_signal_active=False,
                    blocker_identity_override_used=False,
                    frontier_depth_signal_active=False,
                    frontier_depth_override_used=False,
                    weakest_slot=None,
                    weakest_state=None,
                    second_weakest_slot=None,
                    second_weakest_state=None,
                    second_blocker_still_ahead_now=False,
                    byte_margin_vs_weakest_resident=0,
                    note="The fixed routed page promoted back to RAW during the update path.",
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
            pool_name=pool_name,
            stack_name=stack_name,
            slot_by_id=slot_by_id,
            decision_rows=decision_rows,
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
                history_override_admission_count=state.history_override_admission_count,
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
        history_override_admission_count=sum(row.history_override_admission_count for row in slot_rows),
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
    return decision_rows, slot_rows, summary_row


def _build_frontier_summary_rows(
    decision_rows: list[ControllerDecisionRow],
) -> list[FrontierSummaryRow]:
    grouped: dict[tuple[str, str, str], list[ControllerDecisionRow]] = defaultdict(list)
    for row in decision_rows:
        if row.event_kind != "admission_attempt" or not row.candidate_preview_success:
            continue
        grouped[(row.pool_name, row.policy_name, row.stack_name)].append(row)

    summary_rows: list[FrontierSummaryRow] = []
    for (pool_name, policy_name, stack_name), rows in sorted(grouped.items()):
        mix_counter = Counter(row.frontier_top2_family_mix for row in rows)
        summary_rows.append(
            FrontierSummaryRow(
                pool_name=pool_name,
                policy_name=policy_name,
                stack_name=stack_name,
                admission_decision_count=len(rows),
                preview_success_count=sum(1 for row in rows if row.candidate_preview_success),
                beat_weakest_by_bytes_count=sum(1 for row in rows if row.preview_beats_weakest_by_bytes),
                beat_second_weakest_by_bytes_count=sum(1 for row in rows if row.preview_beats_second_weakest_by_bytes),
                positive_residual_frontier_slack_count=sum(
                    1 for row in rows if row.residual_frontier_slack_after_weakest > 0
                ),
                average_residual_frontier_slack=_average(
                    [row.residual_frontier_slack_after_weakest for row in rows]
                ),
                average_candidate_reuse_bucket=_average([row.candidate_reuse_bucket for row in rows]),
                average_candidate_value_score=_average([row.candidate_value_score for row in rows]),
                average_weakest_resident_value_score=_average([row.weakest_resident_value_score for row in rows]),
                average_second_weakest_resident_value_score=_average(
                    [row.second_weakest_resident_value_score for row in rows]
                ),
                top2_same_irregular_count=mix_counter["irregular+irregular"],
                top2_same_structured_count=mix_counter["structured+structured"],
                top2_mixed_family_count=sum(
                    count
                    for mix, count in mix_counter.items()
                    if mix in {"irregular+structured", "structured+irregular"}
                ),
                top2_missing_second_count=sum(count for mix, count in mix_counter.items() if mix.endswith("+none")),
                note="Controller-side frontier summary for bounded non-local admission decisions.",
            )
        )
    return summary_rows


def _load_exp41_baseline() -> dict[tuple[str, str, str], dict[str, str]]:
    return {
        (row["pool_name"], row["policy_name"], row["stack_name"]): row
        for row in read_csv(EXP41_SUMMARY_PATH)
    }


def _validate_baselines_against_prior_experiments(summary_rows: list[ControllerSummaryRow]) -> None:
    exp41_rows = _load_exp41_baseline()
    fields_to_match = (
        "effective_capacity_multiplier",
        "controller_eviction_rate",
        "recompress_success_rate",
        "format_promotion_rate",
        "fraction_accesses_served_while_compressed",
        "admission_rejection_rate",
    )
    for row in summary_rows:
        if row.policy_name not in {ACTIVE_SLOT_LRU, BYTE_GAIN_ADMISSION_V1}:
            continue
        baseline = exp41_rows[(row.pool_name, row.policy_name, row.stack_name)]
        for field_name in fields_to_match:
            if getattr(row, field_name) != float(baseline[field_name]):
                raise ValueError(
                    f"Exp42 baseline drifted for {row.pool_name} / {row.policy_name} / {row.stack_name} / {field_name}: "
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
                    delta_vs_byte_gain_guarded_v7=round(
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
                    note="Exp42 comparison against the reproduced Exp41 byte-gain baseline and the new frontier-interface policies.",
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

    candidate_rows: list[CandidateSummaryRow] = []
    for policy_name in CANDIDATE_POLICY_NAMES:
        comparisons = sorted(comparison_by_policy[policy_name], key=lambda row: row.pool_name)
        summaries = summary_by_policy[policy_name]
        exact_correct = all(row.exact_correct for row in summaries)
        zero_format_promotions = all(row.format_promotion_rate == 0.0 for row in summaries)
        beats_guarded_v7 = all(row.delta_vs_exp30_active_slot_guarded_v7 > 0.0 for row in comparisons)
        beats_guarded_v6 = all(row.delta_vs_exp30_active_slot_guarded_v6 > 0.0 for row in comparisons)
        beats_byte_gain_guarded_v7 = all(row.delta_vs_byte_gain_guarded_v7 > 0.0 for row in comparisons)
        beats_same_policy_guarded_v6 = all(row.delta_vs_same_policy_guarded_v6 > 0.0 for row in comparisons)
        pools_beating_byte_gain_target = sum(row.delta_vs_byte_gain_guarded_v7 >= 0.010 for row in comparisons)
        no_negative_byte_gain = all(row.delta_vs_byte_gain_guarded_v7 >= 0.0 for row in comparisons)
        pools_positive_same_policy = sum(row.delta_vs_same_policy_guarded_v6 > 0.0 for row in comparisons)
        no_negative_same_policy = all(row.delta_vs_same_policy_guarded_v6 >= 0.0 for row in comparisons)
        min_byte_gain_delta = min((row.delta_vs_byte_gain_guarded_v7 for row in comparisons), default=0.0)
        max_byte_gain_delta = max((row.delta_vs_byte_gain_guarded_v7 for row in comparisons), default=0.0)
        min_same_policy_delta = min((row.delta_vs_same_policy_guarded_v6 for row in comparisons), default=0.0)
        max_same_policy_delta = max((row.delta_vs_same_policy_guarded_v6 for row in comparisons), default=0.0)

        verdict = "failed"
        if exact_correct and zero_format_promotions and (
            (pools_beating_byte_gain_target >= 2 and no_negative_byte_gain)
            or (pools_positive_same_policy >= 2 and no_negative_same_policy)
        ):
            verdict = "winner"
        elif exact_correct and zero_format_promotions and (
            max_byte_gain_delta > 0.0 or max_same_policy_delta > 0.0
        ):
            verdict = "partial"
        elif exact_correct and zero_format_promotions:
            verdict = "not_kept"

        candidate_rows.append(
            CandidateSummaryRow(
                policy_name=policy_name,
                exact_correct=exact_correct,
                zero_format_promotions=zero_format_promotions,
                beats_exp30_active_slot_guarded_v7_in_all_pools=beats_guarded_v7,
                beats_exp30_active_slot_guarded_v6_in_all_pools=beats_guarded_v6,
                beats_byte_gain_guarded_v7_in_all_pools=beats_byte_gain_guarded_v7,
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
                min_capacity_delta_vs_byte_gain_guarded_v7=min_byte_gain_delta,
                max_capacity_delta_vs_byte_gain_guarded_v7=max_byte_gain_delta,
                min_capacity_delta_vs_same_policy_guarded_v6=min_same_policy_delta,
                max_capacity_delta_vs_same_policy_guarded_v6=max_same_policy_delta,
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
                verdict=verdict,
                note=POLICY_BY_NAME[policy_name].rationale,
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


def run_stack_frontier_interface_v1(
    runs: list[str | Path],
) -> tuple[
    list[ControllerDecisionRow],
    list[ControllerSlotRow],
    list[ControllerSummaryRow],
    list[ControllerComparisonRow],
    list[CandidateSummaryRow],
    list[ControllerFailureModeRow],
    list[FrontierSummaryRow],
]:
    fixtures, guarded_predictions = exp30.exp28._load_validation_inputs(runs)
    pools, schedules, spec_by_name = exp30._build_pool_slots(fixtures)
    decision_rows: list[ControllerDecisionRow] = []
    slot_rows: list[ControllerSlotRow] = []
    summary_rows: list[ControllerSummaryRow] = []

    for pool_name, slots in sorted(pools.items()):
        spec = spec_by_name[pool_name]
        access_schedule = schedules[pool_name]
        for policy in POLICIES:
            for stack_name in STACK_NAMES:
                pool_decision_rows, pool_slot_rows, summary_row = _simulate_pool(
                    pool_name=pool_name,
                    policy=policy,
                    stack_name=stack_name,
                    slots=slots,
                    access_schedule=access_schedule,
                    compressed_slot_budget=spec.compressed_slot_budget,
                    guarded_predictions=guarded_predictions,
                )
                decision_rows.extend(pool_decision_rows)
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
    frontier_summary_rows = _build_frontier_summary_rows(decision_rows)
    return (
        decision_rows,
        slot_rows,
        summary_rows,
        comparison_rows,
        candidate_rows,
        failure_rows,
        frontier_summary_rows,
    )


def _best_policy_candidate(candidate_rows: list[CandidateSummaryRow]) -> CandidateSummaryRow | None:
    if not candidate_rows:
        return None
    ordered = sorted(
        candidate_rows,
        key=lambda row: (
            {"winner": 4, "partial": 3, "not_kept": 2, "failed": 0}[row.verdict],
            row.min_capacity_delta_vs_byte_gain_guarded_v7,
            row.min_capacity_delta_vs_same_policy_guarded_v6,
            -row.total_admission_rejection_count,
        ),
        reverse=True,
    )
    return ordered[0]


def _plain_language_summary(
    summary_rows: list[ControllerSummaryRow],
    candidate_rows: list[CandidateSummaryRow],
    frontier_summary_rows: list[FrontierSummaryRow],
) -> tuple[list[str], str]:
    best_policy = _best_policy_candidate(candidate_rows)
    progress_label = "partial progress"
    if best_policy is not None and best_policy.verdict == "winner":
        progress_label = "strong narrow progress"
    elif best_policy is None:
        progress_label = "no real progress"

    by_key = {(row.pool_name, row.policy_name, row.stack_name): row for row in summary_rows}
    candidate_large = by_key[(STRESS_SPECS[-1].pool_name, BYTE_GAIN_ADMISSION_V1, GUARDED_V7_STACK)]
    byte_gain_frontier = [
        row
        for row in frontier_summary_rows
        if row.policy_name == BYTE_GAIN_ADMISSION_V1 and row.stack_name == GUARDED_V7_STACK
    ]
    total_preview = sum(row.preview_success_count for row in byte_gain_frontier)
    beat_weakest = sum(row.beat_weakest_by_bytes_count for row in byte_gain_frontier)
    beat_second = sum(row.beat_second_weakest_by_bytes_count for row in byte_gain_frontier)
    positive_slack = sum(row.positive_residual_frontier_slack_count for row in byte_gain_frontier)
    summary_lines = [
        "## Plain-Language Summary",
        (
            "1. Did the bounded non-local frontier interface recover real RAM relief? "
            + (
                f"Yes. `{best_policy.policy_name}` produced a real controller-level gain."
                if best_policy is not None and best_policy.verdict == "winner"
                else "No. The new frontier-interface policies stayed exact, but they did not produce a strong enough RAM-relief win over the current byte-gain controller."
            )
        ),
        f"2. Progress level: {progress_label}.",
        (
            f"3. What held up? `{GUARDED_V7_STACK}` stayed exact and promotion-free under `{ACTIVE_SLOT_LRU}`, `{BYTE_GAIN_ADMISSION_V1}`, `{TOP2_FRONTIER_GAIN_V1}`, and `{FRONTIER_VALUE_DENSITY_V1}`, while `{BYTE_GAIN_ADMISSION_V1}` still reproduced `{candidate_large.effective_capacity_multiplier}x` on `{STRESS_SPECS[-1].pool_name}`."
        ),
        (
            f"4. What did the frontier interface actually see? Under `{BYTE_GAIN_ADMISSION_V1}`, guarded spill16 preview admissions beat the weakest resident `{beat_weakest}` out of `{total_preview}` times, but only beat the second frontier resident `{beat_second}` times, with positive residual frontier slack only `{positive_slack}` times."
        ),
        (
            "5. What is the honest conclusion? "
            + (
                f"The non-local frontier summary was enough: `{best_policy.policy_name}` created a real RAM-relief gain without losing exactness."
                if best_policy is not None and best_policy.verdict == "winner"
                else "The bounded frontier interface gave a stronger system question than the old retry loop, but controller-only management still looks exhausted under the current deployment model. The next step should be the backing-compressed working-set pivot."
            )
        ),
        "",
    ]
    return summary_lines, progress_label


def _build_report_text(
    summary_rows: list[ControllerSummaryRow],
    comparison_rows: list[ControllerComparisonRow],
    candidate_rows: list[CandidateSummaryRow],
    failure_rows: list[ControllerFailureModeRow],
    frontier_summary_rows: list[FrontierSummaryRow],
) -> str:
    summary_lines, _progress_label = _plain_language_summary(
        summary_rows,
        candidate_rows,
        frontier_summary_rows,
    )
    by_key = {(row.pool_name, row.policy_name, row.stack_name): row for row in summary_rows}
    best_policy = _best_policy_candidate(candidate_rows)
    lines = [f"# Experiment 42 Report — {REPORT_DATE}", ""]
    lines.extend(summary_lines)
    lines.extend(
        [
            "## Hypothesis",
            "If the controller can see a bounded non-local frontier summary, weakest, second-weakest, residual slack after evicting the weakest resident, and the tiny family mix of those two residents, then it may recover real RAM relief that the local retry-signal line could not see.",
            "",
            "## Design",
            "- Keep taxonomy unchanged.",
            "- Keep selector routing fixed.",
            f"- Keep `{exp29.STRUCTURED_BASELINE_V3}` fixed.",
            "- Keep `IRREGULAR_LINE_V6_SPILL16` fixed.",
            "- Reuse the Exp30 long controller pools and schedules unchanged.",
            f"- Reproduce `{ACTIVE_SLOT_LRU}` and `{BYTE_GAIN_ADMISSION_V1}` from Exp41 exactly before judging any new rule.",
            "- Expose a bounded frontier summary at each admission decision: weakest resident bytes saved, second-weakest bytes saved, residual slack after evicting the weakest resident, and the top-2 family mix.",
            f"- Test `{TOP2_FRONTIER_GAIN_V1}` and `{FRONTIER_VALUE_DENSITY_V1}` as the only new candidate policies.",
            "",
            "## Policies",
        ]
    )
    for policy in POLICIES:
        lines.append(f"- `{policy.policy_name}`: {policy.rationale}")

    lines.extend(
        [
            "",
            "## Metrics",
            "- exact read and write correctness",
            "- format promotion rate",
            "- effective capacity multiplier",
            "- time-weighted compressed bytes resident",
            "- fraction accesses served while compressed",
            "- admission rejection rate",
            "- controller eviction rate",
            "- bytes touched proxy",
            "- write amplification proxy",
            "- same-policy guarded spill16 minus guarded spill14",
            "- frontier-summary distributions and how often second-blocker pressure was actually actionable",
            "",
            "## Frontier summary observation",
        ]
    )
    for row in frontier_summary_rows:
        if row.stack_name != GUARDED_V7_STACK:
            continue
        if row.policy_name not in {BYTE_GAIN_ADMISSION_V1, TOP2_FRONTIER_GAIN_V1, FRONTIER_VALUE_DENSITY_V1}:
            continue
        lines.append(
            f"- `{row.pool_name}` / `{row.policy_name}`: preview-success `{row.preview_success_count}`, beat-weakest `{row.beat_weakest_by_bytes_count}`, beat-second `{row.beat_second_weakest_by_bytes_count}`, positive residual slack `{row.positive_residual_frontier_slack_count}`, average candidate reuse bucket `{row.average_candidate_reuse_bucket}`, and average residual slack `{row.average_residual_frontier_slack}`."
        )

    lines.extend(["", "## Candidate outcomes"])
    for row in candidate_rows:
        lines.append(
            f"- `{row.policy_name}`: verdict `{row.verdict}`, guarded spill16 versus the byte-gain baseline stayed between `{row.min_capacity_delta_vs_byte_gain_guarded_v7:+.3f}x` and `{row.max_capacity_delta_vs_byte_gain_guarded_v7:+.3f}x`, and same-policy guarded spill16 minus guarded spill14 stayed between `{row.min_capacity_delta_vs_same_policy_guarded_v6:+.3f}x` and `{row.max_capacity_delta_vs_same_policy_guarded_v6:+.3f}x`."
        )

    lines.extend(["", "## Pool comparison for guarded spill16"])
    for spec in STRESS_SPECS:
        byte_gain = by_key[(spec.pool_name, BYTE_GAIN_ADMISSION_V1, GUARDED_V7_STACK)]
        top2 = by_key[(spec.pool_name, TOP2_FRONTIER_GAIN_V1, GUARDED_V7_STACK)]
        value_density = by_key[(spec.pool_name, FRONTIER_VALUE_DENSITY_V1, GUARDED_V7_STACK)]
        byte_gain_compare = next(
            row
            for row in comparison_rows
            if row.pool_name == spec.pool_name
            and row.policy_name == BYTE_GAIN_ADMISSION_V1
            and row.stack_name == GUARDED_V7_STACK
        )
        top2_compare = next(
            row
            for row in comparison_rows
            if row.pool_name == spec.pool_name
            and row.policy_name == TOP2_FRONTIER_GAIN_V1
            and row.stack_name == GUARDED_V7_STACK
        )
        density_compare = next(
            row
            for row in comparison_rows
            if row.pool_name == spec.pool_name
            and row.policy_name == FRONTIER_VALUE_DENSITY_V1
            and row.stack_name == GUARDED_V7_STACK
        )
        lines.append(
            f"- `{spec.pool_name}` / `{BYTE_GAIN_ADMISSION_V1}`: guarded spill16 `{byte_gain.effective_capacity_multiplier}x`, same-policy delta `{byte_gain_compare.delta_vs_same_policy_guarded_v6:+.3f}x`, compressed-hit fraction `{byte_gain.fraction_accesses_served_while_compressed}`, rejection rate `{byte_gain.admission_rejection_rate}`."
        )
        lines.append(
            f"- `{spec.pool_name}` / `{TOP2_FRONTIER_GAIN_V1}`: guarded spill16 `{top2.effective_capacity_multiplier}x`, byte-gain delta `{top2_compare.delta_vs_byte_gain_guarded_v7:+.3f}x`, same-policy delta `{top2_compare.delta_vs_same_policy_guarded_v6:+.3f}x`, compressed-hit fraction `{top2.fraction_accesses_served_while_compressed}`."
        )
        lines.append(
            f"- `{spec.pool_name}` / `{FRONTIER_VALUE_DENSITY_V1}`: guarded spill16 `{value_density.effective_capacity_multiplier}x`, byte-gain delta `{density_compare.delta_vs_byte_gain_guarded_v7:+.3f}x`, same-policy delta `{density_compare.delta_vs_same_policy_guarded_v6:+.3f}x`, compressed-hit fraction `{value_density.fraction_accesses_served_while_compressed}`."
        )

    lines.extend(["", "## Regressions and failure modes"])
    if failure_rows:
        grouped_failures = defaultdict(list)
        for row in failure_rows:
            if row.policy_name in CANDIDATE_POLICY_NAMES and row.stack_name == GUARDED_V7_STACK:
                grouped_failures[(row.pool_name, row.policy_name, row.failure_kind)].append(row)
        if grouped_failures:
            for (pool_name, policy_name, failure_kind), rows in sorted(grouped_failures.items()):
                first_row = min(rows, key=lambda item: item.first_failure_access)
                lines.append(
                    f"- `{pool_name}` / `{policy_name}`: `{failure_kind}` hit `{len(rows)}` guarded spill16 slots, first appeared at access `{first_row.first_failure_access}` on `{first_row.page_id}`."
                )
        else:
            lines.append("- No new guarded spill16 regression appeared under the frontier-interface rules.")
    else:
        lines.append("- No new guarded spill16 regression appeared under the frontier-interface rules.")

    lines.extend(
        [
            "",
            "## Conservative conclusion",
            (
                f"`{best_policy.policy_name}` restored a real controller-level RAM-relief gain."
                if best_policy is not None and best_policy.verdict == "winner"
                else "The bounded frontier interface changed the controller question in a useful way, but it still did not recover a strong enough RAM-relief advantage. If Exp43 also fails, the RAM-relief path should be treated as blocked under the current deployment model."
            ),
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def _build_readme_text() -> str:
    return "\n".join(
        [
            "# Experiment 42 — Stack Frontier Interface V1",
            "",
            "## Hypothesis",
            "A bounded non-local frontier summary may recover RAM relief that local controller retry signals could not.",
            "",
            "## Design",
            "- keep the page families and selector fixed",
            "- reproduce the Exp41 active-slot and byte-gain baselines exactly",
            "- expose weakest resident, second-weakest resident, residual frontier slack, and top-2 family mix at admission time",
            f"- test `{TOP2_FRONTIER_GAIN_V1}` and `{FRONTIER_VALUE_DENSITY_V1}` only",
            "",
            "## Metrics",
            "- exact correctness",
            "- effective capacity multiplier",
            "- same-policy guarded spill16 minus guarded spill14",
            "- time-weighted compressed bytes resident",
            "- frontier-summary distributions",
            "",
            "## Exit criteria",
            "- success: one candidate delivers a real RAM-relief gain over byte-gain or a positive same-policy spill16 lead in the required pools",
            "- failure: both candidates stay tie-only, inert, or cost more without improving RAM relief",
        ]
    ) + "\n"


def _build_decisions_text() -> str:
    return "\n".join(
        [
            "# Decisions",
            "",
            "- 2026-03-26: stop the bounded controller-local retry line after Exp41 and pivot to bounded non-local frontier summaries.",
            "- 2026-03-26: keep the fixed split stack unchanged so any change is attributable to the controller/stack interface only.",
            "- 2026-03-26: use one tiny bounded reuse bucket in `FRONTIER_VALUE_DENSITY_V1` instead of introducing larger history state in Exp42.",
        ]
    ) + "\n"


def _build_changelog_text() -> str:
    return "\n".join(
        [
            "# Changelog",
            "",
            "- 2026-03-26: created Exp42 stack frontier interface study from the Exp41 controller harness.",
            f"- 2026-03-26: added `{TOP2_FRONTIER_GAIN_V1}` and `{FRONTIER_VALUE_DENSITY_V1}`.",
            "- 2026-03-26: added controller-side frontier summary outputs for admission decisions.",
        ]
    ) + "\n"


def write_reports(
    summary_rows: list[ControllerSummaryRow],
    comparison_rows: list[ControllerComparisonRow],
    candidate_rows: list[CandidateSummaryRow],
    failure_rows: list[ControllerFailureModeRow],
    frontier_summary_rows: list[FrontierSummaryRow],
) -> tuple[Path, Path]:
    results_report = _build_report_text(
        summary_rows,
        comparison_rows,
        candidate_rows,
        failure_rows,
        frontier_summary_rows,
    )
    experiment_report_path = EXPERIMENT_REPORT_PATH
    results_report_path = RESULTS_REPORT_PATH
    experiment_report_path.write_text(results_report, encoding="utf-8")
    results_report_path.write_text(results_report, encoding="utf-8")
    (EXPERIMENT_DIR / "README.md").write_text(_build_readme_text(), encoding="utf-8")
    (EXPERIMENT_DIR / "DECISIONS.md").write_text(_build_decisions_text(), encoding="utf-8")
    (EXPERIMENT_DIR / "CHANGELOG.md").write_text(_build_changelog_text(), encoding="utf-8")
    return results_report_path, experiment_report_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Exp42 stack frontier interface study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the Exp28/Exp29 broader validation runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(DEFAULT_BROADER_RUNS)

    EXP42_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    (
        decision_rows,
        slot_rows,
        summary_rows,
        comparison_rows,
        candidate_rows,
        failure_rows,
        frontier_summary_rows,
    ) = run_stack_frontier_interface_v1(runs)
    results_report_path, experiment_report_path = write_reports(
        summary_rows,
        comparison_rows,
        candidate_rows,
        failure_rows,
        frontier_summary_rows,
    )

    write_json(
        EXP42_RESULTS_DIR / "stack_frontier_interface_v1_config.json",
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
        EXP42_RESULTS_DIR / "stack_frontier_interface_v1_decision_rows.csv",
        decision_rows,
        list(ControllerDecisionRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP42_RESULTS_DIR / "stack_frontier_interface_v1_frontier_summary.csv",
        frontier_summary_rows,
        list(FrontierSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP42_RESULTS_DIR / "stack_frontier_interface_v1_slot_rows.csv",
        slot_rows,
        list(ControllerSlotRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP42_RESULTS_DIR / "stack_frontier_interface_v1_pool_summary.csv",
        summary_rows,
        list(ControllerSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP42_RESULTS_DIR / "stack_frontier_interface_v1_policy_comparison.csv",
        comparison_rows,
        list(ControllerComparisonRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP42_RESULTS_DIR / "stack_frontier_interface_v1_candidate_summary.csv",
        candidate_rows,
        list(CandidateSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP42_RESULTS_DIR / "stack_frontier_interface_v1_failure_modes.csv",
        failure_rows,
        list(ControllerFailureModeRow.__dataclass_fields__.keys()),
    )
    print(f"Wrote Exp42 controller outputs to {EXP42_RESULTS_DIR}")
    print(f"Wrote Exp42 results report to {results_report_path}")
    print(f"Wrote Exp42 experiment report to {experiment_report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
