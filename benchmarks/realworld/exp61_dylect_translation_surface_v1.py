from __future__ import annotations

import argparse
import json
import math
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

from simulator.page_formats.raw import RawFormat

from . import controller_deployment_v1 as exp30
from . import exact_tier_head_to_head_v1 as exp57
from . import operator_aware_family_redesign_v2 as exp55
from . import stack_broader_v3 as exp28
from . import tier_b_write_coverage_v1 as exp49
from .common import write_csv, write_json


REPORT_DATE = "2026-03-27"
RESULTS_DIR = Path("results/exp61_dylect_translation_surface_v1")
EXPERIMENT_DIR = Path("experiments/exp61_dylect_translation_surface_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / f"REPORT_{REPORT_DATE}.md"
RESULTS_REPORT_PATH = RESULTS_DIR / "exp61_dylect_translation_surface_v1_report.md"
CONFIG_PATH = RESULTS_DIR / "exp61_dylect_translation_surface_v1_config.json"
POOL_ROWS_PATH = RESULTS_DIR / "exp61_dylect_translation_surface_v1_pool_rows.csv"
SUMMARY_ROWS_PATH = RESULTS_DIR / "exp61_dylect_translation_surface_v1_summary_rows.csv"
LIMITATIONS_PATH = RESULTS_DIR / "exp61_dylect_translation_surface_v1_adapter_limitations.csv"
SCORECARD_UPDATE_PATH = RESULTS_DIR / "exp61_dylect_translation_surface_v1_scorecard_updates.json"

EXP55_SYSTEM_ID = exp57.EXP55_SYSTEM_ID
EXP55_SYSTEM_LABEL = exp57.EXP55_SYSTEM_LABEL
DYLECT_SYSTEM_ID = "DYLECT"
DYLECT_SYSTEM_LABEL = "DyLeCT translation-surface proxy"

DYLECT_TRANSLATION_CACHE_BYTES = 128 * 1024
DYLECT_TRANSLATION_BLOCK_BYTES = 64
DYLECT_LONG_CTE_BYTES = 8
DYLECT_SHORT_CTE_BITS = 2
DYLECT_ACCESS_COUNTER_BITS = 5
DYLECT_SHORT_WAYS = 3
DYLECT_PRE_GATHERED_PAGES_PER_BLOCK = 256
DYLECT_UNIFIED_PAGES_PER_BLOCK = 8
DYLECT_COUNTER_BLOCK_BYTES = 64
DYLECT_PROMOTION_MIN_COUNTER = 2
DYLECT_PROMOTION_MARGIN = 2
DYLECT_ML0 = "ML0"
DYLECT_ML1 = "ML1"
DYLECT_ML2 = "ML2"


@dataclass
class Exp61PoolRow:
    pool_name: str
    system_id: str
    system_label: str
    comparison_method: str
    adapter_kind: str
    exact_correct: bool
    effective_capacity_multiplier: float
    fraction_accesses_served_while_compressed: float
    bytes_touched_proxy: int
    hot_materialization_count: int
    full_page_materialization_count: int
    format_promotion_rate: float
    translation_metadata_overhead_bytes: int
    translation_remap_update_count: int
    deterministic_line_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    normal_read_requires_full_page_materialization: bool
    normal_update_requires_full_page_materialization: bool
    note: str


@dataclass
class Exp61SummaryRow:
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
    max_format_promotion_rate: float
    average_translation_metadata_overhead_bytes: float
    total_translation_remap_update_count: int
    deterministic_line_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class DylectWorkingSetPageState(exp49.WorkingSetPageState):
    page_ordinal: int = 0
    translation_level: str = DYLECT_ML2
    translation_access_counter: int = 0
    translation_update_count: int = 0
    translation_cache_miss_count: int = 0
    translation_metadata_fetch_bytes: int = 0


class DylectTranslationCache:
    def __init__(self, capacity_bytes: int) -> None:
        self.capacity_blocks = max(1, capacity_bytes // DYLECT_TRANSLATION_BLOCK_BYTES)
        self._blocks: OrderedDict[str, None] = OrderedDict()

    def _lookup(self, key: str) -> bool:
        if key not in self._blocks:
            return False
        self._blocks.move_to_end(key)
        return True

    def _insert(self, key: str) -> None:
        if key in self._blocks:
            self._blocks.move_to_end(key)
            return
        self._blocks[key] = None
        if len(self._blocks) > self.capacity_blocks:
            self._blocks.popitem(last=False)

    def access(self, *, page_ordinal: int, translation_level: str) -> int:
        pre_key = f"pre:{page_ordinal // DYLECT_PRE_GATHERED_PAGES_PER_BLOCK}"
        unified_key = f"unified:{page_ordinal // DYLECT_UNIFIED_PAGES_PER_BLOCK}"
        pre_hit = self._lookup(pre_key)
        if translation_level == DYLECT_ML0:
            if pre_hit:
                return 0
            self._insert(pre_key)
            return DYLECT_TRANSLATION_BLOCK_BYTES * 2
        if not pre_hit:
            self._insert(pre_key)
            self._insert(unified_key)
            return DYLECT_TRANSLATION_BLOCK_BYTES * 2
        if self._lookup(unified_key):
            return 0
        self._insert(unified_key)
        return DYLECT_TRANSLATION_BLOCK_BYTES


def _page_size_bytes() -> int:
    return 4096


def _translation_metadata_overhead_bytes(page_count: int) -> int:
    unified = page_count * DYLECT_LONG_CTE_BYTES
    pre_gathered = math.ceil(page_count * DYLECT_SHORT_CTE_BITS / 8)
    access_counters = math.ceil(page_count * DYLECT_ACCESS_COUNTER_BITS / 8)
    return unified + pre_gathered + access_counters


def _translation_update_count(previous_level: str, target_level: str) -> int:
    if previous_level == target_level:
        return 0
    if {previous_level, target_level} == {DYLECT_ML0, DYLECT_ML1}:
        return 2
    if {previous_level, target_level} == {DYLECT_ML1, DYLECT_ML2}:
        return 1
    if {previous_level, target_level} == {DYLECT_ML0, DYLECT_ML2}:
        return 2
    return 1


def _translation_change_outcome(
    state: DylectWorkingSetPageState,
    *,
    target_level: str,
    ml0_members_by_group: dict[int, set[str]],
    group_count: int,
) -> exp49.CostOutcome:
    previous_level = state.translation_level
    if previous_level == target_level:
        return exp49.CostOutcome(False, 0, 0, 0, 0)
    group_id = state.page_ordinal % group_count
    if previous_level == DYLECT_ML0:
        ml0_members_by_group[group_id].discard(state.slot_id)
    if target_level == DYLECT_ML0:
        ml0_members_by_group[group_id].add(state.slot_id)
    state.translation_level = target_level
    update_count = _translation_update_count(previous_level, target_level)
    state.translation_update_count += update_count
    bytes_touched = update_count * DYLECT_TRANSLATION_BLOCK_BYTES
    return exp49.CostOutcome(True, bytes_touched, bytes_touched, 0, 0)


def _build_dylect_initial_state(
    slot,
    *,
    page_ordinal: int,
    guarded_predictions: dict[str, str],
) -> DylectWorkingSetPageState:
    base_state = exp49._build_initial_state(
        slot,
        guarded_predictions=guarded_predictions,
        stack_name=exp57.EXP55_BASELINE_STACK,
    )
    translation_level = DYLECT_ML2 if exp49._backing_is_compressed(base_state) else DYLECT_ML1
    return DylectWorkingSetPageState(
        **base_state.__dict__,
        page_ordinal=page_ordinal,
        translation_level=translation_level,
    )


def _dylect_total_resident_bytes(states: dict[str, DylectWorkingSetPageState]) -> tuple[int, int]:
    raw_bytes = 0
    compressed_bytes = 0
    for state in states.values():
        if exp49._hot_copy_active(state) or not exp49._backing_is_compressed(state):
            raw_bytes += state.raw_size_bytes
        else:
            compressed_bytes += state.backing_page.stats().stored_size
    translation_metadata = _translation_metadata_overhead_bytes(len(states))
    return raw_bytes + compressed_bytes + translation_metadata, translation_metadata


def _translation_lookup_outcome(
    state: DylectWorkingSetPageState,
    *,
    translation_cache: DylectTranslationCache,
) -> exp49.CostOutcome:
    bytes_touched = translation_cache.access(
        page_ordinal=state.page_ordinal,
        translation_level=state.translation_level,
    )
    if bytes_touched:
        state.translation_cache_miss_count += 1
        state.translation_metadata_fetch_bytes += bytes_touched
    return exp49.CostOutcome(True, bytes_touched, bytes_touched, 0, 0)


def _maybe_promote_to_ml0(
    state: DylectWorkingSetPageState,
    *,
    states: dict[str, DylectWorkingSetPageState],
    ml0_members_by_group: dict[int, set[str]],
    group_count: int,
) -> exp49.CostOutcome:
    if not exp49._hot_copy_active(state):
        return exp49.CostOutcome(False, 0, 0, 0, 0)
    if state.translation_level == DYLECT_ML0:
        return exp49.CostOutcome(False, 0, 0, 0, 0)
    if state.translation_access_counter < DYLECT_PROMOTION_MIN_COUNTER:
        return exp49.CostOutcome(False, 0, 0, 0, 0)

    group_id = state.page_ordinal % group_count
    members = ml0_members_by_group[group_id]
    total_bytes = DYLECT_COUNTER_BLOCK_BYTES
    total_meta = DYLECT_COUNTER_BLOCK_BYTES

    if len(members) < DYLECT_SHORT_WAYS:
        transition = _translation_change_outcome(
            state,
            target_level=DYLECT_ML0,
            ml0_members_by_group=ml0_members_by_group,
            group_count=group_count,
        )
        total_bytes += transition.bytes_touched_proxy
        total_meta += transition.metadata_access_bytes_proxy
        return exp49.CostOutcome(True, total_bytes, total_meta, 0, 0)

    coldest_slot_id = min(
        members,
        key=lambda slot_id: (
            states[slot_id].translation_access_counter,
            states[slot_id].last_access_tick,
            slot_id,
        ),
    )
    coldest = states[coldest_slot_id]
    if state.translation_access_counter < coldest.translation_access_counter + DYLECT_PROMOTION_MARGIN:
        return exp49.CostOutcome(False, total_bytes, total_meta, 0, 0)

    demote = _translation_change_outcome(
        coldest,
        target_level=DYLECT_ML1,
        ml0_members_by_group=ml0_members_by_group,
        group_count=group_count,
    )
    exp49._record_costs(coldest, demote)
    promote = _translation_change_outcome(
        state,
        target_level=DYLECT_ML0,
        ml0_members_by_group=ml0_members_by_group,
        group_count=group_count,
    )
    total_bytes += demote.bytes_touched_proxy + promote.bytes_touched_proxy
    total_meta += demote.metadata_access_bytes_proxy + promote.metadata_access_bytes_proxy
    return exp49.CostOutcome(True, total_bytes, total_meta, 0, 0)


def _dylect_demote_hot_copy(
    state: DylectWorkingSetPageState,
    *,
    ml0_members_by_group: dict[int, set[str]],
    group_count: int,
    reason: str,
    access_index: int,
) -> exp49.CostOutcome:
    if not exp49._hot_copy_active(state):
        return exp49.CostOutcome(False, 0, 0, 0, 0)

    if reason == "hot_window_eviction":
        state.controller_eviction_count += 1
        if state.first_controller_eviction_access == 0:
            state.first_controller_eviction_access = access_index

    current_bytes = state.hot_page.decompress()
    bytes_touched = 0
    metadata_bytes = 0
    decode_work = 0
    write_amp = 0

    target_level = DYLECT_ML1
    if state.hot_dirty:
        state.demotion_attempt_count += 1
        if state.routed_format_name != "RAW":
            next_format, next_page, started_compressed, _note = exp30.exp29._compress_underlying_format(
                state.routed_format_name,
                current_bytes,
            )
            if started_compressed and next_format != "RAW":
                state.backing_format = next_format
                state.backing_page = next_page
                state.successful_demotion_recompress_count += 1
                state.ever_backed_compressed = True
                target_level = DYLECT_ML2
                bytes_touched += len(current_bytes) + next_page.stats().stored_size
                metadata_bytes += next_page.stats().metadata_bytes
                decode_work += len(current_bytes) // exp57.LINE_WORD_SIZE
                write_amp += next_page.stats().stored_size
            else:
                state.backing_format = "RAW"
                state.backing_page = RawFormat().compress(current_bytes)
                state.raw_transition_count += 1
                target_level = DYLECT_ML1
                bytes_touched += len(current_bytes)
                decode_work += len(current_bytes) // exp57.LINE_WORD_SIZE
                if state.first_format_promotion_access == 0:
                    state.first_format_promotion_access = access_index
                state.format_promotion_count += 1
        else:
            state.backing_format = "RAW"
            state.backing_page = RawFormat().compress(current_bytes)
            target_level = DYLECT_ML1
    else:
        target_level = DYLECT_ML2 if exp49._backing_is_compressed(state) else DYLECT_ML1

    transition = _translation_change_outcome(
        state,
        target_level=target_level,
        ml0_members_by_group=ml0_members_by_group,
        group_count=group_count,
    )
    bytes_touched += transition.bytes_touched_proxy
    metadata_bytes += transition.metadata_access_bytes_proxy

    exp49._finalize_hot_streak(state)
    state.hot_page = None
    state.hot_dirty = False
    state.hot_last_access_tick = -1
    return exp49.CostOutcome(True, bytes_touched, metadata_bytes, decode_work, write_amp)


def _dylect_enforce_hot_window_budget(
    states: dict[str, DylectWorkingSetPageState],
    *,
    ml0_members_by_group: dict[int, set[str]],
    group_count: int,
    hot_window_budget: int,
    current_slot_id: str,
    access_index: int,
) -> exp49.CostOutcome:
    total_bytes = 0
    total_meta = 0
    total_decode = 0
    total_write_amp = 0
    while sum(1 for state in states.values() if exp49._hot_copy_active(state)) > hot_window_budget:
        candidate_ids = [
            slot_id
            for slot_id, state in states.items()
            if slot_id != current_slot_id and exp49._hot_copy_active(state)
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
        outcome = _dylect_demote_hot_copy(
            states[evict_slot_id],
            ml0_members_by_group=ml0_members_by_group,
            group_count=group_count,
            reason="hot_window_eviction",
            access_index=access_index,
        )
        exp49._record_costs(states[evict_slot_id], outcome)
        total_bytes += outcome.bytes_touched_proxy
        total_meta += outcome.metadata_access_bytes_proxy
        total_decode += outcome.decode_work_proxy
        total_write_amp += outcome.write_amplification_proxy
    return exp49.CostOutcome(True, total_bytes, total_meta, total_decode, total_write_amp)


def _simulate_dylect_pool(
    *,
    pool_name: str,
    slots: list,
    access_schedule: list[str],
    hot_window_budget: int,
    guarded_predictions: dict[str, str],
) -> Exp61PoolRow:
    ordered_slots = sorted(slots, key=lambda slot: slot.slot_id)
    slot_by_id = {slot.slot_id: slot for slot in ordered_slots}
    states = {
        slot.slot_id: _build_dylect_initial_state(
            slot,
            page_ordinal=index,
            guarded_predictions=guarded_predictions,
        )
        for index, slot in enumerate(ordered_slots)
    }
    group_count = max(1, math.ceil(len(states) / DYLECT_SHORT_WAYS))
    ml0_members_by_group: dict[int, set[str]] = {group_id: set() for group_id in range(group_count)}
    translation_cache = DylectTranslationCache(DYLECT_TRANSLATION_CACHE_BYTES)

    raw_pool_bytes = sum(len(slot.fixture.sample_bytes) for slot in ordered_slots)
    total_reads = 0
    total_writes = 0
    read_correct = 0
    write_correct = 0
    cumulative_bytes = 0
    resident_bytes_timeline: list[int] = []

    for access_index, slot_id in enumerate(access_schedule, start=1):
        slot = slot_by_id[slot_id]
        state = states[slot_id]
        query, truth_digest, truth_page_bytes_after_step = slot.canonical_steps[state.next_step_index]
        state.next_step_index += 1
        state.translation_access_counter = min(
            (1 << DYLECT_ACCESS_COUNTER_BITS) - 1,
            state.translation_access_counter + 1,
        )

        translation_outcome = _translation_lookup_outcome(
            state,
            translation_cache=translation_cache,
        )
        exp49._record_costs(state, translation_outcome)
        cumulative_bytes += translation_outcome.bytes_touched_proxy

        is_read = exp30._is_read_query(query)
        if exp49._hot_copy_active(state):
            current_format = "RAW"
            current_page = state.hot_page
            served_from = "hot_window"
        elif exp49._backing_is_compressed(state):
            materialize_outcome = exp49._materialize_hot_copy(state)
            exp49._record_costs(state, materialize_outcome)
            cumulative_bytes += materialize_outcome.bytes_touched_proxy
            transition = _translation_change_outcome(
                state,
                target_level=DYLECT_ML1,
                ml0_members_by_group=ml0_members_by_group,
                group_count=group_count,
            )
            exp49._record_costs(state, transition)
            cumulative_bytes += transition.bytes_touched_proxy
            current_format = "RAW"
            current_page = state.hot_page
            served_from = "hot_window"
        else:
            state.translation_level = DYLECT_ML1
            current_format = "RAW"
            current_page = state.backing_page
            served_from = "raw_backing"

        if is_read:
            total_reads += 1
            state.read_total += 1
            execution, _used_tier_b = exp49._execute_read_with_tier_b(current_format, current_page, query)
            correct = execution.result_digest == truth_digest
            if correct:
                read_correct += 1
                state.read_correct += 1
        else:
            total_writes += 1
            state.write_total += 1
            preview, execution, _path = exp30.exp29.exp23._execute_actual_update(current_format, current_page, query)
            correct = execution.result_digest == truth_digest and preview.updated_page_bytes == truth_page_bytes_after_step
            if correct:
                write_correct += 1
                state.write_correct += 1
            if served_from == "hot_window":
                state.hot_dirty = True

        state.last_access_tick = access_index
        cumulative_bytes += execution.bytes_touched_proxy
        state.cumulative_bytes_touched_proxy += execution.bytes_touched_proxy
        state.cumulative_metadata_access_bytes_proxy += execution.metadata_access_bytes_proxy
        state.cumulative_decode_work_proxy += execution.decode_work_proxy
        state.cumulative_write_amplification_proxy += execution.write_amplification_proxy if not is_read else 0

        if served_from == "hot_window":
            state.hot_access_count += 1
            state.current_hot_streak_length += 1
            state.hot_last_access_tick = access_index
            if not is_read:
                state.hot_write_count += 1

        promotion = _maybe_promote_to_ml0(
            state,
            states=states,
            ml0_members_by_group=ml0_members_by_group,
            group_count=group_count,
        )
        exp49._record_costs(state, promotion)
        cumulative_bytes += promotion.bytes_touched_proxy

        eviction = _dylect_enforce_hot_window_budget(
            states,
            ml0_members_by_group=ml0_members_by_group,
            group_count=group_count,
            hot_window_budget=hot_window_budget,
            current_slot_id=slot_id,
            access_index=access_index,
        )
        cumulative_bytes += eviction.bytes_touched_proxy

        resident_bytes, _translation_metadata = _dylect_total_resident_bytes(states)
        resident_bytes_timeline.append(resident_bytes)

    for state in states.values():
        exp49._finalize_hot_streak(state)

    translation_metadata = _translation_metadata_overhead_bytes(len(states))
    translation_updates = sum(state.translation_update_count for state in states.values())
    translation_cache_misses = sum(state.translation_cache_miss_count for state in states.values())
    effective_capacity_multiplier = round(raw_pool_bytes / max(exp49._average(resident_bytes_timeline), 1.0), 3)
    hot_materializations = sum(state.hot_materialization_count for state in states.values())
    note = (
        "Bounded DyLeCT translation proxy: frozen Exp55 exact compressed backing, "
        f"{DYLECT_LONG_CTE_BYTES}B long CTEs, {DYLECT_SHORT_CTE_BITS}-bit pre-gathered short CTEs, "
        f"{DYLECT_ACCESS_COUNTER_BITS}-bit access counters, {DYLECT_TRANSLATION_CACHE_BYTES // 1024}KB unified CTE cache, "
        f"{translation_metadata}B translation metadata, {translation_updates} translation updates, "
        f"{translation_cache_misses} translation-cache misses."
    )
    return Exp61PoolRow(
        pool_name=pool_name,
        system_id=DYLECT_SYSTEM_ID,
        system_label=DYLECT_SYSTEM_LABEL,
        comparison_method="proxy_adapter",
        adapter_kind="exact_tier_adapter",
        exact_correct=read_correct == total_reads and write_correct == total_writes,
        effective_capacity_multiplier=effective_capacity_multiplier,
        fraction_accesses_served_while_compressed=0.0,
        bytes_touched_proxy=cumulative_bytes,
        hot_materialization_count=hot_materializations,
        full_page_materialization_count=hot_materializations,
        format_promotion_rate=exp49._round_fraction(
            sum(state.format_promotion_count for state in states.values()),
            max(total_writes, 1),
        ),
        translation_metadata_overhead_bytes=translation_metadata,
        translation_remap_update_count=translation_updates,
        deterministic_line_lookup_status="no",
        direct_update_support_status="no",
        fused_operator_support_status="no",
        normal_read_requires_full_page_materialization=True,
        normal_update_requires_full_page_materialization=True,
        note=note,
    )


def _build_baseline_pool_rows() -> list[Exp61PoolRow]:
    baseline_rows = exp57._build_baseline_pool_rows()
    return [
        Exp61PoolRow(
            pool_name=row.pool_name,
            system_id=row.system_id,
            system_label=row.system_label,
            comparison_method=row.comparison_method,
            adapter_kind=row.adapter_kind,
            exact_correct=row.exact_correct,
            effective_capacity_multiplier=row.effective_capacity_multiplier,
            fraction_accesses_served_while_compressed=row.fraction_accesses_served_while_compressed,
            bytes_touched_proxy=row.bytes_touched_proxy,
            hot_materialization_count=row.hot_materialization_count,
            full_page_materialization_count=row.full_page_materialization_count,
            format_promotion_rate=row.format_promotion_rate,
            translation_metadata_overhead_bytes=0,
            translation_remap_update_count=0,
            deterministic_line_lookup_status=row.deterministic_line_lookup_status,
            direct_update_support_status=row.direct_update_support_status,
            fused_operator_support_status=row.fused_operator_support_status,
            normal_read_requires_full_page_materialization=row.normal_read_requires_full_page_materialization,
            normal_update_requires_full_page_materialization=row.normal_update_requires_full_page_materialization,
            note=row.note,
        )
        for row in baseline_rows
    ]


def _build_summary_rows(pool_rows: list[Exp61PoolRow]) -> list[Exp61SummaryRow]:
    grouped: dict[str, list[Exp61PoolRow]] = {}
    for row in pool_rows:
        grouped.setdefault(row.system_id, []).append(row)
    summary_rows: list[Exp61SummaryRow] = []
    for system_id, rows in sorted(grouped.items()):
        sample = rows[0]
        average_translation_metadata = round(
            sum(row.translation_metadata_overhead_bytes for row in rows) / len(rows),
            3,
        )
        total_translation_updates = sum(row.translation_remap_update_count for row in rows)
        note = sample.note
        if system_id == DYLECT_SYSTEM_ID:
            note = (
                "Bounded DyLeCT translation proxy summary: frozen Exp55 exact compressed backing, "
                f"average translation metadata {average_translation_metadata:.3f}B, "
                f"total translation updates {total_translation_updates}."
            )
        summary_rows.append(
            Exp61SummaryRow(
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
                max_format_promotion_rate=max(row.format_promotion_rate for row in rows),
                average_translation_metadata_overhead_bytes=average_translation_metadata,
                total_translation_remap_update_count=total_translation_updates,
                deterministic_line_lookup_status=sample.deterministic_line_lookup_status,
                direct_update_support_status=sample.direct_update_support_status,
                fused_operator_support_status=sample.fused_operator_support_status,
                note=note,
            )
        )
    return summary_rows


def _decision_from_pool_rows(
    baseline_rows: list[Exp61PoolRow],
    comparator_rows: list[Exp61PoolRow],
) -> dict[str, str]:
    baseline_by_pool = {row.pool_name: row for row in baseline_rows}
    comparator_by_pool = {row.pool_name: row for row in comparator_rows}
    shared_pools = sorted(set(baseline_by_pool) & set(comparator_by_pool))
    capacity_non_worse = all(
        baseline_by_pool[pool].effective_capacity_multiplier
        >= comparator_by_pool[pool].effective_capacity_multiplier
        for pool in shared_pools
    )
    bytes_non_worse = all(
        baseline_by_pool[pool].bytes_touched_proxy
        <= comparator_by_pool[pool].bytes_touched_proxy
        for pool in shared_pools
    )
    hot_non_worse = all(
        baseline_by_pool[pool].hot_materialization_count
        <= comparator_by_pool[pool].hot_materialization_count
        for pool in shared_pools
    )
    promotion_non_worse = all(
        baseline_by_pool[pool].format_promotion_rate
        <= comparator_by_pool[pool].format_promotion_rate
        for pool in shared_pools
    )
    crossover_pools = [
        pool
        for pool in shared_pools
        if baseline_by_pool[pool].effective_capacity_multiplier
        < comparator_by_pool[pool].effective_capacity_multiplier
    ]
    if capacity_non_worse and bytes_non_worse and hot_non_worse and promotion_non_worse:
        return {
            "comparator_id": DYLECT_SYSTEM_ID,
            "comparison_method": "proxy_adapter",
            "status": "subsumed_with_evidence",
            "blocking_gap": (
                "Exp61 added a bounded DyLeCT translation-surface proxy with an 8B unified CTE per page, a 2-bit pre-gathered short-CTE table, 5-bit access counters, a 128KB single CTE cache, and explicit ML0/ML1/ML2 translation-update counting. On the unchanged long pools, Exp55 stays non-worse on effective capacity, bytes touched, hot materialization, and promotion rate, so DyLeCT closes as evidence-backed subsumption."
            ),
        }
    crossover_text = ", ".join(f"`{pool}`" for pool in crossover_pools) if crossover_pools else "at least one unchanged long pool"
    return {
        "comparator_id": DYLECT_SYSTEM_ID,
        "comparison_method": "proxy_adapter",
        "status": "open_gap",
        "blocking_gap": (
            f"Exp61 converted DyLeCT from a paper-only row into a bounded translation-surface proxy, but {crossover_text} still leaves DyLeCT ahead of Exp55 on effective capacity after charging translation metadata, pre-gathered lookup behavior, translation-cache misses, and ML0/ML1/ML2 remap updates. The remaining DyLeCT gap is now a real exact-tier system gap on this benchmark surface, not just a missing literature row."
        ),
    }


def _build_limitations() -> list[exp57.AdapterLimitationRow]:
    return [
        exp57.AdapterLimitationRow(
            comparator_id=DYLECT_SYSTEM_ID,
            comparison_method="proxy_adapter",
            limitation_id="dylect_underlying_codec_is_neutral_proxy",
            description=(
                "Exp61 reuses the frozen Exp55 exact compressed backing only to isolate DyLeCT's translation-layer costs; it does not implement TMCC's codec or its exact compression ratio."
            ),
            likely_impact_on_results="Absolute capacity can move up or down, but the translation metadata footprint, cache reach, and remap costs are charged directly instead of being hidden inside codec choice.",
        ),
        exp57.AdapterLimitationRow(
            comparator_id=DYLECT_SYSTEM_ID,
            comparison_method="proxy_adapter",
            limitation_id="dylect_cte_cache_is_flat_lru_proxy",
            description=(
                "The 128KB DyLeCT CTE cache is modeled as a flat 64B-block LRU over pre-gathered and unified translation blocks, not as a cycle-accurate controller cache."
            ),
            likely_impact_on_results="Good enough for first-order translation reach and metadata traffic, but not a cycle-level latency model.",
        ),
        exp57.AdapterLimitationRow(
            comparator_id=DYLECT_SYSTEM_ID,
            comparison_method="proxy_adapter",
            limitation_id="dylect_ml0_promotion_is_bounded_heuristic",
            description=(
                "The ML1-to-ML0 policy uses a bounded 5-bit counter threshold and a 3-way page-group model rather than the paper's exact sampled promotion algorithm."
            ),
            likely_impact_on_results="Can move the exact ML0 hit rate slightly, but keeps short-translation conflicts and translation-update pressure explicit.",
        ),
    ]


def _build_report_text(
    pool_rows: list[Exp61PoolRow],
    summary_rows: list[Exp61SummaryRow],
    decision_row: dict[str, str],
    limitation_rows: list[exp57.AdapterLimitationRow],
) -> str:
    pool_map = {(row.pool_name, row.system_id): row for row in pool_rows}
    baseline = next(row for row in summary_rows if row.system_id == EXP55_SYSTEM_ID)
    dylect = next(row for row in summary_rows if row.system_id == DYLECT_SYSTEM_ID)
    lines = [
        f"# Experiment 61 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        "Exp61 keeps Exp55 frozen and turns DyLeCT from a paper-only exact-tier row into the first bounded translation-surface proxy on the unchanged long pools.",
        "The proxy isolates DyLeCT where it matters for this scorecard row: unified and pre-gathered translation metadata, translation-cache reach, ML0/ML1/ML2 remap behavior, and the full-page materialization cost of page-granular compressed memory.",
        "",
        "## Hypothesis",
        "If DyLeCT's remaining gap is mainly about compressed-memory translation rather than a missing codec detail, then a bounded translation-surface proxy should be enough to decide whether Exp55 is still non-worse on the unchanged long pools.",
        "",
        "## Bounded DyLeCT Model",
        "- keep Exp55 frozen",
        "- reuse the frozen Exp55 exact compressed backing only to isolate translation-layer costs instead of introducing another codec variable",
        "- charge one 8B unified CTE per page, one 2-bit pre-gathered short CTE per page, and one 5-bit access counter per page",
        "- model a 128KB single CTE cache over 64B pre-gathered and unified translation blocks",
        "- model ML0 short-translation placement as a bounded 3-way page-group policy with explicit promotion and demotion updates",
        "- materialize compressed pages to RAW on access, then count ML0/ML1/ML2 translation updates when the page changes level",
        "",
        "## Head-To-Head Table",
    ]
    for pool_name in sorted({row.pool_name for row in pool_rows}):
        baseline_row = pool_map[(pool_name, EXP55_SYSTEM_ID)]
        dylect_row = pool_map[(pool_name, DYLECT_SYSTEM_ID)]
        lines.append(
            f"- `{pool_name}`: Exp55 `{baseline_row.effective_capacity_multiplier:.3f}x` / `{baseline_row.bytes_touched_proxy}` bytes / `{baseline_row.hot_materialization_count}` hot-materializations; DYLECT `{dylect_row.effective_capacity_multiplier:.3f}x` / `{dylect_row.bytes_touched_proxy}` / `{dylect_row.hot_materialization_count}` / translation-metadata `{dylect_row.translation_metadata_overhead_bytes}`B / translation-updates `{dylect_row.translation_remap_update_count}`."
        )
    lines.extend(
        [
            "",
            "## Required Metrics",
            f"- `EXP55` / exact `{baseline.exact_correct_all_pools}` / capacity `{baseline.min_effective_capacity_multiplier:.3f}x` to `{baseline.max_effective_capacity_multiplier:.3f}x` / bytes `{baseline.total_bytes_touched_proxy}` / hot-materializations `{baseline.total_hot_materialization_count}` / translation-metadata `0B` / translation-updates `0` / direct-update `{baseline.direct_update_support_status}` / fused-operators `{baseline.fused_operator_support_status}` / deterministic lookup `{baseline.deterministic_line_lookup_status}`.",
            f"- `DYLECT` / exact `{dylect.exact_correct_all_pools}` / capacity `{dylect.min_effective_capacity_multiplier:.3f}x` to `{dylect.max_effective_capacity_multiplier:.3f}x` / bytes `{dylect.total_bytes_touched_proxy}` / hot-materializations `{dylect.total_hot_materialization_count}` / average translation-metadata `{dylect.average_translation_metadata_overhead_bytes:.3f}B` / translation-updates `{dylect.total_translation_remap_update_count}` / direct-update `{dylect.direct_update_support_status}` / fused-operators `{dylect.fused_operator_support_status}` / deterministic lookup `{dylect.deterministic_line_lookup_status}`.",
            "",
            "## Adapter Limitations",
        ]
    )
    for row in limitation_rows:
        lines.append(f"- `{row.limitation_id}`: {row.description} Impact: {row.likely_impact_on_results}")
    lines.extend(
        [
            "",
            "## Scorecard Movement",
            f"- `DYLECT`: `{decision_row['status']}` — {decision_row['blocking_gap']}",
            "",
            "## Conservative Conclusion",
        ]
    )
    if decision_row["status"] == "open_gap":
        lines.append(
            "This first honest translation-surface pass is enough to say the remaining DyLeCT issue is a real exact-tier system gap on this benchmark surface. It should not get another adapter-polish pass."
        )
    else:
        lines.append(
            "This first honest translation-surface pass was enough to close DyLeCT. Once its translation tables, CTE-cache behavior, and ML0/ML1/ML2 update costs are charged directly, Exp55 remains non-worse on the unchanged long pools."
        )
    lines.extend(
        [
            "",
            "**What did we learn that changes the next experiment?**",
            (
                "Stop polishing literature adapters. The exact tier is now mapped into closed rows plus the real remaining DMU system gap, so the next step should target a redesign against DMU or move to the operator-aware scorecard."
                if decision_row["status"] == "subsumed_with_evidence"
                else "Stop polishing literature adapters. The exact tier is now fully mapped into closed rows plus real remaining system gaps (`DMU`, `DYLECT`), so the next step should target a redesign rather than another comparator-fidelity pass."
            ),
            "",
        ]
    )
    return "\n".join(lines)


def _build_readme_text() -> str:
    return "\n".join(
        [
            "# Exp61 DyLeCT Translation Surface V1",
            "",
            "## Goal",
            "Turn the broad DyLeCT paper-only row into an evidence-backed exact-tier comparison without changing Exp55.",
            "",
            "## Design",
            "- keep Exp55 frozen",
            "- model DyLeCT's translation layer, not a full MMU",
            "- charge unified and pre-gathered translation metadata, a bounded CTE cache, and ML0/ML1/ML2 remap updates",
            "- rerun the unchanged long pools on the same benchmark surface",
            "",
            "## Metrics",
            "- exact correctness",
            "- effective capacity multiplier",
            "- bytes touched proxy",
            "- hot-materialization count",
            "- format promotion rate",
            "- translation metadata overhead",
            "- translation remap or update count",
            "- deterministic lookup status",
            "- direct update support status",
            "- fused operator support status",
            "",
            "## Exit Criteria",
            "- DyLeCT ends as `subsumed_with_evidence` or a narrow real `open_gap`",
            "- no hidden change to Exp55",
            "- the DyLeCT row is no longer a broad paper-only gap",
            "",
            "**What did we learn that changes the next experiment?**",
            "",
        ]
    ) + "\n"


def _build_decisions_text(decision_row: dict[str, str]) -> str:
    return "\n".join(
        [
            "# Decisions",
            "",
            f"- {REPORT_DATE}: keep Exp55 frozen and resolve the DyLeCT scorecard row on the unchanged long pools.",
            f"- {REPORT_DATE}: classify the DyLeCT comparison path as a `proxy_adapter` because this experiment isolates translation-layer effects instead of building a full MMU or TMCC implementation.",
            f"- {REPORT_DATE}: treat DyLeCT as `{decision_row['status']}` after the first bounded translation-surface pass.",
            "",
        ]
    ) + "\n"


def _build_changelog_text(decision_row: dict[str, str]) -> str:
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/exp61_dylect_translation_surface_v1.py`.",
            f"- {REPORT_DATE}: added Exp61 machine-readable rows under `{RESULTS_DIR}`.",
            f"- {REPORT_DATE}: refreshed the `DYLECT` scorecard row to `{decision_row['status']}` after the bounded translation-surface pass.",
            "",
        ]
    ) + "\n"


def run_exp61_dylect_translation_surface_v1(
    runs: list[str | Path],
) -> tuple[list[Exp61PoolRow], list[Exp61SummaryRow], dict[str, str], list[exp57.AdapterLimitationRow]]:
    baseline_pool_rows = _build_baseline_pool_rows()
    fixtures, guarded_predictions = exp28._load_validation_inputs(runs)
    pools, schedules, spec_by_name = exp30._build_pool_slots(fixtures)
    comparator_rows: list[Exp61PoolRow] = []
    for pool_name, slots in sorted(pools.items()):
        spec = spec_by_name[pool_name]
        comparator_rows.append(
            _simulate_dylect_pool(
                pool_name=pool_name,
                slots=slots,
                access_schedule=schedules[pool_name],
                hot_window_budget=exp49._derive_hot_window_budget(spec.compressed_slot_budget),
                guarded_predictions=guarded_predictions,
            )
        )
    pool_rows = [*baseline_pool_rows, *comparator_rows]
    summary_rows = _build_summary_rows(pool_rows)
    limitations = _build_limitations()
    decision_row = _decision_from_pool_rows(baseline_pool_rows, comparator_rows)
    return pool_rows, summary_rows, decision_row, limitations


def write_outputs(
    pool_rows: list[Exp61PoolRow],
    summary_rows: list[Exp61SummaryRow],
    decision_row: dict[str, str],
    limitation_rows: list[exp57.AdapterLimitationRow],
    runs: list[str | Path],
) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    report_text = _build_report_text(pool_rows, summary_rows, decision_row, limitation_rows)
    RESULTS_REPORT_PATH.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    (EXPERIMENT_DIR / "README.md").write_text(_build_readme_text(), encoding="utf-8")
    (EXPERIMENT_DIR / "DECISIONS.md").write_text(_build_decisions_text(decision_row), encoding="utf-8")
    (EXPERIMENT_DIR / "CHANGELOG.md").write_text(_build_changelog_text(decision_row), encoding="utf-8")
    write_csv(POOL_ROWS_PATH, pool_rows, list(Exp61PoolRow.__dataclass_fields__))
    write_csv(SUMMARY_ROWS_PATH, summary_rows, list(Exp61SummaryRow.__dataclass_fields__))
    write_csv(LIMITATIONS_PATH, limitation_rows, list(exp57.AdapterLimitationRow.__dataclass_fields__))
    write_json(
        CONFIG_PATH,
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "frozen_exp55_commit": exp57.EXP55_FROZEN_BASELINE_COMMIT,
            "frozen_exp55_stack": exp57.EXP55_BASELINE_STACK,
            "comparators": [
                {
                    "comparator_id": DYLECT_SYSTEM_ID,
                    "comparison_method": "proxy_adapter",
                    "underlying_stack": exp57.EXP55_BASELINE_STACK,
                    "translation_cache_bytes": DYLECT_TRANSLATION_CACHE_BYTES,
                    "translation_block_bytes": DYLECT_TRANSLATION_BLOCK_BYTES,
                    "long_cte_bytes": DYLECT_LONG_CTE_BYTES,
                    "short_cte_bits": DYLECT_SHORT_CTE_BITS,
                    "access_counter_bits": DYLECT_ACCESS_COUNTER_BITS,
                    "short_translation_ways": DYLECT_SHORT_WAYS,
                }
            ],
        },
    )
    SCORECARD_UPDATE_PATH.write_text(
        json.dumps(
            {
                "decisions": [
                    {
                        **decision_row,
                        "results_ref": str(RESULTS_REPORT_PATH),
                        "limitations_ref": str(LIMITATIONS_PATH),
                    }
                ]
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Exp61 DyLeCT translation surface v1.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        help="Real-world trace run directory or run id. Can be specified multiple times.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(exp55.DEFAULT_BROADER_RUNS)
    pool_rows, summary_rows, decision_row, limitation_rows = run_exp61_dylect_translation_surface_v1(runs)
    write_outputs(pool_rows, summary_rows, decision_row, limitation_rows, runs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
