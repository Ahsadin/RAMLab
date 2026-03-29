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
EXP41_RESULTS_DIR = Path("results/exp41_controller_frontier_depth_v1")
EXPERIMENT_DIR = Path("experiments/exp41_controller_frontier_depth_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-26.md"
RESULTS_REPORT_PATH = EXP41_RESULTS_DIR / "controller_frontier_depth_v1_report.md"
EXP40_SUMMARY_PATH = Path("results/exp40_controller_blocker_identity_v1/controller_blocker_identity_v1_pool_summary.csv")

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
VISIBLE_HEADROOM_TIEBREAK_V1 = "VISIBLE_HEADROOM_TIEBREAK_V1"
RETAINED_HEADROOM_RETRY2_V1 = "RETAINED_HEADROOM_RETRY2_V1"
RETAINED_HEADROOM_RETRY1_V1 = "RETAINED_HEADROOM_RETRY1_V1"
RETAINED_MARGIN_RETRY2_V1 = "RETAINED_MARGIN_RETRY2_V1"
RETAINED_MARGIN_RETRY1_V1 = "RETAINED_MARGIN_RETRY1_V1"
RETAINED_PREVIEW_CLASS_RETRY2_V1 = "RETAINED_PREVIEW_CLASS_RETRY2_V1"
RETAINED_PREVIEW_CLASS_RETRY1_V1 = "RETAINED_PREVIEW_CLASS_RETRY1_V1"
RETAINED_BLOCKER_TIER_RETRY2_V1 = "RETAINED_BLOCKER_TIER_RETRY2_V1"
RETAINED_BLOCKER_TIER_RETRY1_V1 = "RETAINED_BLOCKER_TIER_RETRY1_V1"
RETAINED_BLOCKER_SIGNATURE_RETRY2_V1 = "RETAINED_BLOCKER_SIGNATURE_RETRY2_V1"
RETAINED_BLOCKER_SIGNATURE_RETRY1_V1 = "RETAINED_BLOCKER_SIGNATURE_RETRY1_V1"
RETAINED_BLOCKER_CONTINUITY_RETRY2_V1 = "RETAINED_BLOCKER_CONTINUITY_RETRY2_V1"
RETAINED_BLOCKER_CONTINUITY_RETRY1_V1 = "RETAINED_BLOCKER_CONTINUITY_RETRY1_V1"
RETAINED_BLOCKER_IDENTITY_RETRY2_V1 = "RETAINED_BLOCKER_IDENTITY_RETRY2_V1"
RETAINED_BLOCKER_IDENTITY_RETRY1_V1 = "RETAINED_BLOCKER_IDENTITY_RETRY1_V1"
RETAINED_FRONTIER_DEPTH_RETRY2_V1 = "RETAINED_FRONTIER_DEPTH_RETRY2_V1"
RETAINED_FRONTIER_DEPTH_RETRY1_V1 = "RETAINED_FRONTIER_DEPTH_RETRY1_V1"
CANDIDATE_POLICY_NAMES = (RETAINED_FRONTIER_DEPTH_RETRY2_V1, RETAINED_FRONTIER_DEPTH_RETRY1_V1)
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
    retained_reentry_rejection_threshold: int
    use_retained_margin_memory: bool
    use_retained_preview_class: bool
    use_retained_blocker_tier: bool
    use_retained_blocker_signature: bool
    use_retained_blocker_continuity: bool
    use_retained_blocker_identity: bool
    use_retained_frontier_depth: bool
    rationale: str


POLICIES = (
    PolicySpec(
        policy_name=ACTIVE_SLOT_LRU,
        gate_on_bytes_saved=False,
        cooldown_after_eviction=0,
        value_mode="lru",
        retained_reentry_rejection_threshold=0,
        use_retained_margin_memory=False,
        use_retained_preview_class=False,
        use_retained_blocker_tier=False,
        use_retained_blocker_signature=False,
        use_retained_blocker_continuity=False,
        use_retained_blocker_identity=False,
        use_retained_frontier_depth=False,
        rationale="Exp30 baseline: admit on access and evict the least-recently-used compressed slot.",
    ),
    PolicySpec(
        policy_name=BYTE_GAIN_ADMISSION_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_only",
        retained_reentry_rejection_threshold=0,
        use_retained_margin_memory=False,
        use_retained_preview_class=False,
        use_retained_blocker_tier=False,
        use_retained_blocker_signature=False,
        use_retained_blocker_continuity=False,
        use_retained_blocker_identity=False,
        use_retained_frontier_depth=False,
        rationale="Only admit a RAW page when its byte savings beat the weakest resident compressed slot.",
    ),
    PolicySpec(
        policy_name=RISK_TIER_TIEBREAK_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_then_risk",
        retained_reentry_rejection_threshold=0,
        use_retained_margin_memory=False,
        use_retained_preview_class=False,
        use_retained_blocker_tier=False,
        use_retained_blocker_signature=False,
        use_retained_blocker_continuity=False,
        use_retained_blocker_identity=False,
        use_retained_frontier_depth=False,
        rationale="Keep byte-gain gating, but break close value ties in favor of lower-risk routed formats.",
    ),
    PolicySpec(
        policy_name=VISIBLE_HEADROOM_TIEBREAK_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_then_headroom",
        retained_reentry_rejection_threshold=0,
        use_retained_margin_memory=False,
        use_retained_preview_class=False,
        use_retained_blocker_tier=False,
        use_retained_blocker_signature=False,
        use_retained_blocker_continuity=False,
        use_retained_blocker_identity=False,
        use_retained_frontier_depth=False,
        rationale="Keep byte-gain gating, but break close value ties in favor of pages with more currently visible bounded local headroom.",
    ),
    PolicySpec(
        policy_name=RETAINED_HEADROOM_RETRY2_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_then_headroom",
        retained_reentry_rejection_threshold=2,
        use_retained_margin_memory=False,
        use_retained_preview_class=False,
        use_retained_blocker_tier=False,
        use_retained_blocker_signature=False,
        use_retained_blocker_continuity=False,
        use_retained_blocker_identity=False,
        use_retained_frontier_depth=False,
        rationale=(
            "Keep byte-gain admission, but after two rejected re-entry attempts let a controller-evicted page with retained positive "
            "local headroom force one retry into compressed residency."
        ),
    ),
    PolicySpec(
        policy_name=RETAINED_HEADROOM_RETRY1_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_then_headroom",
        retained_reentry_rejection_threshold=1,
        use_retained_margin_memory=False,
        use_retained_preview_class=False,
        use_retained_blocker_tier=False,
        use_retained_blocker_signature=False,
        use_retained_blocker_continuity=False,
        use_retained_blocker_identity=False,
        use_retained_frontier_depth=False,
        rationale=(
            "Keep byte-gain admission, but after one rejected re-entry attempt let a controller-evicted page with retained positive "
            "local headroom force one retry into compressed residency."
        ),
    ),
    PolicySpec(
        policy_name=RETAINED_MARGIN_RETRY2_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_then_headroom",
        retained_reentry_rejection_threshold=2,
        use_retained_margin_memory=True,
        use_retained_preview_class=False,
        use_retained_blocker_tier=False,
        use_retained_blocker_signature=False,
        use_retained_blocker_continuity=False,
        use_retained_blocker_identity=False,
        use_retained_frontier_depth=False,
        rationale=(
            "Keep the Exp34 two-step retained-headroom retry rule, but only force a retry when the last rejected preview missed the "
            "eviction line by less than one preview metadata block."
        ),
    ),
    PolicySpec(
        policy_name=RETAINED_MARGIN_RETRY1_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_then_headroom",
        retained_reentry_rejection_threshold=1,
        use_retained_margin_memory=True,
        use_retained_preview_class=False,
        use_retained_blocker_tier=False,
        use_retained_blocker_signature=False,
        use_retained_blocker_continuity=False,
        use_retained_blocker_identity=False,
        use_retained_frontier_depth=False,
        rationale=(
            "Keep the Exp34 one-step retained-headroom retry rule, but only force a retry when the last rejected preview missed the "
            "eviction line by less than one preview metadata block."
        ),
    ),
    PolicySpec(
        policy_name=RETAINED_PREVIEW_CLASS_RETRY2_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_then_headroom",
        retained_reentry_rejection_threshold=2,
        use_retained_margin_memory=True,
        use_retained_preview_class=True,
        use_retained_blocker_tier=False,
        use_retained_blocker_signature=False,
        use_retained_blocker_continuity=False,
        use_retained_blocker_identity=False,
        use_retained_frontier_depth=False,
        rationale=(
            "Keep the Exp35 two-step retained-margin retry rule, but only force a retry when the last rejected near-miss "
            "was a spill16-only preview-success case instead of a generic byte-margin miss."
        ),
    ),
    PolicySpec(
        policy_name=RETAINED_PREVIEW_CLASS_RETRY1_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_then_headroom",
        retained_reentry_rejection_threshold=1,
        use_retained_margin_memory=True,
        use_retained_preview_class=True,
        use_retained_blocker_tier=False,
        use_retained_blocker_signature=False,
        use_retained_blocker_continuity=False,
        use_retained_blocker_identity=False,
        use_retained_frontier_depth=False,
        rationale=(
            "Keep the Exp35 one-step retained-margin retry rule, but only force a retry when the last rejected near-miss "
            "was a spill16-only preview-success case instead of a generic byte-margin miss."
        ),
    ),
    PolicySpec(
        policy_name=RETAINED_BLOCKER_TIER_RETRY2_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_then_headroom",
        retained_reentry_rejection_threshold=2,
        use_retained_margin_memory=True,
        use_retained_preview_class=True,
        use_retained_blocker_tier=True,
        use_retained_blocker_signature=False,
        use_retained_blocker_continuity=False,
        use_retained_blocker_identity=False,
        use_retained_frontier_depth=False,
        rationale=(
            "Keep the Exp36 two-step retained-preview-class retry rule, but only force a retry when the current weakest resident "
            "still falls in the same tiny blocker-tier bucket as the last rejected spill16-only near-miss."
        ),
    ),
    PolicySpec(
        policy_name=RETAINED_BLOCKER_TIER_RETRY1_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_then_headroom",
        retained_reentry_rejection_threshold=1,
        use_retained_margin_memory=True,
        use_retained_preview_class=True,
        use_retained_blocker_tier=True,
        use_retained_blocker_signature=False,
        use_retained_blocker_continuity=False,
        use_retained_blocker_identity=False,
        use_retained_frontier_depth=False,
        rationale=(
            "Keep the Exp36 one-step retained-preview-class retry rule, but only force a retry when the current weakest resident "
            "still falls in the same tiny blocker-tier bucket as the last rejected spill16-only near-miss."
        ),
    ),
    PolicySpec(
        policy_name=RETAINED_BLOCKER_SIGNATURE_RETRY2_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_then_headroom",
        retained_reentry_rejection_threshold=2,
        use_retained_margin_memory=True,
        use_retained_preview_class=True,
        use_retained_blocker_tier=True,
        use_retained_blocker_signature=True,
        use_retained_blocker_continuity=False,
        use_retained_blocker_identity=False,
        use_retained_frontier_depth=False,
        rationale=(
            "Keep the Exp37 two-step retained-blocker-tier retry rule, but only force a retry when the current weakest resident "
            "still matches the same exact bounded blocker signature, family class plus bytes-saved bucket, as the last rejected "
            "spill16-only near-miss."
        ),
    ),
    PolicySpec(
        policy_name=RETAINED_BLOCKER_SIGNATURE_RETRY1_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_then_headroom",
        retained_reentry_rejection_threshold=1,
        use_retained_margin_memory=True,
        use_retained_preview_class=True,
        use_retained_blocker_tier=True,
        use_retained_blocker_signature=True,
        use_retained_blocker_continuity=False,
        use_retained_blocker_identity=False,
        use_retained_frontier_depth=False,
        rationale=(
            "Keep the Exp37 one-step retained-blocker-tier retry rule, but only force a retry when the current weakest resident "
            "still matches the same exact bounded blocker signature, family class plus bytes-saved bucket, as the last rejected "
            "spill16-only near-miss."
        ),
    ),
    PolicySpec(
        policy_name=RETAINED_BLOCKER_CONTINUITY_RETRY2_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_then_headroom",
        retained_reentry_rejection_threshold=2,
        use_retained_margin_memory=True,
        use_retained_preview_class=True,
        use_retained_blocker_tier=True,
        use_retained_blocker_signature=True,
        use_retained_blocker_continuity=True,
        use_retained_blocker_identity=False,
        use_retained_frontier_depth=False,
        rationale=(
            "Keep the Exp38 blocker-signature guard, but only force a retry after two consecutive same-blocker spill16 near-miss "
            "rejects prove that the exact blocker state persisted across retries."
        ),
    ),
    PolicySpec(
        policy_name=RETAINED_BLOCKER_CONTINUITY_RETRY1_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_then_headroom",
        retained_reentry_rejection_threshold=1,
        use_retained_margin_memory=True,
        use_retained_preview_class=True,
        use_retained_blocker_tier=True,
        use_retained_blocker_signature=True,
        use_retained_blocker_continuity=True,
        use_retained_blocker_identity=False,
        use_retained_frontier_depth=False,
        rationale=(
            "Keep the Exp38 blocker-signature guard, but only force a retry after one observed same-blocker continuity step, two "
            "consecutive spill16 near-miss rejects with the same exact blocker state."
        ),
    ),
    PolicySpec(
        policy_name=RETAINED_BLOCKER_IDENTITY_RETRY2_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_then_headroom",
        retained_reentry_rejection_threshold=2,
        use_retained_margin_memory=True,
        use_retained_preview_class=True,
        use_retained_blocker_tier=True,
        use_retained_blocker_signature=True,
        use_retained_blocker_continuity=True,
        use_retained_blocker_identity=True,
        use_retained_frontier_depth=False,
        rationale=(
            "Keep the Exp39 blocker-continuity guard, but only force a retry after two continuity steps when the current weakest "
            "resident is still the same exact resident competition, tracked by a tiny retained blocker-slot fingerprint."
        ),
    ),
    PolicySpec(
        policy_name=RETAINED_BLOCKER_IDENTITY_RETRY1_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_then_headroom",
        retained_reentry_rejection_threshold=1,
        use_retained_margin_memory=True,
        use_retained_preview_class=True,
        use_retained_blocker_tier=True,
        use_retained_blocker_signature=True,
        use_retained_blocker_continuity=True,
        use_retained_blocker_identity=True,
        use_retained_frontier_depth=False,
        rationale=(
            "Keep the Exp39 blocker-continuity guard, but only force a retry after one continuity step when the current weakest "
            "resident is still the same exact resident competition, tracked by a tiny retained blocker-slot fingerprint."
        ),
    ),
    PolicySpec(
        policy_name=RETAINED_FRONTIER_DEPTH_RETRY2_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_then_headroom",
        retained_reentry_rejection_threshold=2,
        use_retained_margin_memory=True,
        use_retained_preview_class=True,
        use_retained_blocker_tier=True,
        use_retained_blocker_signature=True,
        use_retained_blocker_continuity=True,
        use_retained_blocker_identity=True,
        use_retained_frontier_depth=True,
        rationale=(
            "Keep the Exp40 blocker-identity guard, but only force a retry after two continuity steps when the last rejected "
            "spill16 near-miss showed no second blocker still ahead after removing the current weakest resident."
        ),
    ),
    PolicySpec(
        policy_name=RETAINED_FRONTIER_DEPTH_RETRY1_V1,
        gate_on_bytes_saved=True,
        cooldown_after_eviction=0,
        value_mode="bytes_then_headroom",
        retained_reentry_rejection_threshold=1,
        use_retained_margin_memory=True,
        use_retained_preview_class=True,
        use_retained_blocker_tier=True,
        use_retained_blocker_signature=True,
        use_retained_blocker_continuity=True,
        use_retained_blocker_identity=True,
        use_retained_frontier_depth=True,
        rationale=(
            "Keep the Exp40 blocker-identity guard, but only force a retry after one continuity step when the last rejected "
            "spill16 near-miss showed no second blocker still ahead after removing the current weakest resident."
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
    byte_margin_vs_weakest_resident: int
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


def _resident_value_key(state: ControllerPageState, policy: PolicySpec) -> tuple[int, ...]:
    bytes_saved = _compressed_bytes_saved(state)
    risk_tier = _risk_tier_for_format(state.routed_format_name)
    _headroom_kind, headroom_used, headroom_remaining, headroom_limit = _state_visible_headroom(state)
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
    if policy.value_mode == "bytes_then_headroom":
        return (
            preview.bytes_saved,
            preview.visible_headroom_remaining,
            -preview.visible_headroom_used,
            preview.visible_headroom_limit,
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
    worst_slot_id = frontier_ids[0]
    second_slot_id = frontier_ids[1] if len(frontier_ids) > 1 else None
    weakest_bytes_saved = _compressed_bytes_saved(states[worst_slot_id])
    byte_margin = preview.bytes_saved - weakest_bytes_saved
    preview_wins = _preview_value_key(states[current_slot_id], preview, policy) > _resident_value_key(
        states[worst_slot_id],
        policy,
    )
    if preview_wins:
        return (True, False)
    if policy.use_retained_frontier_depth:
        if _retained_frontier_depth_signal_active(
            states[current_slot_id],
            preview,
            policy,
            byte_margin,
            worst_slot_id,
            states[worst_slot_id].routed_format_name,
            weakest_bytes_saved,
        ):
            return (True, True)
    elif policy.use_retained_blocker_identity:
        if _retained_blocker_identity_signal_active(
            states[current_slot_id],
            preview,
            policy,
            byte_margin,
            worst_slot_id,
            states[worst_slot_id].routed_format_name,
            weakest_bytes_saved,
        ):
            return (True, True)
    elif policy.use_retained_blocker_continuity:
        if _retained_blocker_continuity_signal_active(
            states[current_slot_id],
            preview,
            policy,
            byte_margin,
            states[worst_slot_id].routed_format_name,
            weakest_bytes_saved,
        ):
            return (True, True)
    elif policy.use_retained_blocker_signature:
        if _retained_blocker_signature_signal_active(
            states[current_slot_id],
            preview,
            policy,
            byte_margin,
            states[worst_slot_id].routed_format_name,
            weakest_bytes_saved,
        ):
            return (True, True)
    elif policy.use_retained_blocker_tier:
        if _retained_blocker_tier_signal_active(
            states[current_slot_id],
            preview,
            policy,
            byte_margin,
            weakest_bytes_saved,
        ):
            return (True, True)
    elif policy.use_retained_preview_class:
        if _retained_preview_class_signal_active(states[current_slot_id], preview, policy, byte_margin):
            return (True, True)
    elif policy.use_retained_margin_memory:
        if _retained_margin_signal_active(states[current_slot_id], preview, policy, byte_margin):
            return (True, True)
    elif _retained_history_signal_active(states[current_slot_id], preview, policy):
        return (True, True)
    return (False, False)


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
    second_resident_slot_id = ""
    second_resident_page_id = ""
    second_resident_format_name = ""
    if second_weakest_state is not None and second_weakest_slot is not None:
        second_resident_slot_id = second_weakest_slot.slot_id
        second_resident_page_id = second_weakest_slot.fixture.page_id
        second_resident_format_name = second_weakest_state.routed_format_name
        second_resident_bytes_saved = _compressed_bytes_saved(second_weakest_state)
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
            byte_margin_vs_weakest_resident=byte_margin_vs_weakest_resident,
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
                retained_history_signal_active = _retained_history_signal_active(state, preview, policy)
                weakest_bytes_saved = _compressed_bytes_saved(weakest_state) if weakest_state is not None else 0
                byte_margin = preview.bytes_saved - weakest_bytes_saved
                second_blocker_still_ahead_now = _second_blocker_still_ahead(
                    state,
                    preview,
                    second_weakest_state,
                    policy,
                )
                margin_memory_signal_active = _retained_margin_signal_active(state, preview, policy, byte_margin)
                preview_class_signal_active = _retained_preview_class_signal_active(
                    state,
                    preview,
                    policy,
                    byte_margin,
                )
                blocker_tier_signal_active = _retained_blocker_tier_signal_active(
                    state,
                    preview,
                    policy,
                    byte_margin,
                    weakest_bytes_saved,
                )
                blocker_signature_signal_active = _retained_blocker_signature_signal_active(
                    state,
                    preview,
                    policy,
                    byte_margin,
                    weakest_state.routed_format_name if weakest_state is not None else "",
                    weakest_bytes_saved,
                )
                blocker_continuity_signal_active = _retained_blocker_continuity_signal_active(
                    state,
                    preview,
                    policy,
                    byte_margin,
                    weakest_state.routed_format_name if weakest_state is not None else "",
                    weakest_bytes_saved,
                )
                blocker_identity_signal_active = _retained_blocker_identity_signal_active(
                    state,
                    preview,
                    policy,
                    byte_margin,
                    weakest_slot_id or "",
                    weakest_state.routed_format_name if weakest_state is not None else "",
                    weakest_bytes_saved,
                )
                frontier_depth_signal_active = _retained_frontier_depth_signal_active(
                    state,
                    preview,
                    policy,
                    byte_margin,
                    weakest_slot_id or "",
                    weakest_state.routed_format_name if weakest_state is not None else "",
                    weakest_bytes_saved,
                )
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
                    if override_used:
                        decision_note = (
                            "Controller used the retained frontier-depth signal to force one retry into compressed residency."
                            if policy.use_retained_frontier_depth
                            else
                            "Controller used the retained blocker-identity signal to force one retry into compressed residency."
                            if policy.use_retained_blocker_identity
                            else
                            "Controller used the retained blocker-continuity signal to force one retry into compressed residency."
                            if policy.use_retained_blocker_continuity
                            else "Controller used the retained blocker-signature signal to force one retry into compressed residency."
                            if policy.use_retained_blocker_signature
                            else "Controller used the retained blocker-tier signal to force one retry into compressed residency."
                            if policy.use_retained_blocker_tier
                            else "Controller used the retained preview-class signal to force one retry into compressed residency."
                            if policy.use_retained_preview_class
                            else "Controller used the retained margin-memory signal to force one retry into compressed residency."
                        )
                    else:
                        decision_note = "Controller admitted the page into compressed residency."
                elif preview.success:
                    decision_outcome = "reject"
                    decision_note = (
                        "Controller rejected re-entry because the preview did not beat the weakest resident slot and the retained "
                        "frontier-depth signal was still not enough."
                        if frontier_depth_signal_active
                        else
                        "Controller rejected re-entry because the preview did not beat the weakest resident slot and the retained "
                        "blocker-identity signal was still not enough."
                        if blocker_identity_signal_active
                        else
                        "Controller rejected re-entry because the preview did not beat the weakest resident slot and the retained "
                        "blocker-continuity signal was still not enough."
                        if blocker_continuity_signal_active
                        else "Controller rejected re-entry because the preview did not beat the weakest resident slot and the retained "
                        "blocker-signature signal was still not enough."
                        if blocker_signature_signal_active
                        else "Controller rejected re-entry because the preview did not beat the weakest resident slot and the retained "
                        "blocker-tier signal was still not enough."
                        if blocker_tier_signal_active
                        else
                        "Controller rejected re-entry because the preview did not beat the weakest resident slot and the retained "
                        "preview-class signal was still not enough."
                        if preview_class_signal_active
                        else "Controller rejected re-entry because the preview did not beat the weakest resident slot and the retained "
                        "margin-memory signal was still not enough."
                        if margin_memory_signal_active
                        else "Controller rejected re-entry because the preview did not beat the weakest resident slot."
                    )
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


def _load_exp40_baseline() -> dict[tuple[str, str, str], dict[str, str]]:
    return {
        (row["pool_name"], row["policy_name"], row["stack_name"]): row
        for row in read_csv(EXP40_SUMMARY_PATH)
    }


def _validate_baselines_against_prior_experiments(summary_rows: list[ControllerSummaryRow]) -> None:
    exp40_rows = _load_exp40_baseline()
    fields_to_match = (
        "effective_capacity_multiplier",
        "controller_eviction_rate",
        "recompress_success_rate",
        "format_promotion_rate",
        "fraction_accesses_served_while_compressed",
        "admission_rejection_rate",
    )
    for row in summary_rows:
        if row.policy_name not in {
            ACTIVE_SLOT_LRU,
            BYTE_GAIN_ADMISSION_V1,
            RISK_TIER_TIEBREAK_V1,
            VISIBLE_HEADROOM_TIEBREAK_V1,
            RETAINED_BLOCKER_CONTINUITY_RETRY2_V1,
            RETAINED_BLOCKER_CONTINUITY_RETRY1_V1,
            RETAINED_BLOCKER_IDENTITY_RETRY2_V1,
            RETAINED_BLOCKER_IDENTITY_RETRY1_V1,
        }:
            continue
        baseline = exp40_rows[(row.pool_name, row.policy_name, row.stack_name)]
        for field_name in fields_to_match:
            if getattr(row, field_name) != float(baseline[field_name]):
                raise ValueError(
                    f"Exp41 baseline drifted for {row.pool_name} / {row.policy_name} / {row.stack_name} / {field_name}: "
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
                    note="Exp41 comparison against the reproduced Exp40 byte-gain, blocker-continuity, blocker-identity baselines, and the new frontier-depth rules.",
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
        beats_byte_gain_guarded_v7 = all(row.delta_vs_exp31_byte_gain_guarded_v7 > 0.0 for row in comparisons)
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


def _build_observability_pair_rows(
    decision_rows: list[ControllerDecisionRow],
) -> list[ObservabilityPairRow]:
    by_key: dict[tuple[str, str, int, str], dict[str, ControllerDecisionRow]] = defaultdict(dict)
    for row in decision_rows:
        if row.event_kind != "admission_attempt":
            continue
        if row.policy_name not in {BYTE_GAIN_ADMISSION_V1, RISK_TIER_TIEBREAK_V1}:
            continue
        if row.stack_name not in {GUARDED_V6_STACK, GUARDED_V7_STACK}:
            continue
        by_key[(row.pool_name, row.policy_name, row.access_index, row.slot_id)][row.stack_name] = row

    pair_rows: list[ObservabilityPairRow] = []
    for (pool_name, policy_name, access_index, slot_id), rows in sorted(by_key.items()):
        if GUARDED_V6_STACK not in rows or GUARDED_V7_STACK not in rows:
            continue
        v6 = rows[GUARDED_V6_STACK]
        v7 = rows[GUARDED_V7_STACK]
        current_visible_signature_equal = (
            v6.candidate_preview_success == v7.candidate_preview_success
            and v6.candidate_bytes_saved == v7.candidate_bytes_saved
            and v6.candidate_visible_headroom_kind == v7.candidate_visible_headroom_kind
            and v6.candidate_visible_headroom_remaining == v7.candidate_visible_headroom_remaining
            and v6.candidate_visible_headroom_limit == v7.candidate_visible_headroom_limit
            and v6.weakest_resident_bytes_saved == v7.weakest_resident_bytes_saved
            and v6.weakest_resident_visible_headroom_kind == v7.weakest_resident_visible_headroom_kind
            and v6.weakest_resident_visible_headroom_remaining == v7.weakest_resident_visible_headroom_remaining
            and v6.weakest_resident_visible_headroom_limit == v7.weakest_resident_visible_headroom_limit
        )
        v7_headroom_advantage_visible = (
            (v7.candidate_preview_success and not v6.candidate_preview_success)
            or (
                v7.candidate_preview_success
                and v6.candidate_preview_success
                and v7.candidate_visible_headroom_kind == v6.candidate_visible_headroom_kind
                and v7.candidate_visible_headroom_remaining > v6.candidate_visible_headroom_remaining
            )
        )
        pair_rows.append(
            ObservabilityPairRow(
                pool_name=pool_name,
                policy_name=policy_name,
                access_index=access_index,
                slot_id=slot_id,
                page_id=v7.page_id,
                source_kind=v7.source_kind,
                profile_label=v7.profile_label,
                pattern_label=v7.pattern_label,
                routed_family_label_v6=v6.routed_family_label,
                routed_family_label_v7=v7.routed_family_label,
                routed_format_name_v6=v6.routed_format_name,
                routed_format_name_v7=v7.routed_format_name,
                decision_outcome_v6=v6.decision_outcome,
                decision_outcome_v7=v7.decision_outcome,
                preview_success_v6=v6.candidate_preview_success,
                preview_success_v7=v7.candidate_preview_success,
                bytes_saved_v6=v6.candidate_bytes_saved,
                bytes_saved_v7=v7.candidate_bytes_saved,
                headroom_kind_v6=v6.candidate_visible_headroom_kind,
                headroom_kind_v7=v7.candidate_visible_headroom_kind,
                headroom_remaining_v6=v6.candidate_visible_headroom_remaining,
                headroom_remaining_v7=v7.candidate_visible_headroom_remaining,
                byte_margin_v6=v6.byte_margin_vs_weakest_resident,
                byte_margin_v7=v7.byte_margin_vs_weakest_resident,
                last_eviction_reason_v6=v6.last_eviction_reason,
                last_eviction_reason_v7=v7.last_eviction_reason,
                accesses_since_last_eviction_v6=v6.accesses_since_last_eviction,
                accesses_since_last_eviction_v7=v7.accesses_since_last_eviction,
                current_visible_signature_equal=current_visible_signature_equal,
                v7_headroom_advantage_visible=v7_headroom_advantage_visible,
                v7_only_preview_success=v7.candidate_preview_success and not v6.candidate_preview_success,
                v7_only_admit=v7.decision_outcome == "admit" and v6.decision_outcome != "admit",
                v6_only_admit=v6.decision_outcome == "admit" and v7.decision_outcome != "admit",
                note=(
                    "The two stacks expose the same decision-time bounded signal to the controller."
                    if current_visible_signature_equal
                    else "The spill16 stack exposes a different bounded signal at this decision point."
                ),
            )
        )
    return pair_rows


def _summarize_observability_pairs(pair_rows: list[ObservabilityPairRow]) -> list[ObservabilitySummaryRow]:
    summary_rows: list[ObservabilitySummaryRow] = []
    grouped: dict[tuple[str, str], list[ObservabilityPairRow]] = defaultdict(list)
    for row in pair_rows:
        grouped[(row.pool_name, row.policy_name)].append(row)
        grouped[("ALL_POOLS", row.policy_name)].append(row)

    for (pool_name, policy_name), rows in sorted(grouped.items()):
        paired_decision_count = len(rows)
        identical_decision_count = sum(1 for row in rows if row.decision_outcome_v6 == row.decision_outcome_v7)
        visible_signature_equal_count = sum(1 for row in rows if row.current_visible_signature_equal)
        headroom_advantage_rows = [row for row in rows if row.v7_headroom_advantage_visible]
        summary_rows.append(
            ObservabilitySummaryRow(
                pool_name=pool_name,
                policy_name=policy_name,
                paired_decision_count=paired_decision_count,
                identical_decision_count=identical_decision_count,
                identical_decision_fraction=_round_fraction(identical_decision_count, max(paired_decision_count, 1)),
                current_visible_signature_equal_count=visible_signature_equal_count,
                current_visible_signature_equal_fraction=_round_fraction(
                    visible_signature_equal_count,
                    max(paired_decision_count, 1),
                ),
                v7_only_preview_success_count=sum(1 for row in rows if row.v7_only_preview_success),
                v7_headroom_advantage_visible_count=len(headroom_advantage_rows),
                v7_headroom_advantage_with_same_bytes_count=sum(
                    1
                    for row in headroom_advantage_rows
                    if row.preview_success_v6 and row.preview_success_v7 and row.bytes_saved_v6 == row.bytes_saved_v7
                ),
                v7_headroom_advantage_rejected_in_both_count=sum(
                    1
                    for row in headroom_advantage_rows
                    if row.decision_outcome_v6 != "admit" and row.decision_outcome_v7 != "admit"
                ),
                v7_only_admit_count=sum(1 for row in rows if row.v7_only_admit),
                v6_only_admit_count=sum(1 for row in rows if row.v6_only_admit),
                note=(
                    "Current bounded signals look effectively indistinguishable."
                    if visible_signature_equal_count == paired_decision_count
                    else "Some bounded signal differences are visible, but they may not change the controller decision."
                ),
            )
        )
    return summary_rows


def _is_spill16_near_miss_reject(row: ControllerDecisionRow) -> bool:
    return (
        row.event_kind == "admission_attempt"
        and row.decision_outcome == "reject"
        and row.routed_format_name == "IRREGULAR_LINE_V6_SPILL16"
        and row.candidate_preview_success
        and row.candidate_visible_headroom_kind == "spill_lines"
        and row.candidate_visible_headroom_remaining > 0
        and row.byte_margin_vs_weakest_resident < 0
    )


def _build_blocker_continuity_rows(
    decision_rows: list[ControllerDecisionRow],
) -> list[BlockerContinuityRow]:
    by_key: dict[tuple[str, str, str, str], list[ControllerDecisionRow]] = defaultdict(list)
    for row in decision_rows:
        if row.event_kind != "admission_attempt":
            continue
        if row.stack_name != GUARDED_V7_STACK:
            continue
        if row.policy_name not in {
            BYTE_GAIN_ADMISSION_V1,
            RETAINED_BLOCKER_CONTINUITY_RETRY2_V1,
            RETAINED_BLOCKER_CONTINUITY_RETRY1_V1,
            RETAINED_BLOCKER_IDENTITY_RETRY2_V1,
            RETAINED_BLOCKER_IDENTITY_RETRY1_V1,
            RETAINED_FRONTIER_DEPTH_RETRY2_V1,
            RETAINED_FRONTIER_DEPTH_RETRY1_V1,
        }:
            continue
        by_key[(row.pool_name, row.policy_name, row.stack_name, row.slot_id)].append(row)

    continuity_rows: list[BlockerContinuityRow] = []
    for (_pool_name, _policy_name, _stack_name, _slot_id), rows in sorted(by_key.items()):
        ordered = sorted(rows, key=lambda row: row.access_index)
        for index, row in enumerate(ordered[:-1]):
            if not _is_spill16_near_miss_reject(row):
                continue
            next_retry = ordered[index + 1]
            same_slot = (
                row.weakest_resident_slot_id != ""
                and row.weakest_resident_slot_id == next_retry.weakest_resident_slot_id
            )
            same_signature = (
                row.weakest_resident_blocker_signature != BLOCKER_SIGNATURE_NONE
                and row.weakest_resident_blocker_signature == next_retry.weakest_resident_blocker_signature
            )
            same_tier = (
                row.weakest_resident_blocker_tier != BLOCKER_TIER_NONE
                and row.weakest_resident_blocker_tier == next_retry.weakest_resident_blocker_tier
            )
            continuity_rows.append(
                BlockerContinuityRow(
                    pool_name=row.pool_name,
                    policy_name=row.policy_name,
                    stack_name=row.stack_name,
                    slot_id=row.slot_id,
                    page_id=row.page_id,
                    reject_access_index=row.access_index,
                    next_retry_access_index=next_retry.access_index,
                    reject_blocker_slot_id=row.weakest_resident_slot_id or BLOCKER_SLOT_NONE,
                    next_retry_blocker_slot_id=next_retry.weakest_resident_slot_id or BLOCKER_SLOT_NONE,
                    reject_blocker_signature=row.weakest_resident_blocker_signature,
                    next_retry_blocker_signature=next_retry.weakest_resident_blocker_signature,
                    reject_blocker_tier=row.weakest_resident_blocker_tier,
                    next_retry_blocker_tier=next_retry.weakest_resident_blocker_tier,
                    same_blocker_slot_on_next_retry=same_slot,
                    same_blocker_signature_on_next_retry=same_signature,
                    same_blocker_tier_on_next_retry=same_tier,
                    reject_second_blocker_still_ahead=row.second_blocker_still_ahead_now,
                    next_retry_second_blocker_still_ahead=next_retry.second_blocker_still_ahead_now,
                    next_retry_decision_outcome=next_retry.decision_outcome,
                    next_retry_override_used=(
                        next_retry.frontier_depth_override_used
                        or next_retry.blocker_identity_override_used
                        or next_retry.blocker_continuity_override_used
                    ),
                    note=(
                        "The last rejected near-miss had a second blocker still ahead even after removing the weakest resident."
                        if row.second_blocker_still_ahead_now
                        else "The last rejected near-miss was blocked by only one resident frontier slot."
                    ),
                )
            )
    return continuity_rows


def _summarize_blocker_continuity_rows(
    continuity_rows: list[BlockerContinuityRow],
) -> list[BlockerContinuitySummaryRow]:
    summary_rows: list[BlockerContinuitySummaryRow] = []
    grouped: dict[tuple[str, str, str], list[BlockerContinuityRow]] = defaultdict(list)
    for row in continuity_rows:
        grouped[(row.pool_name, row.policy_name, row.stack_name)].append(row)
        grouped[("ALL_POOLS", row.policy_name, row.stack_name)].append(row)

    for (pool_name, policy_name, stack_name), rows in sorted(grouped.items()):
        same_slot_count = sum(1 for row in rows if row.same_blocker_slot_on_next_retry)
        same_signature_count = sum(1 for row in rows if row.same_blocker_signature_on_next_retry)
        same_tier_count = sum(1 for row in rows if row.same_blocker_tier_on_next_retry)
        reject_second_blocker_count = sum(1 for row in rows if row.reject_second_blocker_still_ahead)
        next_retry_second_blocker_count = sum(1 for row in rows if row.next_retry_second_blocker_still_ahead)
        override_rows = [row for row in rows if row.next_retry_override_used]
        summary_rows.append(
            BlockerContinuitySummaryRow(
                pool_name=pool_name,
                policy_name=policy_name,
                stack_name=stack_name,
                candidate_near_miss_reject_count=len(rows),
                next_retry_count=len(rows),
                same_blocker_slot_next_retry_count=same_slot_count,
                same_blocker_slot_next_retry_fraction=_round_fraction(same_slot_count, max(len(rows), 1)),
                same_blocker_signature_next_retry_count=same_signature_count,
                same_blocker_signature_next_retry_fraction=_round_fraction(same_signature_count, max(len(rows), 1)),
                same_blocker_tier_next_retry_count=same_tier_count,
                same_blocker_tier_next_retry_fraction=_round_fraction(same_tier_count, max(len(rows), 1)),
                reject_second_blocker_still_ahead_count=reject_second_blocker_count,
                reject_second_blocker_still_ahead_fraction=_round_fraction(reject_second_blocker_count, max(len(rows), 1)),
                next_retry_second_blocker_still_ahead_count=next_retry_second_blocker_count,
                next_retry_second_blocker_still_ahead_fraction=_round_fraction(next_retry_second_blocker_count, max(len(rows), 1)),
                next_retry_override_count=len(override_rows),
                next_retry_override_after_single_blocker_count=sum(
                    1 for row in override_rows if not row.reject_second_blocker_still_ahead
                ),
                next_retry_override_with_same_slot_count=sum(
                    1 for row in override_rows if row.same_blocker_slot_on_next_retry
                ),
                next_retry_override_with_same_signature_count=sum(
                    1 for row in override_rows if row.same_blocker_signature_on_next_retry
                ),
                note=(
                    "Most spill16 near-miss rejects still have a second blocker behind the weakest resident."
                    if reject_second_blocker_count * 2 >= len(rows)
                    else "Most spill16 near-miss rejects are blocked by only one resident frontier slot."
                ),
            )
        )
    return summary_rows


def run_controller_frontier_depth_v1(
    runs: list[str | Path],
) -> tuple[
    list[ControllerDecisionRow],
    list[ControllerSlotRow],
    list[ControllerSummaryRow],
    list[ControllerComparisonRow],
    list[CandidateSummaryRow],
    list[ControllerFailureModeRow],
    list[ObservabilityPairRow],
    list[ObservabilitySummaryRow],
    list[BlockerContinuityRow],
    list[BlockerContinuitySummaryRow],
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
    observability_pair_rows = _build_observability_pair_rows(decision_rows)
    observability_summary_rows = _summarize_observability_pairs(observability_pair_rows)
    identity_rows = _build_blocker_continuity_rows(decision_rows)
    identity_summary_rows = _summarize_blocker_continuity_rows(identity_rows)
    return (
        decision_rows,
        slot_rows,
        summary_rows,
        comparison_rows,
        candidate_rows,
        failure_rows,
        observability_pair_rows,
        observability_summary_rows,
        identity_rows,
        identity_summary_rows,
    )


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


def _history_override_total(
    summary_rows: list[ControllerSummaryRow],
    *,
    policy_name: str,
    stack_name: str,
) -> int:
    return sum(
        row.history_override_admission_count
        for row in summary_rows
        if row.policy_name == policy_name and row.stack_name == stack_name
    )


def _plain_language_summary(
    summary_rows: list[ControllerSummaryRow],
    candidate_rows: list[CandidateSummaryRow],
    identity_summary_rows: list[BlockerContinuitySummaryRow],
) -> tuple[list[str], str]:
    best_policy = _best_policy_candidate(candidate_rows)
    progress_label = "partial progress"
    if best_policy is not None and best_policy.verdict == "winner":
        progress_label = "strong narrow progress"
    elif best_policy is None:
        progress_label = "no real progress"

    by_key = {(row.pool_name, row.policy_name, row.stack_name): row for row in summary_rows}
    candidate_large = by_key[(STRESS_SPECS[-1].pool_name, BYTE_GAIN_ADMISSION_V1, GUARDED_V7_STACK)]
    retry2_overrides = _history_override_total(
        summary_rows,
        policy_name=RETAINED_FRONTIER_DEPTH_RETRY2_V1,
        stack_name=GUARDED_V7_STACK,
    )
    retry1_overrides = _history_override_total(
        summary_rows,
        policy_name=RETAINED_FRONTIER_DEPTH_RETRY1_V1,
        stack_name=GUARDED_V7_STACK,
    )
    byte_gain_frontier = next(
        row
        for row in identity_summary_rows
        if row.pool_name == "ALL_POOLS"
        and row.policy_name == BYTE_GAIN_ADMISSION_V1
        and row.stack_name == GUARDED_V7_STACK
    )
    summary_lines = [
        "## Plain-Language Summary",
        (
            "1. Is retained frontier depth enough to separate guarded spill16 from guarded spill14? "
            + (
                f"Yes. `{best_policy.policy_name}` restored a non-zero same-policy guarded spill16 lead."
                if best_policy is not None and best_policy.verdict == "winner"
                else "No. On the unchanged long pools, the retained frontier-depth rules still failed to create a non-zero same-policy guarded spill16 lead."
            )
        ),
        f"2. Progress level: {progress_label}.",
        (
            f"3. What held up? `{GUARDED_V7_STACK}` stayed exact and promotion-free under `{BYTE_GAIN_ADMISSION_V1}`, "
            f"`{RETAINED_BLOCKER_CONTINUITY_RETRY2_V1}`, `{RETAINED_BLOCKER_CONTINUITY_RETRY1_V1}`, "
            f"`{RETAINED_BLOCKER_IDENTITY_RETRY2_V1}`, `{RETAINED_BLOCKER_IDENTITY_RETRY1_V1}`, "
            f"`{RETAINED_FRONTIER_DEPTH_RETRY2_V1}`, and `{RETAINED_FRONTIER_DEPTH_RETRY1_V1}`, while "
            f"`{BYTE_GAIN_ADMISSION_V1}` still reproduced `{candidate_large.effective_capacity_multiplier}x` on `{STRESS_SPECS[-1].pool_name}`."
        ),
        (
            f"4. What did the frontier-depth rules actually do? Under `{BYTE_GAIN_ADMISSION_V1}`, a second blocker still remained "
            f"ahead after removing the weakest resident `{byte_gain_frontier.reject_second_blocker_still_ahead_count}` out of "
            f"`{byte_gain_frontier.next_retry_count}` times (`{byte_gain_frontier.reject_second_blocker_still_ahead_fraction}`), "
            f"so only `{byte_gain_frontier.next_retry_count - byte_gain_frontier.reject_second_blocker_still_ahead_count}` near-miss "
            f"rejects looked like true single-blocker cases. That left `{RETAINED_FRONTIER_DEPTH_RETRY2_V1}` forcing only "
            f"`{retry2_overrides}` guarded spill16 overrides and `{RETAINED_FRONTIER_DEPTH_RETRY1_V1}` forcing only `{retry1_overrides}`, "
            f"with same-policy spill16 delta still between "
            f"`{best_policy.min_capacity_delta_vs_same_policy_guarded_v6:+.3f}x` and "
            f"`{best_policy.max_capacity_delta_vs_same_policy_guarded_v6:+.3f}x`."
        ),
        (
            "5. What is the honest conclusion? "
            + (
                f"The retained frontier-depth signal is enough: `{best_policy.policy_name}` restored a non-zero same-policy spill16 lead."
                if best_policy is not None and best_policy.verdict == "winner"
                else "Frontier depth is still not enough. This was the last bounded controller-local metadata test in this line, and it failed, so bounded controller-local signals are exhausted. The next pivot should move away from controller-local retry heuristics and toward either explicit multi-resident frontier metadata from the stack or a different stack/deployment study."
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
    identity_summary_rows: list[BlockerContinuitySummaryRow],
) -> str:
    summary_lines, _progress_label = _plain_language_summary(
        summary_rows,
        candidate_rows,
        identity_summary_rows,
    )
    by_key = {(row.pool_name, row.policy_name, row.stack_name): row for row in summary_rows}
    best_policy = _best_policy_candidate(candidate_rows)
    lines = [f"# Experiment 41 Report — {REPORT_DATE}", ""]
    lines.extend(summary_lines)
    lines.extend(
        [
            "## Hypothesis",
            "If the controller keeps one extra bounded retained frontier-depth snapshot from the last rejected spill16 near-miss, then it may tell whether removing the current weakest resident would still leave another blocker in front of spill16 and convert the true single-blocker retries into a real same-policy guarded spill16 lead.",
            "",
            "## Design",
            "- Keep taxonomy unchanged.",
            "- Keep selector routing fixed.",
            f"- Keep `{exp29.STRUCTURED_BASELINE_V3}` fixed.",
            "- Keep `IRREGULAR_LINE_V6_SPILL16` fixed.",
            "- Reuse the Exp30 long controller pools and schedules unchanged.",
            f"- Reproduce `{BYTE_GAIN_ADMISSION_V1}`, `{RETAINED_BLOCKER_CONTINUITY_RETRY2_V1}`, `{RETAINED_BLOCKER_CONTINUITY_RETRY1_V1}`, `{RETAINED_BLOCKER_IDENTITY_RETRY2_V1}`, and `{RETAINED_BLOCKER_IDENTITY_RETRY1_V1}` from Exp40 before judging any new rule.",
            "- First instrument how often a second blocker still remains ahead after the weakest resident would be removed.",
            "- Allow only one extra retained signal: a bounded second-blocker or frontier-depth snapshot from the last rejected near-miss.",
            f"- Test `{RETAINED_FRONTIER_DEPTH_RETRY2_V1}` first, then `{RETAINED_FRONTIER_DEPTH_RETRY1_V1}` as the only escalation.",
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
            "- same-policy guarded spill16 minus guarded spill14",
            "- exact read and write correctness",
            "- fraction accesses served while compressed",
            "- admission rejection rate",
            "- controller eviction rate",
            "- recompress success rate",
            "- format promotion rate",
            "- bytes touched proxy",
            "- write amplification proxy",
            "- same weakest-resident-slot continuity on the next retry",
            "- whether a second blocker still remains ahead after removing the weakest resident",
            "- retained frontier-depth override admissions",
            "",
            "## Frontier-depth observation",
        ]
    )
    for row in identity_summary_rows:
        if row.stack_name != GUARDED_V7_STACK:
            continue
        if row.policy_name not in {
            BYTE_GAIN_ADMISSION_V1,
            RETAINED_BLOCKER_CONTINUITY_RETRY2_V1,
            RETAINED_BLOCKER_CONTINUITY_RETRY1_V1,
            RETAINED_BLOCKER_IDENTITY_RETRY2_V1,
            RETAINED_BLOCKER_IDENTITY_RETRY1_V1,
            RETAINED_FRONTIER_DEPTH_RETRY2_V1,
            RETAINED_FRONTIER_DEPTH_RETRY1_V1,
        }:
            continue
        lines.append(
            f"- `{row.pool_name}` / `{row.policy_name}`: same weakest resident slot stayed present on the next retry "
            f"`{row.same_blocker_slot_next_retry_count}` of `{row.next_retry_count}` times "
            f"(`{row.same_blocker_slot_next_retry_fraction}`); a second blocker still remained ahead after removing the weakest "
            f"resident on `{row.reject_second_blocker_still_ahead_count}` of `{row.next_retry_count}` near-miss rejects "
            f"(`{row.reject_second_blocker_still_ahead_fraction}`); next-retry overrides `{row.next_retry_override_count}`."
        )

    lines.extend(["", "## Candidate outcomes"])
    for row in candidate_rows:
        override_total = _history_override_total(summary_rows, policy_name=row.policy_name, stack_name=GUARDED_V7_STACK)
        lines.append(
            f"- `{row.policy_name}`: verdict `{row.verdict}`, same-policy guarded spill16 minus guarded spill14 stayed between "
            f"`{row.min_capacity_delta_vs_same_policy_guarded_v6:+.3f}x` and `{row.max_capacity_delta_vs_same_policy_guarded_v6:+.3f}x`, "
            f"guarded spill16 versus the byte-gain baseline stayed between "
            f"`{row.min_capacity_delta_vs_exp31_byte_gain_guarded_v7:+.3f}x` and `{row.max_capacity_delta_vs_exp31_byte_gain_guarded_v7:+.3f}x`, "
            f"and guarded spill16 forced `{override_total}` frontier-depth override admissions."
        )

    lines.extend(["", "## Pool comparison for guarded spill16"])
    for spec in STRESS_SPECS:
        byte_gain = by_key[(spec.pool_name, BYTE_GAIN_ADMISSION_V1, GUARDED_V7_STACK)]
        continuity_retry2 = by_key[(spec.pool_name, RETAINED_BLOCKER_CONTINUITY_RETRY2_V1, GUARDED_V7_STACK)]
        continuity_retry1 = by_key[(spec.pool_name, RETAINED_BLOCKER_CONTINUITY_RETRY1_V1, GUARDED_V7_STACK)]
        identity_retry2 = by_key[(spec.pool_name, RETAINED_BLOCKER_IDENTITY_RETRY2_V1, GUARDED_V7_STACK)]
        identity_retry1 = by_key[(spec.pool_name, RETAINED_BLOCKER_IDENTITY_RETRY1_V1, GUARDED_V7_STACK)]
        byte_gain_compare = next(
            row
            for row in comparison_rows
            if row.pool_name == spec.pool_name
            and row.policy_name == BYTE_GAIN_ADMISSION_V1
            and row.stack_name == GUARDED_V7_STACK
        )
        lines.append(
            f"- `{spec.pool_name}` / `{BYTE_GAIN_ADMISSION_V1}`: guarded spill16 `{byte_gain.effective_capacity_multiplier}x`, "
            f"same-policy delta `{byte_gain_compare.delta_vs_same_policy_guarded_v6:+.3f}x`, compressed-hit fraction "
            f"`{byte_gain.fraction_accesses_served_while_compressed}`, rejection rate `{byte_gain.admission_rejection_rate}`."
        )
        lines.append(
            f"- `{spec.pool_name}` / `{RETAINED_BLOCKER_CONTINUITY_RETRY2_V1}`: guarded spill16 `{continuity_retry2.effective_capacity_multiplier}x`, "
            f"compressed-hit fraction `{continuity_retry2.fraction_accesses_served_while_compressed}`, rejection rate `{continuity_retry2.admission_rejection_rate}`, "
            f"override admits `{continuity_retry2.history_override_admission_count}`."
        )
        lines.append(
            f"- `{spec.pool_name}` / `{RETAINED_BLOCKER_CONTINUITY_RETRY1_V1}`: guarded spill16 `{continuity_retry1.effective_capacity_multiplier}x`, "
            f"compressed-hit fraction `{continuity_retry1.fraction_accesses_served_while_compressed}`, rejection rate `{continuity_retry1.admission_rejection_rate}`, "
            f"override admits `{continuity_retry1.history_override_admission_count}`."
        )
        lines.append(
            f"- `{spec.pool_name}` / `{RETAINED_BLOCKER_IDENTITY_RETRY2_V1}`: guarded spill16 `{identity_retry2.effective_capacity_multiplier}x`, "
            f"compressed-hit fraction `{identity_retry2.fraction_accesses_served_while_compressed}`, rejection rate `{identity_retry2.admission_rejection_rate}`, "
            f"override admits `{identity_retry2.history_override_admission_count}`."
        )
        lines.append(
            f"- `{spec.pool_name}` / `{RETAINED_BLOCKER_IDENTITY_RETRY1_V1}`: guarded spill16 `{identity_retry1.effective_capacity_multiplier}x`, "
            f"compressed-hit fraction `{identity_retry1.fraction_accesses_served_while_compressed}`, rejection rate `{identity_retry1.admission_rejection_rate}`, "
            f"override admits `{identity_retry1.history_override_admission_count}`."
        )
        for policy_name in CANDIDATE_POLICY_NAMES:
            candidate = by_key[(spec.pool_name, policy_name, GUARDED_V7_STACK)]
            candidate_compare = next(
                row
                for row in comparison_rows
                if row.pool_name == spec.pool_name
                and row.policy_name == policy_name
                and row.stack_name == GUARDED_V7_STACK
            )
            lines.append(
                f"- `{spec.pool_name}` / `{policy_name}`: guarded spill16 `{candidate.effective_capacity_multiplier}x`, "
                f"same-policy delta `{candidate_compare.delta_vs_same_policy_guarded_v6:+.3f}x`, compressed-hit fraction "
                f"`{candidate.fraction_accesses_served_while_compressed}`, rejection rate `{candidate.admission_rejection_rate}`, "
                f"override admits `{candidate.history_override_admission_count}`."
            )

    new_failures = [
        row
        for row in failure_rows
        if row.policy_name in CANDIDATE_POLICY_NAMES and row.stack_name == GUARDED_V7_STACK
    ]
    lines.extend(["", "## Regressions and failure modes"])
    if new_failures:
        grouped_failures: dict[tuple[str, str, str], list[ControllerFailureModeRow]] = defaultdict(list)
        for row in new_failures:
            grouped_failures[(row.pool_name, row.policy_name, row.failure_kind)].append(row)
        for (pool_name, policy_name, failure_kind), rows in sorted(grouped_failures.items()):
            first_row = min(rows, key=lambda row: (row.first_failure_access, row.page_id))
            lines.append(
                f"- `{pool_name}` / `{policy_name}`: `{failure_kind}` hit `{len(rows)}` guarded spill16 slots, first appeared at access `{first_row.first_failure_access}` on `{first_row.page_id}`."
            )
    else:
        lines.append("- No new guarded spill16 regression appeared under the retained frontier-depth rules.")

    lines.extend(
        [
            "",
            "## Conservative conclusion",
            (
                f"`{best_policy.policy_name}` restored a real same-policy spill16 edge."
                if best_policy is not None and best_policy.verdict == "winner"
                else "Retained frontier depth still does not separate spill16 from spill14."
            ),
            (
                "The controller can now convert retained frontier depth into a real spill16-specific capacity advantage."
                if best_policy is not None and best_policy.verdict == "winner"
                else "This was the last bounded controller-local metadata test in this line, and it still failed, so bounded controller-local signals are exhausted. The next pivot should move away from controller-local retry rules and toward explicit non-local frontier metadata or a new stack/deployment study."
            ),
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def _build_readme_text() -> str:
    return "\n".join(
        [
            "# Exp41 Controller Frontier Depth V1",
            "",
            "## Goal",
            "Test whether one extra retained second-blocker or frontier-depth snapshot from the last rejected spill16 near-miss is enough to turn the true single-blocker retry cases into a real same-policy guarded spill16 lead on the unchanged long controller pools.",
            "",
            "## Scope",
            "- exact-only",
            "- fixed selector routing",
            "- fixed `STRUCTURED_DELTA_V3_SLOT8`",
            "- fixed `IRREGULAR_LINE_V6_SPILL16`",
            "- unchanged Exp30 long pools",
            "- controller policy only",
            "- retained frontier depth only",
            "- last bounded controller-local metadata test in this line",
            "",
            "## How To Run",
            "- `make controller-frontier-depth-v1`",
            "- `make test`",
            "- `make realworld`",
            "- `make residency-policy`",
            "- `make lint`",
            "",
            "## Outputs",
            "- decision logs and controller summaries under `results/exp41_controller_frontier_depth_v1/`",
            "- report mirrored to this experiment directory",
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
            "- 2026-03-26: keep the Exp30 long pools and traces unchanged so the frontier-depth policy effect stays directly comparable to Exp40.",
            f"- 2026-03-26: reproduce `{BYTE_GAIN_ADMISSION_V1}`, `{RETAINED_BLOCKER_CONTINUITY_RETRY2_V1}`, `{RETAINED_BLOCKER_CONTINUITY_RETRY1_V1}`, `{RETAINED_BLOCKER_IDENTITY_RETRY2_V1}`, and `{RETAINED_BLOCKER_IDENTITY_RETRY1_V1}` exactly before judging any retained-frontier-depth rule.",
            "- 2026-03-26: allow only one extra bounded retained signal: whether the last rejected near-miss still had a second blocker ahead after removing the weakest resident.",
            f"- 2026-03-26: test `{RETAINED_FRONTIER_DEPTH_RETRY2_V1}` first, then `{RETAINED_FRONTIER_DEPTH_RETRY1_V1}` as the only bounded escalation.",
            "- 2026-03-26: treat this as the last bounded controller-local metadata test in this controller line and pivot away if it still ties at `+0.000x`.",
            "",
        ]
    )


def _build_changelog_text() -> str:
    return "\n".join(
        [
            "# Changelog",
            "",
            "- 2026-03-26: added Exp41 retained frontier-depth controller benchmark code.",
            "- 2026-03-26: added second-blocker and frontier-depth instrumentation for spill16 near-miss rejects.",
            "- 2026-03-26: added two bounded frontier-depth retry rules on top of the Exp40 continuity and identity baselines.",
            "",
        ]
    )


def write_reports(
    summary_rows: list[ControllerSummaryRow],
    comparison_rows: list[ControllerComparisonRow],
    candidate_rows: list[CandidateSummaryRow],
    failure_rows: list[ControllerFailureModeRow],
    identity_summary_rows: list[BlockerContinuitySummaryRow],
) -> tuple[Path, Path]:
    report_text = _build_report_text(
        summary_rows,
        comparison_rows,
        candidate_rows,
        failure_rows,
        identity_summary_rows,
    )
    RESULTS_REPORT_PATH.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    (EXPERIMENT_DIR / "README.md").write_text(_build_readme_text(), encoding="utf-8")
    (EXPERIMENT_DIR / "DECISIONS.md").write_text(_build_decisions_text(), encoding="utf-8")
    (EXPERIMENT_DIR / "CHANGELOG.md").write_text(_build_changelog_text(), encoding="utf-8")
    return RESULTS_REPORT_PATH, EXPERIMENT_REPORT_PATH


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Exp41 bounded controller frontier-depth study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the Exp28/Exp29 broader validation runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(DEFAULT_BROADER_RUNS)

    EXP41_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    (
        decision_rows,
        slot_rows,
        summary_rows,
        comparison_rows,
        candidate_rows,
        failure_rows,
        observability_pair_rows,
        observability_summary_rows,
        identity_rows,
        identity_summary_rows,
    ) = run_controller_frontier_depth_v1(runs)
    results_report_path, experiment_report_path = write_reports(
        summary_rows,
        comparison_rows,
        candidate_rows,
        failure_rows,
        identity_summary_rows,
    )

    write_json(
        EXP41_RESULTS_DIR / "controller_frontier_depth_v1_config.json",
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
                    "retained_reentry_rejection_threshold": policy.retained_reentry_rejection_threshold,
                    "use_retained_margin_memory": policy.use_retained_margin_memory,
                    "use_retained_preview_class": policy.use_retained_preview_class,
                    "use_retained_blocker_tier": policy.use_retained_blocker_tier,
                    "use_retained_blocker_signature": policy.use_retained_blocker_signature,
                    "use_retained_blocker_continuity": policy.use_retained_blocker_continuity,
                    "use_retained_blocker_identity": policy.use_retained_blocker_identity,
                    "use_retained_frontier_depth": policy.use_retained_frontier_depth,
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
        EXP41_RESULTS_DIR / "controller_frontier_depth_v1_decision_rows.csv",
        decision_rows,
        list(ControllerDecisionRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP41_RESULTS_DIR / "controller_frontier_depth_v1_pair_rows.csv",
        observability_pair_rows,
        list(ObservabilityPairRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP41_RESULTS_DIR / "controller_frontier_depth_v1_observability_summary.csv",
        observability_summary_rows,
        list(ObservabilitySummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP41_RESULTS_DIR / "controller_frontier_depth_v1_frontier_depth_rows.csv",
        identity_rows,
        list(BlockerContinuityRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP41_RESULTS_DIR / "controller_frontier_depth_v1_frontier_depth_summary.csv",
        identity_summary_rows,
        list(BlockerContinuitySummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP41_RESULTS_DIR / "controller_frontier_depth_v1_slot_rows.csv",
        slot_rows,
        list(ControllerSlotRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP41_RESULTS_DIR / "controller_frontier_depth_v1_pool_summary.csv",
        summary_rows,
        list(ControllerSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP41_RESULTS_DIR / "controller_frontier_depth_v1_policy_comparison.csv",
        comparison_rows,
        list(ControllerComparisonRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP41_RESULTS_DIR / "controller_frontier_depth_v1_candidate_summary.csv",
        candidate_rows,
        list(CandidateSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP41_RESULTS_DIR / "controller_frontier_depth_v1_failure_modes.csv",
        failure_rows,
        list(ControllerFailureModeRow.__dataclass_fields__.keys()),
    )
    print(f"Wrote Exp41 controller outputs to {EXP41_RESULTS_DIR}")
    print(f"Wrote Exp41 results report to {results_report_path}")
    print(f"Wrote Exp41 experiment report to {experiment_report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
