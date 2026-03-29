from __future__ import annotations

import argparse
import json
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from simulator.page_formats.base import CompressionStats, PromotablePage, WordUpdateOutcome, replace_range
from simulator.page_formats.fixed_size_line import (
    LINE_MODE_BYTES,
    LINE_SIZE,
    LINE_WORD_SIZE,
    WORDS_PER_LINE,
    _encode_line,
)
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
from . import irregular_boundary_v3 as exp29
from . import operator_aware_family_redesign_v2 as exp55
from . import operator_aware_tail_cost_reduction_v1 as exp53
from . import stack_broader_v3 as exp28
from . import tier_b_write_coverage_v1 as exp49
from .common import read_csv, write_csv, write_json


REPORT_DATE = "2026-03-27"
RESULTS_DIR = Path("results/exp57_exact_tier_head_to_head_v1")
EXPERIMENT_DIR = Path("experiments/exp57_exact_tier_head_to_head_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / f"REPORT_{REPORT_DATE}.md"
RESULTS_REPORT_PATH = RESULTS_DIR / "exact_tier_head_to_head_v1_report.md"
CONFIG_PATH = RESULTS_DIR / "exact_tier_head_to_head_v1_config.json"
HEAD_TO_HEAD_POOL_PATH = RESULTS_DIR / "exact_tier_head_to_head_v1_pool_rows.csv"
HEAD_TO_HEAD_SUMMARY_PATH = RESULTS_DIR / "exact_tier_head_to_head_v1_summary_rows.csv"
LIMITATIONS_PATH = RESULTS_DIR / "exact_tier_head_to_head_v1_adapter_limitations.csv"
SCORECARD_UPDATE_PATH = RESULTS_DIR / "exact_tier_head_to_head_v1_scorecard_updates.json"

EXP55_POOL_SUMMARY_PATH = Path(
    "results/exp55_operator_aware_family_redesign_v2/operator_aware_family_redesign_v2_pool_summary.csv"
)
EXP55_FROZEN_BASELINE_COMMIT = "a8dca766f6689073be4b49b68af39d0348756061"
EXP55_BASELINE_STACK = exp55.GUARDED_V7_STACK
EXP55_SYSTEM_ID = "EXP55"
EXP55_SYSTEM_LABEL = "Exp55 kept baseline"

LCP_SYSTEM_ID = "LCP"
LCP_STACK_NAME = "LCP_RUNNABLE_ADAPTER_V1"
COMPRESSO_SYSTEM_ID = "COMPRESSO"
COMPRESSO_STACK_NAME = "COMPRESSO_PROXY_ADAPTER_V1"

LCP_METADATA_BYTES = 64
COMPRESSO_METADATA_BYTES = 64
COMPRESSO_CHUNK_BYTES = 512
COMPRESSO_ALLOWED_BUCKETS = (8, 24, 40, 64)
RAW_LINE_MODE = 255

_BASE_COMPRESS_UNDERLYING_FORMAT = exp29._compress_underlying_format
_BASE_BUILD_STACK_START_STATE = exp29._build_stack_start_state
_BASE_EXECUTE_READ = exp29.exp23._execute_read
_BASE_EXECUTE_ACTUAL_UPDATE = exp29.exp23._execute_actual_update


@dataclass
class ExactTierPoolRow:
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
    format_promotion_rate: float
    backing_direct_success_rate: float
    backing_recompress_success_rate: float
    full_page_materialization_count: int
    normal_read_requires_full_page_materialization: bool
    normal_update_requires_full_page_materialization: bool
    deterministic_line_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class ExactTierSummaryRow:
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
    max_format_promotion_rate: float
    total_full_page_materialization_count: int
    deterministic_line_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class AdapterLimitationRow:
    comparator_id: str
    comparison_method: str
    limitation_id: str
    description: str
    likely_impact_on_results: str


@dataclass
class LcpEncoding:
    slot_size: int
    line_modes: list[int]
    compressed_slots: list[bytes]
    exception_slot_by_line: list[int]
    exception_slots: list[bytes | None]
    stored_size: int
    metadata_bytes: int


@dataclass
class CompressoProxyEncoding:
    line_modes: list[int]
    line_buckets: list[int]
    packed_payloads: list[bytes]
    packed_offsets: list[int]
    inflation_slot_by_line: list[int]
    inflation_slots: list[bytes | None]
    allocated_chunk_bytes: int
    logical_used_bytes: int
    metadata_bytes: int


def _coerce_float(value: str) -> float:
    return round(float(value), 3)


def _coerce_int(value: str) -> int:
    return int(float(value))


def _decode_delta_encoded_line(mode: int, slot: bytes) -> bytes:
    base = int.from_bytes(slot[:LINE_WORD_SIZE], byteorder="little", signed=False)
    if mode == 0:
        return int(base).to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False) * WORDS_PER_LINE
    out = bytearray()
    delta_data = slot[LINE_WORD_SIZE: LINE_WORD_SIZE + mode * WORDS_PER_LINE]
    for index in range(0, len(delta_data), mode):
        delta = int.from_bytes(delta_data[index: index + mode], byteorder="little", signed=True)
        out.extend(int((base + delta) & UINT64_MASK).to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False))
    return bytes(out)


def _line_words(line_bytes: bytes) -> list[int]:
    return [
        int.from_bytes(line_bytes[offset: offset + LINE_WORD_SIZE], byteorder="little", signed=False)
        for offset in range(0, len(line_bytes), LINE_WORD_SIZE)
    ]


def _words_to_line(words: list[int]) -> bytes:
    return b"".join(
        int(word & UINT64_MASK).to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False)
        for word in words
    )


def _line_crosses_cache_line_boundary(offset: int, size: int) -> bool:
    return (offset // LINE_SIZE) != ((offset + max(size - 1, 0)) // LINE_SIZE)


def _split_access_penalty(offset: int, size: int) -> int:
    return LINE_SIZE if _line_crosses_cache_line_boundary(offset, size) else 0


def _quantize_compresso_bucket(payload_length: int) -> int:
    for bucket in COMPRESSO_ALLOWED_BUCKETS:
        if payload_length <= bucket:
            return bucket
    return LINE_SIZE


def _round_up_chunk(value: int, chunk_bytes: int) -> int:
    return ((value + chunk_bytes - 1) // chunk_bytes) * chunk_bytes


def encode_lcp(page_bytes: bytes) -> LcpEncoding | None:
    if len(page_bytes) % LINE_SIZE != 0:
        return None
    encoded_lines: list[tuple[int, bytes] | None] = []
    slot_sizes: set[int] = set()
    for offset in range(0, len(page_bytes), LINE_SIZE):
        encoded = _encode_line(page_bytes[offset: offset + LINE_SIZE])
        encoded_lines.append(encoded)
        if encoded is not None:
            slot_sizes.add(len(encoded[1]))
    if not slot_sizes:
        return None

    line_count = len(encoded_lines)
    best: LcpEncoding | None = None
    for slot_size in sorted(slot_sizes):
        line_modes: list[int] = []
        compressed_slots: list[bytes] = []
        exception_slot_by_line = [-1] * line_count
        exception_slots: list[bytes | None] = []
        used_exception_count = 0
        for line_index, encoded in enumerate(encoded_lines):
            line_bytes = page_bytes[line_index * LINE_SIZE: (line_index + 1) * LINE_SIZE]
            if encoded is not None and len(encoded[1]) <= slot_size:
                mode, payload = encoded
                line_modes.append(mode)
                compressed_slots.append(payload.ljust(slot_size, b"\x00"))
                continue
            line_modes.append(RAW_LINE_MODE)
            compressed_slots.append(b"\x00" * slot_size)
            exception_slot_by_line[line_index] = used_exception_count
            exception_slots.append(line_bytes)
            used_exception_count += 1
        stored_size = LCP_METADATA_BYTES + (line_count * slot_size) + (used_exception_count * LINE_SIZE)
        if stored_size >= len(page_bytes):
            continue
        candidate = LcpEncoding(
            slot_size=slot_size,
            line_modes=line_modes,
            compressed_slots=compressed_slots,
            exception_slot_by_line=exception_slot_by_line,
            exception_slots=exception_slots,
            stored_size=stored_size,
            metadata_bytes=LCP_METADATA_BYTES,
        )
        if best is None or (
            candidate.stored_size,
            len([slot for slot in candidate.exception_slots if slot is not None]),
            candidate.slot_size,
        ) < (
            best.stored_size,
            len([slot for slot in best.exception_slots if slot is not None]),
            best.slot_size,
        ):
            best = candidate
    return best


def encode_compresso_proxy(page_bytes: bytes) -> CompressoProxyEncoding | None:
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
        bucket = _quantize_compresso_bucket(len(payload))
        packed_offsets.append(offset)
        line_modes.append(mode)
        line_buckets.append(bucket)
        packed_payloads.append(payload.ljust(bucket, b"\x00"))
        offset += bucket
    logical_used_bytes = COMPRESSO_METADATA_BYTES + sum(line_buckets)
    stored_size = _round_up_chunk(logical_used_bytes, COMPRESSO_CHUNK_BYTES)
    if stored_size >= len(page_bytes):
        return None
    return CompressoProxyEncoding(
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


class LcpPage(PromotablePage):
    def __init__(self, original: bytes, encoding: LcpEncoding | None):
        super().__init__(original, "LCP")
        self._encoding = encoding
        if encoding is None:
            self._promote_to_raw(original)

    def _line_count(self) -> int:
        return len(self._encoding.line_modes)

    def _line_is_exception(self, line_index: int) -> bool:
        return self._encoding.exception_slot_by_line[line_index] >= 0

    def _line_storage_bytes(self, line_index: int) -> int:
        return LINE_SIZE if self._line_is_exception(line_index) else self._encoding.slot_size

    def _decode_line(self, line_index: int) -> bytes:
        if self._line_is_exception(line_index):
            slot_index = self._encoding.exception_slot_by_line[line_index]
            slot = self._encoding.exception_slots[slot_index]
            if slot is None:
                raise ValueError("LCP exception slot unexpectedly empty")
            return slot
        return _decode_delta_encoded_line(
            self._encoding.line_modes[line_index],
            self._encoding.compressed_slots[line_index],
        )

    def _read_word_value(self, logical_index: int) -> int:
        line_index = logical_index // WORDS_PER_LINE
        word_index = logical_index % WORDS_PER_LINE
        line_bytes = self._decode_line(line_index)
        start = word_index * LINE_WORD_SIZE
        return int.from_bytes(line_bytes[start: start + LINE_WORD_SIZE], byteorder="little", signed=False)

    def _rewrite_page(self, updated_page: bytes) -> WordUpdateOutcome:
        initial_stats = self._stats_compressed()
        next_encoding = encode_lcp(updated_page)
        if next_encoding is None:
            self._promote_to_raw(updated_page)
            self._record_write_amplification(self._original_size)
            return WordUpdateOutcome(
                path="PROMOTE_RAW",
                changed=True,
                read_back_word=0,
                bytes_touched=initial_stats.stored_size + self._original_size,
                metadata_bytes=initial_stats.metadata_bytes,
                decode_work=self._original_size // LINE_WORD_SIZE,
                write_amplification=self._original_size,
            )
        self._encoding = next_encoding
        self._record_write_amplification(next_encoding.stored_size)
        return WordUpdateOutcome(
            path="FULL_RECOMPRESS",
            changed=True,
            read_back_word=0,
            bytes_touched=initial_stats.stored_size + next_encoding.stored_size,
            metadata_bytes=initial_stats.metadata_bytes + next_encoding.metadata_bytes,
            decode_work=self._original_size // LINE_WORD_SIZE,
            write_amplification=next_encoding.stored_size,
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
        current_storage_bytes = self._line_storage_bytes(line_index)
        metadata_bytes = self._encoding.metadata_bytes
        if next_value == current:
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=metadata_bytes + current_storage_bytes,
                metadata_bytes=metadata_bytes,
                decode_work=1,
                write_amplification=0,
            )

        words = _line_words(self._decode_line(line_index))
        words[word_index] = next_value
        updated_line = _words_to_line(words)
        encoded = _encode_line(updated_line)

        if encoded is not None and len(encoded[1]) <= self._encoding.slot_size:
            mode, payload = encoded
            self._encoding.line_modes[line_index] = mode
            self._encoding.compressed_slots[line_index] = payload.ljust(self._encoding.slot_size, b"\x00")
            if self._line_is_exception(line_index):
                exception_slot = self._encoding.exception_slot_by_line[line_index]
                self._encoding.exception_slot_by_line[line_index] = -1
                self._encoding.exception_slots[exception_slot] = None
            self._record_write_amplification(self._encoding.slot_size)
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=True,
                read_back_word=next_value,
                bytes_touched=metadata_bytes + max(current_storage_bytes, self._encoding.slot_size),
                metadata_bytes=metadata_bytes,
                decode_work=WORDS_PER_LINE,
                write_amplification=self._encoding.slot_size,
            )

        if self._line_is_exception(line_index):
            exception_slot = self._encoding.exception_slot_by_line[line_index]
            self._encoding.exception_slots[exception_slot] = updated_line
            self._record_write_amplification(LINE_SIZE)
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=True,
                read_back_word=next_value,
                bytes_touched=metadata_bytes + LINE_SIZE,
                metadata_bytes=metadata_bytes,
                decode_work=WORDS_PER_LINE,
                write_amplification=LINE_SIZE,
            )

        free_exception_slots = [
            index for index, slot in enumerate(self._encoding.exception_slots)
            if slot is None
        ]
        if free_exception_slots:
            exception_slot = free_exception_slots[0]
            self._encoding.exception_slot_by_line[line_index] = exception_slot
            self._encoding.exception_slots[exception_slot] = updated_line
            self._encoding.line_modes[line_index] = RAW_LINE_MODE
            self._encoding.compressed_slots[line_index] = b"\x00" * self._encoding.slot_size
            self._record_write_amplification(LINE_SIZE)
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=True,
                read_back_word=next_value,
                bytes_touched=metadata_bytes + self._encoding.slot_size + LINE_SIZE,
                metadata_bytes=metadata_bytes,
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
            return WordUpdateOutcome(
                path="RAW_FALLBACK" if self.is_promoted else "DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=LINE_WORD_SIZE if self.is_promoted else self._encoding.metadata_bytes + self._line_storage_bytes(logical_index // WORDS_PER_LINE),
                metadata_bytes=0 if self.is_promoted else self._encoding.metadata_bytes,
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
            metadata_bytes=outcome.metadata_bytes,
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
        next_encoding = encode_lcp(updated_page)
        if next_encoding is None:
            self._promote_to_raw(updated_page)
            self._record_write_amplification(self._original_size)
            return
        self._encoding = next_encoding
        self._record_write_amplification(next_encoding.stored_size)

    def _stats_compressed(self) -> CompressionStats:
        return CompressionStats(
            format_name="LCP",
            original_size=self._original_size,
            stored_size=self._encoding.stored_size,
            metadata_bytes=self._encoding.metadata_bytes,
            random_access_cost=1,
            write_amplification=self._write_amplification,
            promoted_to_raw=False,
            notes={
                "slot_size": self._encoding.slot_size,
                "allocated_exception_slots": len(self._encoding.exception_slots),
                "used_exception_slots": sum(1 for slot in self._encoding.exception_slots if slot is not None),
            },
        )

    def _decompress_compressed(self) -> bytes:
        out = bytearray()
        for line_index in range(self._line_count()):
            out.extend(self._decode_line(line_index))
        return bytes(out)


class CompressoProxyPage(PromotablePage):
    def __init__(self, original: bytes, encoding: CompressoProxyEncoding | None):
        super().__init__(original, "COMPRESSO_PROXY")
        self._encoding = encoding
        if encoding is None:
            self._promote_to_raw(original)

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
                raise ValueError("Compresso proxy inflation slot unexpectedly empty")
            return slot
        mode = self._encoding.line_modes[line_index]
        payload = self._encoding.packed_payloads[line_index]
        if mode == RAW_LINE_MODE:
            return payload[:LINE_SIZE]
        return _decode_delta_encoded_line(mode, payload)

    def _read_word_value(self, logical_index: int) -> int:
        line_index = logical_index // WORDS_PER_LINE
        word_index = logical_index % WORDS_PER_LINE
        line_bytes = self._decode_line(line_index)
        start = word_index * LINE_WORD_SIZE
        return int.from_bytes(line_bytes[start: start + LINE_WORD_SIZE], byteorder="little", signed=False)

    def _free_inflation_slot_indices(self) -> list[int]:
        return [
            index for index, slot in enumerate(self._encoding.inflation_slots)
            if slot is None
        ]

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

    def _rewrite_page(self, updated_page: bytes) -> WordUpdateOutcome:
        initial_stats = self._stats_compressed()
        next_encoding = encode_compresso_proxy(updated_page)
        if next_encoding is None:
            self._promote_to_raw(updated_page)
            self._record_write_amplification(self._original_size)
            return WordUpdateOutcome(
                path="PROMOTE_RAW",
                changed=True,
                read_back_word=0,
                bytes_touched=initial_stats.stored_size + self._original_size,
                metadata_bytes=initial_stats.metadata_bytes,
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
            metadata_bytes=initial_stats.metadata_bytes + next_encoding.metadata_bytes,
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
        metadata_bytes = self._encoding.metadata_bytes
        storage_bytes = self._line_storage_bytes(line_index)
        storage_offset = self._packed_storage_offset(line_index)
        split_penalty = 0 if self._line_in_inflation_room(line_index) else _split_access_penalty(storage_offset, storage_bytes)
        if next_value == current:
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=metadata_bytes + storage_bytes + split_penalty,
                metadata_bytes=metadata_bytes,
                decode_work=1,
                write_amplification=0,
            )

        words = _line_words(self._decode_line(line_index))
        words[word_index] = next_value
        updated_line = _words_to_line(words)
        encoded = _encode_line(updated_line)
        payload = updated_line if encoded is None else encoded[1]
        mode = RAW_LINE_MODE if encoded is None else encoded[0]
        bucket = _quantize_compresso_bucket(len(payload))
        current_bucket = self._current_packed_bucket(line_index)

        if self._line_in_inflation_room(line_index):
            inflation_slot = self._encoding.inflation_slot_by_line[line_index]
            if bucket <= current_bucket and encoded is not None:
                self._encoding.line_modes[line_index] = mode
                self._encoding.packed_payloads[line_index] = payload.ljust(current_bucket, b"\x00")
                self._encoding.inflation_slot_by_line[line_index] = -1
                self._encoding.inflation_slots[inflation_slot] = None
                self._encoding.logical_used_bytes -= LINE_SIZE
                self._record_write_amplification(current_bucket)
                return WordUpdateOutcome(
                    path="DIRECT_COMPRESSED",
                    changed=True,
                    read_back_word=next_value,
                    bytes_touched=metadata_bytes + current_bucket,
                    metadata_bytes=metadata_bytes,
                    decode_work=WORDS_PER_LINE,
                    write_amplification=current_bucket,
                )
            self._encoding.inflation_slots[inflation_slot] = updated_line
            self._record_write_amplification(LINE_SIZE)
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=True,
                read_back_word=next_value,
                bytes_touched=metadata_bytes + LINE_SIZE,
                metadata_bytes=metadata_bytes,
                decode_work=WORDS_PER_LINE,
                write_amplification=LINE_SIZE,
            )

        if bucket <= current_bucket:
            self._encoding.line_modes[line_index] = mode
            self._encoding.packed_payloads[line_index] = payload.ljust(current_bucket, b"\x00")
            self._record_write_amplification(current_bucket)
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=True,
                read_back_word=next_value,
                bytes_touched=metadata_bytes + current_bucket + split_penalty,
                metadata_bytes=metadata_bytes,
                decode_work=WORDS_PER_LINE,
                write_amplification=current_bucket,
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
                bytes_touched=metadata_bytes + LINE_SIZE,
                metadata_bytes=metadata_bytes,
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
                bytes_touched=storage_bytes if self.is_promoted else self._encoding.metadata_bytes + storage_bytes,
                metadata_bytes=0 if self.is_promoted else self._encoding.metadata_bytes,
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
            metadata_bytes=outcome.metadata_bytes,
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
        next_encoding = encode_compresso_proxy(updated_page)
        if next_encoding is None:
            self._promote_to_raw(updated_page)
            self._record_write_amplification(self._original_size)
            return
        self._encoding = next_encoding
        self._record_write_amplification(next_encoding.allocated_chunk_bytes)

    def _stats_compressed(self) -> CompressionStats:
        return CompressionStats(
            format_name="COMPRESSO_PROXY",
            original_size=self._original_size,
            stored_size=self._encoding.allocated_chunk_bytes,
            metadata_bytes=self._encoding.metadata_bytes,
            random_access_cost=2,
            write_amplification=self._write_amplification,
            promoted_to_raw=False,
            notes={
                "line_bins": len(COMPRESSO_ALLOWED_BUCKETS),
                "inflation_slots_used": sum(1 for slot in self._encoding.inflation_slots if slot is not None),
                "allocated_chunk_bytes": self._encoding.allocated_chunk_bytes,
                "logical_used_bytes": self._encoding.logical_used_bytes,
            },
        )

    def _decompress_compressed(self) -> bytes:
        out = bytearray()
        for line_index in range(self._line_count()):
            out.extend(self._decode_line(line_index))
        return bytes(out)


def build_lcp_probe_page(page_bytes: bytes) -> tuple[LcpPage | None, str]:
    page = LcpPage(page_bytes, encode_lcp(page_bytes))
    if page.is_promoted or page._encoding is None:
        return None, "LCP adapter promoted to RAW on this page"
    return page, ""


def build_compresso_proxy_probe_page(page_bytes: bytes) -> tuple[CompressoProxyPage | None, str]:
    page = CompressoProxyPage(page_bytes, encode_compresso_proxy(page_bytes))
    if page.is_promoted or page._encoding is None:
        return None, "Compresso proxy could not keep the page compressed under the bounded LinePack model"
    return page, ""


def _execute_lcp_point_read_word(page: LcpPage, query: PointReadWordQuery) -> OperatorExecution:
    line_index = query.logical_index // WORDS_PER_LINE
    value = page._read_word_value(query.logical_index)
    storage_bytes = page._line_storage_bytes(line_index)
    return _build_execution(
        query=query,
        operator_name="point_read_word",
        result=value,
        bytes_touched_proxy=page._encoding.metadata_bytes + storage_bytes,
        metadata_access_bytes_proxy=page._encoding.metadata_bytes,
        decode_work_proxy=1,
    )


def _execute_lcp_equality_first_match(page: LcpPage, query: EqualityFirstMatchQuery) -> OperatorExecution:
    result: int | None = None
    bytes_touched = page._encoding.metadata_bytes
    for line_index in range(page._line_count()):
        line_words = _line_words(page._decode_line(line_index))
        bytes_touched += page._line_storage_bytes(line_index)
        for word_index, word in enumerate(line_words):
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
        metadata_access_bytes_proxy=page._encoding.metadata_bytes,
        decode_work_proxy=0,
    )


def _execute_lcp_actual_update(page: LcpPage, query) -> tuple[UpdatePreview, UpdateExecution, str]:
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
        bytes_touched_proxy=outcome.bytes_touched,
        metadata_access_bytes_proxy=outcome.metadata_bytes,
        decode_work_proxy=outcome.decode_work,
        write_amplification_proxy=outcome.write_amplification,
    )
    return preview, execution, outcome.path


def _execute_compresso_point_read_word(page: CompressoProxyPage, query: PointReadWordQuery) -> OperatorExecution:
    line_index = query.logical_index // WORDS_PER_LINE
    value = page._read_word_value(query.logical_index)
    storage_bytes = page._line_storage_bytes(line_index)
    split_penalty = 0
    if not page._line_in_inflation_room(line_index):
        split_penalty = _split_access_penalty(page._packed_storage_offset(line_index), storage_bytes)
    return _build_execution(
        query=query,
        operator_name="point_read_word",
        result=value,
        bytes_touched_proxy=page._encoding.metadata_bytes + storage_bytes + split_penalty,
        metadata_access_bytes_proxy=page._encoding.metadata_bytes,
        decode_work_proxy=1,
    )


def _execute_compresso_equality_first_match(
    page: CompressoProxyPage,
    query: EqualityFirstMatchQuery,
) -> OperatorExecution:
    result: int | None = None
    bytes_touched = page._encoding.metadata_bytes
    for line_index in range(page._line_count()):
        storage_bytes = page._line_storage_bytes(line_index)
        split_penalty = 0
        if not page._line_in_inflation_room(line_index):
            split_penalty = _split_access_penalty(page._packed_storage_offset(line_index), storage_bytes)
        bytes_touched += storage_bytes + split_penalty
        for word_index, word in enumerate(_line_words(page._decode_line(line_index))):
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
        metadata_access_bytes_proxy=page._encoding.metadata_bytes,
        decode_work_proxy=0,
    )


def _execute_compresso_actual_update(
    page: CompressoProxyPage,
    query,
) -> tuple[UpdatePreview, UpdateExecution, str]:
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
        bytes_touched_proxy=outcome.bytes_touched,
        metadata_access_bytes_proxy=outcome.metadata_bytes,
        decode_work_proxy=outcome.decode_work,
        write_amplification_proxy=outcome.write_amplification,
    )
    return preview, execution, outcome.path


def _exp57_compress_underlying_format(format_name: str, page_bytes: bytes) -> tuple[str, object, bool, str]:
    if format_name == LCP_STACK_NAME:
        page, note = build_lcp_probe_page(page_bytes)
        if page is None:
            return "RAW", RawFormat().compress(page_bytes), False, note
        return format_name, page, True, ""
    if format_name == COMPRESSO_STACK_NAME:
        page, note = build_compresso_proxy_probe_page(page_bytes)
        if page is None:
            return "RAW", RawFormat().compress(page_bytes), False, note
        return format_name, page, True, ""
    return _BASE_COMPRESS_UNDERLYING_FORMAT(format_name, page_bytes)


def _exp57_build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str):
    if stack_name not in {LCP_STACK_NAME, COMPRESSO_STACK_NAME}:
        return _BASE_BUILD_STACK_START_STATE(fixture, guarded_predictions, stack_name)
    current_format, page, started_compressed, note = _exp57_compress_underlying_format(stack_name, fixture.sample_bytes)
    return exp29.exp18.StackStartState(
        current_format=current_format,
        page=page,
        started_compressed=started_compressed,
        routed_family_label=fixture.probe_family_label if current_format != "RAW" else "RAW",
        routed_format_name=stack_name if current_format != "RAW" else "RAW",
        note=note or f"{stack_name} routed every page through the comparator adapter.",
    )


def _exp57_execute_read(current_format: str, page: object, query: EqualityFirstMatchQuery | PointReadWordQuery):
    if current_format == LCP_STACK_NAME:
        if isinstance(query, EqualityFirstMatchQuery):
            return _execute_lcp_equality_first_match(page, query)
        return _execute_lcp_point_read_word(page, query)
    if current_format == COMPRESSO_STACK_NAME:
        if isinstance(query, EqualityFirstMatchQuery):
            return _execute_compresso_equality_first_match(page, query)
        return _execute_compresso_point_read_word(page, query)
    return _BASE_EXECUTE_READ(current_format, page, query)


def _exp57_execute_actual_update(current_format: str, page: object, query):
    if current_format == LCP_STACK_NAME:
        return _execute_lcp_actual_update(page, query)
    if current_format == COMPRESSO_STACK_NAME:
        return _execute_compresso_actual_update(page, query)
    return _BASE_EXECUTE_ACTUAL_UPDATE(current_format, page, query)


@contextmanager
def _patched_comparator_model(model_name: str):
    original_compress = exp29._compress_underlying_format
    original_build = exp29._build_stack_start_state
    original_execute_read = exp29.exp23._execute_read
    original_execute_update = exp29.exp23._execute_actual_update
    original_model_name = exp49.TIER_B_WRITE_COVERAGE_MODEL
    exp29._compress_underlying_format = _exp57_compress_underlying_format
    exp29._build_stack_start_state = _exp57_build_stack_start_state
    exp29.exp23._execute_read = _exp57_execute_read
    exp29.exp23._execute_actual_update = _exp57_execute_actual_update
    exp49.TIER_B_WRITE_COVERAGE_MODEL = model_name
    try:
        yield
    finally:
        exp29._compress_underlying_format = original_compress
        exp29._build_stack_start_state = original_build
        exp29.exp23._execute_read = original_execute_read
        exp29.exp23._execute_actual_update = original_execute_update
        exp49.TIER_B_WRITE_COVERAGE_MODEL = original_model_name


def _run_comparator_model(
    *,
    stack_name: str,
    model_name: str,
    runs: list[str | Path],
) -> list[exp49.WorkingSetSummaryRow]:
    fixtures, guarded_predictions = exp28._load_validation_inputs(runs)
    pools, schedules, spec_by_name = exp30._build_pool_slots(fixtures)
    summary_rows: list[exp49.WorkingSetSummaryRow] = []
    with _patched_comparator_model(model_name):
        for pool_name, slots in sorted(pools.items()):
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
            if stack_name == LCP_STACK_NAME:
                summary_row.note = (
                    "Runnable LCP adapter: fixed per-page slot size, 64B page metadata, explicit exception storage, deterministic line lookup, and bounded direct updates only when the line stays inside the current slot or an already-allocated exception slot."
                )
            else:
                summary_row.note = (
                    "Bounded Compresso proxy: variable-size LinePack with four bins, 64B page metadata, chunk-rounded capacity, split-access penalty, and a simplified inflation-room update path without a metadata-cache model."
                )
            summary_rows.append(summary_row)
    exp53._rank_summary_rows(summary_rows)
    return summary_rows


def _build_baseline_pool_rows() -> list[ExactTierPoolRow]:
    rows = [
        row
        for row in read_csv(EXP55_POOL_SUMMARY_PATH)
        if row["stack_name"] == EXP55_BASELINE_STACK
    ]
    pool_rows: list[ExactTierPoolRow] = []
    for row in rows:
        full_page_materialization_count = (
            _coerce_int(row["backing_recompress_success_count"])
            + _coerce_int(row["hot_materialization_after_backing_fail_count"])
        )
        pool_rows.append(
            ExactTierPoolRow(
                pool_name=row["pool_name"],
                system_id=EXP55_SYSTEM_ID,
                system_label=EXP55_SYSTEM_LABEL,
                comparison_method="frozen_baseline",
                adapter_kind="baseline",
                exact_correct=row["exact_correct"] == "True",
                effective_capacity_multiplier=_coerce_float(row["effective_capacity_multiplier"]),
                fraction_accesses_served_while_compressed=_coerce_float(
                    row["fraction_accesses_served_while_compressed"]
                ),
                bytes_touched_proxy=_coerce_int(row["cumulative_bytes_touched_proxy"]),
                hot_materialization_count=_coerce_int(row["hot_materialization_count"]),
                format_promotion_rate=_coerce_float(row["format_promotion_rate"]),
                backing_direct_success_rate=_coerce_float(row["backing_direct_success_rate"]),
                backing_recompress_success_rate=_coerce_float(row["backing_recompress_success_rate"]),
                full_page_materialization_count=full_page_materialization_count,
                normal_read_requires_full_page_materialization=False,
                normal_update_requires_full_page_materialization=full_page_materialization_count > 0,
                deterministic_line_lookup_status="yes",
                direct_update_support_status=(
                    "yes"
                    if _coerce_float(row["backing_direct_success_rate"]) > 0.0
                    else "limited"
                ),
                fused_operator_support_status="yes_tier_b",
                note="Frozen Exp55 kept baseline loaded from the unchanged spill16 path.",
            )
        )
    return sorted(pool_rows, key=lambda item: item.pool_name)


def _build_comparator_pool_rows(
    system_id: str,
    system_label: str,
    comparison_method: str,
    adapter_kind: str,
    summary_rows: list[exp49.WorkingSetSummaryRow],
    *,
    deterministic_line_lookup_status: str,
    direct_update_support_status: str,
    fused_operator_support_status: str,
) -> list[ExactTierPoolRow]:
    rows: list[ExactTierPoolRow] = []
    for row in sorted(summary_rows, key=lambda item: item.pool_name):
        full_page_materialization_count = (
            row.backing_recompress_success_count
            + row.hot_materialization_after_backing_fail_count
        )
        rows.append(
            ExactTierPoolRow(
                pool_name=row.pool_name,
                system_id=system_id,
                system_label=system_label,
                comparison_method=comparison_method,
                adapter_kind=adapter_kind,
                exact_correct=row.exact_correct,
                effective_capacity_multiplier=row.effective_capacity_multiplier,
                fraction_accesses_served_while_compressed=row.fraction_accesses_served_while_compressed,
                bytes_touched_proxy=row.cumulative_bytes_touched_proxy,
                hot_materialization_count=row.hot_materialization_count,
                format_promotion_rate=row.format_promotion_rate,
                backing_direct_success_rate=row.backing_direct_success_rate,
                backing_recompress_success_rate=row.backing_recompress_success_rate,
                full_page_materialization_count=full_page_materialization_count,
                normal_read_requires_full_page_materialization=False,
                normal_update_requires_full_page_materialization=full_page_materialization_count > 0,
                deterministic_line_lookup_status=deterministic_line_lookup_status,
                direct_update_support_status=direct_update_support_status,
                fused_operator_support_status=fused_operator_support_status,
                note=row.note,
            )
        )
    return rows


def _build_summary_rows(pool_rows: list[ExactTierPoolRow]) -> list[ExactTierSummaryRow]:
    grouped: dict[str, list[ExactTierPoolRow]] = {}
    for row in pool_rows:
        grouped.setdefault(row.system_id, []).append(row)
    summary_rows: list[ExactTierSummaryRow] = []
    for system_id, rows in sorted(grouped.items()):
        sample = rows[0]
        summary_rows.append(
            ExactTierSummaryRow(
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
                max_format_promotion_rate=max(row.format_promotion_rate for row in rows),
                total_full_page_materialization_count=sum(
                    row.full_page_materialization_count for row in rows
                ),
                deterministic_line_lookup_status=sample.deterministic_line_lookup_status,
                direct_update_support_status=sample.direct_update_support_status,
                fused_operator_support_status=sample.fused_operator_support_status,
                note=sample.note,
            )
        )
    return summary_rows


def _decision_from_pool_rows(
    baseline_rows: list[ExactTierPoolRow],
    comparator_rows: list[ExactTierPoolRow],
    *,
    comparator_id: str,
    comparison_method: str,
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

    if comparator_id == LCP_SYSTEM_ID:
        if capacity_non_worse and bytes_non_worse and hot_non_worse and promotion_non_worse:
            return {
                "comparator_id": comparator_id,
                "comparison_method": comparison_method,
                "status": "direct_win",
                "blocking_gap": (
                    "Exp57 runnable LCP rows on the unchanged long pools show Exp55 is non-worse on capacity, bytes touched, hot-materializations, and promotion rate while keeping direct-update and fused-operator support."
                ),
            }
        return {
            "comparator_id": comparator_id,
            "comparison_method": comparison_method,
            "status": "open_gap",
            "blocking_gap": (
                "Exp57 narrowed LCP to a runnable adapter, but at least one unchanged long pool still leaves a metric crossover against the deterministic fixed-slot-plus-exception path."
            ),
        }

    if capacity_non_worse and bytes_non_worse and hot_non_worse and promotion_non_worse:
        return {
            "comparator_id": comparator_id,
            "comparison_method": comparison_method,
            "status": "subsumed_with_evidence",
            "blocking_gap": (
                "Exp57 bounded Compresso proxy rows capture LinePack bins, chunk-rounded capacity, split-access penalty, and inflation-room growth; Exp55 is non-worse on the unchanged long pools, but metadata-cache and full BPC effects remain outside the proxy."
            ),
        }
    return {
        "comparator_id": comparator_id,
        "comparison_method": comparison_method,
        "status": "open_gap",
        "blocking_gap": (
            "Exp57 reduced Compresso to a bounded proxy with LinePack, chunk allocation, and inflation-room behavior, but metadata-cache, BPC-specific compression, and repack-policy details still keep at least one comparison axis open."
        ),
    }


def _build_limitations() -> list[AdapterLimitationRow]:
    return [
        AdapterLimitationRow(
            comparator_id=LCP_SYSTEM_ID,
            comparison_method="runnable_adapter",
            limitation_id="lcp_current_slot_only_updates",
            description=(
                "The runnable LCP adapter models fixed-slot data plus explicit exceptions, but it only allows bounded direct updates when a line stays within the current slot or an already-allocated exception slot; slot-size retargeting requires full repack."
            ),
            likely_impact_on_results="Conservative on write-path cost and promotion pressure.",
        ),
        AdapterLimitationRow(
            comparator_id=COMPRESSO_SYSTEM_ID,
            comparison_method="proxy_adapter",
            limitation_id="compresso_no_metadata_cache_model",
            description=(
                "The Compresso adapter does not model the metadata cache, so every compressed access pays explicit metadata bytes and cannot benefit from metadata hit-rate optimizations."
            ),
            likely_impact_on_results="Conservative on Compresso movement cost.",
        ),
        AdapterLimitationRow(
            comparator_id=COMPRESSO_SYSTEM_ID,
            comparison_method="proxy_adapter",
            limitation_id="compresso_proxy_uses_current_line_encoder",
            description=(
                "The proxy uses RAMLab's current 64B delta-line encoder and four quantized LinePack bins instead of Compresso's BPC implementation and published size classes."
            ),
            likely_impact_on_results="Compression ratio can differ in either direction depending on page shape.",
        ),
        AdapterLimitationRow(
            comparator_id=COMPRESSO_SYSTEM_ID,
            comparison_method="proxy_adapter",
            limitation_id="compresso_repacking_is_forced_only",
            description=(
                "The proxy only repacks on forced overflow rather than modeling Compresso's dynamic metadata-guided repack trigger and reclaim policy."
            ),
            likely_impact_on_results="Likely conservative on recovered capacity and optimistic on avoided repack traffic.",
        ),
    ]


def _build_report_text(
    pool_rows: list[ExactTierPoolRow],
    summary_rows: list[ExactTierSummaryRow],
    decision_rows: list[dict[str, str]],
    limitation_rows: list[AdapterLimitationRow],
) -> str:
    pool_map = {(row.pool_name, row.system_id): row for row in pool_rows}
    baseline_rows = [row for row in pool_rows if row.system_id == EXP55_SYSTEM_ID]
    lcp_status = next(row for row in decision_rows if row["comparator_id"] == LCP_SYSTEM_ID)
    compresso_status = next(row for row in decision_rows if row["comparator_id"] == COMPRESSO_SYSTEM_ID)
    lines = [
        f"# Experiment 57 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        "Exp57 keeps Exp55 frozen and runs the first exact-tier head-to-head pack on the unchanged long pools.",
        "LCP is modeled as a runnable fixed-slot-plus-exception adapter. COMPRESSO is modeled as a bounded LinePack proxy with chunk-rounded capacity and inflation-room growth.",
        "",
        "## Hypothesis",
        "If Exp55's kept baseline truly subsumes the strongest exact-tier compressed-memory comparators on RAMLab's benchmark surface, then it should stay exact and non-worse on the unchanged long pools against a runnable LCP path and a bounded Compresso proxy.",
        "",
        "## Design",
        "- Keep Exp55 frozen and load its existing spill16 baseline rows without changing the family or controller behavior.",
        "- Run LCP through a dedicated runnable adapter with deterministic fixed-slot lookup and explicit exception storage.",
        "- Run Compresso through a bounded proxy with four LinePack bins, 64B per-page metadata, 512B chunk-rounded residency, split-access penalty, and inflation-room growth.",
        "- Use the unchanged Exp30 long pools and the existing Exp49 working-set harness for all comparisons.",
        "",
        "## Head-To-Head Table",
    ]
    for pool_name in sorted({row.pool_name for row in pool_rows}):
        baseline = pool_map[(pool_name, EXP55_SYSTEM_ID)]
        lcp = pool_map[(pool_name, LCP_SYSTEM_ID)]
        compresso = pool_map[(pool_name, COMPRESSO_SYSTEM_ID)]
        lines.append(
            f"- `{pool_name}`: Exp55 `{baseline.effective_capacity_multiplier:.3f}x` / `{baseline.bytes_touched_proxy}` bytes / `{baseline.hot_materialization_count}` hot-materializations; LCP `{lcp.effective_capacity_multiplier:.3f}x` / `{lcp.bytes_touched_proxy}` / `{lcp.hot_materialization_count}`; COMPRESSO `{compresso.effective_capacity_multiplier:.3f}x` / `{compresso.bytes_touched_proxy}` / `{compresso.hot_materialization_count}`."
        )
    lines.extend(
        [
            "",
            "## Required Metrics",
        ]
    )
    for summary in summary_rows:
        lines.append(
            f"- `{summary.system_id}` / exact `{summary.exact_correct_all_pools}` / capacity `{summary.min_effective_capacity_multiplier:.3f}x` to `{summary.max_effective_capacity_multiplier:.3f}x` / bytes `{summary.total_bytes_touched_proxy}` / full-page-materializations `{summary.total_full_page_materialization_count}` / direct-update `{summary.direct_update_support_status}` / fused-operators `{summary.fused_operator_support_status}` / deterministic lookup `{summary.deterministic_line_lookup_status}`."
        )
    lines.extend(
        [
            "",
            "## Adapter Limitations",
        ]
    )
    for row in limitation_rows:
        lines.append(
            f"- `{row.comparator_id}` / `{row.limitation_id}`: {row.description} Impact: {row.likely_impact_on_results}"
        )
    lines.extend(
        [
            "",
            "## Scorecard Movement",
            f"- `LCP`: `{lcp_status['status']}` — {lcp_status['blocking_gap']}",
            f"- `COMPRESSO`: `{compresso_status['status']}` — {compresso_status['blocking_gap']}",
            "",
            "## Conservative Conclusion",
        ]
    )
    if lcp_status["status"] == "direct_win":
        lines.append(
            "Exp55 closes the broad LCP gap on this benchmark surface. The runnable LCP adapter stays exact, but Exp55 is still non-worse on the unchanged long pools while retaining direct-update and fused-operator coverage."
        )
    else:
        lines.append(
            "LCP is no longer a vague paper-only gap, but the runnable adapter still leaves at least one metric crossover on the unchanged long pools."
        )
    if compresso_status["status"] == "subsumed_with_evidence":
        lines.append(
            "Compresso is narrowed to a bounded proxy story rather than a broad undefined gap. The remaining caveat is specifically the missing metadata-cache and BPC-specific behavior, not the whole system idea."
        )
    else:
        lines.append(
            "Compresso remains open, but only in a narrower form tied to the remaining proxy limitations rather than a missing head-to-head row."
        )
    lines.extend(
        [
            "",
            "**What did we learn that changes the next experiment?**",
            "The exact tier is now partially grounded by runnable/proxy rows, so the next experiment should either close the remaining Compresso-specific proxy caveats or move to the next mandatory exact-tier gap instead of returning to internal-only tuning.",
            "",
        ]
    )
    return "\n".join(lines)


def _build_readme_text() -> str:
    return "\n".join(
        [
            "# Exp57 Exact Tier Head To Head V1",
            "",
            "## Goal",
            "Run the first apples-to-apples exact-tier head-to-head pack for the frozen Exp55 baseline against LCP and COMPRESSO on the unchanged long pools.",
            "",
            "## Design",
            "- keep Exp55 frozen",
            "- LCP uses a runnable fixed-slot-plus-exception adapter",
            "- COMPRESSO uses a bounded LinePack proxy with chunk-rounded residency and inflation-room growth",
            "- reuse the existing Exp49 working-set harness and Exp30 long pools",
            "",
            "## Metrics",
            "- exact correctness",
            "- effective capacity multiplier",
            "- bytes touched proxy",
            "- hot-materialization count",
            "- format promotion rate",
            "- full-page-materialization count on the normal update path",
            "- deterministic line lookup status",
            "- direct update support status",
            "- fused operator support status",
            "",
            "## Exit Criteria",
            "- both LCP and COMPRESSO have head-to-head rows on the unchanged long pools",
            "- the scorecard rows are updated from vague open gaps to direct evidence-backed states",
            "- Exp55 stays frozen throughout the experiment",
            "",
            "**What did we learn that changes the next experiment?**",
            "",
        ]
    ) + "\n"


def _build_decisions_text(decision_rows: list[dict[str, str]]) -> str:
    lcp = next(row for row in decision_rows if row["comparator_id"] == LCP_SYSTEM_ID)
    compresso = next(row for row in decision_rows if row["comparator_id"] == COMPRESSO_SYSTEM_ID)
    return "\n".join(
        [
            "# Decisions",
            "",
            f"- {REPORT_DATE}: keep Exp55 frozen and use its unchanged spill16 rows as the exact-tier baseline reference.",
            f"- {REPORT_DATE}: treat LCP as a `{lcp['status']}` after the runnable adapter comparison rows were added.",
            f"- {REPORT_DATE}: treat COMPRESSO as a `{compresso['status']}` based on the bounded LinePack proxy, not by paper description alone.",
            "",
        ]
    ) + "\n"


def _build_changelog_text(decision_rows: list[dict[str, str]]) -> str:
    lcp = next(row for row in decision_rows if row["comparator_id"] == LCP_SYSTEM_ID)
    compresso = next(row for row in decision_rows if row["comparator_id"] == COMPRESSO_SYSTEM_ID)
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/exact_tier_head_to_head_v1.py`.",
            f"- {REPORT_DATE}: added Exp57 machine-readable rows under `{RESULTS_DIR}`.",
            f"- {REPORT_DATE}: updated scorecard evidence for `LCP` to `{lcp['status']}`.",
            f"- {REPORT_DATE}: updated scorecard evidence for `COMPRESSO` to `{compresso['status']}`.",
            "",
        ]
    ) + "\n"


def run_exact_tier_head_to_head_v1(
    runs: list[str | Path],
) -> tuple[list[ExactTierPoolRow], list[ExactTierSummaryRow], list[dict[str, str]], list[AdapterLimitationRow]]:
    baseline_pool_rows = _build_baseline_pool_rows()
    lcp_summary_rows = _run_comparator_model(
        stack_name=LCP_STACK_NAME,
        model_name=LCP_SYSTEM_ID,
        runs=runs,
    )
    compresso_summary_rows = _run_comparator_model(
        stack_name=COMPRESSO_STACK_NAME,
        model_name=COMPRESSO_SYSTEM_ID,
        runs=runs,
    )
    comparator_pool_rows = [
        *_build_comparator_pool_rows(
            LCP_SYSTEM_ID,
            "LCP runnable adapter",
            "runnable_adapter",
            "exact_tier_adapter",
            lcp_summary_rows,
            deterministic_line_lookup_status="yes",
            direct_update_support_status="limited",
            fused_operator_support_status="no",
        ),
        *_build_comparator_pool_rows(
            COMPRESSO_SYSTEM_ID,
            "Compresso bounded proxy",
            "proxy_adapter",
            "exact_tier_adapter",
            compresso_summary_rows,
            deterministic_line_lookup_status="no",
            direct_update_support_status="limited",
            fused_operator_support_status="no",
        ),
    ]
    pool_rows = [*baseline_pool_rows, *comparator_pool_rows]
    summary_rows = _build_summary_rows(pool_rows)
    limitations = _build_limitations()
    decision_rows = [
        _decision_from_pool_rows(
            baseline_pool_rows,
            [row for row in comparator_pool_rows if row.system_id == LCP_SYSTEM_ID],
            comparator_id=LCP_SYSTEM_ID,
            comparison_method="runnable_adapter",
        ),
        _decision_from_pool_rows(
            baseline_pool_rows,
            [row for row in comparator_pool_rows if row.system_id == COMPRESSO_SYSTEM_ID],
            comparator_id=COMPRESSO_SYSTEM_ID,
            comparison_method="proxy_adapter",
        ),
    ]
    return pool_rows, summary_rows, decision_rows, limitations


def write_outputs(
    pool_rows: list[ExactTierPoolRow],
    summary_rows: list[ExactTierSummaryRow],
    decision_rows: list[dict[str, str]],
    limitation_rows: list[AdapterLimitationRow],
    runs: list[str | Path],
) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    report_text = _build_report_text(pool_rows, summary_rows, decision_rows, limitation_rows)
    RESULTS_REPORT_PATH.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    (EXPERIMENT_DIR / "README.md").write_text(_build_readme_text(), encoding="utf-8")
    (EXPERIMENT_DIR / "DECISIONS.md").write_text(_build_decisions_text(decision_rows), encoding="utf-8")
    (EXPERIMENT_DIR / "CHANGELOG.md").write_text(_build_changelog_text(decision_rows), encoding="utf-8")
    write_csv(HEAD_TO_HEAD_POOL_PATH, pool_rows, list(ExactTierPoolRow.__dataclass_fields__))
    write_csv(HEAD_TO_HEAD_SUMMARY_PATH, summary_rows, list(ExactTierSummaryRow.__dataclass_fields__))
    write_csv(LIMITATIONS_PATH, limitation_rows, list(AdapterLimitationRow.__dataclass_fields__))
    write_json(
        CONFIG_PATH,
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "frozen_exp55_commit": EXP55_FROZEN_BASELINE_COMMIT,
            "frozen_exp55_stack": EXP55_BASELINE_STACK,
            "comparators": [
                {
                    "comparator_id": LCP_SYSTEM_ID,
                    "comparison_method": "runnable_adapter",
                    "adapter_stack_name": LCP_STACK_NAME,
                },
                {
                    "comparator_id": COMPRESSO_SYSTEM_ID,
                    "comparison_method": "proxy_adapter",
                    "adapter_stack_name": COMPRESSO_STACK_NAME,
                },
            ],
        },
    )
    SCORECARD_UPDATE_PATH.write_text(json.dumps({"decisions": decision_rows}, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Exp57 exact-tier head-to-head v1.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        help="Real-world trace run directory or run id. Can be specified multiple times.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(exp55.DEFAULT_BROADER_RUNS)
    pool_rows, summary_rows, decision_rows, limitation_rows = run_exact_tier_head_to_head_v1(runs)
    write_outputs(pool_rows, summary_rows, decision_rows, limitation_rows, runs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
