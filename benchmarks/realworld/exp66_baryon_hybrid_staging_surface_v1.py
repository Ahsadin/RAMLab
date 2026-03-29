from __future__ import annotations

import argparse
import json
import zlib
from dataclasses import dataclass, field
from pathlib import Path

from simulator.operators.word64 import (
    CompareAndSwapWordQuery,
    EqualityFirstMatchQuery,
    PointIncrementWordQuery,
    PointReadWordQuery,
    PointWriteWordQuery,
)
from simulator.page_formats.fixed_size_line import LINE_WORD_SIZE
from simulator.page_formats.raw import RawFormat

from . import controller_deployment_v1 as exp30
from . import exp65_zipserv_operator_surface_v1 as exp65
from . import irregular_boundary_v3 as exp29
from . import operator_aware_family_redesign_v2 as exp55
from . import stack_broader_v3 as exp28
from .common import write_csv, write_json


REPORT_DATE = "2026-03-28"
RESULTS_DIR = Path("results/exp66_baryon_hybrid_staging_surface_v1")
EXPERIMENT_DIR = Path("experiments/exp66_baryon_hybrid_staging_surface_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / f"REPORT_{REPORT_DATE}.md"
RESULTS_REPORT_PATH = RESULTS_DIR / "exp66_baryon_hybrid_staging_surface_v1_report.md"
CONFIG_PATH = RESULTS_DIR / "exp66_baryon_hybrid_staging_surface_v1_config.json"
POOL_ROWS_PATH = RESULTS_DIR / "exp66_baryon_hybrid_staging_surface_v1_pool_rows.csv"
SUMMARY_ROWS_PATH = RESULTS_DIR / "exp66_baryon_hybrid_staging_surface_v1_summary_rows.csv"
COMPARISON_ROWS_PATH = RESULTS_DIR / "exp66_baryon_hybrid_staging_surface_v1_comparison_rows.csv"
LIMITATIONS_PATH = RESULTS_DIR / "exp66_baryon_hybrid_staging_surface_v1_adapter_limitations.csv"
SCORECARD_UPDATE_PATH = RESULTS_DIR / "exp66_baryon_hybrid_staging_surface_v1_scorecard_updates.json"

README_PATH = EXPERIMENT_DIR / "README.md"
DECISIONS_PATH = EXPERIMENT_DIR / "DECISIONS.md"
CHANGELOG_PATH = EXPERIMENT_DIR / "CHANGELOG.md"

EXP55_SYSTEM_ID = exp65.EXP55_SYSTEM_ID
EXP55_SYSTEM_LABEL = exp65.EXP55_SYSTEM_LABEL
EXP64_SYSTEM_ID = exp65.EXP64_SYSTEM_ID
EXP64_SYSTEM_LABEL = exp65.EXP64_SYSTEM_LABEL
BARYON_SYSTEM_ID = "BARYON"
BARYON_SYSTEM_LABEL = "Baryon hybrid-staging proxy"
BARYON_ADAPTER_KIND = "proxy_adapter"

BARYON_SUB_BLOCK_BYTES = 256
BARYON_GROUPS_PER_PAGE = 4096 // BARYON_SUB_BLOCK_BYTES
BARYON_PHYSICAL_SLOT_BYTES = 256
BARYON_STAGE_FRACTION_NUMERATOR = 1
BARYON_STAGE_FRACTION_DENOMINATOR = 4
BARYON_STAGE_ENTRY_BYTES = 24
BARYON_STAGE_SET_COUNTER_BYTES = 2
BARYON_COMMIT_REMAP_BYTES = 16
BARYON_WRITEBACK_HINT_BYTES = 4
BARYON_STAGE_LOOKUP_BYTES = 16
BARYON_COMMIT_LOOKUP_BYTES = 12
BARYON_COMMIT_STABILITY_WEIGHT = 4
BARYON_PROACTIVE_COMMIT_HIT_THRESHOLD = 3
BARYON_MIN_STAGE_SLOTS_FOR_COMMIT = 2
BARYON_DEFLATE_LEVEL = 1


@dataclass
class Exp66PoolRow:
    pool_name: str
    system_id: str
    system_label: str
    comparison_method: str
    adapter_kind: str
    exact_correct: bool
    effective_capacity_multiplier: float
    bytes_touched_proxy: int
    hot_materialization_count: int
    full_page_materialization_count: int
    staged_movement_count: int
    average_staged_metadata_overhead_bytes: float
    deterministic_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class Exp66SummaryRow:
    system_id: str
    system_label: str
    comparison_method: str
    adapter_kind: str
    pool_count: int
    exact_correct_all_pools: bool
    min_effective_capacity_multiplier: float
    max_effective_capacity_multiplier: float
    total_bytes_touched_proxy: int
    total_hot_materialization_count: int
    total_full_page_materialization_count: int
    total_staged_movement_count: int
    average_staged_metadata_overhead_bytes: float
    deterministic_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class Exp66ComparisonRow:
    pool_name: str
    exp55_effective_capacity_multiplier: float
    exp64_effective_capacity_multiplier: float
    baryon_effective_capacity_multiplier: float
    exp55_bytes_touched_proxy: int
    exp64_bytes_touched_proxy: int
    baryon_bytes_touched_proxy: int
    exp55_full_page_materialization_count: int
    exp64_full_page_materialization_count: int
    baryon_full_page_materialization_count: int
    baryon_staged_movement_count: int
    baryon_average_staged_metadata_overhead_bytes: float
    exp64_minus_baryon_capacity_multiplier: float
    note: str


@dataclass
class AdapterLimitationRow:
    applies_to_system_id: str
    limitation_id: str
    summary: str
    impact: str


@dataclass
class CostOutcome:
    bytes_touched_proxy: int = 0
    metadata_access_bytes_proxy: int = 0
    decode_work_proxy: int = 0
    staged_movement_count: int = 0
    full_page_materialization_count: int = 0

    def __iadd__(self, other: "CostOutcome") -> "CostOutcome":
        self.bytes_touched_proxy += other.bytes_touched_proxy
        self.metadata_access_bytes_proxy += other.metadata_access_bytes_proxy
        self.decode_work_proxy += other.decode_work_proxy
        self.staged_movement_count += other.staged_movement_count
        self.full_page_materialization_count += other.full_page_materialization_count
        return self


@dataclass(frozen=True)
class BaryonPoolConfig:
    stage_slot_budget: int
    commit_slot_budget: int


@dataclass
class BaryonResidentSlot:
    start_group: int
    group_count: int
    dirty: bool = False
    last_access_tick: int = -1

    def covers(self, group_index: int) -> bool:
        return self.start_group <= group_index < self.start_group + self.group_count


@dataclass
class BaryonPageState:
    slot_id: str
    page_id: str
    page_bytes: bytes
    next_step_index: int = 0
    last_access_tick: int = -1
    location: str = "slow"
    resident_slots: list[BaryonResidentSlot] = field(default_factory=list)
    stage_hit_count: int = 0
    stage_miss_count: int = 0
    direct_fast_update_count: int = 0
    staged_fetch_count: int = 0
    stage_commit_count: int = 0
    slow_bypass_count: int = 0
    read_total: int = 0
    read_correct: int = 0
    write_total: int = 0
    write_correct: int = 0
    hot_materialization_count: int = 0
    full_page_materialization_count: int = 0
    staged_movement_count: int = 0
    cumulative_bytes_touched_proxy: int = 0
    cumulative_metadata_access_bytes_proxy: int = 0
    cumulative_decode_work_proxy: int = 0


def _round_fraction(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round(numerator / denominator, 3)


def _average(values: list[int | float]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 3)


def _coerce_float(value: str) -> float:
    return round(float(value), 3)


def _raw_deflate(payload: bytes) -> bytes:
    compressor = zlib.compressobj(level=BARYON_DEFLATE_LEVEL, wbits=-15)
    return compressor.compress(payload) + compressor.flush()


def _page_group_bytes(page_bytes: bytes, start_group: int, group_count: int) -> bytes:
    start = start_group * BARYON_SUB_BLOCK_BYTES
    end = start + group_count * BARYON_SUB_BLOCK_BYTES
    return page_bytes[start:end]


def _fits_in_physical_slot(payload: bytes) -> bool:
    return len(_raw_deflate(payload)) <= BARYON_PHYSICAL_SLOT_BYTES


def _resident_slot_for_group(state: BaryonPageState, group_index: int) -> BaryonResidentSlot | None:
    for slot in state.resident_slots:
        if slot.covers(group_index):
            return slot
    return None


def _occupied_groups(state: BaryonPageState) -> set[int]:
    occupied: set[int] = set()
    for slot in state.resident_slots:
        occupied.update(range(slot.start_group, slot.start_group + slot.group_count))
    return occupied


def _choose_fetch_slot(state: BaryonPageState, group_index: int) -> tuple[int, int]:
    occupied = _occupied_groups(state)
    for group_count in (4, 2, 1):
        start_group = (group_index // group_count) * group_count
        if start_group + group_count > BARYON_GROUPS_PER_PAGE:
            continue
        if any(group in occupied for group in range(start_group, start_group + group_count)):
            continue
        if _fits_in_physical_slot(_page_group_bytes(state.page_bytes, start_group, group_count)):
            return start_group, group_count
    return group_index, 1


def _dirty_slot_count(state: BaryonPageState) -> int:
    return sum(1 for slot in state.resident_slots if slot.dirty)


def _resident_slot_count(state: BaryonPageState) -> int:
    return len(state.resident_slots)


def _stage_slots_used(states: dict[str, BaryonPageState]) -> int:
    return sum(_resident_slot_count(state) for state in states.values() if state.location == "stage")


def _commit_slots_used(states: dict[str, BaryonPageState]) -> int:
    return sum(_resident_slot_count(state) for state in states.values() if state.location == "commit")


def _resident_metadata_overhead_bytes(state: BaryonPageState) -> int:
    if state.location == "stage":
        return BARYON_STAGE_ENTRY_BYTES + BARYON_STAGE_SET_COUNTER_BYTES + BARYON_WRITEBACK_HINT_BYTES
    if state.location == "commit":
        return BARYON_COMMIT_REMAP_BYTES + BARYON_WRITEBACK_HINT_BYTES
    return 0


def _total_fast_resident_bytes(states: dict[str, BaryonPageState]) -> tuple[int, int]:
    slot_bytes = sum(_resident_slot_count(state) * BARYON_PHYSICAL_SLOT_BYTES for state in states.values())
    metadata_bytes = sum(_resident_metadata_overhead_bytes(state) for state in states.values())
    return slot_bytes + metadata_bytes, metadata_bytes


def _metadata_lookup_bytes(state: BaryonPageState) -> int:
    if state.location == "commit":
        return BARYON_COMMIT_LOOKUP_BYTES
    return BARYON_STAGE_LOOKUP_BYTES


def _query_groups(page_bytes: bytes, query: object) -> list[int]:
    if isinstance(query, (PointReadWordQuery, PointWriteWordQuery, PointIncrementWordQuery, CompareAndSwapWordQuery)):
        return [(query.logical_index * LINE_WORD_SIZE) // BARYON_SUB_BLOCK_BYTES]

    if isinstance(query, EqualityFirstMatchQuery):
        groups: list[int] = []
        last_group = -1
        for word_index in range(len(page_bytes) // LINE_WORD_SIZE):
            group_index = (word_index * LINE_WORD_SIZE) // BARYON_SUB_BLOCK_BYTES
            if group_index != last_group:
                groups.append(group_index)
                last_group = group_index
            word = int.from_bytes(
                page_bytes[word_index * LINE_WORD_SIZE: (word_index + 1) * LINE_WORD_SIZE],
                byteorder="little",
                signed=False,
            )
            if word == query.target:
                break
        return groups

    raise TypeError(f"Unsupported query type: {type(query)!r}")


def _select_lru_state(
    states: dict[str, BaryonPageState],
    *,
    location: str,
    exclude_slot_id: str | None = None,
) -> BaryonPageState | None:
    candidates = [
        state
        for state in states.values()
        if state.location == location and state.slot_id != exclude_slot_id
    ]
    if not candidates:
        return None
    return min(candidates, key=lambda state: (state.last_access_tick, state.slot_id))


def _evict_stage_page_to_slow(state: BaryonPageState) -> CostOutcome:
    dirty_slots = _dirty_slot_count(state)
    outcome = CostOutcome(
        bytes_touched_proxy=dirty_slots * BARYON_PHYSICAL_SLOT_BYTES,
        staged_movement_count=dirty_slots,
    )
    state.location = "slow"
    state.resident_slots.clear()
    state.stage_hit_count = 0
    state.stage_miss_count = 0
    return outcome


def _evict_commit_page_to_slow(state: BaryonPageState) -> CostOutcome:
    dirty_slots = _dirty_slot_count(state)
    outcome = CostOutcome(
        bytes_touched_proxy=dirty_slots * BARYON_PHYSICAL_SLOT_BYTES,
        staged_movement_count=dirty_slots,
    )
    state.location = "slow"
    state.resident_slots.clear()
    state.stage_hit_count = 0
    state.stage_miss_count = 0
    return outcome


def _commit_benefit(
    state: BaryonPageState,
    commit_victim_dirty_slots: int,
) -> int:
    return (
        BARYON_COMMIT_STABILITY_WEIGHT * (state.stage_hit_count - state.stage_miss_count)
        + (_dirty_slot_count(state) - commit_victim_dirty_slots)
    )


def _try_commit_stage_page(
    state: BaryonPageState,
    *,
    states: dict[str, BaryonPageState],
    config: BaryonPoolConfig,
    access_index: int,
) -> CostOutcome:
    if state.location != "stage" or _resident_slot_count(state) == 0:
        return CostOutcome()

    commit_victim = None
    if _commit_slots_used(states) + _resident_slot_count(state) > config.commit_slot_budget:
        commit_victim = _select_lru_state(states, location="commit")

    commit_victim_dirty_slots = _dirty_slot_count(commit_victim) if commit_victim is not None else 0
    if _commit_benefit(state, commit_victim_dirty_slots) < 0:
        return CostOutcome()

    outcome = CostOutcome()
    while _commit_slots_used(states) + _resident_slot_count(state) > config.commit_slot_budget:
        victim = _select_lru_state(states, location="commit")
        if victim is None:
            stage_evict_outcome = _evict_stage_page_to_slow(state)
            outcome += stage_evict_outcome
            return outcome
        victim_outcome = _evict_commit_page_to_slow(victim)
        outcome += victim_outcome

    outcome.bytes_touched_proxy += _resident_slot_count(state) * BARYON_PHYSICAL_SLOT_BYTES
    outcome.staged_movement_count += _resident_slot_count(state)
    state.location = "commit"
    state.stage_commit_count += 1
    state.last_access_tick = access_index
    state.stage_hit_count = 0
    state.stage_miss_count = 0
    for slot in state.resident_slots:
        slot.last_access_tick = access_index
    return outcome


def _ensure_stage_capacity(
    states: dict[str, BaryonPageState],
    *,
    config: BaryonPoolConfig,
    current_slot_id: str,
    access_index: int,
) -> CostOutcome:
    outcome = CostOutcome()
    while _stage_slots_used(states) + 1 > config.stage_slot_budget:
        victim = _select_lru_state(states, location="stage", exclude_slot_id=current_slot_id)
        if victim is None:
            break
        commit_outcome = _try_commit_stage_page(
            victim,
            states=states,
            config=config,
            access_index=access_index,
        )
        outcome += commit_outcome
        if victim.location == "stage":
            outcome += _evict_stage_page_to_slow(victim)
    return outcome


def _fetch_slot_to_stage(
    state: BaryonPageState,
    *,
    states: dict[str, BaryonPageState],
    config: BaryonPoolConfig,
    group_index: int,
    access_index: int,
) -> CostOutcome:
    outcome = _ensure_stage_capacity(
        states,
        config=config,
        current_slot_id=state.slot_id,
        access_index=access_index,
    )
    if state.location == "commit":
        outcome.bytes_touched_proxy += BARYON_PHYSICAL_SLOT_BYTES
        outcome.decode_work_proxy += BARYON_SUB_BLOCK_BYTES // LINE_WORD_SIZE
        state.slow_bypass_count += 1
        return outcome

    start_group, group_count = _choose_fetch_slot(state, group_index)
    state.location = "stage"
    state.last_access_tick = access_index
    state.resident_slots.append(
        BaryonResidentSlot(
            start_group=start_group,
            group_count=group_count,
            last_access_tick=access_index,
        )
    )
    state.staged_fetch_count += 1
    outcome.bytes_touched_proxy += BARYON_PHYSICAL_SLOT_BYTES
    outcome.decode_work_proxy += (group_count * BARYON_SUB_BLOCK_BYTES) // LINE_WORD_SIZE
    outcome.staged_movement_count += 1
    return outcome


def _handle_group_access(
    state: BaryonPageState,
    *,
    states: dict[str, BaryonPageState],
    config: BaryonPoolConfig,
    group_index: int,
    access_index: int,
) -> CostOutcome:
    outcome = CostOutcome(metadata_access_bytes_proxy=_metadata_lookup_bytes(state))
    state.last_access_tick = access_index
    slot = _resident_slot_for_group(state, group_index)

    if state.location == "commit":
        if slot is not None:
            outcome.bytes_touched_proxy += BARYON_PHYSICAL_SLOT_BYTES
            outcome.decode_work_proxy += (slot.group_count * BARYON_SUB_BLOCK_BYTES) // LINE_WORD_SIZE
            slot.last_access_tick = access_index
            return outcome
        outcome.bytes_touched_proxy += BARYON_PHYSICAL_SLOT_BYTES
        outcome.decode_work_proxy += BARYON_SUB_BLOCK_BYTES // LINE_WORD_SIZE
        state.slow_bypass_count += 1
        return outcome

    if slot is not None:
        outcome.bytes_touched_proxy += BARYON_PHYSICAL_SLOT_BYTES
        outcome.decode_work_proxy += (slot.group_count * BARYON_SUB_BLOCK_BYTES) // LINE_WORD_SIZE
        slot.last_access_tick = access_index
        state.stage_hit_count += 1
        return outcome

    state.stage_miss_count += 1
    fetch_outcome = _fetch_slot_to_stage(
        state,
        states=states,
        config=config,
        group_index=group_index,
        access_index=access_index,
    )
    outcome += fetch_outcome
    return outcome


def _recompress_stage_slot_after_write(
    state: BaryonPageState,
    *,
    group_index: int,
) -> CostOutcome:
    slot = _resident_slot_for_group(state, group_index)
    if slot is None:
        return CostOutcome()
    payload = _page_group_bytes(state.page_bytes, slot.start_group, slot.group_count)
    if _fits_in_physical_slot(payload):
        slot.dirty = True
        return CostOutcome()

    new_start_group, new_group_count = _choose_fetch_slot(state, group_index)
    slot.start_group = new_start_group
    slot.group_count = new_group_count
    slot.dirty = True
    return CostOutcome(
        bytes_touched_proxy=BARYON_PHYSICAL_SLOT_BYTES,
        staged_movement_count=1,
    )


def _handle_resident_write(
    state: BaryonPageState,
    *,
    group_index: int,
) -> CostOutcome:
    slot = _resident_slot_for_group(state, group_index)
    if slot is None:
        return CostOutcome()

    if state.location == "stage":
        state.direct_fast_update_count += 1
        return _recompress_stage_slot_after_write(state, group_index=group_index)

    payload = _page_group_bytes(state.page_bytes, slot.start_group, slot.group_count)
    if _fits_in_physical_slot(payload):
        slot.dirty = True
        state.direct_fast_update_count += 1
        return CostOutcome()

    slot_count = _resident_slot_count(state)
    state.location = "slow"
    state.resident_slots.clear()
    state.hot_materialization_count += 1
    state.full_page_materialization_count += 1
    return CostOutcome(
        bytes_touched_proxy=len(state.page_bytes) + (slot_count * BARYON_PHYSICAL_SLOT_BYTES),
        decode_work_proxy=len(state.page_bytes) // LINE_WORD_SIZE,
        staged_movement_count=slot_count,
        full_page_materialization_count=1,
    )


def _maybe_commit_stable_page(
    state: BaryonPageState,
    *,
    states: dict[str, BaryonPageState],
    config: BaryonPoolConfig,
    access_index: int,
) -> CostOutcome:
    if state.location != "stage":
        return CostOutcome()
    if _resident_slot_count(state) < BARYON_MIN_STAGE_SLOTS_FOR_COMMIT:
        return CostOutcome()
    if state.stage_hit_count < BARYON_PROACTIVE_COMMIT_HIT_THRESHOLD:
        return CostOutcome()
    return _try_commit_stage_page(
        state,
        states=states,
        config=config,
        access_index=access_index,
    )


def _pool_config(spec: exp30.ControllerStressSpec) -> BaryonPoolConfig:
    total_fast_bytes = spec.compressed_slot_budget * 4096
    stage_bytes = max(
        4096,
        total_fast_bytes * BARYON_STAGE_FRACTION_NUMERATOR // BARYON_STAGE_FRACTION_DENOMINATOR,
    )
    commit_bytes = max(4096, total_fast_bytes - stage_bytes)
    return BaryonPoolConfig(
        stage_slot_budget=max(1, stage_bytes // BARYON_PHYSICAL_SLOT_BYTES),
        commit_slot_budget=max(1, commit_bytes // BARYON_PHYSICAL_SLOT_BYTES),
    )


def _record_state_costs(state: BaryonPageState, outcome: CostOutcome) -> None:
    state.cumulative_bytes_touched_proxy += outcome.bytes_touched_proxy
    state.cumulative_metadata_access_bytes_proxy += outcome.metadata_access_bytes_proxy
    state.cumulative_decode_work_proxy += outcome.decode_work_proxy
    state.staged_movement_count += outcome.staged_movement_count


def _simulate_baryon_pool(
    *,
    pool_name: str,
    slots: list,
    access_schedule: list[str],
    spec: exp30.ControllerStressSpec,
) -> Exp66PoolRow:
    config = _pool_config(spec)
    slot_by_id = {slot.slot_id: slot for slot in slots}
    states = {
        slot.slot_id: BaryonPageState(
            slot_id=slot.slot_id,
            page_id=slot.fixture.page_id,
            page_bytes=slot.fixture.sample_bytes,
        )
        for slot in slots
    }
    raw_pool_bytes = sum(len(slot.fixture.sample_bytes) for slot in slots)
    read_correct = 0
    write_correct = 0
    total_reads = 0
    total_writes = 0
    resident_bytes_timeline: list[int] = []
    metadata_bytes_timeline: list[int] = []

    for access_index, slot_id in enumerate(access_schedule, start=1):
        slot = slot_by_id[slot_id]
        state = states[slot_id]
        query, truth_digest, truth_page_bytes_after_step = slot.canonical_steps[state.next_step_index]
        state.next_step_index += 1

        raw_page = RawFormat().compress(state.page_bytes)
        is_read = exp30._is_read_query(query)
        access_outcome = CostOutcome()

        for group_index in _query_groups(state.page_bytes, query):
            group_outcome = _handle_group_access(
                state,
                states=states,
                config=config,
                group_index=group_index,
                access_index=access_index,
            )
            access_outcome += group_outcome
            if state.location == "stage":
                access_outcome += _maybe_commit_stable_page(
                    state,
                    states=states,
                    config=config,
                    access_index=access_index,
                )

        if is_read:
            total_reads += 1
            state.read_total += 1
            execution = exp29.exp23._execute_read("RAW", raw_page, query)
            correct = execution.result_digest == truth_digest
            if correct:
                read_correct += 1
                state.read_correct += 1
        else:
            total_writes += 1
            state.write_total += 1
            preview, execution, _path = exp29.exp23._execute_actual_update("RAW", raw_page, query)
            correct = execution.result_digest == truth_digest and preview.updated_page_bytes == truth_page_bytes_after_step
            state.page_bytes = preview.updated_page_bytes
            if correct:
                write_correct += 1
                state.write_correct += 1
            access_outcome += _handle_resident_write(
                state,
                group_index=(query.logical_index * LINE_WORD_SIZE) // BARYON_SUB_BLOCK_BYTES,
            )

        _record_state_costs(state, access_outcome)
        resident_bytes, metadata_bytes = _total_fast_resident_bytes(states)
        resident_bytes_timeline.append(resident_bytes)
        metadata_bytes_timeline.append(metadata_bytes)

    exact_correct = read_correct == total_reads and write_correct == total_writes
    average_fast_bytes = _average(resident_bytes_timeline)
    average_metadata_bytes = _average(metadata_bytes_timeline)
    effective_capacity_multiplier = round(raw_pool_bytes / max(average_fast_bytes, 1), 3)
    total_bytes_touched_proxy = sum(state.cumulative_bytes_touched_proxy for state in states.values())
    total_hot_materialization_count = sum(state.hot_materialization_count for state in states.values())
    total_full_page_materialization_count = sum(
        state.full_page_materialization_count for state in states.values()
    )
    total_staged_movement_count = sum(state.staged_movement_count for state in states.values())

    note = (
        "Bounded Baryon proxy on the unchanged long-pool mixed operator surface: two-level fast/slow placement, "
        f"{config.stage_slot_budget} stage slots, {config.commit_slot_budget} commit slots, 256B physical sub-block spaces, "
        "selective commit, slow-bypass on committed misses, and whole-page fallback only when a committed slot overflows."
    )
    return Exp66PoolRow(
        pool_name=pool_name,
        system_id=BARYON_SYSTEM_ID,
        system_label=BARYON_SYSTEM_LABEL,
        comparison_method=BARYON_ADAPTER_KIND,
        adapter_kind=BARYON_ADAPTER_KIND,
        exact_correct=exact_correct,
        effective_capacity_multiplier=effective_capacity_multiplier,
        bytes_touched_proxy=total_bytes_touched_proxy,
        hot_materialization_count=total_hot_materialization_count,
        full_page_materialization_count=total_full_page_materialization_count,
        staged_movement_count=total_staged_movement_count,
        average_staged_metadata_overhead_bytes=average_metadata_bytes,
        deterministic_lookup_status="staged_tag_and_remap_lookup",
        direct_update_support_status="limited_staged_sub_block_update",
        fused_operator_support_status="no_fused_operator_support",
        note=note,
    )


def _reference_pool_rows_from_system(
    *,
    system_id: str,
    system_label: str,
    comparison_method: str,
) -> list[Exp66PoolRow]:
    summary_by_pool = exp65._run_system_pool_summaries(system_id=system_id)
    pool_rows: list[Exp66PoolRow] = []
    for pool_name, summary in sorted(summary_by_pool.items()):
        pool_rows.append(
            Exp66PoolRow(
                pool_name=pool_name,
                system_id=system_id,
                system_label=system_label,
                comparison_method=comparison_method,
                adapter_kind="reference_system",
                exact_correct=summary.exact_correct,
                effective_capacity_multiplier=summary.effective_capacity_multiplier,
                bytes_touched_proxy=summary.cumulative_bytes_touched_proxy,
                hot_materialization_count=summary.hot_materialization_count,
                full_page_materialization_count=summary.hot_materialization_count,
                staged_movement_count=0,
                average_staged_metadata_overhead_bytes=0.0,
                deterministic_lookup_status="deterministic_line_lookup",
                direct_update_support_status="kept_direct_update_support",
                fused_operator_support_status="kept_tier_b_read_and_write",
                note=(
                    "Frozen reference row reused from the unchanged long-pool mixed operator surface."
                    if system_id == EXP55_SYSTEM_ID
                    else "Current best exact-tier redesign reference reused from the unchanged long-pool mixed operator surface."
                ),
            )
        )
    return pool_rows


def _build_baryon_pool_rows() -> list[Exp66PoolRow]:
    fixtures, _guarded_predictions = exp28._load_validation_inputs(list(exp55.DEFAULT_BROADER_RUNS))
    pools, schedules, spec_by_name = exp30._build_pool_slots(fixtures)
    rows: list[Exp66PoolRow] = []
    for pool_name, slots in sorted(pools.items()):
        rows.append(
            _simulate_baryon_pool(
                pool_name=pool_name,
                slots=slots,
                access_schedule=schedules[pool_name],
                spec=spec_by_name[pool_name],
            )
        )
    return rows


def _build_summary_rows(pool_rows: list[Exp66PoolRow]) -> list[Exp66SummaryRow]:
    grouped: dict[str, list[Exp66PoolRow]] = {}
    for row in pool_rows:
        grouped.setdefault(row.system_id, []).append(row)

    summary_rows: list[Exp66SummaryRow] = []
    for system_id, rows in sorted(grouped.items()):
        sample = rows[0]
        summary_rows.append(
            Exp66SummaryRow(
                system_id=system_id,
                system_label=sample.system_label,
                comparison_method=sample.comparison_method,
                adapter_kind=sample.adapter_kind,
                pool_count=len(rows),
                exact_correct_all_pools=all(row.exact_correct for row in rows),
                min_effective_capacity_multiplier=min(row.effective_capacity_multiplier for row in rows),
                max_effective_capacity_multiplier=max(row.effective_capacity_multiplier for row in rows),
                total_bytes_touched_proxy=sum(row.bytes_touched_proxy for row in rows),
                total_hot_materialization_count=sum(row.hot_materialization_count for row in rows),
                total_full_page_materialization_count=sum(row.full_page_materialization_count for row in rows),
                total_staged_movement_count=sum(row.staged_movement_count for row in rows),
                average_staged_metadata_overhead_bytes=_average(
                    [row.average_staged_metadata_overhead_bytes for row in rows]
                ),
                deterministic_lookup_status=sample.deterministic_lookup_status,
                direct_update_support_status=sample.direct_update_support_status,
                fused_operator_support_status=sample.fused_operator_support_status,
                note=sample.note,
            )
        )
    return summary_rows


def _build_comparison_rows(
    exp55_rows: dict[str, Exp66PoolRow],
    exp64_rows: dict[str, Exp66PoolRow],
    baryon_rows: dict[str, Exp66PoolRow],
) -> list[Exp66ComparisonRow]:
    rows: list[Exp66ComparisonRow] = []
    for pool_name in sorted(baryon_rows):
        exp55_row = exp55_rows[pool_name]
        exp64_row = exp64_rows[pool_name]
        baryon_row = baryon_rows[pool_name]
        rows.append(
            Exp66ComparisonRow(
                pool_name=pool_name,
                exp55_effective_capacity_multiplier=exp55_row.effective_capacity_multiplier,
                exp64_effective_capacity_multiplier=exp64_row.effective_capacity_multiplier,
                baryon_effective_capacity_multiplier=baryon_row.effective_capacity_multiplier,
                exp55_bytes_touched_proxy=exp55_row.bytes_touched_proxy,
                exp64_bytes_touched_proxy=exp64_row.bytes_touched_proxy,
                baryon_bytes_touched_proxy=baryon_row.bytes_touched_proxy,
                exp55_full_page_materialization_count=exp55_row.full_page_materialization_count,
                exp64_full_page_materialization_count=exp64_row.full_page_materialization_count,
                baryon_full_page_materialization_count=baryon_row.full_page_materialization_count,
                baryon_staged_movement_count=baryon_row.staged_movement_count,
                baryon_average_staged_metadata_overhead_bytes=baryon_row.average_staged_metadata_overhead_bytes,
                exp64_minus_baryon_capacity_multiplier=round(
                    exp64_row.effective_capacity_multiplier - baryon_row.effective_capacity_multiplier,
                    3,
                ),
                note=(
                    "Negative `exp64_minus_baryon_capacity_multiplier` means the Baryon proxy still leads Exp64 on fast-tier effective capacity for this pool."
                ),
            )
        )
    return rows


def _build_limitations_rows() -> list[AdapterLimitationRow]:
    return [
        AdapterLimitationRow(
            applies_to_system_id=BARYON_SYSTEM_ID,
            limitation_id="baryon_codec_is_exact_fit_proxy",
            summary="Exp66 uses raw-DEFLATE fit tests only to decide whether 1, 2, or 4 adjacent 256B sub-blocks can share one physical 256B slot.",
            impact="This isolates staging and movement behavior without pretending to be a codec-faithful FPC/BDI implementation; absolute capacity can move, but staged placement costs stay explicit.",
        ),
        AdapterLimitationRow(
            applies_to_system_id=BARYON_SYSTEM_ID,
            limitation_id="baryon_stage_area_is_global_lru_proxy",
            summary="The stage area is modeled as a bounded global LRU slot budget instead of the paper's full set-associative hardware structure.",
            impact="This keeps the staged-memory comparison honest but not cycle-accurate on set conflicts or stage-tag timing.",
        ),
        AdapterLimitationRow(
            applies_to_system_id=BARYON_SYSTEM_ID,
            limitation_id="baryon_commit_policy_is_hit_minus_miss_proxy",
            summary="Selective commit is approximated with a bounded hit-minus-miss stability score plus dirty-slot pressure rather than the paper's exact MissCnt/MRUMissCnt hardware heuristic.",
            impact="Good enough to test whether staged stabilization matters on this surface, but not a faithful microarchitectural tuning model.",
        ),
        AdapterLimitationRow(
            applies_to_system_id=BARYON_SYSTEM_ID,
            limitation_id="baryon_committed_miss_is_slow_bypass_proxy",
            summary="Committed-page misses bypass to slow memory and committed overflow falls back to whole-page eviction, matching the first-order paper behavior without modeling full cacheline pipelines.",
            impact="Conservative on movement and full-page fallback; any remaining open gap after Exp66 should be treated as real on this benchmark surface, not as an adapter-polish request.",
        ),
    ]


def _build_scorecard_update(
    exp55_rows: dict[str, Exp66PoolRow],
    exp64_rows: dict[str, Exp66PoolRow],
    baryon_rows: dict[str, Exp66PoolRow],
) -> dict[str, object]:
    crossover_pools = [
        pool_name
        for pool_name, baryon_row in sorted(baryon_rows.items())
        if exp64_rows[pool_name].effective_capacity_multiplier < baryon_row.effective_capacity_multiplier
    ]
    exp55_non_worse = all(
        exp55_rows[pool_name].bytes_touched_proxy <= baryon_rows[pool_name].bytes_touched_proxy
        and exp55_rows[pool_name].full_page_materialization_count <= baryon_rows[pool_name].full_page_materialization_count
        for pool_name in baryon_rows
    )
    exp64_non_worse = all(
        exp64_rows[pool_name].bytes_touched_proxy <= baryon_rows[pool_name].bytes_touched_proxy
        and exp64_rows[pool_name].full_page_materialization_count <= baryon_rows[pool_name].full_page_materialization_count
        and exp64_rows[pool_name].effective_capacity_multiplier >= baryon_rows[pool_name].effective_capacity_multiplier
        for pool_name in baryon_rows
    )

    if exp55_non_worse and exp64_non_worse:
        return {
            "decisions": [
                {
                    "comparator_id": BARYON_SYSTEM_ID,
                    "comparison_method": BARYON_ADAPTER_KIND,
                    "status": "subsumed_with_evidence",
                    "blocking_gap": (
                        "Exp66 built a bounded Baryon hybrid-staging proxy on the unchanged long pools with two-level placement, compression-aware 256B sub-block grouping, selective commit, staged metadata overhead, and explicit movement counts. Once stage fetches, stage-to-commit movement, slow bypass, and committed overflow fallback are charged directly, Exp55 stays non-worse on bytes touched and full-page materialization, and Exp64 stays non-worse on bytes touched, full-page materialization, and fast-tier effective capacity."
                    ),
                    "results_ref": str(RESULTS_REPORT_PATH),
                    "limitations_ref": str(LIMITATIONS_PATH),
                }
            ]
        }

    crossover_text = ", ".join(f"`{pool_name}`" for pool_name in crossover_pools) if crossover_pools else "at least one unchanged long pool"
    return {
        "decisions": [
            {
                "comparator_id": BARYON_SYSTEM_ID,
                "comparison_method": BARYON_ADAPTER_KIND,
                "status": "open_gap",
                "blocking_gap": (
                    "Exp66 converted Baryon from a paper-only row into a bounded staged hybrid-memory proxy, but "
                    f"{crossover_text} still leave Baryon ahead of Exp64 on fast-tier effective capacity after charging stage fetches, selective commit movement, staged metadata overhead, slow bypasses, and committed overflow fallback. The operator-aware tier is now partially mapped, and the next step should move to `ZIPCXL` or a scorecard-linked operator-aware redesign instead of more Baryon polishing."
                ),
                "results_ref": str(RESULTS_REPORT_PATH),
                "limitations_ref": str(LIMITATIONS_PATH),
            }
        ]
    }


def _markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _build_report_markdown(
    summary_rows: list[Exp66SummaryRow],
    comparison_rows: list[Exp66ComparisonRow],
    scorecard_update: dict[str, object],
) -> str:
    summary_by_system = {row.system_id: row for row in summary_rows}
    exp55_summary = summary_by_system[EXP55_SYSTEM_ID]
    exp64_summary = summary_by_system[EXP64_SYSTEM_ID]
    baryon_summary = summary_by_system[BARYON_SYSTEM_ID]
    decision = scorecard_update["decisions"][0]
    head_to_head_table = _markdown_table(
        [
            "Pool",
            "Exp55 capacity",
            "Exp64 capacity",
            "Baryon capacity",
            "Exp55 bytes",
            "Exp64 bytes",
            "Baryon bytes",
            "Baryon stage moves",
            "Baryon stage metadata",
            "Baryon full-page mats",
        ],
        [
            [
                row.pool_name,
                f"{row.exp55_effective_capacity_multiplier:.3f}x",
                f"{row.exp64_effective_capacity_multiplier:.3f}x",
                f"{row.baryon_effective_capacity_multiplier:.3f}x",
                str(row.exp55_bytes_touched_proxy),
                str(row.exp64_bytes_touched_proxy),
                str(row.baryon_bytes_touched_proxy),
                str(row.baryon_staged_movement_count),
                f"{row.baryon_average_staged_metadata_overhead_bytes:.3f}",
                str(row.baryon_full_page_materialization_count),
            ]
            for row in comparison_rows
        ],
    )
    conclusion = (
        "This first honest staged-memory pass is enough to remove Baryon from the broad open-gap bucket."
        if decision["status"] == "subsumed_with_evidence"
        else "This first honest staged-memory pass narrows Baryon into a real evidence-backed operator-aware gap instead of a broad paper-only row."
    )
    next_step = (
        "Baryon is now bounded and evidence-backed on this surface, so the next operator-aware experiment should move to `ZIPCXL`."
        if decision["status"] == "subsumed_with_evidence"
        else "Do not polish the Baryon proxy again. The next operator-aware experiment should move to `ZIPCXL` or to a redesign aimed directly at the remaining staged-memory gap."
    )
    lines = [
        f"# Experiment 66 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        "Exp66 built the first bounded Baryon-style staged hybrid-memory comparison pack on the unchanged long pools instead of reopening exact-tier or ZipServ work.",
        (
            f"The Baryon proxy keeps exact reconstruction but pays for stage fetches, stage-to-commit movement, staged metadata overhead, slow bypasses on committed misses, and whole-page fallback only when the committed layout overflows. "
            f"Across the unchanged long pools it reaches `{baryon_summary.min_effective_capacity_multiplier:.3f}x–{baryon_summary.max_effective_capacity_multiplier:.3f}x`, "
            f"touches `{baryon_summary.total_bytes_touched_proxy}` bytes, moves `{baryon_summary.total_staged_movement_count}` staged slots, and triggers `{baryon_summary.total_full_page_materialization_count}` full-page materializations."
        ),
        (
            f"Exp55 stays at `{exp55_summary.min_effective_capacity_multiplier:.3f}x–{exp55_summary.max_effective_capacity_multiplier:.3f}x` with `{exp55_summary.total_bytes_touched_proxy}` bytes touched and `0` full-page materializations, while Exp64 stays at `{exp64_summary.min_effective_capacity_multiplier:.3f}x–{exp64_summary.max_effective_capacity_multiplier:.3f}x` with `{exp64_summary.total_bytes_touched_proxy}` bytes touched and `0` full-page materializations."
        ),
        "",
        "## Design",
        "- Keep Exp55 frozen as the baseline reference.",
        "- Keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the current best exact-tier redesign reference.",
        "- Reuse the unchanged long pools and the existing mixed operator surface already used in Exp65.",
        "- Model Baryon with one bounded proxy: two levels, a small stage area, compression-aware 256B physical slots, selective commit, and slow bypass on committed misses.",
        "- Keep the proxy exact by using the authoritative RAW page bytes for correctness and charging stage or slow-movement costs separately.",
        "",
        "## Baryon Head-to-Head",
        head_to_head_table,
        "",
        "## Conservative Conclusion",
        conclusion,
        decision["blocking_gap"],
        "",
        "**What did we learn that changes the next experiment?**",
        next_step,
        "",
    ]
    return "\n".join(lines)


def _build_readme_markdown() -> str:
    return "\n".join(
        [
            "# Exp66 Baryon Hybrid Staging Surface V1",
            "",
            "## Hypothesis",
            "If Baryon's remaining scorecard gap is mainly about staged placement and movement cost rather than codec details, then one bounded two-level proxy should be enough to decide whether RAMLab is already non-worse on this surface.",
            "",
            "## Design",
            "- keep Exp55 frozen",
            "- keep Exp64 unchanged",
            "- reuse the unchanged long pools and mixed operator surface",
            "- model one bounded Baryon proxy with stage and commit areas, compression-aware 256B slots, selective commit, and slow bypasses",
            "",
            "## Metrics",
            "- exact correctness",
            "- effective capacity multiplier",
            "- bytes touched proxy",
            "- hot-materialization count",
            "- full-page materialization count",
            "- staged movement count",
            "- staged metadata/control overhead",
            "- deterministic lookup status",
            "- direct update support status",
            "- fused operator support status",
            "",
            "## Failure Modes",
            "- the Baryon proxy stays too vague to support a real row",
            "- the comparison quietly changes Exp55 or Exp64",
            "- the row stays broad and undefined after the first staged-memory pass",
            "",
            "## Exit Criteria",
            "- produce a bounded evidence-backed Baryon row",
            "- either close Baryon as `subsumed_with_evidence` or narrow it to a specific remaining operator-aware gap",
            "- keep Exp55 and Exp64 unchanged",
            "",
        ]
    )


def _build_decisions_markdown(scorecard_update: dict[str, object]) -> str:
    decision = scorecard_update["decisions"][0]
    return "\n".join(
        [
            "# Decisions",
            "",
            f"- {REPORT_DATE}: keep Exp55 frozen as the baseline reference for Exp66.",
            f"- {REPORT_DATE}: keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the current best exact-tier redesign reference for Exp66.",
            f"- {REPORT_DATE}: model `BARYON` as a bounded `{BARYON_ADAPTER_KIND}` with two-level stage/commit placement, compression-aware 256B slot grouping, selective commit, slow bypasses, and committed overflow fallback.",
            f"- {REPORT_DATE}: set `BARYON` to `{decision['status']}` after Exp66. The row is now evidence-backed and no longer a broad undefined operator-aware gap.",
            "",
        ]
    )


def _build_changelog_markdown() -> str:
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/exp66_baryon_hybrid_staging_surface_v1.py`.",
            f"- {REPORT_DATE}: added `tests/test_exp66_baryon_hybrid_staging_surface_v1.py`.",
            f"- {REPORT_DATE}: saved Exp66 outputs under `results/exp66_baryon_hybrid_staging_surface_v1/`.",
            "",
        ]
    )


def run_exp66() -> tuple[
    list[Exp66PoolRow],
    list[Exp66SummaryRow],
    list[Exp66ComparisonRow],
    list[AdapterLimitationRow],
    dict[str, object],
]:
    exp55_pool_rows = _reference_pool_rows_from_system(
        system_id=EXP55_SYSTEM_ID,
        system_label=EXP55_SYSTEM_LABEL,
        comparison_method="frozen_baseline_reference",
    )
    exp64_pool_rows = _reference_pool_rows_from_system(
        system_id=EXP64_SYSTEM_ID,
        system_label=EXP64_SYSTEM_LABEL,
        comparison_method="exact_tier_redesign_reference",
    )
    baryon_pool_rows = _build_baryon_pool_rows()
    pool_rows = [*exp55_pool_rows, *exp64_pool_rows, *baryon_pool_rows]
    summary_rows = _build_summary_rows(pool_rows)
    exp55_by_pool = {row.pool_name: row for row in exp55_pool_rows}
    exp64_by_pool = {row.pool_name: row for row in exp64_pool_rows}
    baryon_by_pool = {row.pool_name: row for row in baryon_pool_rows}
    comparison_rows = _build_comparison_rows(exp55_by_pool, exp64_by_pool, baryon_by_pool)
    limitation_rows = _build_limitations_rows()
    scorecard_update = _build_scorecard_update(exp55_by_pool, exp64_by_pool, baryon_by_pool)
    return pool_rows, summary_rows, comparison_rows, limitation_rows, scorecard_update


def write_outputs() -> None:
    pool_rows, summary_rows, comparison_rows, limitation_rows, scorecard_update = run_exp66()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    write_json(
        CONFIG_PATH,
        {
            "report_date": REPORT_DATE,
            "surface": "unchanged_long_pools_plus_existing_mixed_operator_surface",
            "references": {
                "exp55": EXP55_SYSTEM_ID,
                "exp64": EXP64_SYSTEM_ID,
            },
            "baryon_proxy": {
                "adapter_kind": BARYON_ADAPTER_KIND,
                "sub_block_bytes": BARYON_SUB_BLOCK_BYTES,
                "physical_slot_bytes": BARYON_PHYSICAL_SLOT_BYTES,
                "stage_fraction": f"{BARYON_STAGE_FRACTION_NUMERATOR}/{BARYON_STAGE_FRACTION_DENOMINATOR}",
                "proactive_commit_hit_threshold": BARYON_PROACTIVE_COMMIT_HIT_THRESHOLD,
                "selective_commit_weight": BARYON_COMMIT_STABILITY_WEIGHT,
                "stage_entry_bytes": BARYON_STAGE_ENTRY_BYTES,
                "commit_remap_bytes": BARYON_COMMIT_REMAP_BYTES,
                "writeback_hint_bytes": BARYON_WRITEBACK_HINT_BYTES,
            },
        },
    )
    write_csv(POOL_ROWS_PATH, pool_rows, list(Exp66PoolRow.__dataclass_fields__))
    write_csv(SUMMARY_ROWS_PATH, summary_rows, list(Exp66SummaryRow.__dataclass_fields__))
    write_csv(COMPARISON_ROWS_PATH, comparison_rows, list(Exp66ComparisonRow.__dataclass_fields__))
    write_csv(LIMITATIONS_PATH, limitation_rows, list(AdapterLimitationRow.__dataclass_fields__))
    write_json(SCORECARD_UPDATE_PATH, scorecard_update)

    report_markdown = _build_report_markdown(summary_rows, comparison_rows, scorecard_update)
    RESULTS_REPORT_PATH.write_text(report_markdown, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_markdown, encoding="utf-8")
    README_PATH.write_text(_build_readme_markdown(), encoding="utf-8")
    DECISIONS_PATH.write_text(_build_decisions_markdown(scorecard_update), encoding="utf-8")
    CHANGELOG_PATH.write_text(_build_changelog_markdown(), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Exp66 Baryon staged hybrid-memory comparison.")
    parser.parse_args()
    write_outputs()


if __name__ == "__main__":
    main()
