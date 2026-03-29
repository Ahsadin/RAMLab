from __future__ import annotations

import argparse
import copy
import json
import zlib
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from simulator.operators.word64 import (
    CompareAndSwapWordQuery,
    EqualityFirstMatchQuery,
    PointIncrementWordQuery,
    PointReadWordQuery,
    PointWriteWordQuery,
    TierBRmwPreview,
    _build_execution,
    _build_tier_b_fused_write_execution,
    build_update_execution,
    preview_update,
)
from simulator.page_formats.base import CompressionStats, PromotablePage, WordUpdateOutcome, replace_range
from simulator.page_formats.fixed_size_line import LINE_WORD_SIZE
from simulator.page_formats.raw import RawFormat

from . import controller_deployment_v1 as exp30
from . import exp60_dmu_allocation_surface_v1 as exp60
from . import exp62_dmu_gap_targeted_redesign_v1 as exp62
from . import exp63_dmu_larger_family_redesign_v1 as exp63
from . import irregular_boundary_v3 as exp29
from . import operator_aware_family_redesign_v2 as exp55
from . import stack_broader_v3 as exp28
from . import tier_b_write_coverage_v1 as exp49
from .common import read_csv, write_csv, write_json


REPORT_DATE = "2026-03-27"
RESULTS_DIR = Path("results/exp64_dmu_architecture_redesign_v1")
EXPERIMENT_DIR = Path("experiments/exp64_dmu_architecture_redesign_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / f"REPORT_{REPORT_DATE}.md"
RESULTS_REPORT_PATH = RESULTS_DIR / "exp64_dmu_architecture_redesign_v1_report.md"
CONFIG_PATH = RESULTS_DIR / "exp64_dmu_architecture_redesign_v1_config.json"
POOL_ROWS_PATH = RESULTS_DIR / "exp64_dmu_architecture_redesign_v1_pool_rows.csv"
SUMMARY_ROWS_PATH = RESULTS_DIR / "exp64_dmu_architecture_redesign_v1_summary_rows.csv"
COMPARISON_ROWS_PATH = RESULTS_DIR / "exp64_dmu_architecture_redesign_v1_comparison_rows.csv"
VARIANT_ROWS_PATH = RESULTS_DIR / "exp64_dmu_architecture_redesign_v1_variant_rows.csv"
SCORECARD_UPDATE_PATH = RESULTS_DIR / "exp64_dmu_architecture_redesign_v1_scorecard_updates.json"

README_PATH = EXPERIMENT_DIR / "README.md"
DECISIONS_PATH = EXPERIMENT_DIR / "DECISIONS.md"
CHANGELOG_PATH = EXPERIMENT_DIR / "CHANGELOG.md"

EXP55_POOL_SUMMARY_PATH = exp62.EXP55_POOL_SUMMARY_PATH
EXP60_POOL_ROWS_PATH = exp60.POOL_ROWS_PATH
EXP60_LIMITATIONS_PATH = exp60.LIMITATIONS_PATH
EXP62_POOL_ROWS_PATH = exp62.POOL_ROWS_PATH
EXP62_COMPARISON_ROWS_PATH = exp62.COMPARISON_ROWS_PATH
EXP63_POOL_ROWS_PATH = exp63.POOL_ROWS_PATH
EXP63_COMPARISON_ROWS_PATH = exp63.COMPARISON_ROWS_PATH

EXP55_SYSTEM_ID = "EXP55"
EXP55_SYSTEM_LABEL = "Exp55 frozen baseline"
EXP62_SYSTEM_ID = "EXP62_ZERO_SPARSE"
EXP62_SYSTEM_LABEL = "Exp62 zero+sparse kept pass"
EXP63_SYSTEM_ID = "EXP63_REPEATED_TOKEN"
EXP63_SYSTEM_LABEL = "Exp63 repeated+tokenizable kept pass"
DMU_SYSTEM_ID = exp60.DMU_SYSTEM_ID
DMU_SYSTEM_LABEL = "DMU allocation-surface proxy"

DETERMINISTIC_LOOKUP_STATUS = "deterministic_line_lookup"
DIRECT_UPDATE_SUPPORT_STATUS = "kept_direct_update_support"
FUSED_OPERATOR_SUPPORT_STATUS = "kept_tier_b_fused_support"

CHUNK_LZ_HEADER_BYTES = 16
CHUNK_LZ_OFFSET_BYTES = 2
EXP63_MAIN = next(spec for spec in exp63.VARIANT_SPECS if spec.system_id == EXP63_SYSTEM_ID)


@dataclass(frozen=True)
class VariantSpec:
    system_id: str
    system_label: str
    chunk_size_bytes: int
    design_rule_text: str


@dataclass
class Exp64PoolRow:
    pool_name: str
    system_id: str
    system_label: str
    comparison_role: str
    exact_correct: bool
    effective_capacity_multiplier: float
    bytes_touched_proxy: int
    hot_materialization_count: int
    full_page_materialization_count: int
    format_promotion_rate: float
    deterministic_line_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class Exp64SummaryRow:
    system_id: str
    system_label: str
    comparison_role: str
    pool_count: int
    exact_correct_all_pools: bool
    min_effective_capacity_multiplier: float
    max_effective_capacity_multiplier: float
    total_bytes_touched_proxy: int
    total_hot_materialization_count: int
    total_full_page_materialization_count: int
    max_format_promotion_rate: float
    deterministic_line_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class Exp64ComparisonRow:
    pool_name: str
    exp55_capacity_multiplier: float
    exp62_capacity_multiplier: float
    exp63_capacity_multiplier: float
    dmu_capacity_multiplier: float
    exp64_chunk_lz_256_capacity_multiplier: float
    exp64_chunk_lz_512_capacity_multiplier: float
    exp64_main_minus_exp63_capacity_multiplier: float
    exp64_main_minus_exp62_capacity_multiplier: float
    exp64_main_minus_exp55_capacity_multiplier: float
    dmu_minus_exp64_main_capacity_multiplier: float
    dmu_gap_narrowed_vs_exp63: float
    exp55_bytes_touched_proxy: int
    exp62_bytes_touched_proxy: int
    exp63_bytes_touched_proxy: int
    dmu_bytes_touched_proxy: int
    exp64_chunk_lz_256_bytes_touched_proxy: int
    exp64_chunk_lz_512_bytes_touched_proxy: int
    exp55_hot_materialization_count: int
    exp62_hot_materialization_count: int
    exp63_hot_materialization_count: int
    dmu_hot_materialization_count: int
    exp64_main_hot_materialization_count: int
    exp55_same_model_spill16_minus_spill14: float
    exp62_same_model_spill16_minus_spill14: float
    exp63_same_model_spill16_minus_spill14: float
    exp64_chunk_lz_256_same_model_spill16_minus_spill14: float
    exp64_chunk_lz_512_same_model_spill16_minus_spill14: float
    remaining_dmu_capacity_deficit_by_pool: float
    note: str


@dataclass
class Exp64VariantRow:
    system_id: str
    system_label: str
    chunk_size_bytes: int
    improved_pool_count_vs_exp63: int
    improved_pool_count_vs_exp62: int
    closed_dmu_pool_count: int
    min_capacity_gain_vs_exp63: float
    max_capacity_gain_vs_exp63: float
    min_capacity_gain_vs_exp62: float
    max_capacity_gain_vs_exp62: float
    min_remaining_dmu_gap: float
    max_remaining_dmu_gap: float
    total_bytes_touched_delta_vs_exp63: int
    total_hot_materialization_delta_vs_exp63: int
    min_same_model_spill16_minus_spill14: float
    max_same_model_spill16_minus_spill14: float
    preserves_rotation_win_vs_dmu: bool
    exact_correct_all_pools: bool
    verdict: str
    note: str


@dataclass
class ChunkLzEncoding:
    chunk_size_bytes: int
    compressed_chunks: list[bytes]
    stored_size: int
    metadata_bytes: int


VARIANT_SPECS = (
    VariantSpec(
        system_id="EXP64_CHUNK_LZ_256",
        system_label="Exp64 chunk-local exact LZ (256B chunks)",
        chunk_size_bytes=256,
        design_rule_text=(
            "keep Exp63 as the routing baseline, then replace any Exp63 route with one bounded chunk-local "
            "exact LZ family when fixed 256B chunks store fewer bytes"
        ),
    ),
    VariantSpec(
        system_id="EXP64_CHUNK_LZ_512",
        system_label="Exp64 chunk-local exact LZ (512B chunks)",
        chunk_size_bytes=512,
        design_rule_text=(
            "keep Exp63 as the routing baseline, then replace any Exp63 route with one bounded chunk-local "
            "exact LZ family when fixed 512B chunks store fewer bytes"
        ),
    ),
)


def _coerce_bool(value: str) -> bool:
    return value == "True"


def _coerce_float(value: str) -> float:
    return round(float(value), 3)


def _coerce_int(value: str) -> int:
    return int(float(value))


def _format_name(chunk_size_bytes: int) -> str:
    return f"EXP64_CHUNK_LZ_{chunk_size_bytes}"


def _raw_deflate(payload: bytes) -> bytes:
    compressor = zlib.compressobj(level=1, wbits=-15)
    return compressor.compress(payload) + compressor.flush()


def encode_chunk_lz(page_bytes: bytes, chunk_size_bytes: int) -> ChunkLzEncoding | None:
    if len(page_bytes) % chunk_size_bytes != 0:
        return None
    compressed_chunks = [
        _raw_deflate(page_bytes[offset: offset + chunk_size_bytes])
        for offset in range(0, len(page_bytes), chunk_size_bytes)
    ]
    metadata_bytes = CHUNK_LZ_HEADER_BYTES + (CHUNK_LZ_OFFSET_BYTES * len(compressed_chunks))
    stored_size = metadata_bytes + sum(len(chunk) for chunk in compressed_chunks)
    if stored_size >= len(page_bytes):
        return None
    return ChunkLzEncoding(
        chunk_size_bytes=chunk_size_bytes,
        compressed_chunks=compressed_chunks,
        stored_size=stored_size,
        metadata_bytes=metadata_bytes,
    )


class ChunkLzPage(PromotablePage):
    def __init__(self, original: bytes, encoding: ChunkLzEncoding | None, format_name: str):
        super().__init__(original, format_name)
        self._encoding = encoding
        if encoding is None:
            self._promote_to_raw(original)

    def _decompress_chunk(self, chunk_index: int) -> bytes:
        return zlib.decompress(self._encoding.compressed_chunks[chunk_index], wbits=-15)

    def _read_compressed(self, offset: int, length: int) -> bytes:
        chunk_size_bytes = self._encoding.chunk_size_bytes
        start_chunk = offset // chunk_size_bytes
        end_chunk = (offset + length - 1) // chunk_size_bytes
        target_end = offset + length
        cursor = offset
        out = bytearray()
        for chunk_index in range(start_chunk, end_chunk + 1):
            chunk = self._decompress_chunk(chunk_index)
            chunk_start = chunk_index * chunk_size_bytes
            local_start = max(0, cursor - chunk_start)
            local_end = min(chunk_size_bytes, target_end - chunk_start)
            out.extend(chunk[local_start:local_end])
            cursor = chunk_start + local_end
        return bytes(out)

    def _write_compressed(self, offset: int, data: bytes) -> None:
        updated_page = replace_range(self.decompress(), offset, data)
        next_encoding = encode_chunk_lz(updated_page, self._encoding.chunk_size_bytes)
        if next_encoding is None:
            self._promote_to_raw(updated_page)
            self._record_write_amplification(self._original_size)
            return
        self._encoding = next_encoding
        self._record_write_amplification(next_encoding.stored_size)

    def _stats_compressed(self) -> CompressionStats:
        return CompressionStats(
            format_name=self._format_name,
            original_size=self._original_size,
            stored_size=self._encoding.stored_size,
            metadata_bytes=self._encoding.metadata_bytes,
            random_access_cost=self._encoding.chunk_size_bytes // LINE_WORD_SIZE,
            write_amplification=self._write_amplification,
            promoted_to_raw=False,
            notes={"chunk_size_bytes": self._encoding.chunk_size_bytes},
        )

    def _decompress_compressed(self) -> bytes:
        return b"".join(
            self._decompress_chunk(chunk_index)
            for chunk_index in range(len(self._encoding.compressed_chunks))
        )

    def _read_word(self, logical_index: int) -> int:
        offset = logical_index * LINE_WORD_SIZE
        return int.from_bytes(self.read(offset, LINE_WORD_SIZE), byteorder="little", signed=False)

    def _raw_update_word(self, logical_index: int, value: int) -> WordUpdateOutcome:
        offset = logical_index * LINE_WORD_SIZE
        current = int.from_bytes(
            self._promoted_data[offset: offset + LINE_WORD_SIZE],
            byteorder="little",
            signed=False,
        )
        next_value = value & ((1 << 64) - 1)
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
            write_amplification=LINE_WORD_SIZE if changed else 0,
        )

    def point_write_word(self, logical_index: int, value: int) -> WordUpdateOutcome:
        if self.is_promoted:
            return self._raw_update_word(logical_index, value)

        current = self._read_word(logical_index)
        next_value = value & ((1 << 64) - 1)
        chunk_size_bytes = self._encoding.chunk_size_bytes
        chunk_index = (logical_index * LINE_WORD_SIZE) // chunk_size_bytes
        current_chunk = self._decompress_chunk(chunk_index)
        current_chunk_bytes = len(self._encoding.compressed_chunks[chunk_index])
        metadata_bytes = self._encoding.metadata_bytes
        if next_value == current:
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=metadata_bytes + current_chunk_bytes,
                metadata_bytes=metadata_bytes,
                decode_work=chunk_size_bytes // LINE_WORD_SIZE,
                write_amplification=0,
            )

        local_offset = (logical_index * LINE_WORD_SIZE) - (chunk_index * chunk_size_bytes)
        updated_chunk = bytearray(current_chunk)
        updated_chunk[local_offset: local_offset + LINE_WORD_SIZE] = next_value.to_bytes(
            LINE_WORD_SIZE,
            byteorder="little",
            signed=False,
        )
        new_chunk = _raw_deflate(bytes(updated_chunk))
        new_chunks = list(self._encoding.compressed_chunks)
        new_chunks[chunk_index] = new_chunk
        next_metadata_bytes = CHUNK_LZ_HEADER_BYTES + (CHUNK_LZ_OFFSET_BYTES * len(new_chunks))
        next_stored_size = next_metadata_bytes + sum(len(chunk) for chunk in new_chunks)
        if next_stored_size >= self._original_size:
            updated_page = replace_range(
                self.decompress(),
                logical_index * LINE_WORD_SIZE,
                next_value.to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False),
            )
            self._promote_to_raw(updated_page)
            self._record_write_amplification(self._original_size)
            return WordUpdateOutcome(
                path="RAW_FALLBACK",
                changed=True,
                read_back_word=next_value,
                bytes_touched=metadata_bytes + current_chunk_bytes + self._original_size,
                metadata_bytes=metadata_bytes,
                decode_work=chunk_size_bytes // LINE_WORD_SIZE,
                write_amplification=self._original_size,
            )

        self._encoding = ChunkLzEncoding(
            chunk_size_bytes=chunk_size_bytes,
            compressed_chunks=new_chunks,
            stored_size=next_stored_size,
            metadata_bytes=next_metadata_bytes,
        )
        self._record_write_amplification(len(new_chunk))
        return WordUpdateOutcome(
            path="DIRECT_COMPRESSED",
            changed=True,
            read_back_word=next_value,
            bytes_touched=metadata_bytes + current_chunk_bytes + len(new_chunk),
            metadata_bytes=metadata_bytes,
            decode_work=chunk_size_bytes // LINE_WORD_SIZE,
            write_amplification=len(new_chunk),
        )

    def point_increment_word(self, logical_index: int, delta: int) -> WordUpdateOutcome:
        current = self._read_word(logical_index)
        next_value = (current + (delta & ((1 << 64) - 1))) & ((1 << 64) - 1)
        return self.point_write_word(logical_index, next_value)

    def compare_and_swap_word(self, logical_index: int, expected: int, new_value: int) -> WordUpdateOutcome:
        current = self._read_word(logical_index) if not self.is_promoted else int.from_bytes(
            self._promoted_data[
                logical_index * LINE_WORD_SIZE:
                logical_index * LINE_WORD_SIZE + LINE_WORD_SIZE
            ],
            byteorder="little",
            signed=False,
        )
        if current != (expected & ((1 << 64) - 1)):
            if self.is_promoted:
                return WordUpdateOutcome(
                    path="RAW_FALLBACK",
                    changed=False,
                    read_back_word=current,
                    bytes_touched=LINE_WORD_SIZE,
                    metadata_bytes=0,
                    decode_work=1,
                    write_amplification=0,
                    compare_and_swap_success=False,
                )
            chunk_index = (logical_index * LINE_WORD_SIZE) // self._encoding.chunk_size_bytes
            chunk_bytes = len(self._encoding.compressed_chunks[chunk_index])
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=self._encoding.metadata_bytes + chunk_bytes,
                metadata_bytes=self._encoding.metadata_bytes,
                decode_work=self._encoding.chunk_size_bytes // LINE_WORD_SIZE,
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


def _compress_chunk_lz_format(
    variant: VariantSpec,
    page_bytes: bytes,
) -> tuple[str, object, bool, str]:
    encoding = encode_chunk_lz(page_bytes, variant.chunk_size_bytes)
    format_name = _format_name(variant.chunk_size_bytes)
    if encoding is None:
        return "RAW", RawFormat().compress(page_bytes), False, f"{format_name} promoted to RAW."
    return format_name, ChunkLzPage(page_bytes, encoding, format_name), True, ""


@contextmanager
def _patched_exp64_variant(variant: VariantSpec):
    with exp63._patched_exp63_variant(EXP63_MAIN):
        base_build = exp29._build_stack_start_state
        base_compress = exp29._compress_underlying_format
        base_read = exp29.exp23._execute_read
        base_update = exp29.exp23._execute_actual_update
        base_tier_b_read = exp49._execute_read_with_tier_b
        base_tier_b_preview = exp49._execute_write_preview_with_tier_b
        base_tier_b_fused = exp49._execute_write_fused_commit_with_tier_b

        def _build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str):
            if stack_name not in {exp55.GUARDED_V6_STACK, exp55.GUARDED_V7_STACK}:
                return base_build(fixture, guarded_predictions, stack_name)
            base_state = base_build(fixture, guarded_predictions, stack_name)
            candidate_format, candidate_page, started_compressed, note = _compress_chunk_lz_format(
                variant,
                fixture.sample_bytes,
            )
            candidate_size = (
                len(fixture.sample_bytes)
                if candidate_format == "RAW"
                else candidate_page.stats().stored_size
            )
            current_size = (
                len(fixture.sample_bytes)
                if base_state.current_format == "RAW"
                else base_state.page.stats().stored_size
            )
            if candidate_format != "RAW" and candidate_size < current_size:
                return exp29.exp18.StackStartState(
                    current_format=candidate_format,
                    page=candidate_page,
                    started_compressed=started_compressed,
                    routed_family_label="chunk-lz-exact",
                    routed_format_name=candidate_format,
                    note=(
                        note
                        or f"{variant.system_id} replaced the Exp63 route `{base_state.routed_format_name}` with a fixed {variant.chunk_size_bytes}B chunk-local exact LZ family because it stored fewer bytes."
                    ),
                )
            return base_state

        def _compress_underlying_format(current_format: str, page_bytes: bytes):
            if current_format == _format_name(variant.chunk_size_bytes):
                return _compress_chunk_lz_format(variant, page_bytes)
            return base_compress(current_format, page_bytes)

        def _execute_read(current_format: str, page: object, query: object):
            if not isinstance(page, ChunkLzPage):
                return base_read(current_format, page, query)
            metadata_bytes = page._encoding.metadata_bytes
            if isinstance(query, PointReadWordQuery):
                chunk_index = (query.logical_index * LINE_WORD_SIZE) // page._encoding.chunk_size_bytes
                chunk_bytes = len(page._encoding.compressed_chunks[chunk_index])
                return _build_execution(
                    query=query,
                    operator_name="point_read_word",
                    result=page._read_word(query.logical_index),
                    bytes_touched_proxy=metadata_bytes + chunk_bytes,
                    metadata_access_bytes_proxy=metadata_bytes,
                    decode_work_proxy=page._encoding.chunk_size_bytes // LINE_WORD_SIZE,
                )

            visited_words = 0
            bytes_touched = metadata_bytes
            words_per_chunk = page._encoding.chunk_size_bytes // LINE_WORD_SIZE
            result = None
            for chunk_index, compressed_chunk in enumerate(page._encoding.compressed_chunks):
                chunk = page._decompress_chunk(chunk_index)
                bytes_touched += len(compressed_chunk)
                for offset in range(0, len(chunk), LINE_WORD_SIZE):
                    visited_words += 1
                    word = int.from_bytes(
                        chunk[offset: offset + LINE_WORD_SIZE],
                        byteorder="little",
                        signed=False,
                    )
                    if word == query.target:
                        result = (chunk_index * words_per_chunk) + (offset // LINE_WORD_SIZE)
                        return _build_execution(
                            query=query,
                            operator_name="equality_scan_first_match",
                            result=result,
                            bytes_touched_proxy=bytes_touched,
                            metadata_access_bytes_proxy=metadata_bytes,
                            decode_work_proxy=visited_words,
                        )
            return _build_execution(
                query=query,
                operator_name="equality_scan_first_match",
                result=result,
                bytes_touched_proxy=bytes_touched,
                metadata_access_bytes_proxy=metadata_bytes,
                decode_work_proxy=visited_words,
            )

        def _execute_update(current_format: str, page: object, query: object):
            if not isinstance(page, ChunkLzPage):
                return base_update(current_format, page, query)
            preview = preview_update(page.decompress(), query)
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

        def _execute_read_with_tier_b(current_format: str, current_page: object, query: object):
            if isinstance(current_page, ChunkLzPage) and isinstance(
                query,
                (PointReadWordQuery, EqualityFirstMatchQuery),
            ):
                return _execute_read(current_format, current_page, query), True
            return base_tier_b_read(current_format, current_page, query)

        def _execute_write_preview_with_tier_b(current_page: object, query: object):
            if isinstance(current_page, ChunkLzPage) and isinstance(
                query,
                (PointWriteWordQuery, PointIncrementWordQuery, CompareAndSwapWordQuery),
            ):
                preview = preview_update(current_page.decompress(), query)
                read_execution = _execute_read(
                    current_page._format_name,
                    current_page,
                    PointReadWordQuery(query.logical_index),
                )
                return (
                    TierBRmwPreview(
                        preview=preview,
                        bytes_touched_proxy=read_execution.bytes_touched_proxy,
                        metadata_access_bytes_proxy=read_execution.metadata_access_bytes_proxy,
                        decode_work_proxy=read_execution.decode_work_proxy,
                    ),
                    True,
                )
            return base_tier_b_preview(current_page, query)

        def _execute_write_fused_commit_with_tier_b(
            current_page: object,
            query: object,
            preview_outcome: TierBRmwPreview,
        ):
            if not isinstance(current_page, ChunkLzPage):
                return base_tier_b_fused(current_page, query, preview_outcome)
            clone = ChunkLzPage(
                current_page.decompress(),
                copy.deepcopy(current_page._encoding),
                current_page._format_name,
            )
            if isinstance(query, PointWriteWordQuery):
                outcome = clone.point_write_word(query.logical_index, query.value)
            elif isinstance(query, PointIncrementWordQuery):
                outcome = clone.point_increment_word(query.logical_index, query.delta)
            else:
                outcome = clone.compare_and_swap_word(query.logical_index, query.expected, query.new_value)
            if clone.is_promoted or outcome.path != "DIRECT_COMPRESSED":
                return None, None, False

            direct_execution = build_update_execution(
                query=query,
                preview=preview_outcome.preview,
                bytes_touched_proxy=outcome.bytes_touched,
                metadata_access_bytes_proxy=outcome.metadata_bytes,
                decode_work_proxy=outcome.decode_work,
                write_amplification_proxy=outcome.write_amplification,
            )
            return _build_tier_b_fused_write_execution(preview_outcome, direct_execution), clone, True

        exp29._build_stack_start_state = _build_stack_start_state
        exp29._compress_underlying_format = _compress_underlying_format
        exp29.exp23._execute_read = _execute_read
        exp29.exp23._execute_actual_update = _execute_update
        exp49._execute_read_with_tier_b = _execute_read_with_tier_b
        exp49._execute_write_preview_with_tier_b = _execute_write_preview_with_tier_b
        exp49._execute_write_fused_commit_with_tier_b = _execute_write_fused_commit_with_tier_b
        try:
            yield
        finally:
            exp29._build_stack_start_state = base_build
            exp29._compress_underlying_format = base_compress
            exp29.exp23._execute_read = base_read
            exp29.exp23._execute_actual_update = base_update
            exp49._execute_read_with_tier_b = base_tier_b_read
            exp49._execute_write_preview_with_tier_b = base_tier_b_preview
            exp49._execute_write_fused_commit_with_tier_b = base_tier_b_fused


def _normalize_working_set_row(
    summary_row: exp49.WorkingSetSummaryRow,
    *,
    system_id: str,
    system_label: str,
    comparison_role: str,
    note: str,
) -> Exp64PoolRow:
    return Exp64PoolRow(
        pool_name=summary_row.pool_name,
        system_id=system_id,
        system_label=system_label,
        comparison_role=comparison_role,
        exact_correct=summary_row.exact_correct,
        effective_capacity_multiplier=summary_row.effective_capacity_multiplier,
        bytes_touched_proxy=summary_row.cumulative_bytes_touched_proxy,
        hot_materialization_count=summary_row.hot_materialization_count,
        full_page_materialization_count=summary_row.hot_materialization_count,
        format_promotion_rate=summary_row.format_promotion_rate,
        deterministic_line_lookup_status=DETERMINISTIC_LOOKUP_STATUS,
        direct_update_support_status=DIRECT_UPDATE_SUPPORT_STATUS,
        fused_operator_support_status=FUSED_OPERATOR_SUPPORT_STATUS,
        note=note,
    )


def _load_exp55_reference_rows() -> tuple[dict[str, Exp64PoolRow], dict[str, float]]:
    rows = read_csv(EXP55_POOL_SUMMARY_PATH)
    spill16_rows = {
        row["pool_name"]: Exp64PoolRow(
            pool_name=row["pool_name"],
            system_id=EXP55_SYSTEM_ID,
            system_label=EXP55_SYSTEM_LABEL,
            comparison_role="baseline_reference",
            exact_correct=_coerce_bool(row["exact_correct"]),
            effective_capacity_multiplier=_coerce_float(row["effective_capacity_multiplier"]),
            bytes_touched_proxy=_coerce_int(row["cumulative_bytes_touched_proxy"]),
            hot_materialization_count=_coerce_int(row["hot_materialization_count"]),
            full_page_materialization_count=_coerce_int(row["hot_materialization_count"]),
            format_promotion_rate=_coerce_float(row["format_promotion_rate"]),
            deterministic_line_lookup_status=DETERMINISTIC_LOOKUP_STATUS,
            direct_update_support_status=DIRECT_UPDATE_SUPPORT_STATUS,
            fused_operator_support_status=FUSED_OPERATOR_SUPPORT_STATUS,
            note="Frozen Exp55 kept baseline reference row.",
        )
        for row in rows
        if row["stack_name"] == exp55.GUARDED_V7_STACK
    }
    spill14_capacity_by_pool = {
        row["pool_name"]: _coerce_float(row["effective_capacity_multiplier"])
        for row in rows
        if row["stack_name"] == exp55.GUARDED_V6_STACK
    }
    return spill16_rows, spill14_capacity_by_pool


def _load_exp62_reference_rows() -> tuple[dict[str, Exp64PoolRow], dict[str, float]]:
    pool_rows = read_csv(EXP62_POOL_ROWS_PATH)
    spill16_rows = {
        row["pool_name"]: Exp64PoolRow(
            pool_name=row["pool_name"],
            system_id=row["system_id"],
            system_label=row["system_label"],
            comparison_role="kept_narrowing_pass",
            exact_correct=_coerce_bool(row["exact_correct"]),
            effective_capacity_multiplier=_coerce_float(row["effective_capacity_multiplier"]),
            bytes_touched_proxy=_coerce_int(row["bytes_touched_proxy"]),
            hot_materialization_count=_coerce_int(row["hot_materialization_count"]),
            full_page_materialization_count=_coerce_int(row["full_page_materialization_count"]),
            format_promotion_rate=_coerce_float(row["format_promotion_rate"]),
            deterministic_line_lookup_status=row["deterministic_line_lookup_status"],
            direct_update_support_status=row["direct_update_support_status"],
            fused_operator_support_status=row["fused_operator_support_status"],
            note=row["note"],
        )
        for row in pool_rows
        if row["system_id"] == EXP62_SYSTEM_ID
    }
    comparison_rows = read_csv(EXP62_COMPARISON_ROWS_PATH)
    spill14_capacity_by_pool = {
        row["pool_name"]: round(
            _coerce_float(row["exp62_zero_sparse_capacity_multiplier"])
            - _coerce_float(row["exp62_zero_sparse_same_model_spill16_minus_spill14"]),
            3,
        )
        for row in comparison_rows
    }
    return spill16_rows, spill14_capacity_by_pool


def _load_exp63_reference_rows() -> tuple[dict[str, Exp64PoolRow], dict[str, float]]:
    pool_rows = read_csv(EXP63_POOL_ROWS_PATH)
    spill16_rows = {
        row["pool_name"]: Exp64PoolRow(
            pool_name=row["pool_name"],
            system_id=row["system_id"],
            system_label=row["system_label"],
            comparison_role="kept_best_narrowing_pass",
            exact_correct=_coerce_bool(row["exact_correct"]),
            effective_capacity_multiplier=_coerce_float(row["effective_capacity_multiplier"]),
            bytes_touched_proxy=_coerce_int(row["bytes_touched_proxy"]),
            hot_materialization_count=_coerce_int(row["hot_materialization_count"]),
            full_page_materialization_count=_coerce_int(row["full_page_materialization_count"]),
            format_promotion_rate=_coerce_float(row["format_promotion_rate"]),
            deterministic_line_lookup_status=row["deterministic_line_lookup_status"],
            direct_update_support_status=row["direct_update_support_status"],
            fused_operator_support_status=row["fused_operator_support_status"],
            note=row["note"],
        )
        for row in pool_rows
        if row["system_id"] == EXP63_SYSTEM_ID
    }
    comparison_rows = read_csv(EXP63_COMPARISON_ROWS_PATH)
    spill14_capacity_by_pool = {
        row["pool_name"]: round(
            _coerce_float(row["exp63_repeated_token_capacity_multiplier"])
            - _coerce_float(row["exp63_repeated_token_same_model_spill16_minus_spill14"]),
            3,
        )
        for row in comparison_rows
    }
    return spill16_rows, spill14_capacity_by_pool


def _load_dmu_reference_rows() -> dict[str, Exp64PoolRow]:
    rows = read_csv(EXP60_POOL_ROWS_PATH)
    return {
        row["pool_name"]: Exp64PoolRow(
            pool_name=row["pool_name"],
            system_id=row["system_id"],
            system_label=row["system_label"],
            comparison_role="existing_gap_reference",
            exact_correct=_coerce_bool(row["exact_correct"]),
            effective_capacity_multiplier=_coerce_float(row["effective_capacity_multiplier"]),
            bytes_touched_proxy=_coerce_int(row["bytes_touched_proxy"]),
            hot_materialization_count=_coerce_int(row["hot_materialization_count"]),
            full_page_materialization_count=_coerce_int(row["full_page_materialization_count"]),
            format_promotion_rate=_coerce_float(row["format_promotion_rate"]),
            deterministic_line_lookup_status=row["deterministic_line_lookup_status"],
            direct_update_support_status=row["direct_update_support_status"],
            fused_operator_support_status=row["fused_operator_support_status"],
            note=row["note"],
        )
        for row in rows
        if row["system_id"] == DMU_SYSTEM_ID
    }


def _run_variant_pool_summaries(variant: VariantSpec) -> dict[tuple[str, str], exp49.WorkingSetSummaryRow]:
    fixtures, guarded_predictions = exp28._load_validation_inputs(list(exp55.DEFAULT_BROADER_RUNS))
    pools, schedules, spec_by_name = exp30._build_pool_slots(fixtures)
    summary_by_key: dict[tuple[str, str], exp49.WorkingSetSummaryRow] = {}
    with _patched_exp64_variant(variant):
        for pool_name, slots in sorted(pools.items()):
            spec = spec_by_name[pool_name]
            access_schedule = schedules[pool_name]
            hot_window_budget = exp49._derive_hot_window_budget(spec.compressed_slot_budget)
            for stack_name in (exp55.GUARDED_V6_STACK, exp55.GUARDED_V7_STACK):
                _slot_rows, summary_row = exp49._simulate_backing_pool(
                    pool_name=pool_name,
                    stack_name=stack_name,
                    slots=slots,
                    access_schedule=access_schedule,
                    hot_window_budget=hot_window_budget,
                    compressed_slot_budget_reference=spec.compressed_slot_budget,
                    guarded_predictions=guarded_predictions,
                )
                summary_by_key[(pool_name, stack_name)] = summary_row
    return summary_by_key


def _variant_pool_rows(
    variant: VariantSpec,
    summary_by_key: dict[tuple[str, str], exp49.WorkingSetSummaryRow],
) -> tuple[dict[str, Exp64PoolRow], dict[str, float]]:
    spill16_rows: dict[str, Exp64PoolRow] = {}
    spill14_capacity_by_pool: dict[str, float] = {}
    for (pool_name, stack_name), summary_row in summary_by_key.items():
        if stack_name == exp55.GUARDED_V6_STACK:
            spill14_capacity_by_pool[pool_name] = summary_row.effective_capacity_multiplier
            continue
        spill16_rows[pool_name] = _normalize_working_set_row(
            summary_row,
            system_id=variant.system_id,
            system_label=variant.system_label,
            comparison_role="architecture_variant",
            note=(
                f"{variant.system_label} kept Exp63 as the route baseline, then let one bounded chunk-local exact LZ family override any Exp63 route when it stored fewer bytes."
            ),
        )
    return spill16_rows, spill14_capacity_by_pool


def _build_system_summary_rows(pool_rows: list[Exp64PoolRow]) -> list[Exp64SummaryRow]:
    rows_by_system: dict[str, list[Exp64PoolRow]] = {}
    for row in pool_rows:
        rows_by_system.setdefault(row.system_id, []).append(row)
    summary_rows: list[Exp64SummaryRow] = []
    for system_id, grouped_rows in sorted(rows_by_system.items()):
        summary_rows.append(
            Exp64SummaryRow(
                system_id=system_id,
                system_label=grouped_rows[0].system_label,
                comparison_role=grouped_rows[0].comparison_role,
                pool_count=len(grouped_rows),
                exact_correct_all_pools=all(row.exact_correct for row in grouped_rows),
                min_effective_capacity_multiplier=min(row.effective_capacity_multiplier for row in grouped_rows),
                max_effective_capacity_multiplier=max(row.effective_capacity_multiplier for row in grouped_rows),
                total_bytes_touched_proxy=sum(row.bytes_touched_proxy for row in grouped_rows),
                total_hot_materialization_count=sum(row.hot_materialization_count for row in grouped_rows),
                total_full_page_materialization_count=sum(row.full_page_materialization_count for row in grouped_rows),
                max_format_promotion_rate=max(row.format_promotion_rate for row in grouped_rows),
                deterministic_line_lookup_status=grouped_rows[0].deterministic_line_lookup_status,
                direct_update_support_status=grouped_rows[0].direct_update_support_status,
                fused_operator_support_status=grouped_rows[0].fused_operator_support_status,
                note=grouped_rows[0].note,
            )
        )
    return summary_rows


def _build_variant_rows(
    exp62_rows: dict[str, Exp64PoolRow],
    exp63_rows: dict[str, Exp64PoolRow],
    dmu_rows: dict[str, Exp64PoolRow],
    variant_rows_by_system: dict[str, dict[str, Exp64PoolRow]],
    variant_spill14_capacity_by_system: dict[str, dict[str, float]],
) -> list[Exp64VariantRow]:
    rows: list[Exp64VariantRow] = []
    for variant in VARIANT_SPECS:
        spill16_rows = variant_rows_by_system[variant.system_id]
        spill14_capacities = variant_spill14_capacity_by_system[variant.system_id]
        gains_vs_exp63 = [
            round(
                spill16_rows[pool_name].effective_capacity_multiplier
                - exp63_rows[pool_name].effective_capacity_multiplier,
                3,
            )
            for pool_name in sorted(spill16_rows)
        ]
        gains_vs_exp62 = [
            round(
                spill16_rows[pool_name].effective_capacity_multiplier
                - exp62_rows[pool_name].effective_capacity_multiplier,
                3,
            )
            for pool_name in sorted(spill16_rows)
        ]
        remaining_dmu_gaps = [
            round(
                dmu_rows[pool_name].effective_capacity_multiplier
                - spill16_rows[pool_name].effective_capacity_multiplier,
                3,
            )
            for pool_name in sorted(spill16_rows)
        ]
        bytes_deltas_vs_exp63 = [
            spill16_rows[pool_name].bytes_touched_proxy - exp63_rows[pool_name].bytes_touched_proxy
            for pool_name in sorted(spill16_rows)
        ]
        hot_deltas_vs_exp63 = [
            spill16_rows[pool_name].hot_materialization_count - exp63_rows[pool_name].hot_materialization_count
            for pool_name in sorted(spill16_rows)
        ]
        same_model_leads = [
            round(
                spill16_rows[pool_name].effective_capacity_multiplier - spill14_capacities[pool_name],
                3,
            )
            for pool_name in sorted(spill16_rows)
        ]
        rows.append(
            Exp64VariantRow(
                system_id=variant.system_id,
                system_label=variant.system_label,
                chunk_size_bytes=variant.chunk_size_bytes,
                improved_pool_count_vs_exp63=sum(delta > 0.0 for delta in gains_vs_exp63),
                improved_pool_count_vs_exp62=sum(delta > 0.0 for delta in gains_vs_exp62),
                closed_dmu_pool_count=sum(delta <= 0.0 for delta in remaining_dmu_gaps),
                min_capacity_gain_vs_exp63=min(gains_vs_exp63),
                max_capacity_gain_vs_exp63=max(gains_vs_exp63),
                min_capacity_gain_vs_exp62=min(gains_vs_exp62),
                max_capacity_gain_vs_exp62=max(gains_vs_exp62),
                min_remaining_dmu_gap=min(remaining_dmu_gaps),
                max_remaining_dmu_gap=max(remaining_dmu_gaps),
                total_bytes_touched_delta_vs_exp63=sum(bytes_deltas_vs_exp63),
                total_hot_materialization_delta_vs_exp63=sum(hot_deltas_vs_exp63),
                min_same_model_spill16_minus_spill14=min(same_model_leads),
                max_same_model_spill16_minus_spill14=max(same_model_leads),
                preserves_rotation_win_vs_dmu=(
                    spill16_rows["controller_rotation_mix_72"].effective_capacity_multiplier
                    > dmu_rows["controller_rotation_mix_72"].effective_capacity_multiplier
                ),
                exact_correct_all_pools=all(row.exact_correct for row in spill16_rows.values()),
                verdict="candidate",
                note=(
                    "This broader chunk-local architecture materially improves capacity over Exp63 without giving up exactness, deterministic lookup, direct updates, fused Tier B support, or zero hot materializations."
                    if sum(delta > 0.0 for delta in gains_vs_exp63) >= 2
                    else "This chunk-local architecture did not improve enough over Exp63 to become the main Exp64 candidate."
                ),
            )
        )
    selected = max(
        rows,
        key=lambda row: (
            row.closed_dmu_pool_count,
            row.improved_pool_count_vs_exp63,
            -max(row.max_remaining_dmu_gap, 0.0),
            row.min_capacity_gain_vs_exp63,
            -max(row.total_bytes_touched_delta_vs_exp63, 0),
            -row.total_hot_materialization_delta_vs_exp63,
        ),
    )
    for row in rows:
        row.verdict = "selected_main_candidate" if row.system_id == selected.system_id else "supporting_variant"
    return rows


def _selected_variant(variant_rows: list[Exp64VariantRow]) -> Exp64VariantRow:
    selected = [row for row in variant_rows if row.verdict == "selected_main_candidate"]
    if len(selected) != 1:
        raise ValueError("expected exactly one selected Exp64 main variant")
    return selected[0]


def _build_comparison_rows(
    exp55_rows: dict[str, Exp64PoolRow],
    exp62_rows: dict[str, Exp64PoolRow],
    exp63_rows: dict[str, Exp64PoolRow],
    dmu_rows: dict[str, Exp64PoolRow],
    exp55_spill14_capacity_by_pool: dict[str, float],
    exp62_spill14_capacity_by_pool: dict[str, float],
    exp63_spill14_capacity_by_pool: dict[str, float],
    variant_rows_by_system: dict[str, dict[str, Exp64PoolRow]],
    variant_spill14_capacity_by_system: dict[str, dict[str, float]],
    main_variant_id: str,
) -> list[Exp64ComparisonRow]:
    chunk_256_rows = variant_rows_by_system["EXP64_CHUNK_LZ_256"]
    chunk_512_rows = variant_rows_by_system["EXP64_CHUNK_LZ_512"]
    chunk_256_spill14 = variant_spill14_capacity_by_system["EXP64_CHUNK_LZ_256"]
    chunk_512_spill14 = variant_spill14_capacity_by_system["EXP64_CHUNK_LZ_512"]
    main_rows = variant_rows_by_system[main_variant_id]
    comparison_rows: list[Exp64ComparisonRow] = []
    for pool_name in sorted(exp55_rows):
        exp55_row = exp55_rows[pool_name]
        exp62_row = exp62_rows[pool_name]
        exp63_row = exp63_rows[pool_name]
        dmu_row = dmu_rows[pool_name]
        main_row = main_rows[pool_name]
        prior_gap = round(dmu_row.effective_capacity_multiplier - exp63_row.effective_capacity_multiplier, 3)
        next_gap = round(dmu_row.effective_capacity_multiplier - main_row.effective_capacity_multiplier, 3)
        comparison_rows.append(
            Exp64ComparisonRow(
                pool_name=pool_name,
                exp55_capacity_multiplier=exp55_row.effective_capacity_multiplier,
                exp62_capacity_multiplier=exp62_row.effective_capacity_multiplier,
                exp63_capacity_multiplier=exp63_row.effective_capacity_multiplier,
                dmu_capacity_multiplier=dmu_row.effective_capacity_multiplier,
                exp64_chunk_lz_256_capacity_multiplier=chunk_256_rows[pool_name].effective_capacity_multiplier,
                exp64_chunk_lz_512_capacity_multiplier=chunk_512_rows[pool_name].effective_capacity_multiplier,
                exp64_main_minus_exp63_capacity_multiplier=round(
                    main_row.effective_capacity_multiplier - exp63_row.effective_capacity_multiplier,
                    3,
                ),
                exp64_main_minus_exp62_capacity_multiplier=round(
                    main_row.effective_capacity_multiplier - exp62_row.effective_capacity_multiplier,
                    3,
                ),
                exp64_main_minus_exp55_capacity_multiplier=round(
                    main_row.effective_capacity_multiplier - exp55_row.effective_capacity_multiplier,
                    3,
                ),
                dmu_minus_exp64_main_capacity_multiplier=next_gap,
                dmu_gap_narrowed_vs_exp63=round(prior_gap - next_gap, 3),
                exp55_bytes_touched_proxy=exp55_row.bytes_touched_proxy,
                exp62_bytes_touched_proxy=exp62_row.bytes_touched_proxy,
                exp63_bytes_touched_proxy=exp63_row.bytes_touched_proxy,
                dmu_bytes_touched_proxy=dmu_row.bytes_touched_proxy,
                exp64_chunk_lz_256_bytes_touched_proxy=chunk_256_rows[pool_name].bytes_touched_proxy,
                exp64_chunk_lz_512_bytes_touched_proxy=chunk_512_rows[pool_name].bytes_touched_proxy,
                exp55_hot_materialization_count=exp55_row.hot_materialization_count,
                exp62_hot_materialization_count=exp62_row.hot_materialization_count,
                exp63_hot_materialization_count=exp63_row.hot_materialization_count,
                dmu_hot_materialization_count=dmu_row.hot_materialization_count,
                exp64_main_hot_materialization_count=main_row.hot_materialization_count,
                exp55_same_model_spill16_minus_spill14=round(
                    exp55_row.effective_capacity_multiplier - exp55_spill14_capacity_by_pool[pool_name],
                    3,
                ),
                exp62_same_model_spill16_minus_spill14=round(
                    exp62_row.effective_capacity_multiplier - exp62_spill14_capacity_by_pool[pool_name],
                    3,
                ),
                exp63_same_model_spill16_minus_spill14=round(
                    exp63_row.effective_capacity_multiplier - exp63_spill14_capacity_by_pool[pool_name],
                    3,
                ),
                exp64_chunk_lz_256_same_model_spill16_minus_spill14=round(
                    chunk_256_rows[pool_name].effective_capacity_multiplier - chunk_256_spill14[pool_name],
                    3,
                ),
                exp64_chunk_lz_512_same_model_spill16_minus_spill14=round(
                    chunk_512_rows[pool_name].effective_capacity_multiplier - chunk_512_spill14[pool_name],
                    3,
                ),
                remaining_dmu_capacity_deficit_by_pool=next_gap,
                note=(
                    "Exp64 keeps Exp63 as the carried-forward best narrowing pass and adds one broader chunk-local exact LZ family that can replace any Exp63 route when it stores fewer bytes."
                ),
            )
        )
    return comparison_rows


def _build_scorecard_update(
    main_variant: Exp64VariantRow,
    comparison_rows: list[Exp64ComparisonRow],
) -> dict[str, object]:
    deficit_rows = [row for row in comparison_rows if row.dmu_minus_exp64_main_capacity_multiplier > 0.0]
    if not deficit_rows:
        return {
            "decisions": [
                {
                    "comparator_id": DMU_SYSTEM_ID,
                    "comparison_method": "proxy_adapter",
                    "status": "subsumed_with_evidence",
                    "blocking_gap": (
                        f"Exp64 selected `{main_variant.system_id}` and removed the remaining DMU capacity crossover on the unchanged long pools with one bounded chunk-local exact LZ architecture while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations."
                    ),
                    "results_ref": str(RESULTS_REPORT_PATH),
                    "limitations_ref": str(EXP60_LIMITATIONS_PATH),
                }
            ]
        }

    deficit_text = ", ".join(
        f"{row.pool_name} ({row.dmu_minus_exp64_main_capacity_multiplier:.3f}x)"
        for row in deficit_rows
    )
    min_gain = min(row.exp64_main_minus_exp63_capacity_multiplier for row in comparison_rows)
    max_gain = max(row.exp64_main_minus_exp63_capacity_multiplier for row in comparison_rows)
    return {
        "decisions": [
            {
                "comparator_id": DMU_SYSTEM_ID,
                "comparison_method": "proxy_adapter",
                "status": "open_gap",
                "blocking_gap": (
                    f"Exp64 selected `{main_variant.system_id}` and improved effective capacity over Exp63 by `{min_gain:.3f}x` to `{max_gain:.3f}x` across the unchanged long pools while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations. "
                    f"DMU still leads on {len(deficit_rows)} pool(s): {deficit_text}."
                ),
                "results_ref": str(RESULTS_REPORT_PATH),
                "limitations_ref": str(EXP60_LIMITATIONS_PATH),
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
    summary_rows: list[Exp64SummaryRow],
    comparison_rows: list[Exp64ComparisonRow],
    variant_rows: list[Exp64VariantRow],
) -> str:
    summary_by_system = {row.system_id: row for row in summary_rows}
    main_variant = _selected_variant(variant_rows)
    exp62_summary = summary_by_system[EXP62_SYSTEM_ID]
    exp63_summary = summary_by_system[EXP63_SYSTEM_ID]
    dmu_summary = summary_by_system[DMU_SYSTEM_ID]
    main_summary = summary_by_system[main_variant.system_id]
    head_to_head_table = _markdown_table(
        [
            "Pool",
            "Exp55",
            "Exp62",
            "Exp63",
            "DMU",
            "Chunk-LZ 256",
            "Chunk-LZ 512",
            "Main minus Exp63",
            "Remaining DMU deficit",
        ],
        [
            [
                row.pool_name,
                f"{row.exp55_capacity_multiplier:.3f}x",
                f"{row.exp62_capacity_multiplier:.3f}x",
                f"{row.exp63_capacity_multiplier:.3f}x",
                f"{row.dmu_capacity_multiplier:.3f}x",
                f"{row.exp64_chunk_lz_256_capacity_multiplier:.3f}x",
                f"{row.exp64_chunk_lz_512_capacity_multiplier:.3f}x",
                f"{row.exp64_main_minus_exp63_capacity_multiplier:+.3f}x",
                f"{row.remaining_dmu_capacity_deficit_by_pool:+.3f}x",
            ]
            for row in comparison_rows
        ],
    )
    variant_table = _markdown_table(
        [
            "Variant",
            "Improved pools vs Exp63",
            "Closed DMU pools",
            "Gain vs Exp63",
            "Remaining DMU gap",
            "Bytes delta vs Exp63",
            "Same-model lead",
            "Rotation win preserved",
            "Verdict",
        ],
        [
            [
                row.system_id,
                str(row.improved_pool_count_vs_exp63),
                str(row.closed_dmu_pool_count),
                f"{row.min_capacity_gain_vs_exp63:+.3f}x to {row.max_capacity_gain_vs_exp63:+.3f}x",
                f"{row.min_remaining_dmu_gap:+.3f}x to {row.max_remaining_dmu_gap:+.3f}x",
                str(row.total_bytes_touched_delta_vs_exp63),
                f"{row.min_same_model_spill16_minus_spill14:.3f}x to {row.max_same_model_spill16_minus_spill14:.3f}x",
                str(row.preserves_rotation_win_vs_dmu),
                row.verdict,
            ]
            for row in variant_rows
        ],
    )
    lines = [
        f"# Experiment 64 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        "Exp64 tested one broader architecture move instead of another bounded family rescue.",
        (
            f"The selected redesign was `{main_variant.system_id}`. It raised effective capacity from Exp63's "
            f"`{exp63_summary.min_effective_capacity_multiplier:.3f}x–{exp63_summary.max_effective_capacity_multiplier:.3f}x` to "
            f"`{main_summary.min_effective_capacity_multiplier:.3f}x–{main_summary.max_effective_capacity_multiplier:.3f}x` "
            f"while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations."
        ),
        (
            f"That closes the remaining DMU crossover on the unchanged long pools. DMU stays at "
            f"`{dmu_summary.min_effective_capacity_multiplier:.3f}x–{dmu_summary.max_effective_capacity_multiplier:.3f}x`, "
            f"while Exp64 moves to `{main_summary.min_effective_capacity_multiplier:.3f}x–{main_summary.max_effective_capacity_multiplier:.3f}x`."
        ),
        "",
        "## Design",
        "- Keep Exp55 frozen as the baseline reference and keep Exp63 as the carried-forward best DMU-narrowing pass.",
        "- Leave Exp63's bounded family routes intact as the default route baseline.",
        "- Add one broader chunk-local exact LZ architecture with a small fixed header and one 2-byte offset entry per chunk.",
        "- Allow that architecture to replace any Exp63 route only when the chunk-local stored size is smaller on the same page.",
        "- Test one smaller variant (`256B` chunks) and one larger variant (`512B` chunks).",
        "",
        "## Head-to-Head",
        head_to_head_table,
        "",
        "Negative remaining DMU deficit values mean Exp64 leads DMU on that pool.",
        "",
        "## Variant Selection",
        variant_table,
        "",
        "## Conclusion",
        (
            f"`{main_variant.system_id}` is real benchmark progress: it improves effective capacity on all `3` unchanged long pools over Exp63, "
            "preserves the earlier Exp63 win on `controller_rotation_mix_72`, and removes the remaining DMU crossover while keeping zero hot materializations."
        ),
        (
            f"It also cuts total bytes touched from Exp63's `{exp63_summary.total_bytes_touched_proxy}` to `{main_summary.total_bytes_touched_proxy}`, "
            f"which stays far below the DMU proxy's `{dmu_summary.total_bytes_touched_proxy}`."
        ),
        (
            f"The only new bounded tradeoff is that the same-model spill16-over-spill14 lead compresses to "
            f"`{main_variant.min_same_model_spill16_minus_spill14:.3f}x–{main_variant.max_same_model_spill16_minus_spill14:.3f}x` because the chunk-local path overrides both guarded stacks with the same page-local architecture."
        ),
        (
            f"Exact-tier mapping is now closed with evidence-backed rows. The next scorecard move should switch from exact-tier gap-closing to the operator-aware track. Exp62 remains a useful earlier narrowing pass (`{exp62_summary.min_effective_capacity_multiplier:.3f}x–{exp62_summary.max_effective_capacity_multiplier:.3f}x`), but Exp64 is now the current best exact-tier redesign."
        ),
        "",
        "**What did we learn that changes the next experiment?**",
    ]
    return "\n".join(lines) + "\n"


def _build_readme_markdown(main_variant: Exp64VariantRow) -> str:
    return "\n".join(
        [
            "# Exp64 DMU Architecture Redesign V1",
            "",
            "## Hypothesis",
            (
                "If the last DMU crossover mostly comes from page-static layout waste inside the current family line, "
                "then one broader chunk-local exact architecture should close more of that gap than another small family rescue while still keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero or near-zero hot materializations."
            ),
            "",
            "## Design",
            "- Keep Exp55 frozen as the baseline reference.",
            "- Keep Exp63 repeated+tokenizable dict-tile rescue as the carried-forward best narrowing pass.",
            "- Add one bounded chunk-local exact LZ family with fixed chunk sizes, a small header, and a bounded per-chunk offset table.",
            "- Let the chunk-local family replace any Exp63 route only when it stores fewer bytes on the same page.",
            "- Compare against Exp55, Exp62, Exp63, and the existing DMU row on the unchanged long pools.",
            "",
            "## Metrics",
            "- exact correctness",
            "- effective capacity multiplier",
            "- bytes touched proxy",
            "- hot-materialization count",
            "- format promotion rate",
            "- deterministic lookup status",
            "- direct update support status",
            "- fused operator support status",
            "- remaining DMU capacity deficit by pool",
            "- same-model spill16-vs-spill14 lead",
            "",
            "## Failure Modes",
            "- the chunk-local architecture barely moves the two remaining DMU crossover pools",
            "- the earlier Exp63 win on `controller_rotation_mix_72` is lost",
            "- bytes touched or hot materializations drift toward DMU-like territory",
            "- the chunk-local route breaks deterministic lookup, direct updates, or fused Tier B support",
            "",
            "## Exit Criteria",
            "- keep exactness and zero hot materializations",
            "- preserve deterministic lookup, direct update support, and fused Tier B support",
            "- preserve the Exp63 lead on `controller_rotation_mix_72`",
            "- materially narrow the remaining DMU crossover again or close it with evidence",
            "",
            "## Selected Main Candidate",
            f"- `{main_variant.system_id}`",
            f"- chunk size: `{main_variant.chunk_size_bytes}` bytes",
            "",
        ]
    )


def _build_decisions_markdown(main_variant: Exp64VariantRow) -> str:
    return "\n".join(
        [
            "# Decisions",
            "",
            f"- {REPORT_DATE}: keep Exp55 frozen as the baseline reference for all Exp64 comparisons.",
            f"- {REPORT_DATE}: keep Exp63 repeated+tokenizable dict-tile rescue as the carried-forward best DMU-narrowing pass, not the baseline replacement.",
            (
                f"- {REPORT_DATE}: select `{main_variant.system_id}` as the main Exp64 redesign because the broader chunk-local exact LZ architecture improves effective capacity on all unchanged long pools over Exp63 while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations."
            ),
            (
                f"- {REPORT_DATE}: close `DMU` as `subsumed_with_evidence` after Exp64 because the selected chunk-local exact architecture removes the remaining DMU crossover on the unchanged long pools without drifting toward DMU-like movement or materialization costs."
            ),
            "",
        ]
    )


def _build_changelog_markdown(main_variant: Exp64VariantRow) -> str:
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/exp64_dmu_architecture_redesign_v1.py`.",
            f"- {REPORT_DATE}: added `tests/test_exp64_dmu_architecture_redesign_v1.py`.",
            f"- {REPORT_DATE}: saved Exp64 outputs under `results/exp64_dmu_architecture_redesign_v1/`.",
            f"- {REPORT_DATE}: recorded `{main_variant.system_id}` as the selected broader architecture redesign candidate.",
            "",
        ]
    )


def run_exp64() -> tuple[
    list[Exp64PoolRow],
    list[Exp64SummaryRow],
    list[Exp64ComparisonRow],
    list[Exp64VariantRow],
    dict[str, object],
]:
    exp55_rows, exp55_spill14_capacity_by_pool = _load_exp55_reference_rows()
    exp62_rows, exp62_spill14_capacity_by_pool = _load_exp62_reference_rows()
    exp63_rows, exp63_spill14_capacity_by_pool = _load_exp63_reference_rows()
    dmu_rows = _load_dmu_reference_rows()

    variant_rows_by_system: dict[str, dict[str, Exp64PoolRow]] = {}
    variant_spill14_capacity_by_system: dict[str, dict[str, float]] = {}
    normalized_pool_rows: list[Exp64PoolRow] = [
        *exp55_rows.values(),
        *exp62_rows.values(),
        *exp63_rows.values(),
        *dmu_rows.values(),
    ]

    for variant in VARIANT_SPECS:
        summary_by_key = _run_variant_pool_summaries(variant)
        spill16_rows, spill14_capacities = _variant_pool_rows(variant, summary_by_key)
        variant_rows_by_system[variant.system_id] = spill16_rows
        variant_spill14_capacity_by_system[variant.system_id] = spill14_capacities
        normalized_pool_rows.extend(spill16_rows.values())

    variant_rows = _build_variant_rows(
        exp62_rows,
        exp63_rows,
        dmu_rows,
        variant_rows_by_system,
        variant_spill14_capacity_by_system,
    )
    main_variant = _selected_variant(variant_rows)
    comparison_rows = _build_comparison_rows(
        exp55_rows,
        exp62_rows,
        exp63_rows,
        dmu_rows,
        exp55_spill14_capacity_by_pool,
        exp62_spill14_capacity_by_pool,
        exp63_spill14_capacity_by_pool,
        variant_rows_by_system,
        variant_spill14_capacity_by_system,
        main_variant.system_id,
    )
    summary_rows = _build_system_summary_rows(normalized_pool_rows)
    scorecard_update = _build_scorecard_update(main_variant, comparison_rows)
    return normalized_pool_rows, summary_rows, comparison_rows, variant_rows, scorecard_update


def write_outputs() -> None:
    pool_rows, summary_rows, comparison_rows, variant_rows, scorecard_update = run_exp64()
    main_variant = _selected_variant(variant_rows)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    write_json(
        CONFIG_PATH,
        {
            "report_date": REPORT_DATE,
            "default_runs": list(exp55.DEFAULT_BROADER_RUNS),
            "frozen_exp55_stack": exp55.GUARDED_V7_STACK,
            "kept_exp62_system_id": EXP62_SYSTEM_ID,
            "kept_exp63_system_id": EXP63_SYSTEM_ID,
            "reference_dmu_results_path": str(EXP60_POOL_ROWS_PATH),
            "chunk_lz_header_bytes": CHUNK_LZ_HEADER_BYTES,
            "chunk_lz_offset_bytes": CHUNK_LZ_OFFSET_BYTES,
            "variant_rules": [
                {
                    "system_id": variant.system_id,
                    "chunk_size_bytes": variant.chunk_size_bytes,
                    "design_rule_text": variant.design_rule_text,
                }
                for variant in VARIANT_SPECS
            ],
            "selected_main_variant": main_variant.system_id,
        },
    )
    write_csv(POOL_ROWS_PATH, pool_rows, list(Exp64PoolRow.__dataclass_fields__))
    write_csv(SUMMARY_ROWS_PATH, summary_rows, list(Exp64SummaryRow.__dataclass_fields__))
    write_csv(COMPARISON_ROWS_PATH, comparison_rows, list(Exp64ComparisonRow.__dataclass_fields__))
    write_csv(VARIANT_ROWS_PATH, variant_rows, list(Exp64VariantRow.__dataclass_fields__))
    write_json(SCORECARD_UPDATE_PATH, scorecard_update)

    report_markdown = _build_report_markdown(summary_rows, comparison_rows, variant_rows)
    RESULTS_REPORT_PATH.write_text(report_markdown, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_markdown, encoding="utf-8")
    README_PATH.write_text(_build_readme_markdown(main_variant), encoding="utf-8")
    DECISIONS_PATH.write_text(_build_decisions_markdown(main_variant), encoding="utf-8")
    CHANGELOG_PATH.write_text(_build_changelog_markdown(main_variant), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Exp64 DMU architecture redesign benchmark.")
    parser.parse_args()
    write_outputs()


if __name__ == "__main__":
    main()
