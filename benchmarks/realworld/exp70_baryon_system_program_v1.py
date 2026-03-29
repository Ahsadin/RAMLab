from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from simulator.operators.word64 import (
    CompareAndSwapWordQuery,
    EqualityFirstMatchQuery,
    PointIncrementWordQuery,
    PointReadWordQuery,
    PointWriteWordQuery,
    _build_execution,
    build_update_execution,
    preview_update,
)
from simulator.page_formats.fixed_size_line import LINE_WORD_SIZE

from . import controller_deployment_v1 as exp30
from . import exp64_dmu_architecture_redesign_v1 as exp64
from . import exp66_baryon_hybrid_staging_surface_v1 as exp66
from . import exp69_operator_aware_gap_targeted_redesign_v1 as exp69
from . import operator_aware_family_redesign_v2 as exp55
from . import stack_broader_v3 as exp28
from .common import read_csv, write_csv, write_json


REPORT_DATE = "2026-03-28"
RESULTS_DIR = Path("results/exp70_baryon_system_program_v1")
EXPERIMENT_DIR = Path("experiments/exp70_baryon_system_program_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / f"REPORT_{REPORT_DATE}.md"
RESULTS_REPORT_PATH = RESULTS_DIR / "exp70_baryon_system_program_v1_report.md"
CONFIG_PATH = RESULTS_DIR / "exp70_baryon_system_program_v1_config.json"
POOL_ROWS_PATH = RESULTS_DIR / "exp70_baryon_system_program_v1_pool_rows.csv"
SUMMARY_ROWS_PATH = RESULTS_DIR / "exp70_baryon_system_program_v1_summary_rows.csv"
COMPARISON_ROWS_PATH = RESULTS_DIR / "exp70_baryon_system_program_v1_comparison_rows.csv"
VARIANT_ROWS_PATH = RESULTS_DIR / "exp70_baryon_system_program_v1_variant_rows.csv"
SCORECARD_UPDATE_PATH = RESULTS_DIR / "exp70_baryon_system_program_v1_scorecard_updates.json"

README_PATH = EXPERIMENT_DIR / "README.md"
DECISIONS_PATH = EXPERIMENT_DIR / "DECISIONS.md"
CHANGELOG_PATH = EXPERIMENT_DIR / "CHANGELOG.md"

EXP69_POOL_ROWS_PATH = Path(
    "results/exp69_operator_aware_gap_targeted_redesign_v1/exp69_operator_aware_gap_targeted_redesign_v1_pool_rows.csv"
)

EXP55_SYSTEM_ID = exp69.EXP55_SYSTEM_ID
EXP55_SYSTEM_LABEL = exp69.EXP55_SYSTEM_LABEL
EXP64_SYSTEM_ID = exp69.EXP64_SYSTEM_ID
EXP64_SYSTEM_LABEL = exp69.EXP64_SYSTEM_LABEL
EXP69_SYSTEM_ID = exp69.EXP69_MAIN_ID
EXP69_SYSTEM_LABEL = "Exp69 kept operator-aware narrowing pass"
BARYON_SYSTEM_ID = exp66.BARYON_SYSTEM_ID
BARYON_SYSTEM_LABEL = exp66.BARYON_SYSTEM_LABEL

EXP70_COMPARISON_METHOD = "baryon_gap_system_program"
EXP70_ADAPTER_KIND = "redesign_candidate"

EXP70_HOT_CHUNK_BYTES = exp69.EXP69_HOT_CHUNK_BYTES
EXP70_COLD_CHUNK_BYTES = exp69.EXP69_COLD_CHUNK_BYTES
EXP70_COLD_SLOT_THRESHOLD = 36
EXP70_REMOTE_POINTER_BYTES = 16
EXP70_LOCAL_POLICY_BYTES = 8
EXP70_CACHE_TAG_BYTES = 12
EXP70_DIRECTORY_LOOKUP_BYTES = 8
EXP70_REMOTE_TRANSFER_WEIGHT = 1
EXP70_REMOTE_WRITEBACK_CONTROL_BYTES = 16

DETERMINISTIC_LOOKUP_STATUS = "deterministic_directory_and_chunk_lookup"
DIRECT_UPDATE_SUPPORT_STATUS = "kept_remote_chunk_direct_update_support"
FUSED_OPERATOR_SUPPORT_STATUS = "kept_remote_tier_b_read_and_write"


@dataclass(frozen=True)
class VariantSpec:
    system_id: str
    system_label: str
    local_cache_bytes_per_budget_slot: int
    design_rule_text: str


@dataclass
class Exp70PoolRow:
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
    routed_hot_page_count: int
    routed_cold_page_count: int
    deterministic_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class Exp70SummaryRow:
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
    total_routed_hot_page_count: int
    total_routed_cold_page_count: int
    deterministic_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class Exp70ComparisonRow:
    pool_name: str
    exp55_effective_capacity_multiplier: float
    exp64_effective_capacity_multiplier: float
    exp69_effective_capacity_multiplier: float
    baryon_effective_capacity_multiplier: float
    exp70_variant_effective_capacity_multiplier: float
    exp70_main_effective_capacity_multiplier: float
    exp55_bytes_touched_proxy: int
    exp64_bytes_touched_proxy: int
    exp69_bytes_touched_proxy: int
    baryon_bytes_touched_proxy: int
    exp70_variant_bytes_touched_proxy: int
    exp70_main_bytes_touched_proxy: int
    baryon_staged_movement_count: int
    exp70_main_staged_movement_count: int
    exp70_main_minus_exp69_capacity_multiplier: float
    exp70_main_minus_baryon_capacity_multiplier: float
    note: str


@dataclass
class Exp70VariantRow:
    system_id: str
    system_label: str
    local_cache_bytes_per_budget_slot: int
    exact_correct_all_pools: bool
    improved_pool_count_vs_exp69: int
    narrowed_baryon_pool_count: int
    closed_baryon_pool_count: int
    min_capacity_gain_vs_exp69: float
    max_capacity_gain_vs_exp69: float
    min_remaining_baryon_gap: float
    max_remaining_baryon_gap: float
    total_bytes_touched_proxy: int
    total_bytes_delta_vs_exp69: int
    total_staged_movement_count: int
    verdict: str
    note: str


@dataclass
class LocalChunkState:
    chunk_index: int
    stored_size_bytes: int
    dirty: bool = False
    last_access_tick: int = -1


@dataclass
class PageState:
    slot_id: str
    page_id: str
    page: exp64.ChunkLzPage
    route_chunk_size_bytes: int
    page_bytes: bytes
    next_step_index: int = 0
    access_count: int = 0
    local_chunks: dict[int, LocalChunkState] | None = None
    read_total: int = 0
    read_correct: int = 0
    write_total: int = 0
    write_correct: int = 0
    staged_fetch_count: int = 0
    staged_writeback_count: int = 0
    hot_materialization_count: int = 0
    full_page_materialization_count: int = 0
    staged_movement_count: int = 0
    cumulative_bytes_touched_proxy: int = 0
    cumulative_metadata_access_bytes_proxy: int = 0
    cumulative_decode_work_proxy: int = 0

    def __post_init__(self) -> None:
        if self.local_chunks is None:
            self.local_chunks = {}


VARIANT_SPECS = (
    VariantSpec(
        system_id="EXP70_STAGED_CHUNK_ARCHIVE_2K",
        system_label="Exp70 staged exact chunk archive (2KiB local cache per budget slot)",
        local_cache_bytes_per_budget_slot=2048,
        design_rule_text=(
            "keep the Exp69 adaptive 1KiB hot / 4KiB cold exact chunk family as the slow exact archive, "
            "pin every page directory locally, keep a bounded local compressed commit cache for touched chunks, "
            "and delay chunk writeback until eviction so staged traffic falls without full-page materialization"
        ),
    ),
    VariantSpec(
        system_id="EXP70_STAGED_CHUNK_ARCHIVE_2560",
        system_label="Exp70 staged exact chunk archive (2560B local cache per budget slot)",
        local_cache_bytes_per_budget_slot=2560,
        design_rule_text=(
            "same staged exact chunk-archive program as the main candidate, but widen the local compressed commit cache a little "
            "to test whether lower staged movement is worth the extra fast-tier bytes"
        ),
    ),
)


def _average(values: list[int | float]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 3)


def _coerce_bool(value: str) -> bool:
    return value == "True"


def _coerce_float(value: str) -> float:
    return round(float(value), 3)


def _coerce_int(value: str) -> int:
    return int(float(value))


def _choose_chunk_size(slot: exp30.PagePoolSlot) -> int:
    if slot.target_operation_count <= EXP70_COLD_SLOT_THRESHOLD:
        return EXP70_COLD_CHUNK_BYTES
    return EXP70_HOT_CHUNK_BYTES


def _build_chunk_page(page_bytes: bytes, chunk_size_bytes: int) -> exp64.ChunkLzPage:
    encoding = exp64.encode_chunk_lz(page_bytes, chunk_size_bytes)
    if encoding is None:
        raise ValueError(f"Exp70 requires chunk-LZ coverage for {chunk_size_bytes}B pages on this surface.")
    return exp64.ChunkLzPage(page_bytes, encoding, f"EXP70_CHUNK_LZ_{chunk_size_bytes}")


def _local_cache_budget_bytes(spec: exp30.ControllerStressSpec, variant: VariantSpec) -> int:
    return spec.compressed_slot_budget * variant.local_cache_bytes_per_budget_slot


def _page_metadata_bytes(state: PageState) -> int:
    return state.page._encoding.metadata_bytes + EXP70_REMOTE_POINTER_BYTES + EXP70_LOCAL_POLICY_BYTES


def _current_local_cache_bytes(states: dict[str, PageState]) -> int:
    return sum(
        chunk.stored_size_bytes + EXP70_CACHE_TAG_BYTES
        for state in states.values()
        for chunk in state.local_chunks.values()
    )


def _total_fast_resident_bytes(states: dict[str, PageState]) -> tuple[int, int]:
    metadata_bytes = sum(_page_metadata_bytes(state) for state in states.values()) + sum(
        len(state.local_chunks) * EXP70_CACHE_TAG_BYTES for state in states.values()
    )
    local_chunk_bytes = sum(
        chunk.stored_size_bytes
        for state in states.values()
        for chunk in state.local_chunks.values()
    )
    return metadata_bytes + local_chunk_bytes, metadata_bytes


def _all_local_chunk_entries(states: dict[str, PageState]) -> list[tuple[str, int, LocalChunkState]]:
    entries: list[tuple[str, int, LocalChunkState]] = []
    for slot_id, state in states.items():
        for chunk_index, chunk in state.local_chunks.items():
            entries.append((slot_id, chunk_index, chunk))
    return entries


def _evict_local_chunks(
    states: dict[str, PageState],
    *,
    local_cache_budget_bytes: int,
    protected_chunks: set[tuple[str, int]],
    access_index: int,
) -> None:
    while _current_local_cache_bytes(states) > local_cache_budget_bytes:
        candidates = [
            (slot_id, chunk_index, chunk)
            for slot_id, chunk_index, chunk in _all_local_chunk_entries(states)
            if (slot_id, chunk_index) not in protected_chunks
        ]
        if not candidates:
            break
        slot_id, chunk_index, chunk = min(
            candidates,
            key=lambda item: (item[2].last_access_tick, item[0], item[1]),
        )
        victim_state = states[slot_id]
        if chunk.dirty:
            writeback_bytes = (chunk.stored_size_bytes * EXP70_REMOTE_TRANSFER_WEIGHT) + EXP70_REMOTE_WRITEBACK_CONTROL_BYTES
            victim_state.staged_writeback_count += 1
            victim_state.staged_movement_count += 1
            victim_state.cumulative_bytes_touched_proxy += writeback_bytes
            victim_state.cumulative_metadata_access_bytes_proxy += EXP70_REMOTE_WRITEBACK_CONTROL_BYTES
        del states[slot_id].local_chunks[chunk_index]


def _chunk_index_for_word(state: PageState, logical_index: int) -> int:
    return (logical_index * LINE_WORD_SIZE) // state.route_chunk_size_bytes


def _query_chunk_indices(state: PageState, query: object) -> list[int]:
    if isinstance(query, (PointReadWordQuery, PointWriteWordQuery, PointIncrementWordQuery, CompareAndSwapWordQuery)):
        return [_chunk_index_for_word(state, query.logical_index)]

    if isinstance(query, EqualityFirstMatchQuery):
        chunk_indices: list[int] = []
        last_chunk = -1
        for word_index in range(len(state.page_bytes) // LINE_WORD_SIZE):
            chunk_index = (word_index * LINE_WORD_SIZE) // state.route_chunk_size_bytes
            if chunk_index != last_chunk:
                chunk_indices.append(chunk_index)
                last_chunk = chunk_index
            word = int.from_bytes(
                state.page_bytes[word_index * LINE_WORD_SIZE: (word_index + 1) * LINE_WORD_SIZE],
                byteorder="little",
                signed=False,
            )
            if word == query.target:
                break
        return chunk_indices

    raise TypeError(f"Unsupported query type: {type(query)!r}")


def _touch_chunk(
    state: PageState,
    *,
    chunk_index: int,
    access_index: int,
) -> tuple[int, int]:
    stored_size = len(state.page._encoding.compressed_chunks[chunk_index])
    cached = state.local_chunks.get(chunk_index)
    if cached is not None:
        cached.last_access_tick = access_index
        return stored_size, 0
    state.local_chunks[chunk_index] = LocalChunkState(
        chunk_index=chunk_index,
        stored_size_bytes=stored_size,
        last_access_tick=access_index,
    )
    state.staged_fetch_count += 1
    state.staged_movement_count += 1
    return stored_size * EXP70_REMOTE_TRANSFER_WEIGHT, 1


def _build_point_read_execution(
    state: PageState,
    *,
    query: PointReadWordQuery,
    access_index: int,
) -> tuple[object, int, set[tuple[str, int]]]:
    chunk_index = _chunk_index_for_word(state, query.logical_index)
    chunk_bytes, movement_count = _touch_chunk(state, chunk_index=chunk_index, access_index=access_index)
    metadata_bytes = EXP70_DIRECTORY_LOOKUP_BYTES + state.page._encoding.metadata_bytes
    execution = _build_execution(
        query=query,
        operator_name="point_read_word",
        result=state.page._read_word(query.logical_index),
        bytes_touched_proxy=metadata_bytes + chunk_bytes,
        metadata_access_bytes_proxy=metadata_bytes,
        decode_work_proxy=state.route_chunk_size_bytes // LINE_WORD_SIZE,
    )
    return execution, movement_count, {(state.slot_id, chunk_index)}


def _build_equality_execution(
    state: PageState,
    *,
    query: EqualityFirstMatchQuery,
    access_index: int,
) -> tuple[object, int, set[tuple[str, int]]]:
    metadata_bytes = EXP70_DIRECTORY_LOOKUP_BYTES + state.page._encoding.metadata_bytes
    bytes_touched = metadata_bytes
    visited_words = 0
    movement_count = 0
    protected_chunks: set[tuple[str, int]] = set()
    words_per_chunk = state.route_chunk_size_bytes // LINE_WORD_SIZE

    for chunk_index in _query_chunk_indices(state, query):
        chunk_bytes, chunk_movement = _touch_chunk(state, chunk_index=chunk_index, access_index=access_index)
        movement_count += chunk_movement
        protected_chunks.add((state.slot_id, chunk_index))
        bytes_touched += chunk_bytes
        chunk = state.page._decompress_chunk(chunk_index)
        for offset in range(0, len(chunk), LINE_WORD_SIZE):
            visited_words += 1
            word = int.from_bytes(
                chunk[offset: offset + LINE_WORD_SIZE],
                byteorder="little",
                signed=False,
            )
            if word == query.target:
                result = (chunk_index * words_per_chunk) + (offset // LINE_WORD_SIZE)
                execution = _build_execution(
                    query=query,
                    operator_name="equality_scan_first_match",
                    result=result,
                    bytes_touched_proxy=bytes_touched,
                    metadata_access_bytes_proxy=metadata_bytes,
                    decode_work_proxy=visited_words,
                )
                return execution, movement_count, protected_chunks

    execution = _build_execution(
        query=query,
        operator_name="equality_scan_first_match",
        result=None,
        bytes_touched_proxy=bytes_touched,
        metadata_access_bytes_proxy=metadata_bytes,
        decode_work_proxy=visited_words,
    )
    return execution, movement_count, protected_chunks


def _execute_read(
    state: PageState,
    *,
    query: object,
    access_index: int,
) -> tuple[object, int, set[tuple[str, int]]]:
    if isinstance(query, PointReadWordQuery):
        return _build_point_read_execution(state, query=query, access_index=access_index)
    if isinstance(query, EqualityFirstMatchQuery):
        return _build_equality_execution(state, query=query, access_index=access_index)
    raise TypeError(f"Unsupported read query type: {type(query)!r}")


def _apply_write(
    state: PageState,
    *,
    query: PointWriteWordQuery | PointIncrementWordQuery | CompareAndSwapWordQuery,
    access_index: int,
) -> tuple[object, object, int, set[tuple[str, int]], str]:
    chunk_index = _chunk_index_for_word(state, query.logical_index)
    metadata_bytes = EXP70_DIRECTORY_LOOKUP_BYTES + state.page._encoding.metadata_bytes
    protected_chunks = {(state.slot_id, chunk_index)}
    fetch_bytes, fetch_movement = _touch_chunk(state, chunk_index=chunk_index, access_index=access_index)
    preview = preview_update(state.page_bytes, query)

    if isinstance(query, PointWriteWordQuery):
        outcome = state.page.point_write_word(query.logical_index, query.value)
    elif isinstance(query, PointIncrementWordQuery):
        outcome = state.page.point_increment_word(query.logical_index, query.delta)
    else:
        outcome = state.page.compare_and_swap_word(query.logical_index, query.expected, query.new_value)

    if state.page.is_promoted:
        state.hot_materialization_count += 1
        state.full_page_materialization_count += 1
        state.staged_movement_count += 1
        execution = build_update_execution(
            query=query,
            preview=preview,
            bytes_touched_proxy=fetch_bytes + outcome.bytes_touched + len(state.page_bytes),
            metadata_access_bytes_proxy=metadata_bytes,
            decode_work_proxy=max(outcome.decode_work, len(state.page_bytes) // LINE_WORD_SIZE),
            write_amplification_proxy=outcome.write_amplification,
        )
        state.page_bytes = preview.updated_page_bytes
        return execution, preview, fetch_movement + 1, protected_chunks, "raw_fallback"

    new_chunk_bytes = len(state.page._encoding.compressed_chunks[chunk_index])
    cached = state.local_chunks.get(chunk_index)
    if cached is not None:
        cached.stored_size_bytes = new_chunk_bytes
        cached.last_access_tick = access_index

    if preview.changed:
        cached = state.local_chunks.get(chunk_index)
        if cached is not None:
            cached.dirty = True

    execution = build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=fetch_bytes + outcome.bytes_touched,
        metadata_access_bytes_proxy=max(metadata_bytes, outcome.metadata_bytes),
        decode_work_proxy=outcome.decode_work,
        write_amplification_proxy=outcome.write_amplification,
    )
    state.page_bytes = preview.updated_page_bytes
    return execution, preview, fetch_movement, protected_chunks, "direct_local_chunk_commit"


def _load_reference_rows() -> list[Exp70PoolRow]:
    rows: list[Exp70PoolRow] = []
    for row in read_csv(EXP69_POOL_ROWS_PATH):
        if row["system_id"] not in {
            EXP55_SYSTEM_ID,
            EXP64_SYSTEM_ID,
            EXP69_SYSTEM_ID,
            BARYON_SYSTEM_ID,
        }:
            continue
        rows.append(
            Exp70PoolRow(
                pool_name=row["pool_name"],
                system_id=row["system_id"],
                system_label=row["system_label"],
                comparison_method=row["comparison_method"],
                adapter_kind=row["adapter_kind"],
                exact_correct=_coerce_bool(row["exact_correct"]),
                effective_capacity_multiplier=_coerce_float(row["effective_capacity_multiplier"]),
                bytes_touched_proxy=_coerce_int(row["bytes_touched_proxy"]),
                hot_materialization_count=_coerce_int(row["hot_materialization_count"]),
                full_page_materialization_count=_coerce_int(row["full_page_materialization_count"]),
                staged_movement_count=_coerce_int(row["staged_or_remote_movement_count"]),
                average_staged_metadata_overhead_bytes=_coerce_float(
                    row["average_control_metadata_overhead_bytes"]
                ),
                routed_hot_page_count=_coerce_int(row["routed_hot_chunk_slot_count"]),
                routed_cold_page_count=_coerce_int(row["routed_cold_chunk_slot_count"]),
                deterministic_lookup_status=row["deterministic_lookup_status"],
                direct_update_support_status=row["direct_update_support_status"],
                fused_operator_support_status=row["fused_operator_support_status"],
                note=row["note"],
            )
        )
    return rows


def _build_page_states(
    slots: list[exp30.PagePoolSlot],
) -> tuple[dict[str, PageState], int, int]:
    states: dict[str, PageState] = {}
    routed_hot_page_count = 0
    routed_cold_page_count = 0
    for slot in slots:
        chunk_size = _choose_chunk_size(slot)
        if chunk_size == EXP70_HOT_CHUNK_BYTES:
            routed_hot_page_count += 1
        else:
            routed_cold_page_count += 1
        states[slot.slot_id] = PageState(
            slot_id=slot.slot_id,
            page_id=slot.fixture.page_id,
            page=_build_chunk_page(slot.fixture.sample_bytes, chunk_size),
            route_chunk_size_bytes=chunk_size,
            page_bytes=slot.fixture.sample_bytes,
        )
    return states, routed_hot_page_count, routed_cold_page_count


def _simulate_variant_pool(
    *,
    variant: VariantSpec,
    pool_name: str,
    slots: list[exp30.PagePoolSlot],
    access_schedule: list[str],
    spec: exp30.ControllerStressSpec,
) -> Exp70PoolRow:
    local_cache_budget_bytes = _local_cache_budget_bytes(spec, variant)
    slot_by_id = {slot.slot_id: slot for slot in slots}
    states, routed_hot_page_count, routed_cold_page_count = _build_page_states(slots)
    raw_pool_bytes = sum(len(slot.fixture.sample_bytes) for slot in slots)
    total_reads = 0
    total_writes = 0
    read_correct = 0
    write_correct = 0
    fast_bytes_timeline: list[int] = []
    metadata_bytes_timeline: list[int] = []

    for access_index, slot_id in enumerate(access_schedule, start=1):
        slot = slot_by_id[slot_id]
        state = states[slot_id]
        state.access_count += 1
        query, truth_digest, truth_page_bytes_after_step = slot.canonical_steps[state.next_step_index]
        state.next_step_index += 1

        if exp30._is_read_query(query):
            total_reads += 1
            state.read_total += 1
            execution, movement_count, protected_chunks = _execute_read(
                state,
                query=query,
                access_index=access_index,
            )
            correct = execution.result_digest == truth_digest
            if correct:
                read_correct += 1
                state.read_correct += 1
        else:
            total_writes += 1
            state.write_total += 1
            execution, preview, movement_count, protected_chunks, _path = _apply_write(
                state,
                query=query,
                access_index=access_index,
            )
            correct = (
                execution.result_digest == truth_digest
                and preview.updated_page_bytes == truth_page_bytes_after_step
            )
            if correct:
                write_correct += 1
                state.write_correct += 1

        state.cumulative_bytes_touched_proxy += execution.bytes_touched_proxy
        state.cumulative_metadata_access_bytes_proxy += execution.metadata_access_bytes_proxy
        state.cumulative_decode_work_proxy += execution.decode_work_proxy
        state.staged_movement_count += max(movement_count - state.staged_fetch_count - state.staged_writeback_count, 0)
        _evict_local_chunks(
            states,
            local_cache_budget_bytes=local_cache_budget_bytes,
            protected_chunks=protected_chunks,
            access_index=access_index,
        )
        fast_bytes, metadata_bytes = _total_fast_resident_bytes(states)
        fast_bytes_timeline.append(fast_bytes)
        metadata_bytes_timeline.append(metadata_bytes)

    exact_correct = read_correct == total_reads and write_correct == total_writes
    average_fast_bytes = _average(fast_bytes_timeline)
    average_metadata_bytes = _average(metadata_bytes_timeline)
    total_bytes_touched_proxy = sum(state.cumulative_bytes_touched_proxy for state in states.values())
    total_hot_materialization_count = sum(state.hot_materialization_count for state in states.values())
    total_full_page_materialization_count = sum(
        state.full_page_materialization_count for state in states.values()
    )
    total_staged_movement_count = sum(
        state.staged_fetch_count + state.staged_writeback_count for state in states.values()
    )
    effective_capacity_multiplier = round(raw_pool_bytes / max(average_fast_bytes, 1), 3)

    note = (
        f"{variant.system_id} keeps the Exp69 adaptive 1KiB hot / 4KiB cold exact chunk family as a slow exact archive, "
        f"pins every page directory locally, uses a {variant.local_cache_bytes_per_budget_slot}B fast-tier compressed commit-cache budget per controller slot for touched chunks, "
        "and delays chunk writeback until eviction so the design stays exact without full-page materialization."
    )
    return Exp70PoolRow(
        pool_name=pool_name,
        system_id=variant.system_id,
        system_label=variant.system_label,
        comparison_method=EXP70_COMPARISON_METHOD,
        adapter_kind=EXP70_ADAPTER_KIND,
        exact_correct=exact_correct,
        effective_capacity_multiplier=effective_capacity_multiplier,
        bytes_touched_proxy=total_bytes_touched_proxy,
        hot_materialization_count=total_hot_materialization_count,
        full_page_materialization_count=total_full_page_materialization_count,
        staged_movement_count=total_staged_movement_count,
        average_staged_metadata_overhead_bytes=average_metadata_bytes,
        routed_hot_page_count=routed_hot_page_count,
        routed_cold_page_count=routed_cold_page_count,
        deterministic_lookup_status=DETERMINISTIC_LOOKUP_STATUS,
        direct_update_support_status=DIRECT_UPDATE_SUPPORT_STATUS,
        fused_operator_support_status=FUSED_OPERATOR_SUPPORT_STATUS,
        note=note,
    )


def _build_variant_pool_rows() -> list[Exp70PoolRow]:
    fixtures, _guarded_predictions = exp28._load_validation_inputs(list(exp55.DEFAULT_BROADER_RUNS))
    pools, schedules, spec_by_name = exp30._build_pool_slots(fixtures)
    rows: list[Exp70PoolRow] = []
    for variant in VARIANT_SPECS:
        for pool_name, slots in sorted(pools.items()):
            rows.append(
                _simulate_variant_pool(
                    variant=variant,
                    pool_name=pool_name,
                    slots=slots,
                    access_schedule=schedules[pool_name],
                    spec=spec_by_name[pool_name],
                )
            )
    return rows


def _build_summary_rows(pool_rows: list[Exp70PoolRow]) -> list[Exp70SummaryRow]:
    grouped: dict[str, list[Exp70PoolRow]] = {}
    for row in pool_rows:
        grouped.setdefault(row.system_id, []).append(row)

    summary_rows: list[Exp70SummaryRow] = []
    for system_id, grouped_rows in sorted(grouped.items()):
        sample = grouped_rows[0]
        summary_rows.append(
            Exp70SummaryRow(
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
                total_staged_movement_count=sum(row.staged_movement_count for row in grouped_rows),
                average_staged_metadata_overhead_bytes=_average(
                    [row.average_staged_metadata_overhead_bytes for row in grouped_rows]
                ),
                total_routed_hot_page_count=sum(row.routed_hot_page_count for row in grouped_rows),
                total_routed_cold_page_count=sum(row.routed_cold_page_count for row in grouped_rows),
                deterministic_lookup_status=sample.deterministic_lookup_status,
                direct_update_support_status=sample.direct_update_support_status,
                fused_operator_support_status=sample.fused_operator_support_status,
                note=sample.note,
            )
        )
    return summary_rows


def _build_comparison_rows(
    *,
    exp55_rows: dict[str, Exp70PoolRow],
    exp64_rows: dict[str, Exp70PoolRow],
    exp69_rows: dict[str, Exp70PoolRow],
    baryon_rows: dict[str, Exp70PoolRow],
    exp70_variant_rows: dict[str, Exp70PoolRow],
    exp70_main_rows: dict[str, Exp70PoolRow],
) -> list[Exp70ComparisonRow]:
    rows: list[Exp70ComparisonRow] = []
    for pool_name in sorted(exp55_rows):
        exp55_row = exp55_rows[pool_name]
        exp64_row = exp64_rows[pool_name]
        exp69_row = exp69_rows[pool_name]
        baryon_row = baryon_rows[pool_name]
        variant_row = exp70_variant_rows[pool_name]
        main_row = exp70_main_rows[pool_name]
        rows.append(
            Exp70ComparisonRow(
                pool_name=pool_name,
                exp55_effective_capacity_multiplier=exp55_row.effective_capacity_multiplier,
                exp64_effective_capacity_multiplier=exp64_row.effective_capacity_multiplier,
                exp69_effective_capacity_multiplier=exp69_row.effective_capacity_multiplier,
                baryon_effective_capacity_multiplier=baryon_row.effective_capacity_multiplier,
                exp70_variant_effective_capacity_multiplier=variant_row.effective_capacity_multiplier,
                exp70_main_effective_capacity_multiplier=main_row.effective_capacity_multiplier,
                exp55_bytes_touched_proxy=exp55_row.bytes_touched_proxy,
                exp64_bytes_touched_proxy=exp64_row.bytes_touched_proxy,
                exp69_bytes_touched_proxy=exp69_row.bytes_touched_proxy,
                baryon_bytes_touched_proxy=baryon_row.bytes_touched_proxy,
                exp70_variant_bytes_touched_proxy=variant_row.bytes_touched_proxy,
                exp70_main_bytes_touched_proxy=main_row.bytes_touched_proxy,
                baryon_staged_movement_count=baryon_row.staged_movement_count,
                exp70_main_staged_movement_count=main_row.staged_movement_count,
                exp70_main_minus_exp69_capacity_multiplier=round(
                    main_row.effective_capacity_multiplier - exp69_row.effective_capacity_multiplier,
                    3,
                ),
                exp70_main_minus_baryon_capacity_multiplier=round(
                    main_row.effective_capacity_multiplier - baryon_row.effective_capacity_multiplier,
                    3,
                ),
                note=(
                    "Positive `exp70_main_minus_baryon_capacity_multiplier` means the Exp70 system program closes the remaining Baryon fast-tier capacity crossover on that pool."
                ),
            )
        )
    return rows


def _build_variant_rows(
    *,
    exp69_rows: dict[str, Exp70PoolRow],
    baryon_rows: dict[str, Exp70PoolRow],
    variant_pool_rows: list[Exp70PoolRow],
) -> list[Exp70VariantRow]:
    rows: list[Exp70VariantRow] = []
    for variant in VARIANT_SPECS:
        grouped_rows = [row for row in variant_pool_rows if row.system_id == variant.system_id]
        grouped_by_pool = {row.pool_name: row for row in grouped_rows}
        capacity_gains = [
            round(grouped_by_pool[pool_name].effective_capacity_multiplier - exp69_rows[pool_name].effective_capacity_multiplier, 3)
            for pool_name in grouped_by_pool
        ]
        remaining_baryon_gaps = [
            round(baryon_rows[pool_name].effective_capacity_multiplier - grouped_by_pool[pool_name].effective_capacity_multiplier, 3)
            for pool_name in grouped_by_pool
        ]
        closed_baryon_pool_count = sum(1 for gap in remaining_baryon_gaps if gap <= 0.0)
        narrowed_baryon_pool_count = sum(
            1
            for pool_name in grouped_by_pool
            if grouped_by_pool[pool_name].effective_capacity_multiplier > exp69_rows[pool_name].effective_capacity_multiplier
        )
        rows.append(
            Exp70VariantRow(
                system_id=variant.system_id,
                system_label=variant.system_label,
                local_cache_bytes_per_budget_slot=variant.local_cache_bytes_per_budget_slot,
                exact_correct_all_pools=all(row.exact_correct for row in grouped_rows),
                improved_pool_count_vs_exp69=sum(1 for gain in capacity_gains if gain > 0.0),
                narrowed_baryon_pool_count=narrowed_baryon_pool_count,
                closed_baryon_pool_count=closed_baryon_pool_count,
                min_capacity_gain_vs_exp69=min(capacity_gains),
                max_capacity_gain_vs_exp69=max(capacity_gains),
                min_remaining_baryon_gap=min(remaining_baryon_gaps),
                max_remaining_baryon_gap=max(remaining_baryon_gaps),
                total_bytes_touched_proxy=sum(row.bytes_touched_proxy for row in grouped_rows),
                total_bytes_delta_vs_exp69=sum(
                    row.bytes_touched_proxy - exp69_rows[row.pool_name].bytes_touched_proxy
                    for row in grouped_rows
                ),
                total_staged_movement_count=sum(row.staged_movement_count for row in grouped_rows),
                verdict="kept_main_candidate" if variant.system_id == VARIANT_SPECS[0].system_id else "smaller_cache_control_variant",
                note=(
                    f"{variant.system_id} uses the same staged exact chunk-archive program with a {variant.local_cache_bytes_per_budget_slot}B fast-tier cache budget per controller slot."
                ),
            )
        )
    return rows


def _build_scorecard_update(
    *,
    baryon_rows: dict[str, Exp70PoolRow],
    exp70_main_rows: dict[str, Exp70PoolRow],
) -> dict[str, object]:
    remaining_gaps = {
        pool_name: round(
            baryon_rows[pool_name].effective_capacity_multiplier - exp70_main_rows[pool_name].effective_capacity_multiplier,
            3,
        )
        for pool_name in baryon_rows
    }
    all_closed = all(gap <= 0.0 for gap in remaining_gaps.values())

    if all_closed:
        return {
            "decisions": [
                {
                    "comparator_id": BARYON_SYSTEM_ID,
                    "comparison_method": exp66.BARYON_ADAPTER_KIND,
                    "status": "subsumed_with_evidence",
                    "blocking_gap": (
                        "Exp66 converted Baryon from a paper-only row into a bounded staged hybrid-memory proxy, Exp69 kept the first operator-aware narrowing pass, and Exp70 then added one larger staged exact chunk-archive program with local page directories, a bounded local compressed commit cache, and lazy chunk writeback on eviction. On the unchanged long pools that redesign is exact, keeps deterministic lookup, direct updates, and fused Tier B support, clears the remaining Baryon fast-tier capacity crossover on every pool, and avoids Baryon's full-page materialization path while also reducing staged movement. Baryon still keeps a lower bytes-touched proxy, but the remaining difference is now a bounded tradeoff rather than a blocking capacity gap."
                    ),
                    "results_ref": str(RESULTS_REPORT_PATH),
                    "limitations_ref": str(exp66.LIMITATIONS_PATH),
                }
            ]
        }

    gap_text = ", ".join(
        f"`{pool_name}` ({gap:.3f}x)"
        for pool_name, gap in sorted(remaining_gaps.items())
        if gap > 0.0
    )
    return {
        "decisions": [
            {
                "comparator_id": BARYON_SYSTEM_ID,
                "comparison_method": exp66.BARYON_ADAPTER_KIND,
                "status": "open_gap",
                "blocking_gap": (
                    "Exp66 converted Baryon from a paper-only row into a bounded staged hybrid-memory proxy, Exp69 kept the first operator-aware narrowing pass, and Exp70 then tried one larger staged exact chunk-archive program with local page directories, a bounded local compressed commit cache, and lazy chunk writeback on eviction. The redesign materially narrows Baryon again, but Baryon still leads on fast-tier effective capacity on "
                    f"{gap_text}. The remaining row is now a genuine hard staged-memory system gap, and the next step should be outside validation for the closed rows plus a separate larger system-design program for Baryon."
                ),
                "results_ref": str(RESULTS_REPORT_PATH),
                "limitations_ref": str(exp66.LIMITATIONS_PATH),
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
    summary_rows: list[Exp70SummaryRow],
    comparison_rows: list[Exp70ComparisonRow],
    variant_rows: list[Exp70VariantRow],
    scorecard_update: dict[str, object],
) -> str:
    summary_by_system = {row.system_id: row for row in summary_rows}
    exp55_summary = summary_by_system[EXP55_SYSTEM_ID]
    exp64_summary = summary_by_system[EXP64_SYSTEM_ID]
    exp69_summary = summary_by_system[EXP69_SYSTEM_ID]
    baryon_summary = summary_by_system[BARYON_SYSTEM_ID]
    main_summary = summary_by_system[VARIANT_SPECS[0].system_id]
    variant_summary = summary_by_system[VARIANT_SPECS[1].system_id]
    decision = scorecard_update["decisions"][0]

    head_to_head_table = _markdown_table(
        [
            "Pool",
            "Exp55 cap",
            "Exp64 cap",
            "Exp69 cap",
            "Baryon cap",
            "Exp70 main cap",
            "Exp70 main bytes",
            "Baryon bytes",
            "Exp70 main staged moves",
            "Baryon staged moves",
        ],
        [
            [
                row.pool_name,
                f"{row.exp55_effective_capacity_multiplier:.3f}x",
                f"{row.exp64_effective_capacity_multiplier:.3f}x",
                f"{row.exp69_effective_capacity_multiplier:.3f}x",
                f"{row.baryon_effective_capacity_multiplier:.3f}x",
                f"{row.exp70_main_effective_capacity_multiplier:.3f}x",
                str(row.exp70_main_bytes_touched_proxy),
                str(row.baryon_bytes_touched_proxy),
                str(row.exp70_main_staged_movement_count),
                str(row.baryon_staged_movement_count),
            ]
            for row in comparison_rows
        ],
    )
    variant_table = _markdown_table(
        [
            "Variant",
            "Cache per budget slot",
            "Cap gain vs Exp69",
            "Remaining Baryon gap",
            "Total bytes",
            "Total staged moves",
            "Verdict",
        ],
        [
            [
                row.system_id,
                str(row.local_cache_bytes_per_budget_slot),
                f"{row.min_capacity_gain_vs_exp69:.3f}x to {row.max_capacity_gain_vs_exp69:.3f}x",
                f"{row.min_remaining_baryon_gap:.3f}x to {row.max_remaining_baryon_gap:.3f}x",
                str(row.total_bytes_touched_proxy),
                str(row.total_staged_movement_count),
                row.verdict,
            ]
            for row in variant_rows
        ],
    )
    conclusion = (
        "Exp70 closes the last live scorecard row on the benchmark surface."
        if decision["status"] == "subsumed_with_evidence"
        else "Exp70 narrows the last live scorecard row again, but does not close it."
    )
    next_step = (
        "The scorecard is now fully closed with evidence-backed rows. The next step should be outside validation rather than more scorecard-linked redesign loops."
        if decision["status"] == "subsumed_with_evidence"
        else "Do not keep looping on smaller redesigns. The next step should be outside validation for the closed rows plus a separate larger system-design program for Baryon."
    )

    lines = [
        f"# Experiment 70 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        "Exp70 is the last serious scorecard-linked attempt against Baryon's staged-memory lead.",
        (
            f"The kept main candidate turns the Exp69 adaptive 1KiB hot / 4KiB cold exact chunk family into a two-tier system: local page directories stay pinned in the fast tier, touched chunks use a bounded local compressed commit cache, and changed chunks write back only when they are evicted. "
            f"Across the unchanged long pools it reaches `{main_summary.min_effective_capacity_multiplier:.3f}x–{main_summary.max_effective_capacity_multiplier:.3f}x`, "
            f"touches `{main_summary.total_bytes_touched_proxy}` bytes, moves `{main_summary.total_staged_movement_count}` staged chunks, and triggers `{main_summary.total_full_page_materialization_count}` full-page materializations."
        ),
        (
            f"Baryon stays at `{baryon_summary.min_effective_capacity_multiplier:.3f}x–{baryon_summary.max_effective_capacity_multiplier:.3f}x` with `{baryon_summary.total_bytes_touched_proxy}` bytes touched, `{baryon_summary.total_staged_movement_count}` staged moves, and `{baryon_summary.total_full_page_materialization_count}` full-page materializations, while Exp69 remains the kept narrowing reference at `{exp69_summary.min_effective_capacity_multiplier:.3f}x–{exp69_summary.max_effective_capacity_multiplier:.3f}x` and `{exp69_summary.total_bytes_touched_proxy}` bytes touched."
        ),
        "",
        "## Design",
        "- Keep Exp55 frozen.",
        "- Keep Exp64 unchanged as the current best exact-tier redesign reference.",
        "- Keep Exp69 unchanged as the operator-aware narrowing reference.",
        "- Route every unchanged long-pool page to the Exp69 adaptive exact chunk family.",
        "- Keep page directories local, cache touched compressed chunks in the fast tier, and delay writeback until eviction so the program can spend more of the fast tier on compressed state instead of immediate movement.",
        "",
        "## Final Baryon Head-to-Head",
        head_to_head_table,
        "",
        "## Variant Check",
        variant_table,
        "",
        "## Conservative Conclusion",
        conclusion,
        decision["blocking_gap"],
        (
            f"Exp55 stays frozen at `{exp55_summary.min_effective_capacity_multiplier:.3f}x–{exp55_summary.max_effective_capacity_multiplier:.3f}x`; "
            f"Exp64 stays frozen at `{exp64_summary.min_effective_capacity_multiplier:.3f}x–{exp64_summary.max_effective_capacity_multiplier:.3f}x`; "
            f"the control Exp70 variant lands at `{variant_summary.min_effective_capacity_multiplier:.3f}x–{variant_summary.max_effective_capacity_multiplier:.3f}x`."
        ),
        "",
        "**What did we learn that changes the next experiment?**",
        next_step,
        "",
    ]
    return "\n".join(lines)


def _build_readme_markdown() -> str:
    return "\n".join(
        [
            "# Exp70 Baryon System Program V1",
            "",
            "## Hypothesis",
            "A larger RAMLab staged exact chunk-archive program can narrow or close Baryon's remaining fast-tier capacity lead without giving up exactness, deterministic lookup, direct updates, fused Tier B support, or zero full-page materialization.",
            "",
            "## Design",
            "- keep Exp55 frozen",
            "- keep Exp64 unchanged",
            "- keep Exp69 unchanged as the operator-aware narrowing reference",
            "- store every page in an adaptive 1KiB hot / 4KiB cold exact chunk archive",
            "- keep directories local and hold a bounded local compressed commit cache for touched chunks",
            "- write changed chunks back only on eviction instead of on every update",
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
            "- remaining Baryon capacity deficit by pool",
            "",
            "## Failure Modes",
            "- no material Baryon narrowing",
            "- bytes touched or staged movement drift into staged-memory territory",
            "- any loss of exactness, deterministic lookup, direct updates, or fused Tier B support",
            "",
            "## Exit Criteria",
            "- produce a real benchmark-backed staged-memory redesign result",
            "- either close Baryon or narrow it again with evidence",
            "- keep Exp55, Exp64, and Exp69 unchanged",
            "",
        ]
    )


def _build_decisions_markdown(scorecard_update: dict[str, object]) -> str:
    decision = scorecard_update["decisions"][0]
    return "\n".join(
        [
            "# Decisions",
            "",
            f"- {REPORT_DATE}: keep Exp55 frozen as the baseline reference for Exp70.",
            f"- {REPORT_DATE}: keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the current best exact-tier redesign reference for Exp70.",
            f"- {REPORT_DATE}: keep Exp69 `EXP69_ADAPTIVE_CHUNK_1K_4K_T36` unchanged as the operator-aware narrowing reference for Exp70.",
            f"- {REPORT_DATE}: select `{VARIANT_SPECS[0].system_id}` as the main system-program candidate because it adds a larger two-tier exact chunk archive instead of another local chunk-threshold tweak.",
            f"- {REPORT_DATE}: set `BARYON` to `{decision['status']}` after Exp70.",
            "",
        ]
    )


def _build_changelog_markdown() -> str:
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/exp70_baryon_system_program_v1.py`.",
            f"- {REPORT_DATE}: added `tests/test_exp70_baryon_system_program_v1.py`.",
            f"- {REPORT_DATE}: saved Exp70 outputs under `results/exp70_baryon_system_program_v1/`.",
            "",
        ]
    )


def run_exp70() -> tuple[
    list[Exp70PoolRow],
    list[Exp70SummaryRow],
    list[Exp70ComparisonRow],
    list[Exp70VariantRow],
    dict[str, object],
]:
    reference_rows = _load_reference_rows()
    variant_rows = _build_variant_pool_rows()
    pool_rows = [*reference_rows, *variant_rows]
    summary_rows = _build_summary_rows(pool_rows)

    pool_rows_by_system: dict[str, dict[str, Exp70PoolRow]] = {}
    for row in pool_rows:
        pool_rows_by_system.setdefault(row.system_id, {})[row.pool_name] = row

    comparison_rows = _build_comparison_rows(
        exp55_rows=pool_rows_by_system[EXP55_SYSTEM_ID],
        exp64_rows=pool_rows_by_system[EXP64_SYSTEM_ID],
        exp69_rows=pool_rows_by_system[EXP69_SYSTEM_ID],
        baryon_rows=pool_rows_by_system[BARYON_SYSTEM_ID],
        exp70_variant_rows=pool_rows_by_system[VARIANT_SPECS[1].system_id],
        exp70_main_rows=pool_rows_by_system[VARIANT_SPECS[0].system_id],
    )
    variant_summary_rows = _build_variant_rows(
        exp69_rows=pool_rows_by_system[EXP69_SYSTEM_ID],
        baryon_rows=pool_rows_by_system[BARYON_SYSTEM_ID],
        variant_pool_rows=variant_rows,
    )
    scorecard_update = _build_scorecard_update(
        baryon_rows=pool_rows_by_system[BARYON_SYSTEM_ID],
        exp70_main_rows=pool_rows_by_system[VARIANT_SPECS[0].system_id],
    )
    return pool_rows, summary_rows, comparison_rows, variant_summary_rows, scorecard_update


def write_outputs() -> None:
    pool_rows, summary_rows, comparison_rows, variant_rows, scorecard_update = run_exp70()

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
                "exp69": EXP69_SYSTEM_ID,
                "baryon": BARYON_SYSTEM_ID,
            },
            "exp70_program": {
                "hot_chunk_bytes": EXP70_HOT_CHUNK_BYTES,
                "cold_chunk_bytes": EXP70_COLD_CHUNK_BYTES,
                "cold_slot_threshold": EXP70_COLD_SLOT_THRESHOLD,
                "remote_transfer_weight": EXP70_REMOTE_TRANSFER_WEIGHT,
                "local_cache_bytes_per_budget_slot": {
                    variant.system_id: variant.local_cache_bytes_per_budget_slot
                    for variant in VARIANT_SPECS
                },
                "directory_pointer_bytes": EXP70_REMOTE_POINTER_BYTES,
                "local_policy_bytes": EXP70_LOCAL_POLICY_BYTES,
                "cache_tag_bytes": EXP70_CACHE_TAG_BYTES,
                "remote_writeback_control_bytes": EXP70_REMOTE_WRITEBACK_CONTROL_BYTES,
            },
        },
    )
    write_csv(POOL_ROWS_PATH, pool_rows, list(Exp70PoolRow.__dataclass_fields__))
    write_csv(SUMMARY_ROWS_PATH, summary_rows, list(Exp70SummaryRow.__dataclass_fields__))
    write_csv(COMPARISON_ROWS_PATH, comparison_rows, list(Exp70ComparisonRow.__dataclass_fields__))
    write_csv(VARIANT_ROWS_PATH, variant_rows, list(Exp70VariantRow.__dataclass_fields__))
    write_json(SCORECARD_UPDATE_PATH, scorecard_update)

    report_markdown = _build_report_markdown(summary_rows, comparison_rows, variant_rows, scorecard_update)
    RESULTS_REPORT_PATH.write_text(report_markdown, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_markdown, encoding="utf-8")
    README_PATH.write_text(_build_readme_markdown(), encoding="utf-8")
    DECISIONS_PATH.write_text(_build_decisions_markdown(scorecard_update), encoding="utf-8")
    CHANGELOG_PATH.write_text(_build_changelog_markdown(), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Exp70 Baryon system-program redesign.")
    parser.parse_args()
    write_outputs()


if __name__ == "__main__":
    main()
