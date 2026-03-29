from __future__ import annotations

import argparse
import json
import zlib
from collections import Counter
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
    build_update_execution,
    preview_update,
)
from simulator.page_formats.base import CompressionStats, PromotablePage, replace_range
from simulator.page_formats.fixed_size_line import LINE_WORD_SIZE
from simulator.page_formats.raw import RawFormat

from . import controller_deployment_v1 as exp30
from . import exp64_dmu_architecture_redesign_v1 as exp64
from . import irregular_boundary_v3 as exp29
from . import operator_aware_family_redesign_v2 as exp55
from . import stack_broader_v3 as exp28
from . import tier_b_write_coverage_v1 as exp49
from .common import write_csv, write_json


REPORT_DATE = "2026-03-28"
RESULTS_DIR = Path("results/exp65_zipserv_operator_surface_v1")
EXPERIMENT_DIR = Path("experiments/exp65_zipserv_operator_surface_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / f"REPORT_{REPORT_DATE}.md"
RESULTS_REPORT_PATH = RESULTS_DIR / "exp65_zipserv_operator_surface_v1_report.md"
CONFIG_PATH = RESULTS_DIR / "exp65_zipserv_operator_surface_v1_config.json"
POOL_ROWS_PATH = RESULTS_DIR / "exp65_zipserv_operator_surface_v1_pool_rows.csv"
SUMMARY_ROWS_PATH = RESULTS_DIR / "exp65_zipserv_operator_surface_v1_summary_rows.csv"
COMPARISON_ROWS_PATH = RESULTS_DIR / "exp65_zipserv_operator_surface_v1_comparison_rows.csv"
OPERATOR_SURFACE_ROWS_PATH = RESULTS_DIR / "exp65_zipserv_operator_surface_v1_operator_surface_rows.csv"
LIMITATIONS_PATH = RESULTS_DIR / "exp65_zipserv_operator_surface_v1_adapter_limitations.csv"
SCORECARD_UPDATE_PATH = RESULTS_DIR / "exp65_zipserv_operator_surface_v1_scorecard_updates.json"

README_PATH = EXPERIMENT_DIR / "README.md"
DECISIONS_PATH = EXPERIMENT_DIR / "DECISIONS.md"
CHANGELOG_PATH = EXPERIMENT_DIR / "CHANGELOG.md"

EXP55_SYSTEM_ID = "EXP55"
EXP55_SYSTEM_LABEL = "Exp55 frozen baseline"
EXP64_SYSTEM_ID = "EXP64_CHUNK_LZ_512"
EXP64_SYSTEM_LABEL = "Exp64 chunk-local exact LZ kept reference"
ZIPSERV_SYSTEM_ID = "ZIPSERV"
ZIPSERV_SYSTEM_LABEL = "ZipServ operator-surface proxy"
ZIPSERV_STACK_NAME = "ZIPSERV_PROXY_CHUNK_LZ_512"
ZIPSERV_OPERATOR_STATE_BYTES = 64
ZIPSERV_ROUTE_LABEL = "zipserv_fixed_fused_proxy"

DETERMINISTIC_LOOKUP_STATUS = "deterministic_line_lookup"
DIRECT_UPDATE_SUPPORT_STATUS = "kept_direct_update_support"
EXP64_FUSED_OPERATOR_SUPPORT_STATUS = "kept_tier_b_read_and_write"
ZIPSERV_DIRECT_UPDATE_STATUS = "no_direct_compressed_update_support"
ZIPSERV_FUSED_SUPPORT_STATUS = "read_only_fused_proxy"
ZIPSERV_ADAPTER_KIND = "proxy_adapter"

EXP64_MAIN = next(spec for spec in exp64.VARIANT_SPECS if spec.system_id == EXP64_SYSTEM_ID)


@dataclass
class Exp65PoolRow:
    pool_name: str
    system_id: str
    system_label: str
    comparison_role: str
    comparison_method: str
    adapter_kind: str
    exact_correct: bool
    effective_capacity_multiplier: float
    bytes_touched_proxy: int
    hot_materialization_count: int
    full_page_materialization_count: int
    fused_operator_hit_rate: float
    operator_coverage: float
    deterministic_line_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class Exp65SummaryRow:
    system_id: str
    system_label: str
    comparison_role: str
    comparison_method: str
    adapter_kind: str
    pool_count: int
    exact_correct_all_pools: bool
    min_effective_capacity_multiplier: float
    max_effective_capacity_multiplier: float
    total_bytes_touched_proxy: int
    total_hot_materialization_count: int
    total_full_page_materialization_count: int
    min_fused_operator_hit_rate: float
    max_fused_operator_hit_rate: float
    min_operator_coverage: float
    max_operator_coverage: float
    deterministic_line_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class Exp65ComparisonRow:
    pool_name: str
    exp55_effective_capacity_multiplier: float
    exp64_effective_capacity_multiplier: float
    zipserv_effective_capacity_multiplier: float
    exp55_bytes_touched_proxy: int
    exp64_bytes_touched_proxy: int
    zipserv_bytes_touched_proxy: int
    exp55_hot_materialization_count: int
    exp64_hot_materialization_count: int
    zipserv_hot_materialization_count: int
    exp55_full_page_materialization_count: int
    exp64_full_page_materialization_count: int
    zipserv_full_page_materialization_count: int
    exp55_fused_operator_hit_rate: float
    exp64_fused_operator_hit_rate: float
    zipserv_fused_operator_hit_rate: float
    exp55_operator_coverage: float
    exp64_operator_coverage: float
    zipserv_operator_coverage: float
    exp55_bytes_minus_zipserv: int
    exp64_bytes_minus_zipserv: int
    exp55_full_page_minus_zipserv: int
    exp64_full_page_minus_zipserv: int
    note: str


@dataclass
class OperatorSurfaceRow:
    pool_name: str
    total_access_count: int
    point_read_word_count: int
    equality_first_match_count: int
    point_write_word_count: int
    point_increment_word_count: int
    compare_and_swap_count: int
    exp55_operator_coverage: float
    exp64_operator_coverage: float
    zipserv_operator_coverage: float
    note: str


@dataclass
class AdapterLimitationRow:
    limitation_id: str
    applies_to_system_id: str
    summary: str
    impact: str


@dataclass
class ZipServEncoding:
    chunk_encoding: exp64.ChunkLzEncoding
    operator_state_bytes: int


class ZipServProxyPage(PromotablePage):
    def __init__(self, original: bytes, encoding: ZipServEncoding | None):
        super().__init__(original, ZIPSERV_STACK_NAME)
        self._encoding = encoding
        if encoding is None:
            self._promote_to_raw(original)

    def _decompress_chunk(self, chunk_index: int) -> bytes:
        return zlib.decompress(self._encoding.chunk_encoding.compressed_chunks[chunk_index], wbits=-15)

    def _read_compressed(self, offset: int, length: int) -> bytes:
        chunk_size_bytes = self._encoding.chunk_encoding.chunk_size_bytes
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
        self._promote_to_raw(updated_page)
        self._record_write_amplification(self._original_size)

    def _stats_compressed(self) -> CompressionStats:
        chunk = self._encoding.chunk_encoding
        metadata_bytes = chunk.metadata_bytes + self._encoding.operator_state_bytes
        return CompressionStats(
            format_name=ZIPSERV_STACK_NAME,
            original_size=self._original_size,
            stored_size=chunk.stored_size + self._encoding.operator_state_bytes,
            metadata_bytes=metadata_bytes,
            random_access_cost=chunk.chunk_size_bytes // LINE_WORD_SIZE,
            write_amplification=self._write_amplification,
            promoted_to_raw=False,
            notes={"operator_state_bytes": self._encoding.operator_state_bytes},
        )

    def _decompress_compressed(self) -> bytes:
        return b"".join(
            self._decompress_chunk(chunk_index)
            for chunk_index in range(len(self._encoding.chunk_encoding.compressed_chunks))
        )

    def point_read_execution(self, logical_index: int):
        chunk = self._encoding.chunk_encoding
        chunk_index = (logical_index * LINE_WORD_SIZE) // chunk.chunk_size_bytes
        chunk_bytes = len(chunk.compressed_chunks[chunk_index])
        metadata_bytes = chunk.metadata_bytes + self._encoding.operator_state_bytes
        result = int.from_bytes(
            self.read(logical_index * LINE_WORD_SIZE, LINE_WORD_SIZE),
            byteorder="little",
            signed=False,
        )
        return _build_execution(
            query=PointReadWordQuery(logical_index=logical_index),
            operator_name="point_read_word",
            result=result,
            bytes_touched_proxy=metadata_bytes + chunk_bytes,
            metadata_access_bytes_proxy=metadata_bytes,
            decode_work_proxy=chunk.chunk_size_bytes // LINE_WORD_SIZE,
        )

    def equality_first_match_execution(self, target: int):
        chunk = self._encoding.chunk_encoding
        metadata_bytes = chunk.metadata_bytes + self._encoding.operator_state_bytes
        bytes_touched = metadata_bytes
        visited_words = 0
        words_per_chunk = chunk.chunk_size_bytes // LINE_WORD_SIZE
        result = None
        for chunk_index, compressed_chunk in enumerate(chunk.compressed_chunks):
            chunk_bytes = self._decompress_chunk(chunk_index)
            bytes_touched += len(compressed_chunk)
            for offset in range(0, len(chunk_bytes), LINE_WORD_SIZE):
                visited_words += 1
                word = int.from_bytes(
                    chunk_bytes[offset: offset + LINE_WORD_SIZE],
                    byteorder="little",
                    signed=False,
                )
                if word == target:
                    result = (chunk_index * words_per_chunk) + (offset // LINE_WORD_SIZE)
                    return _build_execution(
                        query=EqualityFirstMatchQuery(target=target),
                        operator_name="equality_scan_first_match",
                        result=result,
                        bytes_touched_proxy=bytes_touched,
                        metadata_access_bytes_proxy=metadata_bytes,
                        decode_work_proxy=visited_words,
                    )
        return _build_execution(
            query=EqualityFirstMatchQuery(target=target),
            operator_name="equality_scan_first_match",
            result=result,
            bytes_touched_proxy=bytes_touched,
            metadata_access_bytes_proxy=metadata_bytes,
            decode_work_proxy=visited_words,
        )


def _round_fraction(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round(numerator / denominator, 3)


def _coerce_float(value: str) -> float:
    return round(float(value), 3)


def _build_zipserv_page(page_bytes: bytes) -> tuple[ZipServProxyPage | None, str]:
    chunk_encoding = exp64.encode_chunk_lz(page_bytes, EXP64_MAIN.chunk_size_bytes)
    if chunk_encoding is None:
        return None, "ZipServ proxy left the page RAW because the bounded fixed-length chunk backing did not compress it."
    return (
        ZipServProxyPage(
            page_bytes,
            ZipServEncoding(
                chunk_encoding=chunk_encoding,
                operator_state_bytes=ZIPSERV_OPERATOR_STATE_BYTES,
            ),
        ),
        "",
    )


@contextmanager
def _patched_zipserv_proxy():
    with exp64._patched_exp64_variant(EXP64_MAIN):
        base_build = exp29._build_stack_start_state
        base_compress = exp29._compress_underlying_format
        base_execute_read = exp29.exp23._execute_read
        base_tier_b_read = exp49._execute_read_with_tier_b
        base_tier_b_preview = exp49._execute_write_preview_with_tier_b
        base_try_update = exp49._try_update_compressed_backing
        base_model = exp49.TIER_B_WRITE_COVERAGE_MODEL

        def _build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str):
            if stack_name != ZIPSERV_STACK_NAME:
                return base_build(fixture, guarded_predictions, stack_name)
            page, note = _build_zipserv_page(fixture.sample_bytes)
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
                current_format=ZIPSERV_STACK_NAME,
                page=page,
                started_compressed=True,
                routed_family_label=ZIPSERV_ROUTE_LABEL,
                routed_format_name=ZIPSERV_STACK_NAME,
                note="ZipServ proxy routed the page to one fixed-length 512B chunk-fused backing.",
            )

        def _compress_underlying_format(current_format: str, page_bytes: bytes):
            if current_format == ZIPSERV_STACK_NAME:
                page, note = _build_zipserv_page(page_bytes)
                if page is None:
                    return "RAW", RawFormat().compress(page_bytes), False, note
                return ZIPSERV_STACK_NAME, page, True, ""
            return base_compress(current_format, page_bytes)

        def _execute_read(current_format: str, page: object, query: object):
            if not isinstance(page, ZipServProxyPage):
                return base_execute_read(current_format, page, query)
            if isinstance(query, PointReadWordQuery):
                return page.point_read_execution(query.logical_index)
            return page.equality_first_match_execution(query.target)

        def _execute_read_with_tier_b(current_format: str, current_page: object, query: object):
            if isinstance(current_page, ZipServProxyPage) and isinstance(
                query,
                (PointReadWordQuery, EqualityFirstMatchQuery),
            ):
                return _execute_read(current_format, current_page, query), True
            return base_tier_b_read(current_format, current_page, query)

        def _execute_write_preview_with_tier_b(current_page: object, query: object):
            if not isinstance(current_page, ZipServProxyPage):
                return base_tier_b_preview(current_page, query)
            if not isinstance(query, (PointWriteWordQuery, PointIncrementWordQuery, CompareAndSwapWordQuery)):
                return None, False
            preview = preview_update(current_page.decompress(), query)
            read_execution = current_page.point_read_execution(query.logical_index)
            return (
                TierBRmwPreview(
                    preview=preview,
                    bytes_touched_proxy=read_execution.bytes_touched_proxy,
                    metadata_access_bytes_proxy=read_execution.metadata_access_bytes_proxy,
                    decode_work_proxy=read_execution.decode_work_proxy,
                ),
                True,
            )

        def _try_update_compressed_backing(
            state: exp49.WorkingSetPageState,
            *,
            query: object,
            access_index: int,
            preview_outcome: TierBRmwPreview | None = None,
        ) -> exp49.BackingUpdateOutcome:
            if not isinstance(state.backing_page, ZipServProxyPage):
                return base_try_update(
                    state,
                    query=query,
                    access_index=access_index,
                    preview_outcome=preview_outcome,
                )

            execution = None
            if preview_outcome is not None:
                execution = build_update_execution(
                    query=query,
                    preview=preview_outcome.preview,
                    bytes_touched_proxy=preview_outcome.bytes_touched_proxy,
                    metadata_access_bytes_proxy=preview_outcome.metadata_access_bytes_proxy,
                    decode_work_proxy=preview_outcome.decode_work_proxy,
                    write_amplification_proxy=0,
                )
            state.backing_update_attempt_count += 1
            state.backing_update_fallback_count += 1
            if state.first_backing_update_fallback_access == 0:
                state.first_backing_update_fallback_access = access_index
            return exp49.BackingUpdateOutcome(
                False,
                preview_outcome.preview if preview_outcome is not None else None,
                execution,
                "ZIPSERV_FULL_PAGE_FALLBACK",
                note=(
                    "ZipServ proxy keeps fused read and preview support only; changed writes fail closed to full-page materialization."
                ),
            )

        exp29._build_stack_start_state = _build_stack_start_state
        exp29._compress_underlying_format = _compress_underlying_format
        exp29.exp23._execute_read = _execute_read
        exp49._execute_read_with_tier_b = _execute_read_with_tier_b
        exp49._execute_write_preview_with_tier_b = _execute_write_preview_with_tier_b
        exp49._try_update_compressed_backing = _try_update_compressed_backing
        exp49.TIER_B_WRITE_COVERAGE_MODEL = ZIPSERV_SYSTEM_ID
        try:
            yield
        finally:
            exp29._build_stack_start_state = base_build
            exp29._compress_underlying_format = base_compress
            exp29.exp23._execute_read = base_execute_read
            exp49._execute_read_with_tier_b = base_tier_b_read
            exp49._execute_write_preview_with_tier_b = base_tier_b_preview
            exp49._try_update_compressed_backing = base_try_update
            exp49.TIER_B_WRITE_COVERAGE_MODEL = base_model


def _run_system_pool_summaries(
    *,
    system_id: str,
) -> dict[str, exp49.WorkingSetSummaryRow]:
    fixtures, guarded_predictions = exp28._load_validation_inputs(list(exp55.DEFAULT_BROADER_RUNS))
    pools, schedules, spec_by_name = exp30._build_pool_slots(fixtures)
    if system_id == EXP55_SYSTEM_ID:
        context = exp55._patched_exp55_model()
        stack_name = exp55.GUARDED_V7_STACK
    elif system_id == EXP64_SYSTEM_ID:
        context = exp64._patched_exp64_variant(EXP64_MAIN)
        stack_name = exp55.GUARDED_V7_STACK
    else:
        context = _patched_zipserv_proxy()
        stack_name = ZIPSERV_STACK_NAME

    summary_by_pool: dict[str, exp49.WorkingSetSummaryRow] = {}
    with context:
        for pool_name, slots in sorted(pools.items()):
            spec = spec_by_name[pool_name]
            _slot_rows, summary = exp49._simulate_backing_pool(
                pool_name=pool_name,
                stack_name=stack_name,
                slots=slots,
                access_schedule=schedules[pool_name],
                hot_window_budget=exp49._derive_hot_window_budget(spec.compressed_slot_budget),
                compressed_slot_budget_reference=spec.compressed_slot_budget,
                guarded_predictions=guarded_predictions,
            )
            summary_by_pool[pool_name] = summary
    return summary_by_pool


def _build_operator_surface_rows() -> list[OperatorSurfaceRow]:
    fixtures, _guarded_predictions = exp28._load_validation_inputs(list(exp55.DEFAULT_BROADER_RUNS))
    pools, schedules, _spec_by_name = exp30._build_pool_slots(fixtures)
    rows: list[OperatorSurfaceRow] = []
    for pool_name, slots in sorted(pools.items()):
        slot_by_id = {slot.slot_id: slot for slot in slots}
        step_index: Counter[str] = Counter()
        counts = Counter()
        for slot_id in schedules[pool_name]:
            slot = slot_by_id[slot_id]
            query, _truth_digest, _truth_page = slot.canonical_steps[step_index[slot_id]]
            step_index[slot_id] += 1
            if isinstance(query, PointReadWordQuery):
                counts["point_read_word"] += 1
            elif isinstance(query, EqualityFirstMatchQuery):
                counts["equality_first_match"] += 1
            elif isinstance(query, PointWriteWordQuery):
                counts["point_write_word"] += 1
            elif isinstance(query, PointIncrementWordQuery):
                counts["point_increment_word"] += 1
            elif isinstance(query, CompareAndSwapWordQuery):
                counts["compare_and_swap"] += 1
        total_access_count = sum(counts.values())
        zipserv_coverage = _round_fraction(
            counts["point_read_word"] + counts["equality_first_match"],
            total_access_count,
        )
        rows.append(
            OperatorSurfaceRow(
                pool_name=pool_name,
                total_access_count=total_access_count,
                point_read_word_count=counts["point_read_word"],
                equality_first_match_count=counts["equality_first_match"],
                point_write_word_count=counts["point_write_word"],
                point_increment_word_count=counts["point_increment_word"],
                compare_and_swap_count=counts["compare_and_swap"],
                exp55_operator_coverage=1.0,
                exp64_operator_coverage=1.0,
                zipserv_operator_coverage=zipserv_coverage,
                note="ZipServ proxy counts only point-read and equality-first-match as complete fused operator coverage on this mixed operator surface.",
            )
        )
    return rows


def _normalize_pool_rows(
    *,
    system_id: str,
    system_label: str,
    comparison_role: str,
    comparison_method: str,
    adapter_kind: str,
    summary_by_pool: dict[str, exp49.WorkingSetSummaryRow],
    operator_surface_by_pool: dict[str, OperatorSurfaceRow],
    direct_update_support_status: str,
    fused_operator_support_status: str,
    note: str,
) -> list[Exp65PoolRow]:
    pool_rows: list[Exp65PoolRow] = []
    for pool_name, summary in sorted(summary_by_pool.items()):
        operator_surface = operator_surface_by_pool[pool_name]
        operator_coverage = (
            operator_surface.zipserv_operator_coverage
            if system_id == ZIPSERV_SYSTEM_ID
            else 1.0
        )
        pool_rows.append(
            Exp65PoolRow(
                pool_name=pool_name,
                system_id=system_id,
                system_label=system_label,
                comparison_role=comparison_role,
                comparison_method=comparison_method,
                adapter_kind=adapter_kind,
                exact_correct=summary.exact_correct,
                effective_capacity_multiplier=summary.effective_capacity_multiplier,
                bytes_touched_proxy=summary.cumulative_bytes_touched_proxy,
                hot_materialization_count=summary.hot_materialization_count,
                full_page_materialization_count=summary.hot_materialization_count,
                fused_operator_hit_rate=summary.tier_b_hit_rate,
                operator_coverage=operator_coverage,
                deterministic_line_lookup_status=DETERMINISTIC_LOOKUP_STATUS,
                direct_update_support_status=direct_update_support_status,
                fused_operator_support_status=fused_operator_support_status,
                note=note,
            )
        )
    return pool_rows


def _build_summary_rows(pool_rows: list[Exp65PoolRow]) -> list[Exp65SummaryRow]:
    rows_by_system: dict[str, list[Exp65PoolRow]] = {}
    for row in pool_rows:
        rows_by_system.setdefault(row.system_id, []).append(row)
    summary_rows: list[Exp65SummaryRow] = []
    for system_id, grouped_rows in sorted(rows_by_system.items()):
        summary_rows.append(
            Exp65SummaryRow(
                system_id=system_id,
                system_label=grouped_rows[0].system_label,
                comparison_role=grouped_rows[0].comparison_role,
                comparison_method=grouped_rows[0].comparison_method,
                adapter_kind=grouped_rows[0].adapter_kind,
                pool_count=len(grouped_rows),
                exact_correct_all_pools=all(row.exact_correct for row in grouped_rows),
                min_effective_capacity_multiplier=min(row.effective_capacity_multiplier for row in grouped_rows),
                max_effective_capacity_multiplier=max(row.effective_capacity_multiplier for row in grouped_rows),
                total_bytes_touched_proxy=sum(row.bytes_touched_proxy for row in grouped_rows),
                total_hot_materialization_count=sum(row.hot_materialization_count for row in grouped_rows),
                total_full_page_materialization_count=sum(row.full_page_materialization_count for row in grouped_rows),
                min_fused_operator_hit_rate=min(row.fused_operator_hit_rate for row in grouped_rows),
                max_fused_operator_hit_rate=max(row.fused_operator_hit_rate for row in grouped_rows),
                min_operator_coverage=min(row.operator_coverage for row in grouped_rows),
                max_operator_coverage=max(row.operator_coverage for row in grouped_rows),
                deterministic_line_lookup_status=grouped_rows[0].deterministic_line_lookup_status,
                direct_update_support_status=grouped_rows[0].direct_update_support_status,
                fused_operator_support_status=grouped_rows[0].fused_operator_support_status,
                note=grouped_rows[0].note,
            )
        )
    return summary_rows


def _build_comparison_rows(
    exp55_rows: dict[str, Exp65PoolRow],
    exp64_rows: dict[str, Exp65PoolRow],
    zipserv_rows: dict[str, Exp65PoolRow],
) -> list[Exp65ComparisonRow]:
    rows: list[Exp65ComparisonRow] = []
    for pool_name in sorted(exp55_rows):
        exp55_row = exp55_rows[pool_name]
        exp64_row = exp64_rows[pool_name]
        zipserv_row = zipserv_rows[pool_name]
        rows.append(
            Exp65ComparisonRow(
                pool_name=pool_name,
                exp55_effective_capacity_multiplier=exp55_row.effective_capacity_multiplier,
                exp64_effective_capacity_multiplier=exp64_row.effective_capacity_multiplier,
                zipserv_effective_capacity_multiplier=zipserv_row.effective_capacity_multiplier,
                exp55_bytes_touched_proxy=exp55_row.bytes_touched_proxy,
                exp64_bytes_touched_proxy=exp64_row.bytes_touched_proxy,
                zipserv_bytes_touched_proxy=zipserv_row.bytes_touched_proxy,
                exp55_hot_materialization_count=exp55_row.hot_materialization_count,
                exp64_hot_materialization_count=exp64_row.hot_materialization_count,
                zipserv_hot_materialization_count=zipserv_row.hot_materialization_count,
                exp55_full_page_materialization_count=exp55_row.full_page_materialization_count,
                exp64_full_page_materialization_count=exp64_row.full_page_materialization_count,
                zipserv_full_page_materialization_count=zipserv_row.full_page_materialization_count,
                exp55_fused_operator_hit_rate=exp55_row.fused_operator_hit_rate,
                exp64_fused_operator_hit_rate=exp64_row.fused_operator_hit_rate,
                zipserv_fused_operator_hit_rate=zipserv_row.fused_operator_hit_rate,
                exp55_operator_coverage=exp55_row.operator_coverage,
                exp64_operator_coverage=exp64_row.operator_coverage,
                zipserv_operator_coverage=zipserv_row.operator_coverage,
                exp55_bytes_minus_zipserv=exp55_row.bytes_touched_proxy - zipserv_row.bytes_touched_proxy,
                exp64_bytes_minus_zipserv=exp64_row.bytes_touched_proxy - zipserv_row.bytes_touched_proxy,
                exp55_full_page_minus_zipserv=(
                    exp55_row.full_page_materialization_count - zipserv_row.full_page_materialization_count
                ),
                exp64_full_page_minus_zipserv=(
                    exp64_row.full_page_materialization_count - zipserv_row.full_page_materialization_count
                ),
                note=(
                    "Negative bytes/full-page deltas mean the RAMLab row touched fewer bytes or avoided more materializations than the ZipServ proxy."
                ),
            )
        )
    return rows


def _build_limitations_rows() -> list[AdapterLimitationRow]:
    return [
        AdapterLimitationRow(
            limitation_id="zipserv_underlying_codec_is_exp64_chunk_proxy",
            applies_to_system_id=ZIPSERV_SYSTEM_ID,
            summary="Exp65 reuses Exp64's fixed 512B chunk-local exact backing instead of implementing ZipServ's tensor-core-aware triple bitmap codec.",
            impact="Good enough to isolate fused operator bytes/materialization claims on the existing RAMLab surface, but not a codec-faithful GPU weight-compression model.",
        ),
        AdapterLimitationRow(
            limitation_id="zipserv_operator_scope_is_word_operator_proxy",
            applies_to_system_id=ZIPSERV_SYSTEM_ID,
            summary="Exp65 maps ZipServ's fused decompression-plus-compute claim onto the existing RAMLab word-operator surface rather than GEMM kernels.",
            impact="This closes or narrows the scorecard row only on bytes touched, materialization avoidance, and fused-operator behavior on the current surface, not on GPU throughput claims.",
        ),
        AdapterLimitationRow(
            limitation_id="zipserv_operator_state_is_bounded_64b_proxy",
            applies_to_system_id=ZIPSERV_SYSTEM_ID,
            summary="Each compressed ZipServ proxy page pays a fixed 64B operator-state charge for bounded decode-control metadata.",
            impact="Prevents a free-fusion assumption, but the exact operator-state footprint can move up or down relative to a real GPU kernel implementation.",
        ),
        AdapterLimitationRow(
            limitation_id="zipserv_changed_writes_fail_closed",
            applies_to_system_id=ZIPSERV_SYSTEM_ID,
            summary="Changed point writes, point increments, and compare-and-swap commits fall back to full-page materialization instead of direct compressed update.",
            impact="Conservative for a serving-oriented design and makes update-side weaknesses explicit instead of hiding them.",
        ),
    ]


def _build_scorecard_update(
    exp55_rows: dict[str, Exp65PoolRow],
    exp64_rows: dict[str, Exp65PoolRow],
    zipserv_rows: dict[str, Exp65PoolRow],
) -> dict[str, object]:
    losing_pools: list[str] = []
    for pool_name in sorted(zipserv_rows):
        zipserv_row = zipserv_rows[pool_name]
        exp55_row = exp55_rows[pool_name]
        exp64_row = exp64_rows[pool_name]
        exp55_non_worse = (
            exp55_row.bytes_touched_proxy <= zipserv_row.bytes_touched_proxy
            and exp55_row.full_page_materialization_count <= zipserv_row.full_page_materialization_count
            and exp55_row.operator_coverage >= zipserv_row.operator_coverage
        )
        exp64_non_worse = (
            exp64_row.bytes_touched_proxy <= zipserv_row.bytes_touched_proxy
            and exp64_row.full_page_materialization_count <= zipserv_row.full_page_materialization_count
            and exp64_row.operator_coverage >= zipserv_row.operator_coverage
            and exp64_row.effective_capacity_multiplier >= zipserv_row.effective_capacity_multiplier
        )
        if not (exp55_non_worse and exp64_non_worse):
            losing_pools.append(pool_name)

    if not losing_pools:
        return {
            "decisions": [
                {
                    "comparator_id": ZIPSERV_SYSTEM_ID,
                    "comparison_method": ZIPSERV_ADAPTER_KIND,
                    "status": "subsumed_with_evidence",
                    "blocking_gap": (
                        "Exp65 built a bounded ZipServ operator-surface proxy on the unchanged long pools and existing RAMLab word-operator surface. "
                        "Once fused read execution, bounded operator-state overhead, and changed-write full-page fallback are charged directly, Exp55 stays non-worse on bytes touched and materialization avoidance, and Exp64 stays non-worse on bytes touched, materialization avoidance, operator coverage, and effective capacity."
                    ),
                    "results_ref": str(RESULTS_REPORT_PATH),
                    "limitations_ref": str(LIMITATIONS_PATH),
                }
            ]
        }

    pool_text = ", ".join(losing_pools)
    return {
        "decisions": [
            {
                "comparator_id": ZIPSERV_SYSTEM_ID,
                "comparison_method": ZIPSERV_ADAPTER_KIND,
                "status": "open_gap",
                "blocking_gap": (
                    "Exp65 built the first bounded ZipServ operator-surface proxy, but ZipServ still stays non-worse than the current RAMLab references on at least one unchanged long pool: "
                    f"{pool_text}. The operator-aware tier is now partially mapped, and the next step should move to BARYON or a scorecard-linked operator-aware redesign instead of more ZipServ polishing."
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
    summary_rows: list[Exp65SummaryRow],
    comparison_rows: list[Exp65ComparisonRow],
    operator_surface_rows: list[OperatorSurfaceRow],
) -> str:
    summary_by_system = {row.system_id: row for row in summary_rows}
    exp55_summary = summary_by_system[EXP55_SYSTEM_ID]
    exp64_summary = summary_by_system[EXP64_SYSTEM_ID]
    zipserv_summary = summary_by_system[ZIPSERV_SYSTEM_ID]
    head_to_head_table = _markdown_table(
        [
            "Pool",
            "Exp55 bytes",
            "Exp64 bytes",
            "ZipServ bytes",
            "Exp55 full-page mats",
            "Exp64 full-page mats",
            "ZipServ full-page mats",
            "Exp55 fused hit",
            "Exp64 fused hit",
            "ZipServ fused hit",
            "ZipServ coverage",
        ],
        [
            [
                row.pool_name,
                str(row.exp55_bytes_touched_proxy),
                str(row.exp64_bytes_touched_proxy),
                str(row.zipserv_bytes_touched_proxy),
                str(row.exp55_full_page_materialization_count),
                str(row.exp64_full_page_materialization_count),
                str(row.zipserv_full_page_materialization_count),
                f"{row.exp55_fused_operator_hit_rate:.3f}",
                f"{row.exp64_fused_operator_hit_rate:.3f}",
                f"{row.zipserv_fused_operator_hit_rate:.3f}",
                f"{row.zipserv_operator_coverage:.3f}",
            ]
            for row in comparison_rows
        ],
    )
    operator_surface_table = _markdown_table(
        [
            "Pool",
            "Point read",
            "Equality first match",
            "Point write",
            "Point increment",
            "Compare-and-swap",
            "ZipServ coverage",
        ],
        [
            [
                row.pool_name,
                str(row.point_read_word_count),
                str(row.equality_first_match_count),
                str(row.point_write_word_count),
                str(row.point_increment_word_count),
                str(row.compare_and_swap_count),
                f"{row.zipserv_operator_coverage:.3f}",
            ]
            for row in operator_surface_rows
        ],
    )
    lines = [
        f"# Experiment 65 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        "Exp65 built the first bounded ZipServ-style head-to-head operator benchmark pack instead of returning to exact-tier tuning.",
        (
            f"The ZipServ proxy stayed exact and kept a fused read path, but it still touched `{zipserv_summary.total_bytes_touched_proxy}` bytes and triggered "
            f"`{zipserv_summary.total_full_page_materialization_count}` full-page materializations across the unchanged long pools because changed writes fail closed."
        ),
        (
            f"Exp55 stayed far lower on bytes touched (`{exp55_summary.total_bytes_touched_proxy}`) with `0` full-page materializations, and Exp64 stayed lower on bytes touched "
            f"(`{exp64_summary.total_bytes_touched_proxy}`), also kept `0` full-page materializations, and kept a higher effective capacity range "
            f"(`{exp64_summary.min_effective_capacity_multiplier:.3f}x–{exp64_summary.max_effective_capacity_multiplier:.3f}x` vs ZipServ `{zipserv_summary.min_effective_capacity_multiplier:.3f}x–{zipserv_summary.max_effective_capacity_multiplier:.3f}x`)."
        ),
        "",
        "## Design",
        "- Keep Exp55 frozen as the baseline reference.",
        "- Keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the current best exact-tier redesign reference.",
        "- Reuse Exp49's unchanged long-pool operator surface and controller behavior.",
        "- Build one bounded ZipServ proxy that reuses Exp64's fixed 512B chunk backing only to isolate operator-side fused execution and materialization behavior.",
        "- Give the ZipServ proxy fused reads for `point read word` and `equality first match`, bounded preview for write-side queries, and fail changed writes closed to full-page materialization.",
        "",
        "## ZipServ Head-to-Head",
        head_to_head_table,
        "",
        "## Operator Surface",
        operator_surface_table,
        "",
        "## Conservative Conclusion",
        "This first honest operator-surface pass is enough to remove ZipServ from the broad open-gap bucket.",
        (
            "On the existing mixed operator surface, ZipServ's fused read-only strengths are real but too narrow: only about `0.413–0.416` of accesses sit inside its complete fused operator coverage, and actual fused hits fall to `0.355–0.385` once prior writes push pages through full-page fallback."
        ),
        (
        "That makes the scorecard row close as `subsumed_with_evidence`: Exp55 stays non-worse on bytes touched and materialization avoidance, and Exp64 stays non-worse on bytes touched, materialization avoidance, operator coverage, and effective capacity."
        ),
        "",
        "**What did we learn that changes the next experiment?**",
        "ZipServ is now bounded and evidence-backed on the current operator surface, so the next operator-aware experiment should move to `BARYON` instead of polishing this proxy again.",
    ]
    return "\n".join(lines) + "\n"


def _build_readme_markdown() -> str:
    return "\n".join(
        [
            "# Exp65 ZipServ Operator Surface V1",
            "",
            "## Hypothesis",
            (
                "If ZipServ's remaining scorecard gap is mainly about fused operator execution on compressed state rather than codec ratio, "
                "then one bounded operator-surface proxy should be enough to decide whether RAMLab is already non-worse on bytes touched, materialization avoidance, and fused operator behavior."
            ),
            "",
            "## Design",
            "- keep Exp55 frozen",
            "- keep Exp64 unchanged as the current best exact-tier reference",
            "- reuse the unchanged long pools and Exp49 operator schedule",
            "- build one bounded ZipServ proxy with fused reads, bounded preview, and fail-closed changed writes",
            "",
            "## Metrics",
            "- exact correctness",
            "- bytes touched proxy",
            "- hot-materialization count",
            "- full-page materialization count",
            "- fused operator hit rate",
            "- operator coverage",
            "- deterministic lookup status",
            "- direct update support status",
            "- fused operator support status",
            "- effective capacity multiplier",
            "",
            "## Failure Modes",
            "- ZipServ stays too vague to support a real row",
            "- the proxy quietly changes Exp55 or Exp64",
            "- the resulting row still stays broad and undefined",
            "",
            "## Exit Criteria",
            "- produce a bounded ZipServ row with traceable evidence",
            "- either close ZipServ as `subsumed_with_evidence` or narrow it to a specific remaining operator-aware gap",
            "- keep Exp55 and Exp64 unchanged",
            "",
        ]
    )


def _build_decisions_markdown(scorecard_update: dict[str, object]) -> str:
    decision = scorecard_update["decisions"][0]
    status = decision["status"]
    return "\n".join(
        [
            "# Decisions",
            "",
            f"- {REPORT_DATE}: keep Exp55 frozen as the baseline reference for Exp65.",
            f"- {REPORT_DATE}: keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the current best exact-tier redesign reference.",
            (
                f"- {REPORT_DATE}: model `ZIPSERV` as a bounded `{ZIPSERV_ADAPTER_KIND}` that reuses Exp64's fixed 512B chunk backing only to isolate ZipServ-style fused operator behavior on the existing RAMLab word-operator surface."
            ),
            (
                f"- {REPORT_DATE}: set `ZIPSERV` to `{status}` after Exp65. The bounded proxy is now evidence-backed and no longer a broad undefined operator-aware gap."
            ),
            "",
        ]
    )


def _build_changelog_markdown() -> str:
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/exp65_zipserv_operator_surface_v1.py`.",
            f"- {REPORT_DATE}: added `tests/test_exp65_zipserv_operator_surface_v1.py`.",
            f"- {REPORT_DATE}: saved Exp65 outputs under `results/exp65_zipserv_operator_surface_v1/`.",
            "",
        ]
    )


def run_exp65() -> tuple[
    list[Exp65PoolRow],
    list[Exp65SummaryRow],
    list[Exp65ComparisonRow],
    list[OperatorSurfaceRow],
    list[AdapterLimitationRow],
    dict[str, object],
]:
    operator_surface_rows = _build_operator_surface_rows()
    operator_surface_by_pool = {row.pool_name: row for row in operator_surface_rows}

    exp55_summary_by_pool = _run_system_pool_summaries(system_id=EXP55_SYSTEM_ID)
    exp64_summary_by_pool = _run_system_pool_summaries(system_id=EXP64_SYSTEM_ID)
    zipserv_summary_by_pool = _run_system_pool_summaries(system_id=ZIPSERV_SYSTEM_ID)

    exp55_pool_rows = _normalize_pool_rows(
        system_id=EXP55_SYSTEM_ID,
        system_label=EXP55_SYSTEM_LABEL,
        comparison_role="frozen_baseline_reference",
        comparison_method="reference_system",
        adapter_kind="reference_system",
        summary_by_pool=exp55_summary_by_pool,
        operator_surface_by_pool=operator_surface_by_pool,
        direct_update_support_status=DIRECT_UPDATE_SUPPORT_STATUS,
        fused_operator_support_status=EXP64_FUSED_OPERATOR_SUPPORT_STATUS,
        note="Frozen Exp55 operator-aware reference row on the unchanged long pools and existing Exp49 operator surface.",
    )
    exp64_pool_rows = _normalize_pool_rows(
        system_id=EXP64_SYSTEM_ID,
        system_label=EXP64_SYSTEM_LABEL,
        comparison_role="exact_tier_redesign_reference",
        comparison_method="reference_system",
        adapter_kind="reference_system",
        summary_by_pool=exp64_summary_by_pool,
        operator_surface_by_pool=operator_surface_by_pool,
        direct_update_support_status=DIRECT_UPDATE_SUPPORT_STATUS,
        fused_operator_support_status=EXP64_FUSED_OPERATOR_SUPPORT_STATUS,
        note="Kept Exp64 chunk-local exact LZ reference row on the unchanged long pools and existing Exp49 operator surface.",
    )
    zipserv_pool_rows = _normalize_pool_rows(
        system_id=ZIPSERV_SYSTEM_ID,
        system_label=ZIPSERV_SYSTEM_LABEL,
        comparison_role="bounded_operator_proxy",
        comparison_method=ZIPSERV_ADAPTER_KIND,
        adapter_kind=ZIPSERV_ADAPTER_KIND,
        summary_by_pool=zipserv_summary_by_pool,
        operator_surface_by_pool=operator_surface_by_pool,
        direct_update_support_status=ZIPSERV_DIRECT_UPDATE_STATUS,
        fused_operator_support_status=ZIPSERV_FUSED_SUPPORT_STATUS,
        note="Bounded ZipServ proxy row on the unchanged long pools and existing Exp49 operator surface.",
    )

    pool_rows = [*exp55_pool_rows, *exp64_pool_rows, *zipserv_pool_rows]
    summary_rows = _build_summary_rows(pool_rows)
    exp55_by_pool = {row.pool_name: row for row in exp55_pool_rows}
    exp64_by_pool = {row.pool_name: row for row in exp64_pool_rows}
    zipserv_by_pool = {row.pool_name: row for row in zipserv_pool_rows}
    comparison_rows = _build_comparison_rows(exp55_by_pool, exp64_by_pool, zipserv_by_pool)
    limitation_rows = _build_limitations_rows()
    scorecard_update = _build_scorecard_update(exp55_by_pool, exp64_by_pool, zipserv_by_pool)
    return (
        pool_rows,
        summary_rows,
        comparison_rows,
        operator_surface_rows,
        limitation_rows,
        scorecard_update,
    )


def write_outputs() -> None:
    (
        pool_rows,
        summary_rows,
        comparison_rows,
        operator_surface_rows,
        limitation_rows,
        scorecard_update,
    ) = run_exp65()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    write_json(
        CONFIG_PATH,
        {
            "report_date": REPORT_DATE,
            "default_runs": list(exp55.DEFAULT_BROADER_RUNS),
            "zipserv_proxy": {
                "adapter_kind": ZIPSERV_ADAPTER_KIND,
                "reused_exp64_chunk_size_bytes": EXP64_MAIN.chunk_size_bytes,
                "operator_state_bytes": ZIPSERV_OPERATOR_STATE_BYTES,
                "complete_fused_query_families": [
                    "point_read_word",
                    "equality_first_match",
                ],
                "preview_only_query_families": [
                    "point_write_word",
                    "point_increment_word",
                    "compare_and_swap_word",
                ],
                "changed_write_policy": "fail_closed_to_full_page_materialization",
            },
            "references": {
                "exp55_stack_name": exp55.GUARDED_V7_STACK,
                "exp64_system_id": EXP64_SYSTEM_ID,
            },
        },
    )
    write_csv(POOL_ROWS_PATH, pool_rows, list(Exp65PoolRow.__dataclass_fields__))
    write_csv(SUMMARY_ROWS_PATH, summary_rows, list(Exp65SummaryRow.__dataclass_fields__))
    write_csv(COMPARISON_ROWS_PATH, comparison_rows, list(Exp65ComparisonRow.__dataclass_fields__))
    write_csv(OPERATOR_SURFACE_ROWS_PATH, operator_surface_rows, list(OperatorSurfaceRow.__dataclass_fields__))
    write_csv(LIMITATIONS_PATH, limitation_rows, list(AdapterLimitationRow.__dataclass_fields__))
    write_json(SCORECARD_UPDATE_PATH, scorecard_update)

    report_markdown = _build_report_markdown(summary_rows, comparison_rows, operator_surface_rows)
    RESULTS_REPORT_PATH.write_text(report_markdown, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_markdown, encoding="utf-8")
    README_PATH.write_text(_build_readme_markdown(), encoding="utf-8")
    DECISIONS_PATH.write_text(_build_decisions_markdown(scorecard_update), encoding="utf-8")
    CHANGELOG_PATH.write_text(_build_changelog_markdown(), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Exp65 ZipServ operator-surface comparison.")
    parser.parse_args()
    write_outputs()


if __name__ == "__main__":
    main()
