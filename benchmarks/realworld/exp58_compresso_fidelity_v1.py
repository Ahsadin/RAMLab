from __future__ import annotations

import argparse
import json
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from simulator.page_formats.base import CompressionStats, PromotablePage, WordUpdateOutcome, replace_range
from simulator.page_formats.fixed_size_line import LINE_SIZE, LINE_WORD_SIZE, WORDS_PER_LINE, _encode_line
from simulator.page_formats.raw import RawFormat
from simulator.operators.word64 import (
    UINT64_MASK,
    CompareAndSwapWordQuery,
    EqualityFirstMatchQuery,
    OperatorExecution,
    PointIncrementWordQuery,
    PointReadWordQuery,
    PointWriteWordQuery,
    UpdateExecution,
    UpdatePreview,
    _build_execution,
    build_update_execution,
    preview_update,
)

from . import controller_deployment_v1 as exp30
from . import exact_tier_head_to_head_v1 as exp57
from . import irregular_boundary_v3 as exp29
from . import operator_aware_family_redesign_v2 as exp55
from . import operator_aware_tail_cost_reduction_v1 as exp53
from . import stack_broader_v3 as exp28
from . import tier_b_write_coverage_v1 as exp49
from .common import write_csv, write_json


REPORT_DATE = "2026-03-27"
RESULTS_DIR = Path("results/exp58_compresso_fidelity_v1")
EXPERIMENT_DIR = Path("experiments/exp58_compresso_fidelity_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / f"REPORT_{REPORT_DATE}.md"
RESULTS_REPORT_PATH = RESULTS_DIR / "exp58_compresso_fidelity_v1_report.md"
CONFIG_PATH = RESULTS_DIR / "exp58_compresso_fidelity_v1_config.json"
POOL_ROWS_PATH = RESULTS_DIR / "exp58_compresso_fidelity_v1_pool_rows.csv"
SUMMARY_ROWS_PATH = RESULTS_DIR / "exp58_compresso_fidelity_v1_summary_rows.csv"
LIMITATIONS_PATH = RESULTS_DIR / "exp58_compresso_fidelity_v1_adapter_limitations.csv"
SCORECARD_UPDATE_PATH = RESULTS_DIR / "exp58_compresso_fidelity_v1_scorecard_updates.json"

EXP55_SYSTEM_ID = exp57.EXP55_SYSTEM_ID
EXP55_SYSTEM_LABEL = exp57.EXP55_SYSTEM_LABEL
COMPRESSO_SYSTEM_ID = exp57.COMPRESSO_SYSTEM_ID
COMPRESSO_STACK_NAME = "COMPRESSO_FIDELITY_ADAPTER_V1"

COMPRESSO_METADATA_BYTES = 64
COMPRESSO_METADATA_CACHE_BYTES = 2048
COMPRESSO_RAW_METADATA_CACHE_BYTES = 32
COMPRESSO_CHUNK_BYTES = 512
COMPRESSO_ALLOWED_BUCKETS = (0, 8, 32, 64)
RAW_LINE_MODE = exp57.RAW_LINE_MODE

_BASE_COMPRESS_UNDERLYING_FORMAT = exp29._compress_underlying_format
_BASE_BUILD_STACK_START_STATE = exp29._build_stack_start_state
_BASE_EXECUTE_READ = exp29.exp23._execute_read
_BASE_EXECUTE_ACTUAL_UPDATE = exp29.exp23._execute_actual_update

_ACTIVE_METADATA_CACHE_MODEL: "CompressoMetadataCacheModel | None" = None


@dataclass
class CompressoFidelityEncoding:
    line_modes: list[int]
    line_buckets: list[int]
    packed_payloads: list[bytes]
    packed_offsets: list[int]
    inflation_slot_by_line: list[int]
    inflation_slots: list[bytes | None]
    allocated_chunk_bytes: int
    logical_used_bytes: int
    metadata_bytes: int


@dataclass
class MaintenanceOutcome:
    bytes_touched: int = 0
    decode_work: int = 0
    write_amplification: int = 0
    repacked: bool = False


@dataclass
class MetadataAccessOutcome:
    metadata_bytes_touched: int = 0
    maintenance_bytes_touched: int = 0
    maintenance_decode_work: int = 0
    maintenance_write_amplification: int = 0
    cache_hit: bool = False
    eviction_count: int = 0
    repack_count: int = 0


@dataclass
class MetadataCacheStats:
    access_count: int
    hit_count: int
    eviction_count: int
    repack_count: int


def _signed_delta(value: int, base: int) -> int:
    delta = (value - base) & UINT64_MASK
    if delta >= (1 << 63):
        delta -= 1 << 64
    return delta


def _informative_delta_byte_planes(deltas: list[int]) -> int:
    informative_planes = 0
    for byte_index in range(LINE_WORD_SIZE):
        plane = [((delta & UINT64_MASK) >> (byte_index * 8)) & 0xFF for delta in deltas]
        if all(byte == 0x00 for byte in plane) or all(byte == 0xFF for byte in plane):
            continue
        informative_planes += 1
    return informative_planes


def _bpc_aligned_bucket_for_line(line_bytes: bytes) -> int:
    if line_bytes == (b"\x00" * LINE_SIZE):
        return 0
    words = exp57._line_words(line_bytes)
    if len(set(words)) == 1:
        return 8
    base = words[0]
    deltas = [_signed_delta(word, base) for word in words[1:]]
    max_abs_delta = max(abs(delta) for delta in deltas) if deltas else 0
    informative_planes = _informative_delta_byte_planes(deltas)
    if max_abs_delta <= 0x7FFF and informative_planes <= 2:
        return 32
    return 64


def encode_compresso_fidelity(page_bytes: bytes) -> CompressoFidelityEncoding | None:
    if len(page_bytes) % LINE_SIZE != 0:
        return None
    line_modes: list[int] = []
    line_buckets: list[int] = []
    packed_payloads: list[bytes] = []
    packed_offsets: list[int] = []
    offset = COMPRESSO_METADATA_BYTES
    for line_offset in range(0, len(page_bytes), LINE_SIZE):
        line_bytes = page_bytes[line_offset: line_offset + LINE_SIZE]
        encoded = _encode_line(line_bytes)
        if encoded is None:
            mode = RAW_LINE_MODE
            payload = line_bytes
        else:
            mode, payload = encoded
        bucket = _bpc_aligned_bucket_for_line(line_bytes)
        packed_offsets.append(offset)
        line_modes.append(mode)
        line_buckets.append(bucket)
        packed_payloads.append(payload)
        offset += bucket
    logical_used_bytes = COMPRESSO_METADATA_BYTES + sum(line_buckets)
    stored_size = exp57._round_up_chunk(logical_used_bytes, COMPRESSO_CHUNK_BYTES)
    if stored_size >= len(page_bytes):
        return None
    return CompressoFidelityEncoding(
        line_modes=line_modes,
        line_buckets=line_buckets,
        packed_payloads=packed_payloads,
        packed_offsets=packed_offsets,
        inflation_slot_by_line=[-1] * len(line_buckets),
        inflation_slots=[],
        allocated_chunk_bytes=stored_size,
        logical_used_bytes=logical_used_bytes,
        metadata_bytes=COMPRESSO_METADATA_BYTES,
    )


class CompressoFidelityPage(PromotablePage):
    def __init__(self, page_id: str, original: bytes, encoding: CompressoFidelityEncoding | None):
        super().__init__(original, "COMPRESSO_FIDELITY_PROXY")
        self._page_id = page_id
        self._encoding = encoding
        if encoding is None:
            self._promote_to_raw(original)

    @property
    def page_id(self) -> str:
        return self._page_id

    def metadata_entry_bytes(self) -> int:
        return COMPRESSO_RAW_METADATA_CACHE_BYTES if self.is_promoted else COMPRESSO_METADATA_BYTES

    def _line_count(self) -> int:
        return len(self._encoding.line_buckets)

    def _line_in_inflation_room(self, line_index: int) -> bool:
        return self._encoding.inflation_slot_by_line[line_index] >= 0

    def _current_packed_bucket(self, line_index: int) -> int:
        return self._encoding.line_buckets[line_index]

    def _packed_storage_offset(self, line_index: int) -> int:
        return self._encoding.packed_offsets[line_index]

    def _line_storage_bytes(self, line_index: int) -> int:
        return LINE_SIZE if self._line_in_inflation_room(line_index) else self._current_packed_bucket(line_index)

    def _decode_line(self, line_index: int) -> bytes:
        if self._line_in_inflation_room(line_index):
            slot_index = self._encoding.inflation_slot_by_line[line_index]
            slot = self._encoding.inflation_slots[slot_index]
            if slot is None:
                raise ValueError("Compresso fidelity inflation slot unexpectedly empty")
            return slot
        mode = self._encoding.line_modes[line_index]
        payload = self._encoding.packed_payloads[line_index]
        if mode == RAW_LINE_MODE:
            return payload[:LINE_SIZE]
        return exp57._decode_delta_encoded_line(mode, payload)

    def _read_word_value(self, logical_index: int) -> int:
        line_index = logical_index // WORDS_PER_LINE
        word_index = logical_index % WORDS_PER_LINE
        line_bytes = self._decode_line(line_index)
        start = word_index * LINE_WORD_SIZE
        return int.from_bytes(line_bytes[start: start + LINE_WORD_SIZE], byteorder="little", signed=False)

    def _free_inflation_slot_indices(self) -> list[int]:
        return [index for index, slot in enumerate(self._encoding.inflation_slots) if slot is None]

    def _available_free_bytes(self) -> int:
        return self._encoding.allocated_chunk_bytes - self._encoding.logical_used_bytes

    def _maybe_expand_inflation_room(self) -> bool:
        if self._available_free_bytes() >= LINE_SIZE:
            return True
        expanded_size = self._encoding.allocated_chunk_bytes + COMPRESSO_CHUNK_BYTES
        if expanded_size >= self._original_size:
            return False
        self._encoding.allocated_chunk_bytes = expanded_size
        return self._available_free_bytes() >= LINE_SIZE

    def repack_on_metadata_eviction(self) -> MaintenanceOutcome:
        if self.is_promoted:
            return MaintenanceOutcome()
        current_allocated = self._encoding.allocated_chunk_bytes
        next_encoding = encode_compresso_fidelity(self._decompress_compressed())
        if next_encoding is None:
            return MaintenanceOutcome()
        if current_allocated - next_encoding.allocated_chunk_bytes < COMPRESSO_CHUNK_BYTES:
            return MaintenanceOutcome()
        self._encoding = next_encoding
        self._record_write_amplification(next_encoding.allocated_chunk_bytes)
        return MaintenanceOutcome(
            bytes_touched=current_allocated + next_encoding.allocated_chunk_bytes,
            decode_work=self._original_size // LINE_WORD_SIZE,
            write_amplification=next_encoding.allocated_chunk_bytes,
            repacked=True,
        )

    def _rewrite_page(self, updated_page: bytes) -> WordUpdateOutcome:
        initial_stats = self._stats_compressed()
        next_encoding = encode_compresso_fidelity(updated_page)
        if next_encoding is None:
            self._promote_to_raw(updated_page)
            self._record_write_amplification(self._original_size)
            return WordUpdateOutcome(
                path="PROMOTE_RAW",
                changed=True,
                read_back_word=0,
                bytes_touched=initial_stats.stored_size + self._original_size,
                metadata_bytes=0,
                decode_work=self._original_size // LINE_WORD_SIZE,
                write_amplification=self._original_size,
            )
        self._encoding = next_encoding
        self._record_write_amplification(next_encoding.allocated_chunk_bytes)
        return WordUpdateOutcome(
            path="FULL_RECOMPRESS",
            changed=True,
            read_back_word=0,
            bytes_touched=initial_stats.stored_size + next_encoding.allocated_chunk_bytes,
            metadata_bytes=0,
            decode_work=self._original_size // LINE_WORD_SIZE,
            write_amplification=next_encoding.allocated_chunk_bytes,
        )

    def _raw_update_word(self, logical_index: int, value: int) -> WordUpdateOutcome:
        offset = logical_index * LINE_WORD_SIZE
        current = int.from_bytes(self._promoted_data[offset: offset + LINE_WORD_SIZE], byteorder="little", signed=False)
        next_value = value & UINT64_MASK
        changed = next_value != current
        if changed:
            self._promoted_data[offset: offset + LINE_WORD_SIZE] = next_value.to_bytes(
                LINE_WORD_SIZE,
                byteorder="little",
                signed=False,
            )
            self._record_write_amplification(LINE_WORD_SIZE)
        return WordUpdateOutcome(
            path="RAW_FALLBACK",
            changed=changed,
            read_back_word=next_value if changed else current,
            bytes_touched=LINE_WORD_SIZE,
            metadata_bytes=0,
            decode_work=1,
            write_amplification=0 if not changed else LINE_WORD_SIZE,
        )

    def point_write_word(self, logical_index: int, value: int) -> WordUpdateOutcome:
        if self.is_promoted:
            return self._raw_update_word(logical_index, value)

        current = self._read_word_value(logical_index)
        next_value = value & UINT64_MASK
        line_index = logical_index // WORDS_PER_LINE
        word_index = logical_index % WORDS_PER_LINE
        storage_bytes = self._line_storage_bytes(line_index)
        storage_offset = self._packed_storage_offset(line_index)
        split_penalty = 0 if self._line_in_inflation_room(line_index) else exp57._split_access_penalty(storage_offset, storage_bytes)
        if next_value == current:
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=storage_bytes + split_penalty,
                metadata_bytes=0,
                decode_work=1,
                write_amplification=0,
            )

        words = exp57._line_words(self._decode_line(line_index))
        words[word_index] = next_value
        updated_line = exp57._words_to_line(words)
        encoded = _encode_line(updated_line)
        payload = updated_line if encoded is None else encoded[1]
        mode = RAW_LINE_MODE if encoded is None else encoded[0]
        bucket = _bpc_aligned_bucket_for_line(updated_line)
        current_bucket = self._current_packed_bucket(line_index)

        if self._line_in_inflation_room(line_index):
            inflation_slot = self._encoding.inflation_slot_by_line[line_index]
            if bucket <= current_bucket:
                self._encoding.line_modes[line_index] = mode
                self._encoding.packed_payloads[line_index] = payload
                self._encoding.inflation_slot_by_line[line_index] = -1
                self._encoding.inflation_slots[inflation_slot] = None
                self._encoding.logical_used_bytes -= LINE_SIZE
                self._record_write_amplification(max(current_bucket, LINE_WORD_SIZE))
                return WordUpdateOutcome(
                    path="DIRECT_COMPRESSED",
                    changed=True,
                    read_back_word=next_value,
                    bytes_touched=current_bucket,
                    metadata_bytes=0,
                    decode_work=WORDS_PER_LINE,
                    write_amplification=max(current_bucket, LINE_WORD_SIZE),
                )
            self._encoding.inflation_slots[inflation_slot] = updated_line
            self._record_write_amplification(LINE_SIZE)
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=True,
                read_back_word=next_value,
                bytes_touched=LINE_SIZE,
                metadata_bytes=0,
                decode_work=WORDS_PER_LINE,
                write_amplification=LINE_SIZE,
            )

        if bucket <= current_bucket:
            self._encoding.line_modes[line_index] = mode
            self._encoding.packed_payloads[line_index] = payload
            self._record_write_amplification(max(current_bucket, LINE_WORD_SIZE))
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=True,
                read_back_word=next_value,
                bytes_touched=current_bucket + split_penalty,
                metadata_bytes=0,
                decode_work=WORDS_PER_LINE,
                write_amplification=max(current_bucket, LINE_WORD_SIZE),
            )

        if self._maybe_expand_inflation_room():
            free_slots = self._free_inflation_slot_indices()
            if free_slots:
                inflation_slot = free_slots[0]
            else:
                inflation_slot = len(self._encoding.inflation_slots)
                self._encoding.inflation_slots.append(None)
            self._encoding.inflation_slots[inflation_slot] = updated_line
            self._encoding.inflation_slot_by_line[line_index] = inflation_slot
            self._encoding.logical_used_bytes += LINE_SIZE
            self._record_write_amplification(LINE_SIZE)
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=True,
                read_back_word=next_value,
                bytes_touched=LINE_SIZE,
                metadata_bytes=0,
                decode_work=WORDS_PER_LINE,
                write_amplification=LINE_SIZE,
            )

        updated_page = replace_range(
            self._decompress_compressed(),
            logical_index * LINE_WORD_SIZE,
            next_value.to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False),
        )
        outcome = self._rewrite_page(updated_page)
        outcome.read_back_word = next_value
        return outcome

    def point_increment_word(self, logical_index: int, delta: int) -> WordUpdateOutcome:
        current = (
            int.from_bytes(
                self._promoted_data[logical_index * LINE_WORD_SIZE: logical_index * LINE_WORD_SIZE + LINE_WORD_SIZE],
                byteorder="little",
                signed=False,
            )
            if self.is_promoted
            else self._read_word_value(logical_index)
        )
        next_value = (current + (delta & UINT64_MASK)) & UINT64_MASK
        return self.point_write_word(logical_index, next_value)

    def compare_and_swap_word(self, logical_index: int, expected: int, new_value: int) -> WordUpdateOutcome:
        current = (
            int.from_bytes(
                self._promoted_data[logical_index * LINE_WORD_SIZE: logical_index * LINE_WORD_SIZE + LINE_WORD_SIZE],
                byteorder="little",
                signed=False,
            )
            if self.is_promoted
            else self._read_word_value(logical_index)
        )
        if current != (expected & UINT64_MASK):
            storage_bytes = LINE_WORD_SIZE if self.is_promoted else self._line_storage_bytes(logical_index // WORDS_PER_LINE)
            return WordUpdateOutcome(
                path="RAW_FALLBACK" if self.is_promoted else "DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=storage_bytes,
                metadata_bytes=0,
                decode_work=1,
                write_amplification=0,
                compare_and_swap_success=False,
            )
        outcome = self.point_write_word(logical_index, new_value)
        return WordUpdateOutcome(
            path=outcome.path,
            changed=outcome.changed,
            read_back_word=outcome.read_back_word,
            bytes_touched=outcome.bytes_touched,
            metadata_bytes=0,
            decode_work=outcome.decode_work,
            write_amplification=outcome.write_amplification,
            compare_and_swap_success=True,
        )

    def _read_compressed(self, offset: int, length: int) -> bytes:
        target_end = offset + length
        cursor = offset
        out = bytearray()
        while cursor < target_end:
            line_index = cursor // LINE_SIZE
            line_offset = cursor % LINE_SIZE
            line_bytes = self._decode_line(line_index)
            take = min(target_end - cursor, LINE_SIZE - line_offset)
            out.extend(line_bytes[line_offset: line_offset + take])
            cursor += take
        return bytes(out)

    def _write_compressed(self, offset: int, data: bytes) -> None:
        if len(data) == LINE_WORD_SIZE and offset % LINE_WORD_SIZE == 0:
            self.point_write_word(
                logical_index=offset // LINE_WORD_SIZE,
                value=int.from_bytes(data, byteorder="little", signed=False),
            )
            return
        updated_page = replace_range(self._decompress_compressed(), offset, data)
        next_encoding = encode_compresso_fidelity(updated_page)
        if next_encoding is None:
            self._promote_to_raw(updated_page)
            self._record_write_amplification(self._original_size)
            return
        self._encoding = next_encoding
        self._record_write_amplification(next_encoding.allocated_chunk_bytes)

    def _stats_compressed(self) -> CompressionStats:
        return CompressionStats(
            format_name="COMPRESSO_FIDELITY_PROXY",
            original_size=self._original_size,
            stored_size=self._encoding.allocated_chunk_bytes,
            metadata_bytes=self._encoding.metadata_bytes,
            random_access_cost=2,
            write_amplification=self._write_amplification,
            promoted_to_raw=False,
            notes={
                "line_bins": len(COMPRESSO_ALLOWED_BUCKETS),
                "metadata_cache_bytes": COMPRESSO_METADATA_CACHE_BYTES,
                "allocated_chunk_bytes": self._encoding.allocated_chunk_bytes,
                "logical_used_bytes": self._encoding.logical_used_bytes,
                "inflation_slots_used": sum(1 for slot in self._encoding.inflation_slots if slot is not None),
            },
        )

    def _decompress_compressed(self) -> bytes:
        out = bytearray()
        for line_index in range(self._line_count()):
            out.extend(self._decode_line(line_index))
        return bytes(out)


class CompressoMetadataCacheModel:
    def __init__(self, capacity_bytes: int = COMPRESSO_METADATA_CACHE_BYTES):
        self.capacity_bytes = capacity_bytes
        self._entries: OrderedDict[str, int] = OrderedDict()
        self._pages: dict[str, CompressoFidelityPage] = {}
        self._used_bytes = 0
        self.access_count = 0
        self.hit_count = 0
        self.eviction_count = 0
        self.repack_count = 0

    def register_page(self, page: CompressoFidelityPage) -> None:
        self._pages[page.page_id] = page

    def access(self, page: CompressoFidelityPage) -> MetadataAccessOutcome:
        self.access_count += 1
        page_id = page.page_id
        entry_bytes = page.metadata_entry_bytes()
        outcome = MetadataAccessOutcome(cache_hit=page_id in self._entries)
        if outcome.cache_hit:
            self.hit_count += 1
            previous_entry_bytes = self._entries.pop(page_id)
            self._entries[page_id] = entry_bytes
            self._used_bytes += entry_bytes - previous_entry_bytes
        else:
            outcome.metadata_bytes_touched = entry_bytes
            self._entries[page_id] = entry_bytes
            self._used_bytes += entry_bytes
        while self._used_bytes > self.capacity_bytes and self._entries:
            evicted_page_id, evicted_entry_bytes = self._entries.popitem(last=False)
            self._used_bytes -= evicted_entry_bytes
            self.eviction_count += 1
            outcome.eviction_count += 1
            if evicted_page_id == page_id:
                continue
            evicted_page = self._pages.get(evicted_page_id)
            if evicted_page is None:
                continue
            maintenance = evicted_page.repack_on_metadata_eviction()
            outcome.maintenance_bytes_touched += maintenance.bytes_touched
            outcome.maintenance_decode_work += maintenance.decode_work
            outcome.maintenance_write_amplification += maintenance.write_amplification
            if maintenance.repacked:
                self.repack_count += 1
                outcome.repack_count += 1
        return outcome

    def stats(self) -> MetadataCacheStats:
        return MetadataCacheStats(
            access_count=self.access_count,
            hit_count=self.hit_count,
            eviction_count=self.eviction_count,
            repack_count=self.repack_count,
        )


def _active_metadata_access(page: CompressoFidelityPage) -> MetadataAccessOutcome:
    if _ACTIVE_METADATA_CACHE_MODEL is None:
        return MetadataAccessOutcome(metadata_bytes_touched=page.metadata_entry_bytes())
    return _ACTIVE_METADATA_CACHE_MODEL.access(page)


def build_compresso_fidelity_probe_page(
    page_bytes: bytes,
    *,
    page_id: str = "probe_page",
) -> tuple[CompressoFidelityPage | None, str]:
    page = CompressoFidelityPage(page_id, page_bytes, encode_compresso_fidelity(page_bytes))
    if page.is_promoted or page._encoding is None:
        return None, "Compresso fidelity proxy could not keep the page compressed under the bounded BPC-aligned model"
    if _ACTIVE_METADATA_CACHE_MODEL is not None:
        _ACTIVE_METADATA_CACHE_MODEL.register_page(page)
    return page, ""


def _execute_compresso_point_read_word(page: CompressoFidelityPage, query: PointReadWordQuery) -> OperatorExecution:
    metadata = _active_metadata_access(page)
    line_index = query.logical_index // WORDS_PER_LINE
    value = page._read_word_value(query.logical_index)
    storage_bytes = page._line_storage_bytes(line_index)
    split_penalty = 0
    if not page._line_in_inflation_room(line_index):
        split_penalty = exp57._split_access_penalty(page._packed_storage_offset(line_index), storage_bytes)
    return _build_execution(
        query=query,
        operator_name="point_read_word",
        result=value,
        bytes_touched_proxy=(
            metadata.metadata_bytes_touched
            + metadata.maintenance_bytes_touched
            + storage_bytes
            + split_penalty
        ),
        metadata_access_bytes_proxy=metadata.metadata_bytes_touched,
        decode_work_proxy=1 + metadata.maintenance_decode_work,
    )


def _execute_compresso_equality_first_match(
    page: CompressoFidelityPage,
    query: EqualityFirstMatchQuery,
) -> OperatorExecution:
    metadata = _active_metadata_access(page)
    result: int | None = None
    bytes_touched = metadata.metadata_bytes_touched + metadata.maintenance_bytes_touched
    for line_index in range(page._line_count()):
        storage_bytes = page._line_storage_bytes(line_index)
        split_penalty = 0
        if not page._line_in_inflation_room(line_index):
            split_penalty = exp57._split_access_penalty(page._packed_storage_offset(line_index), storage_bytes)
        bytes_touched += storage_bytes + split_penalty
        for word_index, word in enumerate(exp57._line_words(page._decode_line(line_index))):
            if word == query.target:
                result = (line_index * WORDS_PER_LINE) + word_index
                break
        if result is not None:
            break
    return _build_execution(
        query=query,
        operator_name="equality_scan_first_match",
        result=result,
        bytes_touched_proxy=bytes_touched,
        metadata_access_bytes_proxy=metadata.metadata_bytes_touched,
        decode_work_proxy=metadata.maintenance_decode_work,
    )


def _execute_compresso_actual_update(
    page: CompressoFidelityPage,
    query,
) -> tuple[UpdatePreview, UpdateExecution, str]:
    metadata = _active_metadata_access(page)
    before_bytes = page.decompress()
    preview = preview_update(before_bytes, query)
    if isinstance(query, PointWriteWordQuery):
        outcome = page.point_write_word(query.logical_index, query.value)
    elif isinstance(query, PointIncrementWordQuery):
        outcome = page.point_increment_word(query.logical_index, query.delta)
    else:
        outcome = page.compare_and_swap_word(query.logical_index, query.expected, query.new_value)
    execution = build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=(
            metadata.metadata_bytes_touched
            + metadata.maintenance_bytes_touched
            + outcome.bytes_touched
        ),
        metadata_access_bytes_proxy=metadata.metadata_bytes_touched,
        decode_work_proxy=metadata.maintenance_decode_work + outcome.decode_work,
        write_amplification_proxy=metadata.maintenance_write_amplification + outcome.write_amplification,
    )
    return preview, execution, outcome.path


def _exp58_compress_underlying_format(format_name: str, page_bytes: bytes) -> tuple[str, object, bool, str]:
    if format_name == COMPRESSO_STACK_NAME:
        page, note = build_compresso_fidelity_probe_page(page_bytes)
        if page is None:
            return "RAW", RawFormat().compress(page_bytes), False, note
        return format_name, page, True, ""
    return _BASE_COMPRESS_UNDERLYING_FORMAT(format_name, page_bytes)


def _exp58_build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str):
    if stack_name != COMPRESSO_STACK_NAME:
        return _BASE_BUILD_STACK_START_STATE(fixture, guarded_predictions, stack_name)
    page, note = build_compresso_fidelity_probe_page(fixture.sample_bytes, page_id=fixture.page_id)
    if page is None:
        return exp29.exp18.StackStartState(
            current_format="RAW",
            page=RawFormat().compress(fixture.sample_bytes),
            started_compressed=False,
            routed_family_label="RAW",
            routed_format_name="RAW",
            note=note,
        )
    return exp29.exp18.StackStartState(
        current_format=COMPRESSO_STACK_NAME,
        page=page,
        started_compressed=True,
        routed_family_label=fixture.probe_family_label,
        routed_format_name=COMPRESSO_STACK_NAME,
        note=note or f"{COMPRESSO_STACK_NAME} routed every page through the tightened Compresso fidelity adapter.",
    )


def _exp58_execute_read(current_format: str, page: object, query: EqualityFirstMatchQuery | PointReadWordQuery):
    if current_format == COMPRESSO_STACK_NAME:
        if isinstance(query, EqualityFirstMatchQuery):
            return _execute_compresso_equality_first_match(page, query)
        return _execute_compresso_point_read_word(page, query)
    return _BASE_EXECUTE_READ(current_format, page, query)


def _exp58_execute_actual_update(current_format: str, page: object, query):
    if current_format == COMPRESSO_STACK_NAME:
        return _execute_compresso_actual_update(page, query)
    return _BASE_EXECUTE_ACTUAL_UPDATE(current_format, page, query)


@contextmanager
def _patched_compresso_model(model_name: str):
    global _ACTIVE_METADATA_CACHE_MODEL
    original_compress = exp29._compress_underlying_format
    original_build = exp29._build_stack_start_state
    original_execute_read = exp29.exp23._execute_read
    original_execute_update = exp29.exp23._execute_actual_update
    original_model_name = exp49.TIER_B_WRITE_COVERAGE_MODEL
    exp29._compress_underlying_format = _exp58_compress_underlying_format
    exp29._build_stack_start_state = _exp58_build_stack_start_state
    exp29.exp23._execute_read = _exp58_execute_read
    exp29.exp23._execute_actual_update = _exp58_execute_actual_update
    exp49.TIER_B_WRITE_COVERAGE_MODEL = model_name
    _ACTIVE_METADATA_CACHE_MODEL = None
    try:
        yield
    finally:
        _ACTIVE_METADATA_CACHE_MODEL = None
        exp29._compress_underlying_format = original_compress
        exp29._build_stack_start_state = original_build
        exp29.exp23._execute_read = original_execute_read
        exp29.exp23._execute_actual_update = original_execute_update
        exp49.TIER_B_WRITE_COVERAGE_MODEL = original_model_name


def _run_compresso_fidelity_model(
    *,
    stack_name: str,
    model_name: str,
    runs: list[str | Path],
) -> tuple[list[exp49.WorkingSetSummaryRow], dict[str, MetadataCacheStats]]:
    global _ACTIVE_METADATA_CACHE_MODEL
    fixtures, guarded_predictions = exp28._load_validation_inputs(runs)
    pools, schedules, spec_by_name = exp30._build_pool_slots(fixtures)
    summary_rows: list[exp49.WorkingSetSummaryRow] = []
    metadata_stats_by_pool: dict[str, MetadataCacheStats] = {}
    with _patched_compresso_model(model_name):
        for pool_name, slots in sorted(pools.items()):
            _ACTIVE_METADATA_CACHE_MODEL = CompressoMetadataCacheModel()
            spec = spec_by_name[pool_name]
            pool_slot_rows, summary_row = exp49._simulate_backing_pool(
                pool_name=pool_name,
                stack_name=stack_name,
                slots=slots,
                access_schedule=schedules[pool_name],
                hot_window_budget=exp49._derive_hot_window_budget(spec.compressed_slot_budget),
                compressed_slot_budget_reference=spec.compressed_slot_budget,
                guarded_predictions=guarded_predictions,
            )
            del pool_slot_rows
            stats = _ACTIVE_METADATA_CACHE_MODEL.stats()
            metadata_stats_by_pool[pool_name] = stats
            hit_rate = stats.hit_count / stats.access_count if stats.access_count else 0.0
            summary_row.note = (
                "Bounded Compresso fidelity proxy: BPC-aligned 0/8/32/64 bins, 64B per-page metadata with a 2KiB LRU metadata cache, 512B chunk-rounded residency, and shrink repacks only on metadata-cache eviction when at least one chunk is reclaimed."
                f" Metadata hit-rate `{hit_rate:.3f}`, evictions `{stats.eviction_count}`, repacks `{stats.repack_count}`."
            )
            summary_rows.append(summary_row)
            _ACTIVE_METADATA_CACHE_MODEL = None
    exp53._rank_summary_rows(summary_rows)
    return summary_rows, metadata_stats_by_pool


def _decision_from_pool_rows(
    baseline_rows: list[exp57.ExactTierPoolRow],
    comparator_rows: list[exp57.ExactTierPoolRow],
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
    if capacity_non_worse and bytes_non_worse and hot_non_worse and promotion_non_worse:
        return {
            "comparator_id": COMPRESSO_SYSTEM_ID,
            "comparison_method": "proxy_adapter",
            "status": "subsumed_with_evidence",
            "blocking_gap": (
                "Exp58 tightened the Compresso proxy with a bounded metadata-cache model, BPC-aligned 0/8/32/64 bins, and eviction-driven shrink repacks; Exp55 is now non-worse on the unchanged long pools, so Compresso is closed as an evidence-backed subsumed proxy row."
            ),
        }
    return {
        "comparator_id": COMPRESSO_SYSTEM_ID,
        "comparison_method": "proxy_adapter",
        "status": "open_gap",
        "blocking_gap": (
            "Exp58 closed the broad adapter-quality caveats by adding a bounded metadata cache, BPC-aligned bins, and eviction-driven shrink repacks, but Compresso still beats Exp55 on effective capacity in the unchanged long pools. The remaining Compresso gap is now a real exact-tier capacity gap, not a vague proxy gap."
        ),
    }


def _build_limitations() -> list[exp57.AdapterLimitationRow]:
    return [
        exp57.AdapterLimitationRow(
            comparator_id=COMPRESSO_SYSTEM_ID,
            comparison_method="proxy_adapter",
            limitation_id="compresso_metadata_cache_is_small_lru_proxy",
            description=(
                "The metadata cache is modeled as a bounded 2KiB LRU proxy with 64B compressed entries and 32B raw entries rather than a hardware-specific cache tied to actual TLB structure."
            ),
            likely_impact_on_results="Second-order movement-cost variance; unlikely to reverse a stable capacity crossover by itself.",
        ),
        exp57.AdapterLimitationRow(
            comparator_id=COMPRESSO_SYSTEM_ID,
            comparison_method="proxy_adapter",
            limitation_id="compresso_bpc_bins_are_proxy_classes",
            description=(
                "The adapter now uses BPC-aligned 0/8/32/64 bins, but the exact bit-plane codec is still approximated by a conservative delta-and-byte-plane classifier rather than a paper-faithful BPC encoder."
            ),
            likely_impact_on_results="Narrower than Exp57 and mainly affects where a line lands inside the published size bins.",
        ),
        exp57.AdapterLimitationRow(
            comparator_id=COMPRESSO_SYSTEM_ID,
            comparison_method="proxy_adapter",
            limitation_id="compresso_growth_path_keeps_bounded_inflation_room",
            description=(
                "Overflow growth still uses bounded inflation-room slots and chunk expansion instead of modeling Compresso's full page-overflow predictor and all reclaim heuristics."
            ),
            likely_impact_on_results="Mostly a write-path fidelity caveat; the remaining open question is narrower than the removed metadata-cache and repack-trigger gaps.",
        ),
    ]


def _build_report_text(
    pool_rows: list[exp57.ExactTierPoolRow],
    summary_rows: list[exp57.ExactTierSummaryRow],
    decision_row: dict[str, str],
    limitation_rows: list[exp57.AdapterLimitationRow],
) -> str:
    pool_map = {(row.pool_name, row.system_id): row for row in pool_rows}
    baseline = next(row for row in summary_rows if row.system_id == EXP55_SYSTEM_ID)
    compresso = next(row for row in summary_rows if row.system_id == COMPRESSO_SYSTEM_ID)
    lines = [
        f"# Experiment 58 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        "Exp58 keeps Exp55 frozen and reruns only the Compresso comparison path on the unchanged long pools.",
        "The Compresso proxy now has a bounded metadata-cache model, BPC-aligned 0/8/32/64 bins, and a stricter shrink-repack trigger tied to metadata-cache eviction.",
        "",
        "## Hypothesis",
        "If the remaining Compresso gap is mostly adapter quality rather than a real comparator gap, then tightening metadata caching, size bins, and repack policy should materially change the exact-tier row on the unchanged long pools.",
        "",
        "## Design",
        "- Keep Exp55 frozen and load its unchanged spill16 baseline rows.",
        "- Improve only the Compresso path with a bounded 2KiB metadata cache, BPC-aligned size bins, and eviction-driven shrink repacks.",
        "- Reuse the existing Exp30 long pools and Exp49 working-set harness without changing the pool surface.",
        "",
        "## Head-To-Head Table",
    ]
    for pool_name in sorted({row.pool_name for row in pool_rows}):
        baseline_row = pool_map[(pool_name, EXP55_SYSTEM_ID)]
        compresso_row = pool_map[(pool_name, COMPRESSO_SYSTEM_ID)]
        lines.append(
            f"- `{pool_name}`: Exp55 `{baseline_row.effective_capacity_multiplier:.3f}x` / `{baseline_row.bytes_touched_proxy}` bytes / `{baseline_row.full_page_materialization_count}` full-page-materializations; COMPRESSO `{compresso_row.effective_capacity_multiplier:.3f}x` / `{compresso_row.bytes_touched_proxy}` / `{compresso_row.full_page_materialization_count}`."
        )
    lines.extend(
        [
            "",
            "## Required Metrics",
            f"- `EXP55` / exact `{baseline.exact_correct_all_pools}` / capacity `{baseline.min_effective_capacity_multiplier:.3f}x` to `{baseline.max_effective_capacity_multiplier:.3f}x` / bytes `{baseline.total_bytes_touched_proxy}` / full-page-materializations `{baseline.total_full_page_materialization_count}` / direct-update `{baseline.direct_update_support_status}` / fused-operators `{baseline.fused_operator_support_status}` / deterministic lookup `{baseline.deterministic_line_lookup_status}`.",
            f"- `COMPRESSO` / exact `{compresso.exact_correct_all_pools}` / capacity `{compresso.min_effective_capacity_multiplier:.3f}x` to `{compresso.max_effective_capacity_multiplier:.3f}x` / bytes `{compresso.total_bytes_touched_proxy}` / full-page-materializations `{compresso.total_full_page_materialization_count}` / direct-update `{compresso.direct_update_support_status}` / fused-operators `{compresso.fused_operator_support_status}` / deterministic lookup `{compresso.deterministic_line_lookup_status}`.",
            "",
            "## Adapter Limitations",
        ]
    )
    for row in limitation_rows:
        lines.append(
            f"- `{row.limitation_id}`: {row.description} Impact: {row.likely_impact_on_results}"
        )
    lines.extend(
        [
            "",
            "## Scorecard Movement",
            f"- `COMPRESSO`: `{decision_row['status']}` — {decision_row['blocking_gap']}",
            "",
            "## Conservative Conclusion",
        ]
    )
    if decision_row["status"] == "subsumed_with_evidence":
        lines.append(
            "This closes the Compresso row as a bounded, evidence-backed proxy comparison. Exp55 remains exact and non-worse on the unchanged long pools after the last planned fidelity pass."
        )
    else:
        lines.append(
            "Compresso still remains open after the last planned fidelity pass. The remaining issue is now a real capacity crossover on the unchanged long pools, not a broad adapter-quality complaint."
        )
    lines.extend(
        [
            "",
            "**What did we learn that changes the next experiment?**",
            (
                "Stop polishing Compresso. The next exact-tier experiment should move to the next named gap or to a direct exact-tier redesign, because the remaining Compresso issue is now evidence-backed rather than a missing-fidelity excuse."
                if decision_row["status"] == "open_gap"
                else "With Compresso closed as a bounded proxy row, the next exact-tier experiment should move to the next named open gap instead of revisiting this adapter."
            ),
            "",
        ]
    )
    return "\n".join(lines)


def _build_readme_text() -> str:
    return "\n".join(
        [
            "# Exp58 Compresso Fidelity V1",
            "",
            "## Goal",
            "Run the last small fidelity pass on the exact-tier Compresso comparison without changing Exp55.",
            "",
            "## Design",
            "- keep Exp55 frozen",
            "- add a bounded metadata-cache model",
            "- replace coarse bins with BPC-aligned 0/8/32/64 bins",
            "- shrink-repack only on metadata-cache eviction when a full 512B chunk can be reclaimed",
            "",
            "## Metrics",
            "- exact correctness",
            "- effective capacity multiplier",
            "- bytes touched proxy",
            "- full-page materialization count",
            "- deterministic lookup status",
            "- direct update support status",
            "- fused operator support status",
            "",
            "## Exit Criteria",
            "- the Compresso row is no longer a vague proxy gap",
            "- Exp55 stays frozen",
            "- the result is either evidence-backed closure or a narrow real remaining exact-tier gap",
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
            f"- {REPORT_DATE}: keep Exp55 frozen and do not change its family, controller, or benchmark surface during the Compresso fidelity pass.",
            f"- {REPORT_DATE}: treat COMPRESSO as `{decision_row['status']}` after the bounded metadata-cache, BPC-bin, and eviction-repack fidelity pass.",
            "",
        ]
    ) + "\n"


def _build_changelog_text(decision_row: dict[str, str]) -> str:
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/exp58_compresso_fidelity_v1.py`.",
            f"- {REPORT_DATE}: added Exp58 machine-readable rows under `{RESULTS_DIR}`.",
            f"- {REPORT_DATE}: refreshed the `COMPRESSO` scorecard row to `{decision_row['status']}` using the tighter fidelity proxy.",
            "",
        ]
    ) + "\n"


def run_exp58_compresso_fidelity_v1(
    runs: list[str | Path],
) -> tuple[list[exp57.ExactTierPoolRow], list[exp57.ExactTierSummaryRow], dict[str, str], list[exp57.AdapterLimitationRow]]:
    baseline_pool_rows = exp57._build_baseline_pool_rows()
    compresso_summary_rows, metadata_stats_by_pool = _run_compresso_fidelity_model(
        stack_name=COMPRESSO_STACK_NAME,
        model_name=COMPRESSO_SYSTEM_ID,
        runs=runs,
    )
    comparator_pool_rows = exp57._build_comparator_pool_rows(
        COMPRESSO_SYSTEM_ID,
        "Compresso fidelity proxy",
        "proxy_adapter",
        "exact_tier_adapter",
        compresso_summary_rows,
        deterministic_line_lookup_status="no",
        direct_update_support_status="limited",
        fused_operator_support_status="no",
    )
    pool_rows = [*baseline_pool_rows, *comparator_pool_rows]
    summary_rows = exp57._build_summary_rows(pool_rows)
    limitations = _build_limitations()
    decision_row = _decision_from_pool_rows(baseline_pool_rows, comparator_pool_rows)
    return pool_rows, summary_rows, decision_row, limitations


def write_outputs(
    pool_rows: list[exp57.ExactTierPoolRow],
    summary_rows: list[exp57.ExactTierSummaryRow],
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
    write_csv(POOL_ROWS_PATH, pool_rows, list(exp57.ExactTierPoolRow.__dataclass_fields__))
    write_csv(SUMMARY_ROWS_PATH, summary_rows, list(exp57.ExactTierSummaryRow.__dataclass_fields__))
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
                    "comparator_id": COMPRESSO_SYSTEM_ID,
                    "comparison_method": "proxy_adapter",
                    "adapter_stack_name": COMPRESSO_STACK_NAME,
                    "metadata_cache_bytes": COMPRESSO_METADATA_CACHE_BYTES,
                    "size_bins": list(COMPRESSO_ALLOWED_BUCKETS),
                    "repack_trigger": "metadata_cache_eviction_and_chunk_reclaim",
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
    parser = argparse.ArgumentParser(description="Run Exp58 Compresso fidelity v1.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        help="Real-world trace run directory or run id. Can be specified multiple times.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(exp55.DEFAULT_BROADER_RUNS)
    pool_rows, summary_rows, decision_row, limitation_rows = run_exp58_compresso_fidelity_v1(runs)
    write_outputs(pool_rows, summary_rows, decision_row, limitation_rows, runs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
