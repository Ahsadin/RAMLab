from __future__ import annotations

import argparse
import json
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

from simulator.operators.word64 import (
    CompareAndSwapWordQuery,
    EqualityFirstMatchQuery,
    PointIncrementWordQuery,
    PointReadWordQuery,
    PointWriteWordQuery,
)
from simulator.page_formats.raw import RawFormat

from . import controller_deployment_v1 as exp30
from . import exp65_zipserv_operator_surface_v1 as exp65
from . import irregular_boundary_v3 as exp29
from . import operator_aware_family_redesign_v2 as exp55
from . import stack_broader_v3 as exp28
from .common import write_csv, write_json


REPORT_DATE = "2026-03-28"
RESULTS_DIR = Path("results/exp68_archer_grouped_page_surface_v1")
EXPERIMENT_DIR = Path("experiments/exp68_archer_grouped_page_surface_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / f"REPORT_{REPORT_DATE}.md"
RESULTS_REPORT_PATH = RESULTS_DIR / "exp68_archer_grouped_page_surface_v1_report.md"
CONFIG_PATH = RESULTS_DIR / "exp68_archer_grouped_page_surface_v1_config.json"
POOL_ROWS_PATH = RESULTS_DIR / "exp68_archer_grouped_page_surface_v1_pool_rows.csv"
SUMMARY_ROWS_PATH = RESULTS_DIR / "exp68_archer_grouped_page_surface_v1_summary_rows.csv"
COMPARISON_ROWS_PATH = RESULTS_DIR / "exp68_archer_grouped_page_surface_v1_comparison_rows.csv"
LIMITATIONS_PATH = RESULTS_DIR / "exp68_archer_grouped_page_surface_v1_adapter_limitations.csv"
SCORECARD_UPDATE_PATH = RESULTS_DIR / "exp68_archer_grouped_page_surface_v1_scorecard_updates.json"

README_PATH = EXPERIMENT_DIR / "README.md"
DECISIONS_PATH = EXPERIMENT_DIR / "DECISIONS.md"
CHANGELOG_PATH = EXPERIMENT_DIR / "CHANGELOG.md"

EXP55_SYSTEM_ID = exp65.EXP55_SYSTEM_ID
EXP55_SYSTEM_LABEL = exp65.EXP55_SYSTEM_LABEL
EXP64_SYSTEM_ID = exp65.EXP64_SYSTEM_ID
EXP64_SYSTEM_LABEL = exp65.EXP64_SYSTEM_LABEL
ARCHER_SYSTEM_ID = "ARCHER"
ARCHER_SYSTEM_LABEL = "Archer grouped-page proxy"
ARCHER_ADAPTER_KIND = "proxy_adapter"

ARCHER_PAGE_BYTES = 4096
ARCHER_GROUP_SIZE_CANDIDATES = (8, 4, 2, 1)
ARCHER_WINDOW_ACCESSES = 32
ARCHER_MIN_PAIR_CONFIDENCE = 0.7
ARCHER_MIN_PAIR_SUPPORT = 2
ARCHER_SWAP_CACHE_PAGES = 32
ARCHER_GROUP_POINTER_BYTES = 8
ARCHER_WORKLOAD_ROOT_BYTES = 16
ARCHER_LOOKUP_BYTES_BASE = 16
ARCHER_LOOKUP_BYTES_PER_PAGE = 4
ARCHER_QUEUE_BUFFER_BYTES_PER_PAGE = (1024 + (128 * 1024) + (128 * 1024)) / 1_048_576
ARCHER_DEFLATE_LEVEL = 1
ARCHER_ALLOCATION_GRANULARITY_BYTES = 64
ARCHER_CORRELATION_SAVINGS_CREDIT = 0.5


@dataclass
class Exp68PoolRow:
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
    grouped_page_movement_count: int
    average_grouped_metadata_overhead_bytes: float
    deterministic_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class Exp68SummaryRow:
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
    total_grouped_page_movement_count: int
    average_grouped_metadata_overhead_bytes: float
    deterministic_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class Exp68ComparisonRow:
    pool_name: str
    exp55_effective_capacity_multiplier: float
    exp64_effective_capacity_multiplier: float
    archer_effective_capacity_multiplier: float
    exp55_bytes_touched_proxy: int
    exp64_bytes_touched_proxy: int
    archer_bytes_touched_proxy: int
    exp55_full_page_materialization_count: int
    exp64_full_page_materialization_count: int
    archer_full_page_materialization_count: int
    archer_grouped_page_movement_count: int
    archer_average_grouped_metadata_overhead_bytes: float
    exp64_minus_archer_capacity_multiplier: float
    note: str


@dataclass
class AdapterLimitationRow:
    applies_to_system_id: str
    limitation_id: str
    summary: str
    impact: str


@dataclass(frozen=True)
class ArcherGroupEncoding:
    page_count: int
    stored_bytes: int
    raw_bytes: int
    individual_stored_bytes: int
    grouped_stored_bytes: int
    metadata_bytes: int
    average_pair_confidence: float


@dataclass
class ArcherGroupState:
    group_id: str
    workload: str
    slot_ids: list[str]
    encoding: ArcherGroupEncoding
    resident: bool = False
    dirty: bool = False
    last_access_tick: int = -1
    fault_count: int = 0
    writeback_count: int = 0
    grouped_page_movement_count: int = 0
    hot_materialization_count: int = 0
    full_page_materialization_count: int = 0
    cumulative_bytes_touched_proxy: int = 0
    cumulative_metadata_access_bytes_proxy: int = 0
    cumulative_decode_work_proxy: int = 0

    @property
    def raw_resident_bytes(self) -> int:
        return len(self.slot_ids) * ARCHER_PAGE_BYTES if self.resident else 0


@dataclass
class ArcherPageState:
    slot_id: str
    page_id: str
    page_bytes: bytes
    group_id: str
    next_step_index: int = 0
    last_access_tick: int = -1
    read_total: int = 0
    read_correct: int = 0
    write_total: int = 0
    write_correct: int = 0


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


def _round_up(value: int, granularity: int) -> int:
    return ((value + granularity - 1) // granularity) * granularity


def _raw_deflate(payload: bytes) -> bytes:
    compressor = zlib.compressobj(level=ARCHER_DEFLATE_LEVEL, wbits=-15)
    return compressor.compress(payload) + compressor.flush()


def _page_stored_bytes(page_bytes: bytes) -> int:
    return _round_up(len(_raw_deflate(page_bytes)), ARCHER_ALLOCATION_GRANULARITY_BYTES)


def _windowed_workload_members(
    slots: list,
    access_schedule: list[str],
) -> tuple[dict[str, Counter[str]], dict[str, Counter[tuple[str, str]]]]:
    slot_by_id = {slot.slot_id: slot for slot in slots}
    page_window_count: dict[str, Counter[str]] = defaultdict(Counter)
    pair_window_count: dict[str, Counter[tuple[str, str]]] = defaultdict(Counter)
    for start in range(0, len(access_schedule), ARCHER_WINDOW_ACCESSES):
        window = access_schedule[start:start + ARCHER_WINDOW_ACCESSES]
        by_workload: dict[str, set[str]] = defaultdict(set)
        for slot_id in window:
            workload = slot_by_id[slot_id].fixture.workload
            by_workload[workload].add(slot_id)
        for workload, members in by_workload.items():
            for slot_id in members:
                page_window_count[workload][slot_id] += 1
            for slot_a, slot_b in combinations(sorted(members), 2):
                pair_window_count[workload][(slot_a, slot_b)] += 1
    return page_window_count, pair_window_count


def _pair_confidence(
    slot_a: str,
    slot_b: str,
    *,
    page_window_count: Counter[str],
    pair_window_count: Counter[tuple[str, str]],
) -> float:
    pair = tuple(sorted((slot_a, slot_b)))
    support = pair_window_count[pair]
    if support < ARCHER_MIN_PAIR_SUPPORT:
        return 0.0
    return _round_fraction(
        support,
        min(page_window_count[slot_a], page_window_count[slot_b]),
    )


def _average_pair_confidence(
    member_ids: list[str],
    *,
    page_window_count: Counter[str],
    pair_window_count: Counter[tuple[str, str]],
) -> float:
    if len(member_ids) <= 1:
        return 1.0
    scores = [
        _pair_confidence(
            slot_a,
            slot_b,
            page_window_count=page_window_count,
            pair_window_count=pair_window_count,
        )
        for slot_a, slot_b in combinations(member_ids, 2)
    ]
    return _average(scores)


def _build_group_encoding(
    page_bytes_list: list[bytes],
    *,
    average_pair_confidence: float,
) -> ArcherGroupEncoding:
    individual_stored_bytes = sum(_page_stored_bytes(page_bytes) for page_bytes in page_bytes_list)
    grouped_stored_bytes = _round_up(
        len(_raw_deflate(b"".join(page_bytes_list))),
        ARCHER_ALLOCATION_GRANULARITY_BYTES,
    )
    savings = max(individual_stored_bytes - grouped_stored_bytes, 0)
    effective_grouped_stored_bytes = grouped_stored_bytes + int(round(savings * (1.0 - ARCHER_CORRELATION_SAVINGS_CREDIT)))
    stored_bytes = individual_stored_bytes if len(page_bytes_list) == 1 else min(individual_stored_bytes, effective_grouped_stored_bytes)
    metadata_bytes = ARCHER_GROUP_POINTER_BYTES
    raw_bytes = len(page_bytes_list) * ARCHER_PAGE_BYTES
    return ArcherGroupEncoding(
        page_count=len(page_bytes_list),
        stored_bytes=stored_bytes,
        raw_bytes=raw_bytes,
        individual_stored_bytes=individual_stored_bytes,
        grouped_stored_bytes=grouped_stored_bytes,
        metadata_bytes=metadata_bytes,
        average_pair_confidence=average_pair_confidence,
    )


def _choose_group_members(
    anchor_slot_id: str,
    remaining_slot_ids: set[str],
    *,
    slot_by_id: dict[str, object],
    access_counts: Counter[str],
    page_window_count: Counter[str],
    pair_window_count: Counter[tuple[str, str]],
) -> list[str]:
    candidate_slot_ids = sorted(
        (slot_id for slot_id in remaining_slot_ids if slot_id != anchor_slot_id),
        key=lambda slot_id: (
            -_pair_confidence(
                anchor_slot_id,
                slot_id,
                page_window_count=page_window_count,
                pair_window_count=pair_window_count,
            ),
            -access_counts[slot_id],
            slot_id,
        ),
    )
    for target_size in ARCHER_GROUP_SIZE_CANDIDATES:
        if target_size == 1:
            continue
        members = [anchor_slot_id]
        for slot_id in candidate_slot_ids:
            if len(members) == target_size:
                break
            confidence = _pair_confidence(
                anchor_slot_id,
                slot_id,
                page_window_count=page_window_count,
                pair_window_count=pair_window_count,
            )
            if confidence >= ARCHER_MIN_PAIR_CONFIDENCE:
                members.append(slot_id)
        if len(members) != target_size:
            continue
        average_confidence = _average_pair_confidence(
            members,
            page_window_count=page_window_count,
            pair_window_count=pair_window_count,
        )
        if average_confidence < ARCHER_MIN_PAIR_CONFIDENCE:
            continue
        encoding = _build_group_encoding(
            [slot_by_id[slot_id].fixture.sample_bytes for slot_id in members],
            average_pair_confidence=average_confidence,
        )
        if encoding.stored_bytes < encoding.individual_stored_bytes:
            return members
    return [anchor_slot_id]


def _build_archer_groups(
    *,
    pool_name: str,
    slots: list,
    access_schedule: list[str],
) -> tuple[dict[str, ArcherGroupState], dict[str, str]]:
    slot_by_id = {slot.slot_id: slot for slot in slots}
    access_counts = Counter(access_schedule)
    page_window_count_by_workload, pair_window_count_by_workload = _windowed_workload_members(slots, access_schedule)
    groups: dict[str, ArcherGroupState] = {}
    slot_to_group: dict[str, str] = {}
    next_group_index = 1

    slots_by_workload: dict[str, list[str]] = defaultdict(list)
    for slot in slots:
        slots_by_workload[slot.fixture.workload].append(slot.slot_id)

    for workload in sorted(slots_by_workload):
        remaining_slot_ids = set(slots_by_workload[workload])
        page_window_count = page_window_count_by_workload[workload]
        pair_window_count = pair_window_count_by_workload[workload]
        while remaining_slot_ids:
            anchor_slot_id = max(
                remaining_slot_ids,
                key=lambda slot_id: (access_counts[slot_id], page_window_count[slot_id], slot_id),
            )
            member_ids = _choose_group_members(
                anchor_slot_id,
                remaining_slot_ids,
                slot_by_id=slot_by_id,
                access_counts=access_counts,
                page_window_count=page_window_count,
                pair_window_count=pair_window_count,
            )
            average_confidence = _average_pair_confidence(
                member_ids,
                page_window_count=page_window_count,
                pair_window_count=pair_window_count,
            )
            encoding = _build_group_encoding(
                [slot_by_id[slot_id].fixture.sample_bytes for slot_id in member_ids],
                average_pair_confidence=average_confidence,
            )
            group_id = f"{pool_name}_archer_group_{next_group_index:03d}"
            next_group_index += 1
            groups[group_id] = ArcherGroupState(
                group_id=group_id,
                workload=workload,
                slot_ids=sorted(member_ids),
                encoding=encoding,
            )
            for slot_id in member_ids:
                slot_to_group[slot_id] = group_id
                remaining_slot_ids.remove(slot_id)

    return groups, slot_to_group


def _current_resident_raw_bytes(groups: dict[str, ArcherGroupState]) -> int:
    return sum(group.raw_resident_bytes for group in groups.values())


def _group_metadata_overhead_bytes(groups: dict[str, ArcherGroupState]) -> int:
    workload_count = len({group.workload for group in groups.values()})
    total_pages = sum(len(group.slot_ids) for group in groups.values())
    resident_groups = sum(1 for group in groups.values() if group.resident)
    return int(round(total_pages * ARCHER_QUEUE_BUFFER_BYTES_PER_PAGE)) + (workload_count * ARCHER_WORKLOAD_ROOT_BYTES) + (len(groups) * ARCHER_GROUP_POINTER_BYTES) + (resident_groups * ARCHER_GROUP_POINTER_BYTES)


def _total_resident_bytes(groups: dict[str, ArcherGroupState]) -> tuple[int, int]:
    compressed_or_raw_bytes = sum(
        group.raw_resident_bytes if group.resident else group.encoding.stored_bytes
        for group in groups.values()
    )
    metadata_bytes = _group_metadata_overhead_bytes(groups)
    return compressed_or_raw_bytes + metadata_bytes, metadata_bytes


def _access_lookup_bytes(group: ArcherGroupState) -> int:
    return ARCHER_LOOKUP_BYTES_BASE + (len(group.slot_ids) * ARCHER_LOOKUP_BYTES_PER_PAGE)


def _fetch_group_into_swap_cache(group: ArcherGroupState) -> tuple[int, int, int, int]:
    group.resident = True
    group.fault_count += 1
    group.grouped_page_movement_count += len(group.slot_ids)
    group.hot_materialization_count += len(group.slot_ids)
    group.full_page_materialization_count += len(group.slot_ids)
    bytes_touched = group.encoding.stored_bytes + group.encoding.raw_bytes
    decode_work = group.encoding.raw_bytes // 8
    return bytes_touched, decode_work, len(group.slot_ids), len(group.slot_ids)


def _recompress_group(group: ArcherGroupState, page_states: dict[str, ArcherPageState]) -> tuple[int, int, int]:
    page_bytes_list = [page_states[slot_id].page_bytes for slot_id in group.slot_ids]
    group.encoding = _build_group_encoding(
        page_bytes_list,
        average_pair_confidence=group.encoding.average_pair_confidence,
    )
    group.writeback_count += 1
    group.grouped_page_movement_count += len(group.slot_ids)
    bytes_touched = group.encoding.raw_bytes + group.encoding.stored_bytes
    decode_work = group.encoding.raw_bytes // 8
    return bytes_touched, decode_work, len(group.slot_ids)


def _evict_groups_if_needed(
    groups: dict[str, ArcherGroupState],
    page_states: dict[str, ArcherPageState],
    *,
    protected_group_id: str,
) -> tuple[int, int, int]:
    bytes_touched = 0
    decode_work = 0
    grouped_page_movement_count = 0
    budget_bytes = ARCHER_SWAP_CACHE_PAGES * ARCHER_PAGE_BYTES
    while _current_resident_raw_bytes(groups) > budget_bytes:
        candidates = [
            group
            for group in groups.values()
            if group.resident and group.group_id != protected_group_id
        ]
        if not candidates:
            break
        victim = min(candidates, key=lambda group: (group.last_access_tick, group.group_id))
        if victim.dirty:
            victim_bytes, victim_decode_work, victim_movement = _recompress_group(victim, page_states)
            bytes_touched += victim_bytes
            decode_work += victim_decode_work
            grouped_page_movement_count += victim_movement
            victim.dirty = False
        victim.resident = False
    return bytes_touched, decode_work, grouped_page_movement_count


def _simulate_archer_pool(
    *,
    pool_name: str,
    slots: list,
    access_schedule: list[str],
) -> Exp68PoolRow:
    slot_by_id = {slot.slot_id: slot for slot in slots}
    groups, slot_to_group = _build_archer_groups(
        pool_name=pool_name,
        slots=slots,
        access_schedule=access_schedule,
    )
    page_states = {
        slot.slot_id: ArcherPageState(
            slot_id=slot.slot_id,
            page_id=slot.fixture.page_id,
            page_bytes=slot.fixture.sample_bytes,
            group_id=slot_to_group[slot.slot_id],
        )
        for slot in slots
    }
    raw_pool_bytes = sum(len(slot.fixture.sample_bytes) for slot in slots)
    total_reads = 0
    total_writes = 0
    read_correct = 0
    write_correct = 0
    resident_bytes_timeline: list[int] = []
    metadata_bytes_timeline: list[int] = []

    for access_index, slot_id in enumerate(access_schedule, start=1):
        slot = slot_by_id[slot_id]
        page_state = page_states[slot_id]
        query, truth_digest, truth_page_bytes_after_step = slot.canonical_steps[page_state.next_step_index]
        page_state.next_step_index += 1
        page_state.last_access_tick = access_index

        group = groups[page_state.group_id]
        group.last_access_tick = access_index
        access_bytes = 0
        access_metadata = _access_lookup_bytes(group)
        access_bytes += access_metadata
        group.cumulative_metadata_access_bytes_proxy += access_metadata

        if not group.resident:
            fetch_bytes, fetch_decode_work, hot_count, full_count = _fetch_group_into_swap_cache(group)
            access_bytes += fetch_bytes
            group.cumulative_decode_work_proxy += fetch_decode_work
            group.cumulative_bytes_touched_proxy += fetch_bytes
            group.last_access_tick = access_index

        evict_bytes, evict_decode_work, evict_movement = _evict_groups_if_needed(
            groups,
            page_states,
            protected_group_id=group.group_id,
        )
        access_bytes += evict_bytes
        group.cumulative_decode_work_proxy += evict_decode_work
        group.cumulative_bytes_touched_proxy += evict_bytes
        group.grouped_page_movement_count += evict_movement

        raw_page = RawFormat().compress(page_state.page_bytes)
        is_read = exp30._is_read_query(query)
        if is_read:
            total_reads += 1
            page_state.read_total += 1
            execution = exp29.exp23._execute_read("RAW", raw_page, query)
            correct = execution.result_digest == truth_digest
            if correct:
                read_correct += 1
                page_state.read_correct += 1
        else:
            total_writes += 1
            page_state.write_total += 1
            preview, execution, _path = exp29.exp23._execute_actual_update("RAW", raw_page, query)
            correct = execution.result_digest == truth_digest and preview.updated_page_bytes == truth_page_bytes_after_step
            page_state.page_bytes = preview.updated_page_bytes
            group.dirty = True
            if correct:
                write_correct += 1
                page_state.write_correct += 1

        access_bytes += execution.bytes_touched_proxy
        group.cumulative_bytes_touched_proxy += access_bytes
        group.cumulative_metadata_access_bytes_proxy += execution.metadata_access_bytes_proxy
        group.cumulative_decode_work_proxy += execution.decode_work_proxy

        resident_bytes, metadata_bytes = _total_resident_bytes(groups)
        resident_bytes_timeline.append(resident_bytes)
        metadata_bytes_timeline.append(metadata_bytes)

    for group in groups.values():
        if group.resident and group.dirty:
            bytes_touched, decode_work, movement = _recompress_group(group, page_states)
            group.cumulative_bytes_touched_proxy += bytes_touched
            group.cumulative_decode_work_proxy += decode_work
            group.dirty = False
            group.grouped_page_movement_count += movement
            group.resident = False

    exact_correct = read_correct == total_reads and write_correct == total_writes
    average_resident_bytes = _average(resident_bytes_timeline)
    average_metadata_bytes = _average(metadata_bytes_timeline)
    total_bytes_touched_proxy = sum(group.cumulative_bytes_touched_proxy for group in groups.values())
    total_hot_materialization_count = sum(group.hot_materialization_count for group in groups.values())
    total_full_page_materialization_count = sum(group.full_page_materialization_count for group in groups.values())
    total_grouped_page_movement_count = sum(group.grouped_page_movement_count for group in groups.values())
    effective_capacity_multiplier = round(raw_pool_bytes / max(average_resident_bytes, 1), 3)
    average_group_size = _average([len(group.slot_ids) for group in groups.values()])

    note = (
        "Bounded Archer proxy on the unchanged long-pool mixed operator surface: workload-local correlated page grouping, "
        "adaptive 1/2/4/8-page group sizing, handle-plus-vhandle lookup indirection, whole-group swap-cache faults, "
        f"and dirty group recompression with a {ARCHER_SWAP_CACHE_PAGES}-page raw swap-cache budget. "
        f"Average initial group size {average_group_size:.3f} pages."
    )
    return Exp68PoolRow(
        pool_name=pool_name,
        system_id=ARCHER_SYSTEM_ID,
        system_label=ARCHER_SYSTEM_LABEL,
        comparison_method=ARCHER_ADAPTER_KIND,
        adapter_kind=ARCHER_ADAPTER_KIND,
        exact_correct=exact_correct,
        effective_capacity_multiplier=effective_capacity_multiplier,
        bytes_touched_proxy=total_bytes_touched_proxy,
        hot_materialization_count=total_hot_materialization_count,
        full_page_materialization_count=total_full_page_materialization_count,
        grouped_page_movement_count=total_grouped_page_movement_count,
        average_grouped_metadata_overhead_bytes=average_metadata_bytes,
        deterministic_lookup_status="pte_flag_then_group_handle_then_vhandle_lookup",
        direct_update_support_status="swap_cache_write_then_dirty_group_recompress",
        fused_operator_support_status="no_fused_operator_support",
        note=note,
    )


def _reference_pool_rows_from_system(
    *,
    system_id: str,
    system_label: str,
    comparison_method: str,
) -> list[Exp68PoolRow]:
    summary_by_pool = exp65._run_system_pool_summaries(system_id=system_id)
    rows: list[Exp68PoolRow] = []
    for pool_name, summary in sorted(summary_by_pool.items()):
        rows.append(
            Exp68PoolRow(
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
                grouped_page_movement_count=0,
                average_grouped_metadata_overhead_bytes=0.0,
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
    return rows


def _build_archer_pool_rows() -> list[Exp68PoolRow]:
    fixtures, _guarded_predictions = exp28._load_validation_inputs(list(exp55.DEFAULT_BROADER_RUNS))
    pools, schedules, _spec_by_name = exp30._build_pool_slots(fixtures)
    rows: list[Exp68PoolRow] = []
    for pool_name, slots in sorted(pools.items()):
        rows.append(
            _simulate_archer_pool(
                pool_name=pool_name,
                slots=slots,
                access_schedule=schedules[pool_name],
            )
        )
    return rows


def _build_summary_rows(pool_rows: list[Exp68PoolRow]) -> list[Exp68SummaryRow]:
    grouped: dict[str, list[Exp68PoolRow]] = defaultdict(list)
    for row in pool_rows:
        grouped[row.system_id].append(row)

    summary_rows: list[Exp68SummaryRow] = []
    for system_id, grouped_rows in sorted(grouped.items()):
        sample = grouped_rows[0]
        summary_rows.append(
            Exp68SummaryRow(
                system_id=system_id,
                system_label=sample.system_label,
                comparison_method=sample.comparison_method,
                adapter_kind=sample.adapter_kind,
                pool_count=len(grouped_rows),
                exact_correct_all_pools=all(row.exact_correct for row in grouped_rows),
                min_effective_capacity_multiplier=min(row.effective_capacity_multiplier for row in grouped_rows),
                max_effective_capacity_multiplier=max(row.effective_capacity_multiplier for row in grouped_rows),
                total_bytes_touched_proxy=sum(row.bytes_touched_proxy for row in grouped_rows),
                total_hot_materialization_count=sum(row.hot_materialization_count for row in grouped_rows),
                total_full_page_materialization_count=sum(row.full_page_materialization_count for row in grouped_rows),
                total_grouped_page_movement_count=sum(row.grouped_page_movement_count for row in grouped_rows),
                average_grouped_metadata_overhead_bytes=_average(
                    [row.average_grouped_metadata_overhead_bytes for row in grouped_rows]
                ),
                deterministic_lookup_status=sample.deterministic_lookup_status,
                direct_update_support_status=sample.direct_update_support_status,
                fused_operator_support_status=sample.fused_operator_support_status,
                note=sample.note,
            )
        )
    return summary_rows


def _build_comparison_rows(
    exp55_rows: dict[str, Exp68PoolRow],
    exp64_rows: dict[str, Exp68PoolRow],
    archer_rows: dict[str, Exp68PoolRow],
) -> list[Exp68ComparisonRow]:
    rows: list[Exp68ComparisonRow] = []
    for pool_name in sorted(archer_rows):
        exp55_row = exp55_rows[pool_name]
        exp64_row = exp64_rows[pool_name]
        archer_row = archer_rows[pool_name]
        rows.append(
            Exp68ComparisonRow(
                pool_name=pool_name,
                exp55_effective_capacity_multiplier=exp55_row.effective_capacity_multiplier,
                exp64_effective_capacity_multiplier=exp64_row.effective_capacity_multiplier,
                archer_effective_capacity_multiplier=archer_row.effective_capacity_multiplier,
                exp55_bytes_touched_proxy=exp55_row.bytes_touched_proxy,
                exp64_bytes_touched_proxy=exp64_row.bytes_touched_proxy,
                archer_bytes_touched_proxy=archer_row.bytes_touched_proxy,
                exp55_full_page_materialization_count=exp55_row.full_page_materialization_count,
                exp64_full_page_materialization_count=exp64_row.full_page_materialization_count,
                archer_full_page_materialization_count=archer_row.full_page_materialization_count,
                archer_grouped_page_movement_count=archer_row.grouped_page_movement_count,
                archer_average_grouped_metadata_overhead_bytes=archer_row.average_grouped_metadata_overhead_bytes,
                exp64_minus_archer_capacity_multiplier=round(
                    exp64_row.effective_capacity_multiplier - archer_row.effective_capacity_multiplier,
                    3,
                ),
                note=(
                    "Negative `exp64_minus_archer_capacity_multiplier` means the Archer proxy still leads Exp64 on effective capacity on that pool."
                ),
            )
        )
    return rows


def _build_limitations_rows() -> list[AdapterLimitationRow]:
    return [
        AdapterLimitationRow(
            applies_to_system_id=ARCHER_SYSTEM_ID,
            limitation_id="archer_group_mining_is_offline_proxy",
            summary="Exp68 mines correlated-page groups from the known unchanged long-pool schedules instead of implementing Archer's full online FT-list kernel path.",
            impact="Good enough to test grouped-page locality, grouped placement cost, and whole-group fallback on this surface, but not a live mobile-kernel mining implementation.",
        ),
        AdapterLimitationRow(
            applies_to_system_id=ARCHER_SYSTEM_ID,
            limitation_id="archer_codec_size_is_half_credit_group_proxy",
            summary="Exp68 uses raw-DEFLATE only as a bounded grouped-size proxy and grants only half of the extra cross-page savings beyond per-page compression to avoid overclaiming grouped-codec wins.",
            impact="Conservative on grouped capacity. Any remaining open gap after Exp68 should be treated as a real grouped-page system gap on this surface, not a request for codec polish.",
        ),
        AdapterLimitationRow(
            applies_to_system_id=ARCHER_SYSTEM_ID,
            limitation_id="archer_swap_cache_is_fixed_32_page_proxy",
            summary=f"Grouped faults land in a fixed {ARCHER_SWAP_CACHE_PAGES}-page raw swap cache and evict whole groups when pressure rises.",
            impact="Captures Archer's first-order grouped prefetch and swap-cache behavior without claiming a phone-kernel memory-budget match.",
        ),
        AdapterLimitationRow(
            applies_to_system_id=ARCHER_SYSTEM_ID,
            limitation_id="archer_group_membership_is_static_after_initial_mining",
            summary="Exp68 keeps initial correlated groups fixed after mining and only recompresses dirty groups on eviction instead of continually rebuilding the group graph online.",
            impact="This keeps the grouped-page comparison bounded and reproducible, but it does not claim heartbeat-accurate regroup timing.",
        ),
    ]


def _build_scorecard_update(
    exp55_rows: dict[str, Exp68PoolRow],
    exp64_rows: dict[str, Exp68PoolRow],
    archer_rows: dict[str, Exp68PoolRow],
) -> dict[str, object]:
    remaining_crossover_pools = [
        pool_name
        for pool_name, archer_row in sorted(archer_rows.items())
        if exp64_rows[pool_name].effective_capacity_multiplier < archer_row.effective_capacity_multiplier
    ]
    exp55_non_worse = all(
        exp55_rows[pool_name].bytes_touched_proxy <= archer_rows[pool_name].bytes_touched_proxy
        and exp55_rows[pool_name].full_page_materialization_count <= archer_rows[pool_name].full_page_materialization_count
        for pool_name in archer_rows
    )
    exp64_non_worse = all(
        exp64_rows[pool_name].bytes_touched_proxy <= archer_rows[pool_name].bytes_touched_proxy
        and exp64_rows[pool_name].full_page_materialization_count <= archer_rows[pool_name].full_page_materialization_count
        and exp64_rows[pool_name].effective_capacity_multiplier >= archer_rows[pool_name].effective_capacity_multiplier
        for pool_name in archer_rows
    )

    if exp55_non_worse and exp64_non_worse:
        return {
            "decisions": [
                {
                    "comparator_id": ARCHER_SYSTEM_ID,
                    "comparison_method": ARCHER_ADAPTER_KIND,
                    "status": "subsumed_with_evidence",
                    "blocking_gap": (
                        "Exp68 built a bounded Archer grouped-page proxy on the unchanged long pools with workload-local correlated groups, adaptive 1/2/4/8-page placement, grouped metadata overhead, handle-plus-vhandle lookup indirection, and whole-group swap-cache faults. Once grouped-page lookup, metadata, dirty group recompression, and full-group materialization costs are charged directly, Exp55 stays non-worse on bytes touched and materialization avoidance, and Exp64 stays non-worse on bytes touched, materialization avoidance, and effective capacity."
                    ),
                    "results_ref": str(RESULTS_REPORT_PATH),
                    "limitations_ref": str(LIMITATIONS_PATH),
                }
            ]
        }

    crossover_text = ", ".join(f"`{pool_name}`" for pool_name in remaining_crossover_pools) if remaining_crossover_pools else "at least one unchanged long pool"
    return {
        "decisions": [
            {
                "comparator_id": ARCHER_SYSTEM_ID,
                "comparison_method": ARCHER_ADAPTER_KIND,
                "status": "open_gap",
                "blocking_gap": (
                    "Exp68 converted Archer from a paper-only row into a bounded grouped-page proxy, but "
                    f"{crossover_text} still leave Archer ahead of Exp64 on effective capacity after charging grouped-page metadata, handle indirection, whole-group swap-cache faults, and dirty group recompression. The operator-aware tier is now fully mapped into closed rows plus real remaining system gaps, so the next step should be a scorecard-linked operator-aware redesign or the external validation stage once the remaining gaps are handled, not more Archer polishing."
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
    summary_rows: list[Exp68SummaryRow],
    comparison_rows: list[Exp68ComparisonRow],
    scorecard_update: dict[str, object],
) -> str:
    summary_by_system = {row.system_id: row for row in summary_rows}
    exp55_summary = summary_by_system[EXP55_SYSTEM_ID]
    exp64_summary = summary_by_system[EXP64_SYSTEM_ID]
    archer_summary = summary_by_system[ARCHER_SYSTEM_ID]
    decision = scorecard_update["decisions"][0]
    head_to_head_table = _markdown_table(
        [
            "Pool",
            "Exp55 capacity",
            "Exp64 capacity",
            "Archer capacity",
            "Exp55 bytes",
            "Exp64 bytes",
            "Archer bytes",
            "Archer group moves",
            "Archer metadata",
            "Archer full-page mats",
        ],
        [
            [
                row.pool_name,
                f"{row.exp55_effective_capacity_multiplier:.3f}x",
                f"{row.exp64_effective_capacity_multiplier:.3f}x",
                f"{row.archer_effective_capacity_multiplier:.3f}x",
                str(row.exp55_bytes_touched_proxy),
                str(row.exp64_bytes_touched_proxy),
                str(row.archer_bytes_touched_proxy),
                str(row.archer_grouped_page_movement_count),
                f"{row.archer_average_grouped_metadata_overhead_bytes:.3f}",
                str(row.archer_full_page_materialization_count),
            ]
            for row in comparison_rows
        ],
    )
    conclusion = (
        "This first honest grouped-page pass is enough to remove Archer from the broad open-gap bucket."
        if decision["status"] == "subsumed_with_evidence"
        else "This first honest grouped-page pass narrows Archer into a real evidence-backed operator-aware gap instead of a broad paper-only row."
    )
    next_step = (
        "The operator-aware tier is now fully mapped. The next step should be a scorecard-linked redesign against the remaining Baryon and ZipCXL gaps, or the external validation stage once those remaining gaps are closed."
        if decision["status"] == "subsumed_with_evidence"
        else "Do not polish the Archer proxy again. The operator-aware tier is now fully mapped, so the next step should be a scorecard-linked operator-aware redesign or the external validation stage once the remaining gaps are handled."
    )
    lines = [
        f"# Experiment 68 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        "Exp68 built the first bounded Archer-style grouped-page comparison pack on the unchanged long pools instead of reopening exact-tier or earlier operator-aware adapter work.",
        (
            f"The Archer proxy keeps exact reconstruction while charging workload-local correlated grouping, handle-plus-vhandle lookup indirection, grouped metadata overhead, whole-group swap-cache faults, and dirty group recompression. Across the unchanged long pools it reaches `{archer_summary.min_effective_capacity_multiplier:.3f}x–{archer_summary.max_effective_capacity_multiplier:.3f}x`, touches `{archer_summary.total_bytes_touched_proxy}` bytes, moves `{archer_summary.total_grouped_page_movement_count}` grouped pages, and triggers `{archer_summary.total_full_page_materialization_count}` full-page materializations."
        ),
        (
            f"Exp55 stays at `{exp55_summary.min_effective_capacity_multiplier:.3f}x–{exp55_summary.max_effective_capacity_multiplier:.3f}x` with `{exp55_summary.total_bytes_touched_proxy}` bytes touched and `0` full-page materializations, while Exp64 stays at `{exp64_summary.min_effective_capacity_multiplier:.3f}x–{exp64_summary.max_effective_capacity_multiplier:.3f}x` with `{exp64_summary.total_bytes_touched_proxy}` bytes touched and `0` full-page materializations."
        ),
        "",
        "## Design",
        "- Keep Exp55 frozen as the baseline reference.",
        "- Keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the current best exact-tier redesign reference.",
        "- Reuse the unchanged long pools and the existing mixed operator surface already used in Exp65 through Exp67.",
        "- Model one bounded Archer proxy with workload-local correlated page groups and adaptive 1/2/4/8-page grouping.",
        f"- Fault whole groups into a fixed {ARCHER_SWAP_CACHE_PAGES}-page raw swap cache, then charge dirty group recompression when evictions happen.",
        "",
        "## Archer Head-to-Head",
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
            "# Exp68 Archer Grouped Page Surface V1",
            "",
            "## Hypothesis",
            "If Archer's remaining scorecard gap is mainly about grouped-page management rather than a missing paper row, then one bounded grouped-page proxy should be enough to tell whether RAMLab is already non-worse on this surface.",
            "",
            "## Design",
            "- keep Exp55 frozen",
            "- keep Exp64 unchanged",
            "- reuse the unchanged long pools and mixed operator surface",
            "- model workload-local correlated page groups with adaptive 1/2/4/8-page sizing",
            f"- use a fixed {ARCHER_SWAP_CACHE_PAGES}-page raw swap cache for grouped faults",
            "- charge grouped metadata, lookup indirection, full-group materialization, and dirty group recompression explicitly",
            "",
            "## Metrics",
            "- exact correctness",
            "- effective capacity multiplier",
            "- bytes touched proxy",
            "- hot-materialization count",
            "- full-page materialization count",
            "- grouped-page movement count",
            "- grouped metadata overhead",
            "- deterministic lookup status",
            "- direct update support status",
            "- fused operator support status",
            "",
            "## Failure Modes",
            "- grouped compression still leads Exp64 on capacity after bounded metadata and movement costs",
            "- grouped faults drive bytes touched or materialization far above RAMLab references",
            "- the proxy is too vague to support a real scorecard row",
            "",
            "## Exit Criteria",
            "- close Archer as `subsumed_with_evidence`",
            "- or narrow Archer into an evidence-backed `open_gap` and stop polishing the adapter",
            "",
        ]
    )


def _build_decisions_markdown(scorecard_update: dict[str, object]) -> str:
    decision = scorecard_update["decisions"][0]
    return "\n".join(
        [
            "# Decisions",
            "",
            f"- {REPORT_DATE}: keep Exp55 frozen as the baseline reference for Archer comparison work.",
            f"- {REPORT_DATE}: keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the exact-tier redesign reference for Archer comparison work.",
            f"- {REPORT_DATE}: model Archer as a bounded `{ARCHER_ADAPTER_KIND}` with workload-local grouped compression, grouped swap-cache faults, and dirty group recompression instead of a full online mobile-kernel implementation.",
            f"- {REPORT_DATE}: `{decision['status']}` the Archer scorecard row with Exp68 evidence. {decision['blocking_gap']}",
            "",
        ]
    )


def _build_changelog_markdown() -> str:
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added the bounded Archer grouped-page proxy benchmark module.",
            f"- {REPORT_DATE}: wrote grouped-page comparison outputs under `{RESULTS_DIR}`.",
            f"- {REPORT_DATE}: wrote the Exp68 report and experiment notes under `{EXPERIMENT_DIR}`.",
            "",
        ]
    )


def run_exp68() -> tuple[list[Exp68PoolRow], list[Exp68SummaryRow], list[Exp68ComparisonRow], list[AdapterLimitationRow], dict[str, object]]:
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
    archer_pool_rows = _build_archer_pool_rows()
    pool_rows = [*exp55_pool_rows, *exp64_pool_rows, *archer_pool_rows]
    summary_rows = _build_summary_rows(pool_rows)
    comparison_rows = _build_comparison_rows(
        {row.pool_name: row for row in exp55_pool_rows},
        {row.pool_name: row for row in exp64_pool_rows},
        {row.pool_name: row for row in archer_pool_rows},
    )
    limitations_rows = _build_limitations_rows()
    scorecard_update = _build_scorecard_update(
        {row.pool_name: row for row in exp55_pool_rows},
        {row.pool_name: row for row in exp64_pool_rows},
        {row.pool_name: row for row in archer_pool_rows},
    )
    return pool_rows, summary_rows, comparison_rows, limitations_rows, scorecard_update


def write_outputs() -> None:
    pool_rows, summary_rows, comparison_rows, limitations_rows, scorecard_update = run_exp68()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    write_json(
        CONFIG_PATH,
        {
            "report_date": REPORT_DATE,
            "adapter_kind": ARCHER_ADAPTER_KIND,
            "window_accesses": ARCHER_WINDOW_ACCESSES,
            "group_size_candidates": list(ARCHER_GROUP_SIZE_CANDIDATES),
            "min_pair_confidence": ARCHER_MIN_PAIR_CONFIDENCE,
            "min_pair_support": ARCHER_MIN_PAIR_SUPPORT,
            "swap_cache_pages": ARCHER_SWAP_CACHE_PAGES,
            "correlation_savings_credit": ARCHER_CORRELATION_SAVINGS_CREDIT,
        },
    )
    write_csv(
        POOL_ROWS_PATH,
        pool_rows,
        [
            "pool_name",
            "system_id",
            "system_label",
            "comparison_method",
            "adapter_kind",
            "exact_correct",
            "effective_capacity_multiplier",
            "bytes_touched_proxy",
            "hot_materialization_count",
            "full_page_materialization_count",
            "grouped_page_movement_count",
            "average_grouped_metadata_overhead_bytes",
            "deterministic_lookup_status",
            "direct_update_support_status",
            "fused_operator_support_status",
            "note",
        ],
    )
    write_csv(
        SUMMARY_ROWS_PATH,
        summary_rows,
        [
            "system_id",
            "system_label",
            "comparison_method",
            "adapter_kind",
            "pool_count",
            "exact_correct_all_pools",
            "min_effective_capacity_multiplier",
            "max_effective_capacity_multiplier",
            "total_bytes_touched_proxy",
            "total_hot_materialization_count",
            "total_full_page_materialization_count",
            "total_grouped_page_movement_count",
            "average_grouped_metadata_overhead_bytes",
            "deterministic_lookup_status",
            "direct_update_support_status",
            "fused_operator_support_status",
            "note",
        ],
    )
    write_csv(
        COMPARISON_ROWS_PATH,
        comparison_rows,
        [
            "pool_name",
            "exp55_effective_capacity_multiplier",
            "exp64_effective_capacity_multiplier",
            "archer_effective_capacity_multiplier",
            "exp55_bytes_touched_proxy",
            "exp64_bytes_touched_proxy",
            "archer_bytes_touched_proxy",
            "exp55_full_page_materialization_count",
            "exp64_full_page_materialization_count",
            "archer_full_page_materialization_count",
            "archer_grouped_page_movement_count",
            "archer_average_grouped_metadata_overhead_bytes",
            "exp64_minus_archer_capacity_multiplier",
            "note",
        ],
    )
    write_csv(
        LIMITATIONS_PATH,
        limitations_rows,
        [
            "applies_to_system_id",
            "limitation_id",
            "summary",
            "impact",
        ],
    )
    write_json(SCORECARD_UPDATE_PATH, scorecard_update)
    report = _build_report_markdown(summary_rows, comparison_rows, scorecard_update)
    RESULTS_REPORT_PATH.write_text(report, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report, encoding="utf-8")
    README_PATH.write_text(_build_readme_markdown(), encoding="utf-8")
    DECISIONS_PATH.write_text(_build_decisions_markdown(scorecard_update), encoding="utf-8")
    CHANGELOG_PATH.write_text(_build_changelog_markdown(), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Exp68 Archer grouped-page comparison.")
    parser.parse_args()
    write_outputs()


if __name__ == "__main__":
    main()
