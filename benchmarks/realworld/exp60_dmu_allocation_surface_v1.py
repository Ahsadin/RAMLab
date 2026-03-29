from __future__ import annotations

import argparse
import json
import math
import zlib
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from simulator.page_formats.base import CompressionStats, PromotablePage, replace_range
from simulator.page_formats.raw import RawFormat

from . import controller_deployment_v1 as exp30
from . import exact_tier_head_to_head_v1 as exp57
from . import irregular_boundary_v3 as exp29
from . import operator_aware_family_redesign_v2 as exp55
from . import stack_broader_v3 as exp28
from . import tier_b_write_coverage_v1 as exp49
from .common import write_csv, write_json


REPORT_DATE = "2026-03-27"
RESULTS_DIR = Path("results/exp60_dmu_allocation_surface_v1")
EXPERIMENT_DIR = Path("experiments/exp60_dmu_allocation_surface_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / f"REPORT_{REPORT_DATE}.md"
RESULTS_REPORT_PATH = RESULTS_DIR / "exp60_dmu_allocation_surface_v1_report.md"
CONFIG_PATH = RESULTS_DIR / "exp60_dmu_allocation_surface_v1_config.json"
POOL_ROWS_PATH = RESULTS_DIR / "exp60_dmu_allocation_surface_v1_pool_rows.csv"
SUMMARY_ROWS_PATH = RESULTS_DIR / "exp60_dmu_allocation_surface_v1_summary_rows.csv"
LIMITATIONS_PATH = RESULTS_DIR / "exp60_dmu_allocation_surface_v1_adapter_limitations.csv"
SCORECARD_UPDATE_PATH = RESULTS_DIR / "exp60_dmu_allocation_surface_v1_scorecard_updates.json"

EXP55_SYSTEM_ID = exp57.EXP55_SYSTEM_ID
EXP55_SYSTEM_LABEL = exp57.EXP55_SYSTEM_LABEL
DMU_SYSTEM_ID = "DMU"
DMU_STACK_NAME = "DMU_ALLOCATION_SURFACE_PROXY_V1"
DMU_TRANSLATION_BYTES = 8
DMU_CONTROL_BLOCK_BYTES = 64
DMU_ALLOCATION_UNIT_BYTES = 64
DMU_MIN_USEFUL_COMPRESSION_RATIO = 1.15
DMU_DEFLATE_LEVEL = 1

_BASE_COMPRESS_UNDERLYING_FORMAT = exp29._compress_underlying_format
_BASE_BUILD_STACK_START_STATE = exp29._build_stack_start_state


@dataclass
class Exp60PoolRow:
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
    allocation_relocation_count: int
    average_allocator_tail_slack_bytes: float
    deterministic_line_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    normal_read_requires_full_page_materialization: bool
    normal_update_requires_full_page_materialization: bool
    note: str


@dataclass
class Exp60SummaryRow:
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
    total_allocation_relocation_count: int
    average_allocator_tail_slack_bytes: float
    deterministic_line_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class DmuEncoding:
    compressed_payload: bytes
    payload_bytes: int
    size_class_bytes: int
    translation_bytes: int
    compression_ratio: float


@dataclass
class DmuWorkingSetPageState(exp49.WorkingSetPageState):
    allocation_relocation_count: int = 0


class DmuProxyPage(PromotablePage):
    def __init__(self, original: bytes, encoding: DmuEncoding | None):
        super().__init__(original, "DMU_PROXY")
        self._encoding = encoding
        if encoding is None:
            self._promote_to_raw(original)

    def _read_compressed(self, offset: int, length: int) -> bytes:
        return self._decompress_compressed()[offset: offset + length]

    def _write_compressed(self, offset: int, data: bytes) -> None:
        updated_page = replace_range(self._decompress_compressed(), offset, data)
        next_encoding = encode_dmu_proxy(updated_page)
        if next_encoding is None:
            self._promote_to_raw(updated_page)
            self._record_write_amplification(self._original_size)
            return
        self._encoding = next_encoding
        self._record_write_amplification(next_encoding.size_class_bytes)

    def _stats_compressed(self) -> CompressionStats:
        return CompressionStats(
            format_name="DMU_PROXY",
            original_size=self._original_size,
            stored_size=self._encoding.size_class_bytes,
            metadata_bytes=self._encoding.translation_bytes,
            random_access_cost=self._original_size // exp57.LINE_WORD_SIZE,
            write_amplification=self._write_amplification,
            promoted_to_raw=False,
            notes={
                "payload_bytes": self._encoding.payload_bytes,
                "size_class_bytes": self._encoding.size_class_bytes,
                "compression_ratio": round(self._encoding.compression_ratio, 3),
            },
        )

    def _decompress_compressed(self) -> bytes:
        return zlib.decompress(self._encoding.compressed_payload, wbits=-15)


def _raw_deflate(page_bytes: bytes) -> bytes:
    compressor = zlib.compressobj(level=DMU_DEFLATE_LEVEL, wbits=-15)
    return compressor.compress(page_bytes) + compressor.flush()


def _round_up_dmu_size_class(payload_bytes: int) -> int:
    return max(
        DMU_ALLOCATION_UNIT_BYTES,
        ((payload_bytes + DMU_ALLOCATION_UNIT_BYTES - 1) // DMU_ALLOCATION_UNIT_BYTES) * DMU_ALLOCATION_UNIT_BYTES,
    )


def encode_dmu_proxy(page_bytes: bytes) -> DmuEncoding | None:
    compressed_payload = _raw_deflate(page_bytes)
    payload_bytes = len(compressed_payload)
    size_class_bytes = _round_up_dmu_size_class(payload_bytes)
    total_stored_bytes = size_class_bytes + DMU_TRANSLATION_BYTES
    compression_ratio = len(page_bytes) / total_stored_bytes
    if total_stored_bytes >= len(page_bytes):
        return None
    if compression_ratio < DMU_MIN_USEFUL_COMPRESSION_RATIO:
        return None
    return DmuEncoding(
        compressed_payload=compressed_payload,
        payload_bytes=payload_bytes,
        size_class_bytes=size_class_bytes,
        translation_bytes=DMU_TRANSLATION_BYTES,
        compression_ratio=compression_ratio,
    )


def build_dmu_proxy_probe_page(page_bytes: bytes) -> tuple[DmuProxyPage | None, str]:
    encoding = encode_dmu_proxy(page_bytes)
    if encoding is None:
        return None, "DMU proxy left the page uncompressed because the bounded raw-DEFLATE payload did not clear the paper's 1.15x usefulness threshold."
    return DmuProxyPage(page_bytes, encoding), ""


def _exp60_compress_underlying_format(format_name: str, page_bytes: bytes) -> tuple[str, object, bool, str]:
    if format_name == DMU_STACK_NAME:
        page, note = build_dmu_proxy_probe_page(page_bytes)
        if page is None:
            return "RAW", RawFormat().compress(page_bytes), False, note
        return format_name, page, True, ""
    return _BASE_COMPRESS_UNDERLYING_FORMAT(format_name, page_bytes)


def _exp60_build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str):
    if stack_name != DMU_STACK_NAME:
        return _BASE_BUILD_STACK_START_STATE(fixture, guarded_predictions, stack_name)
    current_format, page, started_compressed, note = _exp60_compress_underlying_format(stack_name, fixture.sample_bytes)
    return exp29.exp18.StackStartState(
        current_format=current_format,
        page=page,
        started_compressed=started_compressed,
        routed_family_label=fixture.probe_family_label if current_format != "RAW" else "RAW",
        routed_format_name=stack_name if current_format != "RAW" else "RAW",
        note=note or f"{DMU_STACK_NAME} routed the page through the bounded DMU allocation proxy.",
    )


@contextmanager
def _patched_dmu_model():
    original_compress = exp29._compress_underlying_format
    original_build = exp29._build_stack_start_state
    exp29._compress_underlying_format = _exp60_compress_underlying_format
    exp29._build_stack_start_state = _exp60_build_stack_start_state
    try:
        yield
    finally:
        exp29._compress_underlying_format = original_compress
        exp29._build_stack_start_state = original_build


def _build_dmu_initial_state(
    slot,
    *,
    guarded_predictions: dict[str, str],
) -> DmuWorkingSetPageState:
    base_state = exp49._build_initial_state(
        slot,
        guarded_predictions=guarded_predictions,
        stack_name=DMU_STACK_NAME,
    )
    return DmuWorkingSetPageState(**base_state.__dict__)


def _dmu_pack_size_classes(size_classes: list[int]) -> tuple[int, int]:
    packed_bytes = 0
    slack_bytes = 0
    for size_class in sorted(set(size_classes)):
        count = size_classes.count(size_class)
        slots_per_page = max(1, _page_size_bytes() // size_class)
        machine_pages = math.ceil(count / slots_per_page)
        class_bytes = machine_pages * _page_size_bytes()
        packed_bytes += class_bytes
        slack_bytes += class_bytes - (count * size_class)
    return packed_bytes, slack_bytes


def _page_size_bytes() -> int:
    return 4096


def _dmu_total_resident_bytes(states: dict[str, DmuWorkingSetPageState]) -> tuple[int, int]:
    raw_bytes = 0
    size_classes: list[int] = []
    for state in states.values():
        if exp49._hot_copy_active(state) or not exp49._backing_is_compressed(state):
            raw_bytes += state.raw_size_bytes
        else:
            size_classes.append(state.backing_page.stats().stored_size)
    packed_bytes, slack_bytes = _dmu_pack_size_classes(size_classes)
    translation_bytes = len(states) * DMU_TRANSLATION_BYTES
    control_block_bytes = DMU_CONTROL_BLOCK_BYTES if states else 0
    return raw_bytes + packed_bytes + translation_bytes + control_block_bytes, slack_bytes


def _allocator_signature(backing_format: str, backing_page: object) -> str:
    if backing_format == "RAW" or getattr(backing_page, "is_promoted", False):
        return "RAW"
    return f"class_{backing_page.stats().stored_size}"


def _dmu_demote_hot_copy(
    state: DmuWorkingSetPageState,
    *,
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
    previous_signature = _allocator_signature(state.backing_format, state.backing_page)

    if state.hot_dirty:
        state.demotion_attempt_count += 1
        if state.routed_format_name != "RAW":
            next_format, next_page, started_compressed, _note = exp29._compress_underlying_format(
                state.routed_format_name,
                current_bytes,
            )
            if started_compressed and next_format != "RAW":
                state.backing_format = next_format
                state.backing_page = next_page
                state.successful_demotion_recompress_count += 1
                state.ever_backed_compressed = True
                next_signature = _allocator_signature(next_format, next_page)
                if next_signature != previous_signature:
                    state.allocation_relocation_count += 1
                bytes_touched += len(current_bytes) + next_page.stats().stored_size
                metadata_bytes += next_page.stats().metadata_bytes
                decode_work += len(current_bytes) // exp57.LINE_WORD_SIZE
                write_amp += next_page.stats().stored_size
            else:
                state.backing_format = "RAW"
                state.backing_page = RawFormat().compress(current_bytes)
                next_signature = "RAW"
                if next_signature != previous_signature:
                    state.allocation_relocation_count += 1
                if previous_signature != "RAW":
                    state.raw_transition_count += 1
                    state.format_promotion_count += 1
                    if state.first_format_promotion_access == 0:
                        state.first_format_promotion_access = access_index
                bytes_touched += len(current_bytes)
                decode_work += len(current_bytes) // exp57.LINE_WORD_SIZE
        else:
            state.backing_format = "RAW"
            state.backing_page = RawFormat().compress(current_bytes)

    exp49._finalize_hot_streak(state)
    state.hot_page = None
    state.hot_dirty = False
    state.hot_last_access_tick = -1
    return exp49.CostOutcome(True, bytes_touched, metadata_bytes, decode_work, write_amp)


def _dmu_enforce_hot_window_budget(
    states: dict[str, DmuWorkingSetPageState],
    *,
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
        outcome = _dmu_demote_hot_copy(
            states[evict_slot_id],
            reason="hot_window_eviction",
            access_index=access_index,
        )
        exp49._record_costs(states[evict_slot_id], outcome)
        total_bytes += outcome.bytes_touched_proxy
        total_meta += outcome.metadata_access_bytes_proxy
        total_decode += outcome.decode_work_proxy
        total_write_amp += outcome.write_amplification_proxy
    return exp49.CostOutcome(True, total_bytes, total_meta, total_decode, total_write_amp)


def _simulate_dmu_pool(
    *,
    pool_name: str,
    slots: list,
    access_schedule: list[str],
    hot_window_budget: int,
    guarded_predictions: dict[str, str],
) -> Exp60PoolRow:
    slot_by_id = {slot.slot_id: slot for slot in slots}
    states = {
        slot.slot_id: _build_dmu_initial_state(slot, guarded_predictions=guarded_predictions)
        for slot in slots
    }
    raw_pool_bytes = sum(len(slot.fixture.sample_bytes) for slot in slots)
    total_reads = 0
    total_writes = 0
    read_correct = 0
    write_correct = 0
    cumulative_bytes = 0
    resident_bytes_timeline: list[int] = []
    allocator_tail_slack_timeline: list[int] = []

    for access_index, slot_id in enumerate(access_schedule, start=1):
        slot = slot_by_id[slot_id]
        state = states[slot_id]
        query, truth_digest, truth_page_bytes_after_step = slot.canonical_steps[state.next_step_index]
        state.next_step_index += 1
        is_read = exp30._is_read_query(query)

        if exp49._hot_copy_active(state):
            served_from = "hot_window"
            current_format = "RAW"
            current_page = state.hot_page
        elif exp49._backing_is_compressed(state):
            materialize_outcome = exp49._materialize_hot_copy(state)
            exp49._record_costs(state, materialize_outcome)
            cumulative_bytes += materialize_outcome.bytes_touched_proxy
            if exp49._hot_copy_active(state):
                served_from = "hot_window"
                current_format = "RAW"
                current_page = state.hot_page
            else:
                served_from = "raw_backing"
                current_format = "RAW"
                current_page = state.backing_page
        else:
            served_from = "raw_backing"
            current_format = "RAW"
            current_page = state.backing_page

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
            preview, execution, _path = exp29.exp23._execute_actual_update(current_format, current_page, query)
            correct = execution.result_digest == truth_digest and preview.updated_page_bytes == truth_page_bytes_after_step
            if correct:
                write_correct += 1
                state.write_correct += 1
            if served_from == "hot_window":
                state.hot_dirty = True

        bytes_touched = execution.bytes_touched_proxy
        metadata_bytes = execution.metadata_access_bytes_proxy
        decode_work = execution.decode_work_proxy
        write_amp = execution.write_amplification_proxy if not is_read else 0
        state.last_access_tick = access_index

        if served_from == "hot_window":
            state.hot_access_count += 1
            if not is_read:
                state.hot_write_count += 1
            state.current_hot_streak_length += 1
            state.hot_last_access_tick = access_index

        cumulative_bytes += bytes_touched
        state.cumulative_bytes_touched_proxy += bytes_touched
        state.cumulative_metadata_access_bytes_proxy += metadata_bytes
        state.cumulative_decode_work_proxy += decode_work
        state.cumulative_write_amplification_proxy += write_amp

        eviction_outcome = _dmu_enforce_hot_window_budget(
            states,
            hot_window_budget=hot_window_budget,
            current_slot_id=slot_id,
            access_index=access_index,
        )
        cumulative_bytes += eviction_outcome.bytes_touched_proxy

        resident_bytes, allocator_tail_slack = _dmu_total_resident_bytes(states)
        resident_bytes_timeline.append(resident_bytes)
        allocator_tail_slack_timeline.append(allocator_tail_slack)

    for state in states.values():
        exp49._finalize_hot_streak(state)

    exact_correct = read_correct == total_reads and write_correct == total_writes
    average_total_resident_bytes = exp49._average(resident_bytes_timeline)
    effective_capacity_multiplier = round(raw_pool_bytes / max(average_total_resident_bytes, 1), 3)
    hot_materialization_count = sum(state.hot_materialization_count for state in states.values())
    average_tail_slack = exp49._average(allocator_tail_slack_timeline)
    relocation_count = sum(state.allocation_relocation_count for state in states.values())
    note = (
        "Bounded DMU allocation proxy: raw-DEFLATE page payloads, 64B ZSMalloc-like size classes, "
        f"64B control block, {DMU_TRANSLATION_BYTES}B/page translation metadata, in-place materialize-on-access behavior, "
        f"average allocator tail slack {average_tail_slack:.3f}B, relocations {relocation_count}."
    )
    return Exp60PoolRow(
        pool_name=pool_name,
        system_id=DMU_SYSTEM_ID,
        system_label="DMU allocation-surface proxy",
        comparison_method="proxy_adapter",
        adapter_kind="exact_tier_adapter",
        exact_correct=exact_correct,
        effective_capacity_multiplier=effective_capacity_multiplier,
        fraction_accesses_served_while_compressed=0.0,
        bytes_touched_proxy=cumulative_bytes,
        hot_materialization_count=hot_materialization_count,
        full_page_materialization_count=hot_materialization_count,
        format_promotion_rate=exp49._round_fraction(
            sum(state.format_promotion_count for state in states.values()),
            max(total_writes, 1),
        ),
        allocation_relocation_count=relocation_count,
        average_allocator_tail_slack_bytes=average_tail_slack,
        deterministic_line_lookup_status="no",
        direct_update_support_status="no",
        fused_operator_support_status="no",
        normal_read_requires_full_page_materialization=True,
        normal_update_requires_full_page_materialization=True,
        note=note,
    )


def _build_baseline_pool_rows() -> list[Exp60PoolRow]:
    baseline_rows = exp57._build_baseline_pool_rows()
    return [
        Exp60PoolRow(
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
            allocation_relocation_count=0,
            average_allocator_tail_slack_bytes=0.0,
            deterministic_line_lookup_status=row.deterministic_line_lookup_status,
            direct_update_support_status=row.direct_update_support_status,
            fused_operator_support_status=row.fused_operator_support_status,
            normal_read_requires_full_page_materialization=row.normal_read_requires_full_page_materialization,
            normal_update_requires_full_page_materialization=row.normal_update_requires_full_page_materialization,
            note=row.note,
        )
        for row in baseline_rows
    ]


def _build_summary_rows(pool_rows: list[Exp60PoolRow]) -> list[Exp60SummaryRow]:
    grouped: dict[str, list[Exp60PoolRow]] = {}
    for row in pool_rows:
        grouped.setdefault(row.system_id, []).append(row)
    summary_rows: list[Exp60SummaryRow] = []
    for system_id, rows in sorted(grouped.items()):
        sample = rows[0]
        average_tail_slack = round(
            sum(row.average_allocator_tail_slack_bytes for row in rows) / len(rows),
            3,
        )
        total_relocations = sum(row.allocation_relocation_count for row in rows)
        summary_note = sample.note
        if system_id == DMU_SYSTEM_ID:
            summary_note = (
                "Bounded DMU allocation proxy summary: raw-DEFLATE page payloads, 64B ZSMalloc-like size classes, "
                f"{DMU_TRANSLATION_BYTES}B/page translation metadata, average allocator tail slack {average_tail_slack:.3f}B, "
                f"total relocations {total_relocations}."
            )
        summary_rows.append(
            Exp60SummaryRow(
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
                total_allocation_relocation_count=total_relocations,
                average_allocator_tail_slack_bytes=average_tail_slack,
                deterministic_line_lookup_status=sample.deterministic_line_lookup_status,
                direct_update_support_status=sample.direct_update_support_status,
                fused_operator_support_status=sample.fused_operator_support_status,
                note=summary_note,
            )
        )
    return summary_rows


def _decision_from_pool_rows(
    baseline_rows: list[Exp60PoolRow],
    comparator_rows: list[Exp60PoolRow],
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
            "comparator_id": DMU_SYSTEM_ID,
            "comparison_method": "proxy_adapter",
            "status": "subsumed_with_evidence",
            "blocking_gap": (
                "Exp60 added a bounded DMU allocation-surface proxy with raw-DEFLATE payload sizing, 64B ZSMalloc-like size classes, per-pool control-block overhead, translation metadata, packing-tail slack, and size-class relocation counts. On the unchanged long pools, Exp55 is non-worse on effective capacity, bytes touched, hot materialization, and promotion rate, so the DMU row closes as evidence-backed subsumption."
            ),
        }
    crossover_text = ", ".join(f"`{pool}`" for pool in crossover_pools) if crossover_pools else "at least one unchanged long pool"
    return {
        "comparator_id": DMU_SYSTEM_ID,
        "comparison_method": "proxy_adapter",
        "status": "open_gap",
        "blocking_gap": (
            f"Exp60 converted DMU from a paper-only row into a bounded allocation-surface proxy, but {crossover_text} still leaves DMU ahead of Exp55 on effective capacity after accounting for size classes, packing-tail slack, translation metadata, and size-change relocations. The remaining DMU gap is now a real exact-tier system gap on this benchmark surface, not just a missing literature row."
        ),
    }


def _build_limitations() -> list[exp57.AdapterLimitationRow]:
    return [
        exp57.AdapterLimitationRow(
            comparator_id=DMU_SYSTEM_ID,
            comparison_method="proxy_adapter",
            limitation_id="dmu_underlying_codec_is_proxy",
            description=(
                "The bounded Exp60 proxy uses raw-DEFLATE page payloads to create page-size variance and recompression pressure; it does not implement the paper's FPGA compressor datapath or its exact TMCC LZ engine."
            ),
            likely_impact_on_results="Could move absolute capacity up or down, but it does not hide allocator slack, relocation pressure, or full-page materialization costs.",
        ),
        exp57.AdapterLimitationRow(
            comparator_id=DMU_SYSTEM_ID,
            comparison_method="proxy_adapter",
            limitation_id="dmu_free_list_state_is_packed_not_explicit",
            description=(
                "The proxy models 64B ZSMalloc-like size classes and per-class tail slack, but it does not simulate each individual free-list mutation or borrow/return event inside the controller."
            ),
            likely_impact_on_results="Conservative on allocator slack, but not a cycle-accurate fragmentation model.",
        ),
        exp57.AdapterLimitationRow(
            comparator_id=DMU_SYSTEM_ID,
            comparison_method="proxy_adapter",
            limitation_id="dmu_fault_handler_not_modeled",
            description=(
                "Exp60 models size-change relocations and materialize-on-access behavior, but not the full compressed-memory-fault grace allocation, cgroup throttling, or spill handler policy from the paper."
            ),
            likely_impact_on_results="Leaves QoS and out-of-budget recovery outside scope; the comparison is about first-order allocation pressure on the unchanged long pools.",
        ),
    ]


def _build_report_text(
    pool_rows: list[Exp60PoolRow],
    summary_rows: list[Exp60SummaryRow],
    decision_row: dict[str, str],
    limitation_rows: list[exp57.AdapterLimitationRow],
) -> str:
    pool_map = {(row.pool_name, row.system_id): row for row in pool_rows}
    baseline = next(row for row in summary_rows if row.system_id == EXP55_SYSTEM_ID)
    dmu = next(row for row in summary_rows if row.system_id == DMU_SYSTEM_ID)
    lines = [
        f"# Experiment 60 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        "Exp60 keeps Exp55 frozen and closes the broad paper-only DMU comparison gap with the first bounded allocation-surface proxy on the unchanged long pools.",
        "The proxy models DMU where it matters for this scorecard row: page-level materialize-on-access behavior, 64B size classes, packing-tail slack, translation/control-block overhead, and relocation pressure when size classes change.",
        "",
        "## Hypothesis",
        "If DMU's remaining gap is mainly about the allocation surface rather than a missing codec detail, then a bounded allocator-aware proxy should be enough to decide whether Exp55 is still non-worse on the unchanged long pools.",
        "",
        "## Bounded DMU Model",
        "- keep Exp55 frozen",
        "- use raw-DEFLATE only as a bounded exact page-payload estimator for the DMU proxy",
        "- round compressed pages to 64B allocation classes, then charge per-class tail slack across the pool",
        "- charge 8B/page translation metadata and one 64B control block per pool",
        "- materialize every compressed-page access to RAW, then recompress only on eviction from the bounded hot set",
        "- count a relocation whenever a dirty page returns to a different allocation class or stops being compressible",
        "",
        "## Head-To-Head Table",
    ]
    for pool_name in sorted({row.pool_name for row in pool_rows}):
        baseline_row = pool_map[(pool_name, EXP55_SYSTEM_ID)]
        dmu_row = pool_map[(pool_name, DMU_SYSTEM_ID)]
        lines.append(
            f"- `{pool_name}`: Exp55 `{baseline_row.effective_capacity_multiplier:.3f}x` / `{baseline_row.bytes_touched_proxy}` bytes / `{baseline_row.hot_materialization_count}` hot-materializations; DMU `{dmu_row.effective_capacity_multiplier:.3f}x` / `{dmu_row.bytes_touched_proxy}` / `{dmu_row.hot_materialization_count}` / relocations `{dmu_row.allocation_relocation_count}` / avg-tail-slack `{dmu_row.average_allocator_tail_slack_bytes:.3f}`B."
        )
    lines.extend(
        [
            "",
            "## Required Metrics",
            f"- `EXP55` / exact `{baseline.exact_correct_all_pools}` / capacity `{baseline.min_effective_capacity_multiplier:.3f}x` to `{baseline.max_effective_capacity_multiplier:.3f}x` / bytes `{baseline.total_bytes_touched_proxy}` / hot-materializations `{baseline.total_hot_materialization_count}` / relocations `{baseline.total_allocation_relocation_count}` / direct-update `{baseline.direct_update_support_status}` / fused-operators `{baseline.fused_operator_support_status}` / deterministic lookup `{baseline.deterministic_line_lookup_status}`.",
            f"- `DMU` / exact `{dmu.exact_correct_all_pools}` / capacity `{dmu.min_effective_capacity_multiplier:.3f}x` to `{dmu.max_effective_capacity_multiplier:.3f}x` / bytes `{dmu.total_bytes_touched_proxy}` / hot-materializations `{dmu.total_hot_materialization_count}` / relocations `{dmu.total_allocation_relocation_count}` / direct-update `{dmu.direct_update_support_status}` / fused-operators `{dmu.fused_operator_support_status}` / deterministic lookup `{dmu.deterministic_line_lookup_status}`.",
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
            f"- `DMU`: `{decision_row['status']}` — {decision_row['blocking_gap']}",
            "",
            "## Conservative Conclusion",
        ]
    )
    if decision_row["status"] == "open_gap":
        lines.append(
            "This first honest allocation-surface pass is enough to say the remaining DMU issue is a real exact-tier system gap on this benchmark surface. It should not get another proxy-polish pass."
        )
    else:
        lines.append(
            "This first honest allocation-surface pass was enough to close DMU. Exp55 stays non-worse even after charging the DMU proxy for allocator-side tail slack, relocation pressure, and materialize-on-access behavior."
        )
    lines.extend(
        [
            "",
            "**What did we learn that changes the next experiment?**",
            (
                "Stop polishing DMU. The next exact-tier step should move to DyLeCT or to a redesign aimed directly at any still-open exact-tier system gap."
                if decision_row["status"] == "open_gap"
                else "With DMU grounded by an honest allocation-surface proxy, the next exact-tier step should move to DyLeCT instead of revisiting this comparator."
            ),
            "",
        ]
    )
    return "\n".join(lines)


def _build_readme_text() -> str:
    return "\n".join(
        [
            "# Exp60 DMU Allocation Surface V1",
            "",
            "## Goal",
            "Turn the broad DMU paper-only row into an evidence-backed exact-tier comparison without changing Exp55.",
            "",
            "## Design",
            "- keep Exp55 frozen",
            "- model DMU's allocation surface, not a full MMU or OS",
            "- use 64B size classes, packing-tail slack, bounded metadata, and relocation counting",
            "- rerun the unchanged long pools on the same benchmark surface",
            "",
            "## Metrics",
            "- exact correctness",
            "- effective capacity multiplier",
            "- bytes touched proxy",
            "- hot-materialization count",
            "- format promotion rate",
            "- allocation relocation count",
            "- deterministic lookup status",
            "- direct update support status",
            "- fused operator support status",
            "",
            "## Exit Criteria",
            "- DMU ends as `subsumed_with_evidence` or a narrow real `open_gap`",
            "- no hidden change to Exp55",
            "- the DMU row is no longer a broad paper-only gap",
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
            f"- {REPORT_DATE}: keep Exp55 frozen and resolve the DMU scorecard row on the unchanged long pools.",
            f"- {REPORT_DATE}: classify the DMU comparison path as a `proxy_adapter` because this experiment models allocator-side behavior, not a full TMCC/OS implementation.",
            f"- {REPORT_DATE}: treat DMU as `{decision_row['status']}` after the first bounded allocation-surface pass.",
            "",
        ]
    ) + "\n"


def _build_changelog_text(decision_row: dict[str, str]) -> str:
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/exp60_dmu_allocation_surface_v1.py`.",
            f"- {REPORT_DATE}: added Exp60 machine-readable rows under `{RESULTS_DIR}`.",
            f"- {REPORT_DATE}: refreshed the `DMU` scorecard row to `{decision_row['status']}` after the bounded allocation-surface pass.",
            "",
        ]
    ) + "\n"


def run_exp60_dmu_allocation_surface_v1(
    runs: list[str | Path],
) -> tuple[list[Exp60PoolRow], list[Exp60SummaryRow], dict[str, str], list[exp57.AdapterLimitationRow]]:
    baseline_pool_rows = _build_baseline_pool_rows()
    fixtures, guarded_predictions = exp28._load_validation_inputs(runs)
    pools, schedules, spec_by_name = exp30._build_pool_slots(fixtures)
    comparator_pool_rows: list[Exp60PoolRow] = []
    with _patched_dmu_model():
        for pool_name, slots in sorted(pools.items()):
            spec = spec_by_name[pool_name]
            comparator_pool_rows.append(
                _simulate_dmu_pool(
                    pool_name=pool_name,
                    slots=slots,
                    access_schedule=schedules[pool_name],
                    hot_window_budget=exp49._derive_hot_window_budget(spec.compressed_slot_budget),
                    guarded_predictions=guarded_predictions,
                )
            )
    pool_rows = [*baseline_pool_rows, *comparator_pool_rows]
    summary_rows = _build_summary_rows(pool_rows)
    limitations = _build_limitations()
    decision_row = _decision_from_pool_rows(baseline_pool_rows, comparator_pool_rows)
    return pool_rows, summary_rows, decision_row, limitations


def write_outputs(
    pool_rows: list[Exp60PoolRow],
    summary_rows: list[Exp60SummaryRow],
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
    write_csv(POOL_ROWS_PATH, pool_rows, list(Exp60PoolRow.__dataclass_fields__))
    write_csv(SUMMARY_ROWS_PATH, summary_rows, list(Exp60SummaryRow.__dataclass_fields__))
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
                    "comparator_id": DMU_SYSTEM_ID,
                    "comparison_method": "proxy_adapter",
                    "adapter_stack_name": DMU_STACK_NAME,
                    "page_payload_proxy": f"raw_deflate_level_{DMU_DEFLATE_LEVEL}",
                    "allocation_unit_bytes": DMU_ALLOCATION_UNIT_BYTES,
                    "translation_bytes_per_page": DMU_TRANSLATION_BYTES,
                    "control_block_bytes_per_pool": DMU_CONTROL_BLOCK_BYTES,
                    "minimum_useful_compression_ratio": DMU_MIN_USEFUL_COMPRESSION_RATIO,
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
    parser = argparse.ArgumentParser(description="Run Exp60 DMU allocation surface v1.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        help="Real-world trace run directory or run id. Can be specified multiple times.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(exp55.DEFAULT_BROADER_RUNS)
    pool_rows, summary_rows, decision_row, limitation_rows = run_exp60_dmu_allocation_surface_v1(runs)
    write_outputs(pool_rows, summary_rows, decision_row, limitation_rows, runs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
