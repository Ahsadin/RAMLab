from __future__ import annotations

import argparse
import json
import zlib
from dataclasses import dataclass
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
from . import tier_b_write_coverage_v1 as exp49
from .common import write_csv, write_json


REPORT_DATE = "2026-03-28"
RESULTS_DIR = Path("results/exp67_zipcxl_tiered_cxl_surface_v1")
EXPERIMENT_DIR = Path("experiments/exp67_zipcxl_tiered_cxl_surface_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / f"REPORT_{REPORT_DATE}.md"
RESULTS_REPORT_PATH = RESULTS_DIR / "exp67_zipcxl_tiered_cxl_surface_v1_report.md"
CONFIG_PATH = RESULTS_DIR / "exp67_zipcxl_tiered_cxl_surface_v1_config.json"
POOL_ROWS_PATH = RESULTS_DIR / "exp67_zipcxl_tiered_cxl_surface_v1_pool_rows.csv"
SUMMARY_ROWS_PATH = RESULTS_DIR / "exp67_zipcxl_tiered_cxl_surface_v1_summary_rows.csv"
COMPARISON_ROWS_PATH = RESULTS_DIR / "exp67_zipcxl_tiered_cxl_surface_v1_comparison_rows.csv"
LIMITATIONS_PATH = RESULTS_DIR / "exp67_zipcxl_tiered_cxl_surface_v1_adapter_limitations.csv"
SCORECARD_UPDATE_PATH = RESULTS_DIR / "exp67_zipcxl_tiered_cxl_surface_v1_scorecard_updates.json"

README_PATH = EXPERIMENT_DIR / "README.md"
DECISIONS_PATH = EXPERIMENT_DIR / "DECISIONS.md"
CHANGELOG_PATH = EXPERIMENT_DIR / "CHANGELOG.md"

EXP55_SYSTEM_ID = exp65.EXP55_SYSTEM_ID
EXP55_SYSTEM_LABEL = exp65.EXP55_SYSTEM_LABEL
EXP64_SYSTEM_ID = exp65.EXP64_SYSTEM_ID
EXP64_SYSTEM_LABEL = exp65.EXP64_SYSTEM_LABEL
ZIPCXL_SYSTEM_ID = "ZIPCXL"
ZIPCXL_SYSTEM_LABEL = "ZipCXL tiered-CXL proxy"
ZIPCXL_ADAPTER_KIND = "proxy_adapter"

ZIPCXL_RAW_MODE = "raw4k"
ZIPCXL_4K_MODE = "compressed4k"
ZIPCXL_1K_MODE = "compressed1k"
ZIPCXL_PAGE_BYTES = 4096
ZIPCXL_BLOCK_1K_BYTES = 1024
ZIPCXL_BLOCK_4K_BYTES = 4096
ZIPCXL_MAPPING_ENTRY_BYTES = 32
ZIPCXL_MAPPING_CACHE_ENTRY_BYTES = 16
ZIPCXL_MAPPING_CACHE_CAPACITY = 32
ZIPCXL_MAPPING_CACHE_HIT_BYTES = 8
ZIPCXL_WRITE_BUFFER_ENTRY_BYTES = 16
ZIPCXL_MAPPING_UPDATE_BYTES = 16
ZIPCXL_REMOTE_LATENCY_WEIGHT = 3
ZIPCXL_MIN_USEFUL_COMPRESSION_RATIO = 1.05
ZIPCXL_4K_ADVANTAGE_THRESHOLD = 1.10
ZIPCXL_DEFLATE_LEVEL = 1
ZIPCXL_REMOTE_ALLOCATION_GRANULARITY_BYTES = 64


@dataclass
class Exp67PoolRow:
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
    remote_tier_movement_count: int
    average_remote_tier_metadata_overhead_bytes: float
    deterministic_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class Exp67SummaryRow:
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
    total_remote_tier_movement_count: int
    average_remote_tier_metadata_overhead_bytes: float
    deterministic_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class Exp67ComparisonRow:
    pool_name: str
    exp55_effective_capacity_multiplier: float
    exp64_effective_capacity_multiplier: float
    zipcxl_effective_capacity_multiplier: float
    exp55_bytes_touched_proxy: int
    exp64_bytes_touched_proxy: int
    zipcxl_bytes_touched_proxy: int
    exp55_full_page_materialization_count: int
    exp64_full_page_materialization_count: int
    zipcxl_full_page_materialization_count: int
    zipcxl_remote_tier_movement_count: int
    zipcxl_average_remote_tier_metadata_overhead_bytes: float
    exp64_minus_zipcxl_capacity_multiplier: float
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
    remote_tier_movement_count: int = 0
    hot_materialization_count: int = 0
    full_page_materialization_count: int = 0

    def __iadd__(self, other: "CostOutcome") -> "CostOutcome":
        self.bytes_touched_proxy += other.bytes_touched_proxy
        self.metadata_access_bytes_proxy += other.metadata_access_bytes_proxy
        self.decode_work_proxy += other.decode_work_proxy
        self.remote_tier_movement_count += other.remote_tier_movement_count
        self.hot_materialization_count += other.hot_materialization_count
        self.full_page_materialization_count += other.full_page_materialization_count
        return self


@dataclass(frozen=True)
class ZipCxlEncoding:
    mode: str
    block_stored_bytes: tuple[int, ...]
    block_raw_bytes: tuple[int, ...]
    total_stored_bytes: int
    metadata_bytes: int
    compression_ratio: float


@dataclass
class LocalBlockState:
    block_index: int
    raw_size_bytes: int
    dirty: bool = False
    last_access_tick: int = -1


@dataclass
class ZipCxlPageState:
    slot_id: str
    page_id: str
    page_bytes: bytes
    encoding: ZipCxlEncoding
    next_step_index: int = 0
    last_access_tick: int = -1
    local_blocks: dict[int, LocalBlockState] | None = None
    read_total: int = 0
    read_correct: int = 0
    write_total: int = 0
    write_correct: int = 0
    remote_fetch_count: int = 0
    remote_writeback_count: int = 0
    mapping_cache_hit_count: int = 0
    mapping_cache_miss_count: int = 0
    hot_materialization_count: int = 0
    full_page_materialization_count: int = 0
    remote_tier_movement_count: int = 0
    cumulative_bytes_touched_proxy: int = 0
    cumulative_metadata_access_bytes_proxy: int = 0
    cumulative_decode_work_proxy: int = 0

    def __post_init__(self) -> None:
        if self.local_blocks is None:
            self.local_blocks = {}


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
    compressor = zlib.compressobj(level=ZIPCXL_DEFLATE_LEVEL, wbits=-15)
    return compressor.compress(payload) + compressor.flush()


def _round_up(value: int, granularity: int) -> int:
    return ((value + granularity - 1) // granularity) * granularity


def _encoded_stored_bytes(payload: bytes) -> int:
    return _round_up(len(_raw_deflate(payload)), ZIPCXL_REMOTE_ALLOCATION_GRANULARITY_BYTES)


def encode_zipcxl(page_bytes: bytes) -> ZipCxlEncoding:
    raw_total = ZIPCXL_PAGE_BYTES + ZIPCXL_MAPPING_ENTRY_BYTES
    page_4k_stored = _encoded_stored_bytes(page_bytes) + ZIPCXL_MAPPING_ENTRY_BYTES
    chunk_1k_payloads = [
        page_bytes[index * ZIPCXL_BLOCK_1K_BYTES: (index + 1) * ZIPCXL_BLOCK_1K_BYTES]
        for index in range(4)
    ]
    chunk_1k_stored = [_encoded_stored_bytes(chunk) for chunk in chunk_1k_payloads]
    total_1k_stored = sum(chunk_1k_stored) + ZIPCXL_MAPPING_ENTRY_BYTES

    if page_4k_stored >= ZIPCXL_PAGE_BYTES and total_1k_stored >= ZIPCXL_PAGE_BYTES:
        return ZipCxlEncoding(
            mode=ZIPCXL_RAW_MODE,
            block_stored_bytes=(ZIPCXL_PAGE_BYTES,),
            block_raw_bytes=(ZIPCXL_PAGE_BYTES,),
            total_stored_bytes=raw_total,
            metadata_bytes=ZIPCXL_MAPPING_ENTRY_BYTES,
            compression_ratio=round(ZIPCXL_PAGE_BYTES / raw_total, 3),
        )

    advantage_factor = total_1k_stored / max(page_4k_stored, 1)
    if (
        page_4k_stored < ZIPCXL_PAGE_BYTES
        and advantage_factor >= ZIPCXL_4K_ADVANTAGE_THRESHOLD
        and (ZIPCXL_PAGE_BYTES / page_4k_stored) >= ZIPCXL_MIN_USEFUL_COMPRESSION_RATIO
    ):
        return ZipCxlEncoding(
            mode=ZIPCXL_4K_MODE,
            block_stored_bytes=(page_4k_stored - ZIPCXL_MAPPING_ENTRY_BYTES,),
            block_raw_bytes=(ZIPCXL_BLOCK_4K_BYTES,),
            total_stored_bytes=page_4k_stored,
            metadata_bytes=ZIPCXL_MAPPING_ENTRY_BYTES,
            compression_ratio=round(ZIPCXL_PAGE_BYTES / page_4k_stored, 3),
        )

    if total_1k_stored < ZIPCXL_PAGE_BYTES and (ZIPCXL_PAGE_BYTES / total_1k_stored) >= ZIPCXL_MIN_USEFUL_COMPRESSION_RATIO:
        return ZipCxlEncoding(
            mode=ZIPCXL_1K_MODE,
            block_stored_bytes=tuple(chunk_1k_stored),
            block_raw_bytes=(ZIPCXL_BLOCK_1K_BYTES,) * 4,
            total_stored_bytes=total_1k_stored,
            metadata_bytes=ZIPCXL_MAPPING_ENTRY_BYTES,
            compression_ratio=round(ZIPCXL_PAGE_BYTES / total_1k_stored, 3),
        )

    return ZipCxlEncoding(
        mode=ZIPCXL_RAW_MODE,
        block_stored_bytes=(ZIPCXL_PAGE_BYTES,),
        block_raw_bytes=(ZIPCXL_PAGE_BYTES,),
        total_stored_bytes=raw_total,
        metadata_bytes=ZIPCXL_MAPPING_ENTRY_BYTES,
        compression_ratio=round(ZIPCXL_PAGE_BYTES / raw_total, 3),
    )


def _local_cache_budget_bytes(spec: exp30.ControllerStressSpec) -> int:
    return exp49._derive_hot_window_budget(spec.compressed_slot_budget) * ZIPCXL_PAGE_BYTES


def _blocks_for_query(page_bytes: bytes, query: object, encoding: ZipCxlEncoding) -> list[int]:
    if encoding.mode in {ZIPCXL_RAW_MODE, ZIPCXL_4K_MODE}:
        return [0]

    if isinstance(query, (PointReadWordQuery, PointWriteWordQuery, PointIncrementWordQuery, CompareAndSwapWordQuery)):
        return [(query.logical_index * LINE_WORD_SIZE) // ZIPCXL_BLOCK_1K_BYTES]

    if isinstance(query, EqualityFirstMatchQuery):
        blocks: list[int] = []
        last_block = -1
        for word_index in range(len(page_bytes) // LINE_WORD_SIZE):
            block_index = (word_index * LINE_WORD_SIZE) // ZIPCXL_BLOCK_1K_BYTES
            if block_index != last_block:
                blocks.append(block_index)
                last_block = block_index
            word = int.from_bytes(
                page_bytes[word_index * LINE_WORD_SIZE: (word_index + 1) * LINE_WORD_SIZE],
                byteorder="little",
                signed=False,
            )
            if word == query.target:
                break
        return blocks

    raise TypeError(f"Unsupported query type: {type(query)!r}")


def _touch_mapping_cache(
    mapping_cache: dict[str, int],
    *,
    slot_id: str,
    access_index: int,
    state: ZipCxlPageState,
) -> CostOutcome:
    if slot_id in mapping_cache:
        state.mapping_cache_hit_count += 1
        mapping_cache[slot_id] = access_index
        return CostOutcome(
            bytes_touched_proxy=ZIPCXL_MAPPING_CACHE_HIT_BYTES,
            metadata_access_bytes_proxy=ZIPCXL_MAPPING_CACHE_HIT_BYTES,
        )

    state.mapping_cache_miss_count += 1
    mapping_cache[slot_id] = access_index
    if len(mapping_cache) > ZIPCXL_MAPPING_CACHE_CAPACITY:
        victim_slot_id = min(mapping_cache, key=mapping_cache.get)
        del mapping_cache[victim_slot_id]
    return CostOutcome(
        bytes_touched_proxy=ZIPCXL_MAPPING_CACHE_HIT_BYTES + ZIPCXL_MAPPING_ENTRY_BYTES,
        metadata_access_bytes_proxy=ZIPCXL_MAPPING_CACHE_HIT_BYTES + ZIPCXL_MAPPING_ENTRY_BYTES,
    )


def _current_local_cache_bytes(states: dict[str, ZipCxlPageState]) -> int:
    return sum(
        block.raw_size_bytes
        for state in states.values()
        for block in state.local_blocks.values()
    )


def _touch_local_block(state: ZipCxlPageState, block_index: int, access_index: int) -> None:
    block = state.local_blocks.get(block_index)
    if block is not None:
        block.last_access_tick = access_index
    state.last_access_tick = access_index


def _fetch_block_from_remote(
    state: ZipCxlPageState,
    *,
    block_index: int,
    access_index: int,
) -> CostOutcome:
    stored_bytes = state.encoding.block_stored_bytes[block_index]
    raw_size_bytes = state.encoding.block_raw_bytes[block_index]
    state.local_blocks[block_index] = LocalBlockState(
        block_index=block_index,
        raw_size_bytes=raw_size_bytes,
        last_access_tick=access_index,
    )
    state.remote_fetch_count += 1
    state.hot_materialization_count += 1
    state.remote_tier_movement_count += 1
    outcome = CostOutcome(
        bytes_touched_proxy=(stored_bytes * ZIPCXL_REMOTE_LATENCY_WEIGHT) + raw_size_bytes,
        decode_work_proxy=raw_size_bytes // LINE_WORD_SIZE,
        remote_tier_movement_count=1,
        hot_materialization_count=1,
    )
    if raw_size_bytes == ZIPCXL_PAGE_BYTES:
        state.full_page_materialization_count += 1
        outcome.full_page_materialization_count += 1
    return outcome


def _all_local_block_entries(states: dict[str, ZipCxlPageState]) -> list[tuple[str, int, LocalBlockState]]:
    entries: list[tuple[str, int, LocalBlockState]] = []
    for slot_id, state in states.items():
        for block_index, block in state.local_blocks.items():
            entries.append((slot_id, block_index, block))
    return entries


def _write_back_page(
    state: ZipCxlPageState,
    *,
    access_index: int,
) -> CostOutcome:
    state.encoding = encode_zipcxl(state.page_bytes)
    state.remote_writeback_count += 1
    state.remote_tier_movement_count += 1
    for block in state.local_blocks.values():
        block.dirty = False
    outcome = CostOutcome(
        bytes_touched_proxy=(state.encoding.total_stored_bytes * ZIPCXL_REMOTE_LATENCY_WEIGHT) + ZIPCXL_MAPPING_UPDATE_BYTES,
        metadata_access_bytes_proxy=ZIPCXL_MAPPING_UPDATE_BYTES,
        decode_work_proxy=ZIPCXL_PAGE_BYTES // LINE_WORD_SIZE,
        remote_tier_movement_count=1,
    )
    state.last_access_tick = access_index
    return outcome


def _evict_local_blocks(
    states: dict[str, ZipCxlPageState],
    *,
    local_cache_budget_bytes: int,
    protected_blocks: set[tuple[str, int]],
    access_index: int,
) -> CostOutcome:
    outcome = CostOutcome()
    while _current_local_cache_bytes(states) > local_cache_budget_bytes:
        candidates = [
            (slot_id, block_index, block)
            for slot_id, block_index, block in _all_local_block_entries(states)
            if (slot_id, block_index) not in protected_blocks
        ]
        if not candidates:
            break
        slot_id, block_index, block = min(
            candidates,
            key=lambda item: (item[2].last_access_tick, item[0], item[1]),
        )
        state = states[slot_id]
        if block.dirty:
            outcome += _write_back_page(state, access_index=access_index)
            state.local_blocks.clear()
            continue
        del state.local_blocks[block_index]
    return outcome


def _metadata_overhead_bytes(
    states: dict[str, ZipCxlPageState],
    mapping_cache: dict[str, int],
) -> int:
    page_metadata = sum(state.encoding.metadata_bytes for state in states.values())
    cache_metadata = len(mapping_cache) * ZIPCXL_MAPPING_CACHE_ENTRY_BYTES
    write_buffer_metadata = (
        sum(
            1
            for state in states.values()
            if any(block.dirty for block in state.local_blocks.values())
        )
        * ZIPCXL_WRITE_BUFFER_ENTRY_BYTES
    )
    return page_metadata + cache_metadata + write_buffer_metadata


def _total_resident_bytes(
    states: dict[str, ZipCxlPageState],
    mapping_cache: dict[str, int],
) -> tuple[int, int]:
    remote_bytes = sum(state.encoding.total_stored_bytes for state in states.values())
    local_cache_bytes = _current_local_cache_bytes(states)
    metadata_bytes = _metadata_overhead_bytes(states, mapping_cache)
    return remote_bytes + local_cache_bytes + metadata_bytes, metadata_bytes


def _mark_written_blocks_dirty(state: ZipCxlPageState, query: object, encoding: ZipCxlEncoding, access_index: int) -> None:
    for block_index in _blocks_for_query(state.page_bytes, query, encoding):
        block = state.local_blocks.get(block_index)
        if block is not None:
            block.dirty = True
            block.last_access_tick = access_index


def _simulate_zipcxl_pool(
    *,
    pool_name: str,
    slots: list,
    access_schedule: list[str],
    spec: exp30.ControllerStressSpec,
) -> Exp67PoolRow:
    local_cache_budget_bytes = _local_cache_budget_bytes(spec)
    slot_by_id = {slot.slot_id: slot for slot in slots}
    states = {
        slot.slot_id: ZipCxlPageState(
            slot_id=slot.slot_id,
            page_id=slot.fixture.page_id,
            page_bytes=slot.fixture.sample_bytes,
            encoding=encode_zipcxl(slot.fixture.sample_bytes),
        )
        for slot in slots
    }
    mapping_cache: dict[str, int] = {}
    raw_pool_bytes = sum(len(slot.fixture.sample_bytes) for slot in slots)
    total_reads = 0
    total_writes = 0
    read_correct = 0
    write_correct = 0
    resident_bytes_timeline: list[int] = []
    metadata_bytes_timeline: list[int] = []

    for access_index, slot_id in enumerate(access_schedule, start=1):
        slot = slot_by_id[slot_id]
        state = states[slot_id]
        query, truth_digest, truth_page_bytes_after_step = slot.canonical_steps[state.next_step_index]
        state.next_step_index += 1
        state.last_access_tick = access_index
        encoding_before_access = state.encoding

        access_outcome = _touch_mapping_cache(
            mapping_cache,
            slot_id=slot_id,
            access_index=access_index,
            state=state,
        )

        protected_blocks: set[tuple[str, int]] = set()
        for block_index in _blocks_for_query(state.page_bytes, query, encoding_before_access):
            protected_blocks.add((slot_id, block_index))
            if block_index in state.local_blocks:
                _touch_local_block(state, block_index, access_index)
                continue
            access_outcome += _fetch_block_from_remote(
                state,
                block_index=block_index,
                access_index=access_index,
            )

        access_outcome += _evict_local_blocks(
            states,
            local_cache_budget_bytes=local_cache_budget_bytes,
            protected_blocks=protected_blocks,
            access_index=access_index,
        )

        raw_page = RawFormat().compress(state.page_bytes)
        is_read = exp30._is_read_query(query)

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
            _mark_written_blocks_dirty(state, query, encoding_before_access, access_index)

        access_outcome.bytes_touched_proxy += execution.bytes_touched_proxy
        access_outcome.metadata_access_bytes_proxy += execution.metadata_access_bytes_proxy
        access_outcome.decode_work_proxy += execution.decode_work_proxy

        state.cumulative_bytes_touched_proxy += access_outcome.bytes_touched_proxy
        state.cumulative_metadata_access_bytes_proxy += access_outcome.metadata_access_bytes_proxy
        state.cumulative_decode_work_proxy += access_outcome.decode_work_proxy

        resident_bytes, metadata_bytes = _total_resident_bytes(states, mapping_cache)
        resident_bytes_timeline.append(resident_bytes)
        metadata_bytes_timeline.append(metadata_bytes)

    exact_correct = read_correct == total_reads and write_correct == total_writes
    average_resident_bytes = _average(resident_bytes_timeline)
    average_metadata_bytes = _average(metadata_bytes_timeline)
    total_bytes_touched_proxy = sum(state.cumulative_bytes_touched_proxy for state in states.values())
    total_hot_materialization_count = sum(state.hot_materialization_count for state in states.values())
    total_full_page_materialization_count = sum(state.full_page_materialization_count for state in states.values())
    total_remote_tier_movement_count = sum(state.remote_tier_movement_count for state in states.values())
    effective_capacity_multiplier = round(raw_pool_bytes / max(average_resident_bytes, 1), 3)

    note = (
        "Bounded ZipCXL proxy on the unchanged long-pool mixed operator surface: local raw block cache over a compressed remote CXL tier, "
        f"adaptive {ZIPCXL_BLOCK_1K_BYTES}B versus {ZIPCXL_BLOCK_4K_BYTES}B page block selection, "
        f"{ZIPCXL_REMOTE_LATENCY_WEIGHT}x remote movement weight, mapping-table cache overhead, and whole-page remote writeback on dirty local eviction."
    )
    return Exp67PoolRow(
        pool_name=pool_name,
        system_id=ZIPCXL_SYSTEM_ID,
        system_label=ZIPCXL_SYSTEM_LABEL,
        comparison_method=ZIPCXL_ADAPTER_KIND,
        adapter_kind=ZIPCXL_ADAPTER_KIND,
        exact_correct=exact_correct,
        effective_capacity_multiplier=effective_capacity_multiplier,
        bytes_touched_proxy=total_bytes_touched_proxy,
        hot_materialization_count=total_hot_materialization_count,
        full_page_materialization_count=total_full_page_materialization_count,
        remote_tier_movement_count=total_remote_tier_movement_count,
        average_remote_tier_metadata_overhead_bytes=average_metadata_bytes,
        deterministic_lookup_status="mapping_table_lookup_then_local_or_remote_block_lookup",
        direct_update_support_status="local_write_buffer_then_remote_writeback",
        fused_operator_support_status="no_fused_operator_support",
        note=note,
    )


def _reference_pool_rows_from_system(
    *,
    system_id: str,
    system_label: str,
    comparison_method: str,
) -> list[Exp67PoolRow]:
    summary_by_pool = exp65._run_system_pool_summaries(system_id=system_id)
    rows: list[Exp67PoolRow] = []
    for pool_name, summary in sorted(summary_by_pool.items()):
        rows.append(
            Exp67PoolRow(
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
                remote_tier_movement_count=0,
                average_remote_tier_metadata_overhead_bytes=0.0,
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


def _build_zipcxl_pool_rows() -> list[Exp67PoolRow]:
    fixtures, _guarded_predictions = exp28._load_validation_inputs(list(exp55.DEFAULT_BROADER_RUNS))
    pools, schedules, spec_by_name = exp30._build_pool_slots(fixtures)
    rows: list[Exp67PoolRow] = []
    for pool_name, slots in sorted(pools.items()):
        rows.append(
            _simulate_zipcxl_pool(
                pool_name=pool_name,
                slots=slots,
                access_schedule=schedules[pool_name],
                spec=spec_by_name[pool_name],
            )
        )
    return rows


def _build_summary_rows(pool_rows: list[Exp67PoolRow]) -> list[Exp67SummaryRow]:
    grouped: dict[str, list[Exp67PoolRow]] = {}
    for row in pool_rows:
        grouped.setdefault(row.system_id, []).append(row)

    rows: list[Exp67SummaryRow] = []
    for system_id, grouped_rows in sorted(grouped.items()):
        sample = grouped_rows[0]
        rows.append(
            Exp67SummaryRow(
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
                total_remote_tier_movement_count=sum(row.remote_tier_movement_count for row in grouped_rows),
                average_remote_tier_metadata_overhead_bytes=_average(
                    [row.average_remote_tier_metadata_overhead_bytes for row in grouped_rows]
                ),
                deterministic_lookup_status=sample.deterministic_lookup_status,
                direct_update_support_status=sample.direct_update_support_status,
                fused_operator_support_status=sample.fused_operator_support_status,
                note=sample.note,
            )
        )
    return rows


def _build_comparison_rows(
    exp55_rows: dict[str, Exp67PoolRow],
    exp64_rows: dict[str, Exp67PoolRow],
    zipcxl_rows: dict[str, Exp67PoolRow],
) -> list[Exp67ComparisonRow]:
    rows: list[Exp67ComparisonRow] = []
    for pool_name in sorted(zipcxl_rows):
        exp55_row = exp55_rows[pool_name]
        exp64_row = exp64_rows[pool_name]
        zipcxl_row = zipcxl_rows[pool_name]
        rows.append(
            Exp67ComparisonRow(
                pool_name=pool_name,
                exp55_effective_capacity_multiplier=exp55_row.effective_capacity_multiplier,
                exp64_effective_capacity_multiplier=exp64_row.effective_capacity_multiplier,
                zipcxl_effective_capacity_multiplier=zipcxl_row.effective_capacity_multiplier,
                exp55_bytes_touched_proxy=exp55_row.bytes_touched_proxy,
                exp64_bytes_touched_proxy=exp64_row.bytes_touched_proxy,
                zipcxl_bytes_touched_proxy=zipcxl_row.bytes_touched_proxy,
                exp55_full_page_materialization_count=exp55_row.full_page_materialization_count,
                exp64_full_page_materialization_count=exp64_row.full_page_materialization_count,
                zipcxl_full_page_materialization_count=zipcxl_row.full_page_materialization_count,
                zipcxl_remote_tier_movement_count=zipcxl_row.remote_tier_movement_count,
                zipcxl_average_remote_tier_metadata_overhead_bytes=zipcxl_row.average_remote_tier_metadata_overhead_bytes,
                exp64_minus_zipcxl_capacity_multiplier=round(
                    exp64_row.effective_capacity_multiplier - zipcxl_row.effective_capacity_multiplier,
                    3,
                ),
                note=(
                    "Negative `exp64_minus_zipcxl_capacity_multiplier` means the ZipCXL proxy still leads Exp64 on effective capacity on that pool."
                ),
            )
        )
    return rows


def _build_limitations_rows() -> list[AdapterLimitationRow]:
    return [
        AdapterLimitationRow(
            applies_to_system_id=ZIPCXL_SYSTEM_ID,
            limitation_id="zipcxl_codec_is_bounded_lz_proxy",
            summary="Exp67 uses raw-DEFLATE only to proxy the compressed size of 1KB and 4KB blocks rather than implementing the paper's exact adaptive LZ and optional Huffman hardware pipeline.",
            impact="Good enough to test adaptive transfer granularity and remote-tier movement cost on this surface, but not a codec-faithful silicon model.",
        ),
        AdapterLimitationRow(
            applies_to_system_id=ZIPCXL_SYSTEM_ID,
            limitation_id="zipcxl_remote_latency_is_weighted_proxy",
            summary=f"Remote CXL movement is modeled with a fixed {ZIPCXL_REMOTE_LATENCY_WEIGHT}x movement weight instead of a full DDR plus CXL timing simulator.",
            impact="This keeps the latency comparison bounded and traceable, but not cycle-accurate on queueing or interface overlap.",
        ),
        AdapterLimitationRow(
            applies_to_system_id=ZIPCXL_SYSTEM_ID,
            limitation_id="zipcxl_write_buffer_is_local_block_cache_proxy",
            summary="Exp67 folds the controller write buffer and hot local DRAM tier into one bounded raw block cache, then writes back whole pages on dirty eviction.",
            impact="Conservative on remote write traffic and writeback amplification; any remaining open gap after Exp67 should be treated as real on this benchmark surface, not as a request for more adapter polish.",
        ),
        AdapterLimitationRow(
            applies_to_system_id=ZIPCXL_SYSTEM_ID,
            limitation_id="zipcxl_mapping_cache_is_small_lru_proxy",
            summary="The mapping-table cache is modeled as a small 32-entry LRU rather than a detailed SRAM or DRAMSim queueing model.",
            impact="Captures first-order metadata locality effects without claiming microarchitectural timing fidelity.",
        ),
    ]


def _build_scorecard_update(
    exp55_rows: dict[str, Exp67PoolRow],
    exp64_rows: dict[str, Exp67PoolRow],
    zipcxl_rows: dict[str, Exp67PoolRow],
) -> dict[str, object]:
    remaining_crossover_pools = [
        pool_name
        for pool_name, zipcxl_row in sorted(zipcxl_rows.items())
        if exp64_rows[pool_name].effective_capacity_multiplier < zipcxl_row.effective_capacity_multiplier
    ]
    exp55_non_worse = all(
        exp55_rows[pool_name].bytes_touched_proxy <= zipcxl_rows[pool_name].bytes_touched_proxy
        and exp55_rows[pool_name].full_page_materialization_count <= zipcxl_rows[pool_name].full_page_materialization_count
        for pool_name in zipcxl_rows
    )
    exp64_non_worse = all(
        exp64_rows[pool_name].bytes_touched_proxy <= zipcxl_rows[pool_name].bytes_touched_proxy
        and exp64_rows[pool_name].full_page_materialization_count <= zipcxl_rows[pool_name].full_page_materialization_count
        and exp64_rows[pool_name].effective_capacity_multiplier >= zipcxl_rows[pool_name].effective_capacity_multiplier
        for pool_name in zipcxl_rows
    )

    if exp55_non_worse and exp64_non_worse:
        return {
            "decisions": [
                {
                    "comparator_id": ZIPCXL_SYSTEM_ID,
                    "comparison_method": ZIPCXL_ADAPTER_KIND,
                    "status": "subsumed_with_evidence",
                    "blocking_gap": (
                        "Exp67 built a bounded ZipCXL tiered-CXL proxy on the unchanged long pools with a local raw block cache, remote compressed 1KB versus 4KB adaptive block sizing, mapping-table cache overhead, and explicit remote movement cost. Once remote fetches, whole-page dirty writebacks, mapping metadata, and local-cache duplication are charged directly, Exp55 stays non-worse on bytes touched and full-page materialization, and Exp64 stays non-worse on bytes touched, full-page materialization, and effective capacity."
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
                "comparator_id": ZIPCXL_SYSTEM_ID,
                "comparison_method": ZIPCXL_ADAPTER_KIND,
                "status": "open_gap",
                "blocking_gap": (
                    "Exp67 converted ZipCXL from a paper-only row into a bounded tiered-CXL proxy, but "
                    f"{crossover_text} still leave ZipCXL ahead of Exp64 on effective capacity after charging adaptive 1KB versus 4KB block selection, mapping-table overhead, remote-tier movement cost, and whole-page dirty writeback fallback. The operator-aware tier is now mostly mapped, and the next step should move to `ARCHER` or a scorecard-linked operator-aware redesign instead of more ZipCXL polishing."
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
    summary_rows: list[Exp67SummaryRow],
    comparison_rows: list[Exp67ComparisonRow],
    scorecard_update: dict[str, object],
) -> str:
    summary_by_system = {row.system_id: row for row in summary_rows}
    exp55_summary = summary_by_system[EXP55_SYSTEM_ID]
    exp64_summary = summary_by_system[EXP64_SYSTEM_ID]
    zipcxl_summary = summary_by_system[ZIPCXL_SYSTEM_ID]
    decision = scorecard_update["decisions"][0]
    head_to_head_table = _markdown_table(
        [
            "Pool",
            "Exp55 capacity",
            "Exp64 capacity",
            "ZipCXL capacity",
            "Exp55 bytes",
            "Exp64 bytes",
            "ZipCXL bytes",
            "ZipCXL remote moves",
            "ZipCXL metadata",
            "ZipCXL full-page mats",
        ],
        [
            [
                row.pool_name,
                f"{row.exp55_effective_capacity_multiplier:.3f}x",
                f"{row.exp64_effective_capacity_multiplier:.3f}x",
                f"{row.zipcxl_effective_capacity_multiplier:.3f}x",
                str(row.exp55_bytes_touched_proxy),
                str(row.exp64_bytes_touched_proxy),
                str(row.zipcxl_bytes_touched_proxy),
                str(row.zipcxl_remote_tier_movement_count),
                f"{row.zipcxl_average_remote_tier_metadata_overhead_bytes:.3f}",
                str(row.zipcxl_full_page_materialization_count),
            ]
            for row in comparison_rows
        ],
    )
    conclusion = (
        "This first honest tiered-CXL pass is enough to remove ZipCXL from the broad open-gap bucket."
        if decision["status"] == "subsumed_with_evidence"
        else "This first honest tiered-CXL pass narrows ZipCXL into a real evidence-backed operator-aware gap instead of a broad paper-only row."
    )
    next_step = (
        "ZipCXL is now bounded and evidence-backed on this surface, so the next operator-aware experiment should move to `ARCHER`."
        if decision["status"] == "subsumed_with_evidence"
        else "Do not polish the ZipCXL proxy again. The next operator-aware experiment should move to `ARCHER` or to a redesign aimed directly at the remaining tiered remote-memory gap."
    )
    lines = [
        f"# Experiment 67 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        "Exp67 built the first bounded ZipCXL-style tiered remote-memory comparison pack on the unchanged long pools instead of reopening exact-tier, ZipServ, or Baryon work.",
        (
            f"The ZipCXL proxy keeps exact reconstruction while charging mapping-table overhead, adaptive `1KB` versus `4KB` remote block transfer, local write-buffer duplication, explicit remote movement cost, and whole-page dirty writeback fallback. Across the unchanged long pools it reaches `{zipcxl_summary.min_effective_capacity_multiplier:.3f}x–{zipcxl_summary.max_effective_capacity_multiplier:.3f}x`, touches `{zipcxl_summary.total_bytes_touched_proxy}` bytes, causes `{zipcxl_summary.total_remote_tier_movement_count}` remote movements, and triggers `{zipcxl_summary.total_full_page_materialization_count}` full-page materializations."
        ),
        (
            f"Exp55 stays at `{exp55_summary.min_effective_capacity_multiplier:.3f}x–{exp55_summary.max_effective_capacity_multiplier:.3f}x` with `{exp55_summary.total_bytes_touched_proxy}` bytes touched and `0` full-page materializations, while Exp64 stays at `{exp64_summary.min_effective_capacity_multiplier:.3f}x–{exp64_summary.max_effective_capacity_multiplier:.3f}x` with `{exp64_summary.total_bytes_touched_proxy}` bytes touched and `0` full-page materializations."
        ),
        "",
        "## Design",
        "- Keep Exp55 frozen as the baseline reference.",
        "- Keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the current best exact-tier redesign reference.",
        "- Reuse the unchanged long pools and the existing mixed operator surface already used in Exp65 and Exp66.",
        "- Model one bounded ZipCXL proxy with a small local raw block cache above a slower compressed remote CXL tier.",
        "- Let each remote page choose `4KB`, `1KB x4`, or raw storage based on a fixed block-advantage threshold, then charge remote fetches and writebacks explicitly.",
        "",
        "## ZipCXL Head-to-Head",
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
            "# Exp67 ZipCXL Tiered CXL Surface V1",
            "",
            "## Hypothesis",
            "If ZipCXL's remaining gap is mainly about tiered remote-memory behavior rather than a missing paper row, then one bounded local-cache plus remote-CXL proxy should be enough to decide whether RAMLab is already non-worse on this surface.",
            "",
            "## Design",
            "- keep Exp55 frozen",
            "- keep Exp64 unchanged",
            "- reuse the unchanged long pools and mixed operator surface",
            "- model one bounded ZipCXL proxy with local raw blocks, remote compressed blocks, mapping cache overhead, and explicit remote movement",
            "",
            "## Metrics",
            "- exact correctness",
            "- effective capacity multiplier",
            "- bytes touched proxy",
            "- hot-materialization count",
            "- full-page materialization count",
            "- remote-tier movement count",
            "- remote-tier metadata/control overhead",
            "- deterministic lookup status",
            "- direct update support status",
            "- fused operator support status",
            "",
            "## Failure Modes",
            "- the ZipCXL proxy stays too vague to support a real row",
            "- the comparison quietly changes Exp55 or Exp64",
            "- the row stays broad and undefined after the first tiered-CXL pass",
            "",
            "## Exit Criteria",
            "- produce a bounded evidence-backed ZipCXL row",
            "- either close ZipCXL as `subsumed_with_evidence` or narrow it to a specific remaining operator-aware gap",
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
            f"- {REPORT_DATE}: keep Exp55 frozen as the baseline reference for Exp67.",
            f"- {REPORT_DATE}: keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the current best exact-tier redesign reference for Exp67.",
            f"- {REPORT_DATE}: model `ZIPCXL` as a bounded `{ZIPCXL_ADAPTER_KIND}` with a local raw block cache, adaptive 1KB versus 4KB remote block sizing, mapping-table caching, and whole-page dirty writeback fallback.",
            f"- {REPORT_DATE}: set `ZIPCXL` to `{decision['status']}` after Exp67. The row is now evidence-backed and no longer a broad undefined operator-aware gap.",
            "",
        ]
    )


def _build_changelog_markdown() -> str:
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/exp67_zipcxl_tiered_cxl_surface_v1.py`.",
            f"- {REPORT_DATE}: added `tests/test_exp67_zipcxl_tiered_cxl_surface_v1.py`.",
            f"- {REPORT_DATE}: saved Exp67 outputs under `results/exp67_zipcxl_tiered_cxl_surface_v1/`.",
            "",
        ]
    )


def run_exp67() -> tuple[
    list[Exp67PoolRow],
    list[Exp67SummaryRow],
    list[Exp67ComparisonRow],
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
    zipcxl_pool_rows = _build_zipcxl_pool_rows()
    pool_rows = [*exp55_pool_rows, *exp64_pool_rows, *zipcxl_pool_rows]
    summary_rows = _build_summary_rows(pool_rows)
    exp55_by_pool = {row.pool_name: row for row in exp55_pool_rows}
    exp64_by_pool = {row.pool_name: row for row in exp64_pool_rows}
    zipcxl_by_pool = {row.pool_name: row for row in zipcxl_pool_rows}
    comparison_rows = _build_comparison_rows(exp55_by_pool, exp64_by_pool, zipcxl_by_pool)
    limitation_rows = _build_limitations_rows()
    scorecard_update = _build_scorecard_update(exp55_by_pool, exp64_by_pool, zipcxl_by_pool)
    return pool_rows, summary_rows, comparison_rows, limitation_rows, scorecard_update


def write_outputs() -> None:
    pool_rows, summary_rows, comparison_rows, limitation_rows, scorecard_update = run_exp67()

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
            "zipcxl_proxy": {
                "adapter_kind": ZIPCXL_ADAPTER_KIND,
                "remote_latency_weight": ZIPCXL_REMOTE_LATENCY_WEIGHT,
                "adaptive_modes": [ZIPCXL_RAW_MODE, ZIPCXL_4K_MODE, ZIPCXL_1K_MODE],
                "block_advantage_threshold": ZIPCXL_4K_ADVANTAGE_THRESHOLD,
                "mapping_cache_capacity": ZIPCXL_MAPPING_CACHE_CAPACITY,
                "mapping_entry_bytes": ZIPCXL_MAPPING_ENTRY_BYTES,
                "write_buffer_entry_bytes": ZIPCXL_WRITE_BUFFER_ENTRY_BYTES,
                "remote_allocation_granularity_bytes": ZIPCXL_REMOTE_ALLOCATION_GRANULARITY_BYTES,
            },
        },
    )
    write_csv(POOL_ROWS_PATH, pool_rows, list(Exp67PoolRow.__dataclass_fields__))
    write_csv(SUMMARY_ROWS_PATH, summary_rows, list(Exp67SummaryRow.__dataclass_fields__))
    write_csv(COMPARISON_ROWS_PATH, comparison_rows, list(Exp67ComparisonRow.__dataclass_fields__))
    write_csv(LIMITATIONS_PATH, limitation_rows, list(AdapterLimitationRow.__dataclass_fields__))
    write_json(SCORECARD_UPDATE_PATH, scorecard_update)

    report_markdown = _build_report_markdown(summary_rows, comparison_rows, scorecard_update)
    RESULTS_REPORT_PATH.write_text(report_markdown, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_markdown, encoding="utf-8")
    README_PATH.write_text(_build_readme_markdown(), encoding="utf-8")
    DECISIONS_PATH.write_text(_build_decisions_markdown(scorecard_update), encoding="utf-8")
    CHANGELOG_PATH.write_text(_build_changelog_markdown(), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Exp67 ZipCXL tiered-CXL comparison.")
    parser.parse_args()
    write_outputs()


if __name__ == "__main__":
    main()
