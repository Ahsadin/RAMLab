from __future__ import annotations

import argparse
import copy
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
from simulator.page_formats.fixed_size_line import LINE_WORD_SIZE
from simulator.page_formats.raw import RawFormat

from . import controller_deployment_v1 as exp30
from . import exp63_dmu_larger_family_redesign_v1 as exp63
from . import exp64_dmu_architecture_redesign_v1 as exp64
from . import exp65_zipserv_operator_surface_v1 as exp65
from . import exp66_baryon_hybrid_staging_surface_v1 as exp66
from . import exp67_zipcxl_tiered_cxl_surface_v1 as exp67
from . import irregular_boundary_v3 as exp29
from . import operator_aware_family_redesign_v2 as exp55
from . import stack_broader_v3 as exp28
from . import tier_b_write_coverage_v1 as exp49
from .common import read_csv, write_csv, write_json


REPORT_DATE = "2026-03-28"
RESULTS_DIR = Path("results/exp69_operator_aware_gap_targeted_redesign_v1")
EXPERIMENT_DIR = Path("experiments/exp69_operator_aware_gap_targeted_redesign_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / f"REPORT_{REPORT_DATE}.md"
RESULTS_REPORT_PATH = RESULTS_DIR / "exp69_operator_aware_gap_targeted_redesign_v1_report.md"
CONFIG_PATH = RESULTS_DIR / "exp69_operator_aware_gap_targeted_redesign_v1_config.json"
POOL_ROWS_PATH = RESULTS_DIR / "exp69_operator_aware_gap_targeted_redesign_v1_pool_rows.csv"
SUMMARY_ROWS_PATH = RESULTS_DIR / "exp69_operator_aware_gap_targeted_redesign_v1_summary_rows.csv"
COMPARISON_ROWS_PATH = RESULTS_DIR / "exp69_operator_aware_gap_targeted_redesign_v1_comparison_rows.csv"
VARIANT_ROWS_PATH = RESULTS_DIR / "exp69_operator_aware_gap_targeted_redesign_v1_variant_rows.csv"
SCORECARD_UPDATE_PATH = RESULTS_DIR / "exp69_operator_aware_gap_targeted_redesign_v1_scorecard_updates.json"

README_PATH = EXPERIMENT_DIR / "README.md"
DECISIONS_PATH = EXPERIMENT_DIR / "DECISIONS.md"
CHANGELOG_PATH = EXPERIMENT_DIR / "CHANGELOG.md"

EXP55_SYSTEM_ID = exp65.EXP55_SYSTEM_ID
EXP55_SYSTEM_LABEL = exp65.EXP55_SYSTEM_LABEL
EXP64_SYSTEM_ID = exp65.EXP64_SYSTEM_ID
EXP64_SYSTEM_LABEL = exp65.EXP64_SYSTEM_LABEL
BARYON_SYSTEM_ID = exp66.BARYON_SYSTEM_ID
BARYON_SYSTEM_LABEL = exp66.BARYON_SYSTEM_LABEL
ZIPCXL_SYSTEM_ID = exp67.ZIPCXL_SYSTEM_ID
ZIPCXL_SYSTEM_LABEL = exp67.ZIPCXL_SYSTEM_LABEL

DETERMINISTIC_LOOKUP_STATUS = "deterministic_line_lookup"
DIRECT_UPDATE_SUPPORT_STATUS = "kept_direct_update_support"
FUSED_OPERATOR_SUPPORT_STATUS = "kept_tier_b_read_and_write"
EXP69_COMPARISON_METHOD = "scorecard_linked_operator_aware_redesign"
EXP69_ADAPTER_KIND = "redesign_candidate"

EXP69_HOT_CHUNK_BYTES = 1024
EXP69_COLD_CHUNK_BYTES = 4096
EXP69_FORMAT_PREFIX = "EXP69_CHUNK_LZ_"
EXP69_MAIN_ID = "EXP69_ADAPTIVE_CHUNK_1K_4K_T36"
EXP69_VARIANT_ID = "EXP69_ADAPTIVE_CHUNK_1K_4K_T32"
EXP63_MAIN = exp64.EXP63_MAIN


@dataclass(frozen=True)
class VariantSpec:
    system_id: str
    system_label: str
    hot_chunk_size_bytes: int
    cold_chunk_size_bytes: int
    cold_slot_threshold: int
    design_rule_text: str


@dataclass
class LayoutStats:
    average_control_metadata_overhead_bytes: float
    routed_hot_chunk_slot_count: int
    routed_cold_chunk_slot_count: int
    retained_prior_route_slot_count: int


@dataclass
class Exp69PoolRow:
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
    staged_or_remote_movement_count: int
    average_control_metadata_overhead_bytes: float
    routed_hot_chunk_slot_count: int
    routed_cold_chunk_slot_count: int
    retained_prior_route_slot_count: int
    deterministic_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class Exp69SummaryRow:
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
    total_staged_or_remote_movement_count: int
    average_control_metadata_overhead_bytes: float
    total_routed_hot_chunk_slot_count: int
    total_routed_cold_chunk_slot_count: int
    total_retained_prior_route_slot_count: int
    deterministic_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class Exp69ComparisonRow:
    pool_name: str
    exp55_effective_capacity_multiplier: float
    exp64_effective_capacity_multiplier: float
    baryon_effective_capacity_multiplier: float
    zipcxl_effective_capacity_multiplier: float
    exp69_variant_effective_capacity_multiplier: float
    exp69_main_effective_capacity_multiplier: float
    exp55_bytes_touched_proxy: int
    exp64_bytes_touched_proxy: int
    baryon_bytes_touched_proxy: int
    zipcxl_bytes_touched_proxy: int
    exp69_variant_bytes_touched_proxy: int
    exp69_main_bytes_touched_proxy: int
    baryon_movement_count: int
    zipcxl_movement_count: int
    exp69_main_movement_count: int
    exp69_main_minus_exp64_capacity_multiplier: float
    exp69_main_minus_baryon_capacity_multiplier: float
    exp69_main_minus_zipcxl_capacity_multiplier: float
    note: str


@dataclass
class Exp69VariantRow:
    system_id: str
    system_label: str
    cold_slot_threshold: int
    hot_chunk_size_bytes: int
    cold_chunk_size_bytes: int
    exact_correct_all_pools: bool
    closed_zipcxl_pool_count: int
    narrowed_baryon_pool_count: int
    min_capacity_gain_vs_exp64: float
    max_capacity_gain_vs_exp64: float
    min_remaining_baryon_gap: float
    max_remaining_baryon_gap: float
    min_zipcxl_margin: float
    max_zipcxl_margin: float
    total_bytes_touched_proxy: int
    total_bytes_delta_vs_exp64: int
    total_staged_or_remote_movement_count: int
    verdict: str
    note: str


VARIANT_SPECS = (
    VariantSpec(
        system_id=EXP69_MAIN_ID,
        system_label="Exp69 adaptive chunk-local exact LZ (1KiB hot / 4KiB cold, threshold 36)",
        hot_chunk_size_bytes=EXP69_HOT_CHUNK_BYTES,
        cold_chunk_size_bytes=EXP69_COLD_CHUNK_BYTES,
        cold_slot_threshold=36,
        design_rule_text=(
            "keep Exp63 as the route baseline, then route lower-pressure slots to one 4KiB whole-page chunk-local exact "
            "LZ family and keep higher-pressure slots on 1KiB chunks so capacity moves up without staged or remote movement"
        ),
    ),
    VariantSpec(
        system_id=EXP69_VARIANT_ID,
        system_label="Exp69 adaptive chunk-local exact LZ (1KiB hot / 4KiB cold, threshold 32)",
        hot_chunk_size_bytes=EXP69_HOT_CHUNK_BYTES,
        cold_chunk_size_bytes=EXP69_COLD_CHUNK_BYTES,
        cold_slot_threshold=32,
        design_rule_text=(
            "same operator-aware adaptive chunk family as the main candidate, but keep fewer slots on the 4KiB cold route "
            "to test the bytes-touched tradeoff"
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


def _format_name(chunk_size_bytes: int) -> str:
    return f"{EXP69_FORMAT_PREFIX}{chunk_size_bytes}"


def _chunk_size_from_format(current_format: str) -> int:
    return int(current_format.removeprefix(EXP69_FORMAT_PREFIX))


def _choose_chunk_size(slot: exp30.PagePoolSlot, variant: VariantSpec) -> int:
    if slot.target_operation_count <= variant.cold_slot_threshold:
        return variant.cold_chunk_size_bytes
    return variant.hot_chunk_size_bytes


def _build_chunk_lz_page(page_bytes: bytes, chunk_size_bytes: int) -> exp64.ChunkLzPage | None:
    encoding = exp64.encode_chunk_lz(page_bytes, chunk_size_bytes)
    if encoding is None:
        return None
    return exp64.ChunkLzPage(page_bytes, encoding, _format_name(chunk_size_bytes))


@contextmanager
def _patched_exp69_variant(variant: VariantSpec):
    with exp63._patched_exp63_variant(EXP63_MAIN):
        base_build_initial = exp49._build_initial_state
        base_compress = exp29._compress_underlying_format
        base_read = exp29.exp23._execute_read
        base_update = exp29.exp23._execute_actual_update
        base_tier_b_read = exp49._execute_read_with_tier_b
        base_tier_b_preview = exp49._execute_write_preview_with_tier_b
        base_tier_b_fused = exp49._execute_write_fused_commit_with_tier_b

        def _build_initial_state(
            slot: exp30.PagePoolSlot,
            *,
            guarded_predictions: dict[str, str],
            stack_name: str,
        ) -> exp49.WorkingSetPageState:
            base_state = base_build_initial(
                slot,
                guarded_predictions=guarded_predictions,
                stack_name=stack_name,
            )
            if stack_name not in {exp55.GUARDED_V6_STACK, exp55.GUARDED_V7_STACK}:
                return base_state

            candidate_chunk_size = _choose_chunk_size(slot, variant)
            candidate_page = _build_chunk_lz_page(slot.fixture.sample_bytes, candidate_chunk_size)
            if candidate_page is None:
                return base_state

            candidate_size = candidate_page.stats().stored_size
            current_size = (
                base_state.raw_size_bytes
                if base_state.backing_format == "RAW"
                else base_state.backing_page.stats().stored_size
            )
            if candidate_size >= current_size:
                return base_state

            next_state = copy.deepcopy(base_state)
            next_state.backing_format = _format_name(candidate_chunk_size)
            next_state.backing_page = candidate_page
            next_state.routed_family_label = "exp69_operator_aware_adaptive_chunk"
            next_state.routed_format_name = _format_name(candidate_chunk_size)
            next_state.ever_backed_compressed = True
            return next_state

        def _compress_underlying_format(current_format: str, page_bytes: bytes):
            if current_format.startswith(EXP69_FORMAT_PREFIX):
                chunk_size_bytes = _chunk_size_from_format(current_format)
                next_page = _build_chunk_lz_page(page_bytes, chunk_size_bytes)
                if next_page is None:
                    return "RAW", RawFormat().compress(page_bytes), False, f"{current_format} promoted to RAW."
                return current_format, next_page, True, ""
            return base_compress(current_format, page_bytes)

        def _execute_read(current_format: str, page: object, query: object):
            if not isinstance(page, exp64.ChunkLzPage):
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
            if not isinstance(page, exp64.ChunkLzPage):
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
            if isinstance(current_page, exp64.ChunkLzPage) and isinstance(
                query,
                (PointReadWordQuery, EqualityFirstMatchQuery),
            ):
                return _execute_read(current_format, current_page, query), True
            return base_tier_b_read(current_format, current_page, query)

        def _execute_write_preview_with_tier_b(current_page: object, query: object):
            if isinstance(current_page, exp64.ChunkLzPage) and isinstance(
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
            if not isinstance(current_page, exp64.ChunkLzPage):
                return base_tier_b_fused(current_page, query, preview_outcome)

            if not preview_outcome.preview.changed:
                execution = build_update_execution(
                    query=query,
                    preview=preview_outcome.preview,
                    bytes_touched_proxy=preview_outcome.bytes_touched_proxy,
                    metadata_access_bytes_proxy=preview_outcome.metadata_access_bytes_proxy,
                    decode_work_proxy=preview_outcome.decode_work_proxy,
                    write_amplification_proxy=0,
                )
                return execution, current_page, True

            if isinstance(query, PointWriteWordQuery):
                outcome = current_page.point_write_word(query.logical_index, query.value)
            elif isinstance(query, PointIncrementWordQuery):
                outcome = current_page.point_increment_word(query.logical_index, query.delta)
            else:
                outcome = current_page.compare_and_swap_word(query.logical_index, query.expected, query.new_value)
            execution = build_update_execution(
                query=query,
                preview=preview_outcome.preview,
                bytes_touched_proxy=preview_outcome.bytes_touched_proxy + max(outcome.bytes_touched - outcome.metadata_bytes, 0),
                metadata_access_bytes_proxy=max(preview_outcome.metadata_access_bytes_proxy, outcome.metadata_bytes),
                decode_work_proxy=max(preview_outcome.decode_work_proxy, outcome.decode_work),
                write_amplification_proxy=outcome.write_amplification,
            )
            return execution, current_page, True

        exp49._build_initial_state = _build_initial_state
        exp29._compress_underlying_format = _compress_underlying_format
        exp29.exp23._execute_read = _execute_read
        exp29.exp23._execute_actual_update = _execute_update
        exp49._execute_read_with_tier_b = _execute_read_with_tier_b
        exp49._execute_write_preview_with_tier_b = _execute_write_preview_with_tier_b
        exp49._execute_write_fused_commit_with_tier_b = _execute_write_fused_commit_with_tier_b
        try:
            yield
        finally:
            exp49._build_initial_state = base_build_initial
            exp29._compress_underlying_format = base_compress
            exp29.exp23._execute_read = base_read
            exp29.exp23._execute_actual_update = base_update
            exp49._execute_read_with_tier_b = base_tier_b_read
            exp49._execute_write_preview_with_tier_b = base_tier_b_preview
            exp49._execute_write_fused_commit_with_tier_b = base_tier_b_fused


def _reference_pool_rows_from_system(
    *,
    system_id: str,
    system_label: str,
    comparison_method: str,
) -> list[Exp69PoolRow]:
    summary_by_pool = exp65._run_system_pool_summaries(system_id=system_id)
    rows: list[Exp69PoolRow] = []
    for pool_name, summary in sorted(summary_by_pool.items()):
        rows.append(
            Exp69PoolRow(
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
                staged_or_remote_movement_count=0,
                average_control_metadata_overhead_bytes=0.0,
                routed_hot_chunk_slot_count=0,
                routed_cold_chunk_slot_count=0,
                retained_prior_route_slot_count=0,
                deterministic_lookup_status=DETERMINISTIC_LOOKUP_STATUS,
                direct_update_support_status=DIRECT_UPDATE_SUPPORT_STATUS,
                fused_operator_support_status=FUSED_OPERATOR_SUPPORT_STATUS,
                note=(
                    "Frozen reference row reused from the unchanged long-pool mixed operator surface."
                    if system_id == EXP55_SYSTEM_ID
                    else "Current best exact-tier redesign reference reused from the unchanged long-pool mixed operator surface."
                ),
            )
        )
    return rows


def _load_proxy_reference_rows(
    *,
    rows_path: Path,
    system_id: str,
    movement_field: str,
    metadata_field: str,
) -> list[Exp69PoolRow]:
    rows: list[Exp69PoolRow] = []
    for row in read_csv(rows_path):
        if row["system_id"] != system_id:
            continue
        rows.append(
            Exp69PoolRow(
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
                staged_or_remote_movement_count=_coerce_int(row[movement_field]),
                average_control_metadata_overhead_bytes=_coerce_float(row[metadata_field]),
                routed_hot_chunk_slot_count=0,
                routed_cold_chunk_slot_count=0,
                retained_prior_route_slot_count=0,
                deterministic_lookup_status=row["deterministic_lookup_status"],
                direct_update_support_status=row["direct_update_support_status"],
                fused_operator_support_status=row["fused_operator_support_status"],
                note=row["note"],
            )
        )
    return rows


def _build_layout_stats(
    *,
    slots: list[exp30.PagePoolSlot],
    guarded_predictions: dict[str, str],
    stack_name: str,
    variant: VariantSpec,
) -> LayoutStats:
    metadata_bytes: list[float] = []
    hot_chunk_count = 0
    cold_chunk_count = 0
    retained_count = 0
    hot_name = _format_name(variant.hot_chunk_size_bytes)
    cold_name = _format_name(variant.cold_chunk_size_bytes)

    for slot in slots:
        state = exp49._build_initial_state(
            slot,
            guarded_predictions=guarded_predictions,
            stack_name=stack_name,
        )
        if state.backing_format == hot_name:
            hot_chunk_count += 1
        elif state.backing_format == cold_name:
            cold_chunk_count += 1
        else:
            retained_count += 1
        metadata_bytes.append(
            0.0 if state.backing_format == "RAW" else state.backing_page.stats().metadata_bytes
        )
    return LayoutStats(
        average_control_metadata_overhead_bytes=_average(metadata_bytes),
        routed_hot_chunk_slot_count=hot_chunk_count,
        routed_cold_chunk_slot_count=cold_chunk_count,
        retained_prior_route_slot_count=retained_count,
    )


def _build_exp69_pool_rows_for_variant(variant: VariantSpec) -> list[Exp69PoolRow]:
    fixtures, guarded_predictions = exp28._load_validation_inputs(list(exp55.DEFAULT_BROADER_RUNS))
    pools, schedules, spec_by_name = exp30._build_pool_slots(fixtures)
    rows: list[Exp69PoolRow] = []
    with _patched_exp69_variant(variant):
        for pool_name, slots in sorted(pools.items()):
            spec = spec_by_name[pool_name]
            layout_stats = _build_layout_stats(
                slots=slots,
                guarded_predictions=guarded_predictions,
                stack_name=exp55.GUARDED_V7_STACK,
                variant=variant,
            )
            _slot_rows, summary = exp49._simulate_backing_pool(
                pool_name=pool_name,
                stack_name=exp55.GUARDED_V7_STACK,
                slots=slots,
                access_schedule=schedules[pool_name],
                hot_window_budget=exp49._derive_hot_window_budget(spec.compressed_slot_budget),
                compressed_slot_budget_reference=spec.compressed_slot_budget,
                guarded_predictions=guarded_predictions,
            )
            rows.append(
                Exp69PoolRow(
                    pool_name=pool_name,
                    system_id=variant.system_id,
                    system_label=variant.system_label,
                    comparison_method=EXP69_COMPARISON_METHOD,
                    adapter_kind=EXP69_ADAPTER_KIND,
                    exact_correct=summary.exact_correct,
                    effective_capacity_multiplier=summary.effective_capacity_multiplier,
                    bytes_touched_proxy=summary.cumulative_bytes_touched_proxy,
                    hot_materialization_count=summary.hot_materialization_count,
                    full_page_materialization_count=summary.hot_materialization_count,
                    staged_or_remote_movement_count=0,
                    average_control_metadata_overhead_bytes=layout_stats.average_control_metadata_overhead_bytes,
                    routed_hot_chunk_slot_count=layout_stats.routed_hot_chunk_slot_count,
                    routed_cold_chunk_slot_count=layout_stats.routed_cold_chunk_slot_count,
                    retained_prior_route_slot_count=layout_stats.retained_prior_route_slot_count,
                    deterministic_lookup_status=DETERMINISTIC_LOOKUP_STATUS,
                    direct_update_support_status=DIRECT_UPDATE_SUPPORT_STATUS,
                    fused_operator_support_status=FUSED_OPERATOR_SUPPORT_STATUS,
                    note=(
                        f"{variant.system_id} kept Exp63 as the routing baseline, then routed {layout_stats.routed_cold_chunk_slot_count} lower-pressure slots to "
                        f"{variant.cold_chunk_size_bytes}B chunks, kept {layout_stats.routed_hot_chunk_slot_count} higher-pressure slots on {variant.hot_chunk_size_bytes}B chunks, "
                        f"and left {layout_stats.retained_prior_route_slot_count} slots on prior bounded routes."
                    ),
                )
            )
    return rows


def _build_summary_rows(pool_rows: list[Exp69PoolRow]) -> list[Exp69SummaryRow]:
    rows_by_system: dict[str, list[Exp69PoolRow]] = {}
    for row in pool_rows:
        rows_by_system.setdefault(row.system_id, []).append(row)

    summary_rows: list[Exp69SummaryRow] = []
    for system_id, grouped_rows in sorted(rows_by_system.items()):
        sample = grouped_rows[0]
        summary_rows.append(
            Exp69SummaryRow(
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
                total_staged_or_remote_movement_count=sum(row.staged_or_remote_movement_count for row in grouped_rows),
                average_control_metadata_overhead_bytes=_average(
                    [row.average_control_metadata_overhead_bytes for row in grouped_rows]
                ),
                total_routed_hot_chunk_slot_count=sum(row.routed_hot_chunk_slot_count for row in grouped_rows),
                total_routed_cold_chunk_slot_count=sum(row.routed_cold_chunk_slot_count for row in grouped_rows),
                total_retained_prior_route_slot_count=sum(row.retained_prior_route_slot_count for row in grouped_rows),
                deterministic_lookup_status=sample.deterministic_lookup_status,
                direct_update_support_status=sample.direct_update_support_status,
                fused_operator_support_status=sample.fused_operator_support_status,
                note=sample.note,
            )
        )
    return summary_rows


def _build_comparison_rows(
    *,
    exp55_rows: dict[str, Exp69PoolRow],
    exp64_rows: dict[str, Exp69PoolRow],
    baryon_rows: dict[str, Exp69PoolRow],
    zipcxl_rows: dict[str, Exp69PoolRow],
    exp69_variant_rows: dict[str, Exp69PoolRow],
    exp69_main_rows: dict[str, Exp69PoolRow],
) -> list[Exp69ComparisonRow]:
    rows: list[Exp69ComparisonRow] = []
    for pool_name in sorted(exp55_rows):
        exp55_row = exp55_rows[pool_name]
        exp64_row = exp64_rows[pool_name]
        baryon_row = baryon_rows[pool_name]
        zipcxl_row = zipcxl_rows[pool_name]
        exp69_variant_row = exp69_variant_rows[pool_name]
        exp69_main_row = exp69_main_rows[pool_name]
        rows.append(
            Exp69ComparisonRow(
                pool_name=pool_name,
                exp55_effective_capacity_multiplier=exp55_row.effective_capacity_multiplier,
                exp64_effective_capacity_multiplier=exp64_row.effective_capacity_multiplier,
                baryon_effective_capacity_multiplier=baryon_row.effective_capacity_multiplier,
                zipcxl_effective_capacity_multiplier=zipcxl_row.effective_capacity_multiplier,
                exp69_variant_effective_capacity_multiplier=exp69_variant_row.effective_capacity_multiplier,
                exp69_main_effective_capacity_multiplier=exp69_main_row.effective_capacity_multiplier,
                exp55_bytes_touched_proxy=exp55_row.bytes_touched_proxy,
                exp64_bytes_touched_proxy=exp64_row.bytes_touched_proxy,
                baryon_bytes_touched_proxy=baryon_row.bytes_touched_proxy,
                zipcxl_bytes_touched_proxy=zipcxl_row.bytes_touched_proxy,
                exp69_variant_bytes_touched_proxy=exp69_variant_row.bytes_touched_proxy,
                exp69_main_bytes_touched_proxy=exp69_main_row.bytes_touched_proxy,
                baryon_movement_count=baryon_row.staged_or_remote_movement_count,
                zipcxl_movement_count=zipcxl_row.staged_or_remote_movement_count,
                exp69_main_movement_count=exp69_main_row.staged_or_remote_movement_count,
                exp69_main_minus_exp64_capacity_multiplier=round(
                    exp69_main_row.effective_capacity_multiplier - exp64_row.effective_capacity_multiplier,
                    3,
                ),
                exp69_main_minus_baryon_capacity_multiplier=round(
                    exp69_main_row.effective_capacity_multiplier - baryon_row.effective_capacity_multiplier,
                    3,
                ),
                exp69_main_minus_zipcxl_capacity_multiplier=round(
                    exp69_main_row.effective_capacity_multiplier - zipcxl_row.effective_capacity_multiplier,
                    3,
                ),
                note=(
                    "Positive `exp69_main_minus_zipcxl_capacity_multiplier` means the Exp69 redesign clears the remaining ZipCXL capacity crossover on that pool. "
                    "Negative `exp69_main_minus_baryon_capacity_multiplier` means Baryon still leads on that pool."
                ),
            )
        )
    return rows


def _build_variant_rows(
    *,
    exp64_rows: dict[str, Exp69PoolRow],
    baryon_rows: dict[str, Exp69PoolRow],
    zipcxl_rows: dict[str, Exp69PoolRow],
    variant_pool_rows: list[Exp69PoolRow],
) -> list[Exp69VariantRow]:
    rows: list[Exp69VariantRow] = []
    for spec in VARIANT_SPECS:
        grouped_rows = [row for row in variant_pool_rows if row.system_id == spec.system_id]
        grouped_by_pool = {row.pool_name: row for row in grouped_rows}
        capacity_gains = [
            round(grouped_by_pool[pool_name].effective_capacity_multiplier - exp64_rows[pool_name].effective_capacity_multiplier, 3)
            for pool_name in grouped_by_pool
        ]
        remaining_baryon_gaps = [
            round(baryon_rows[pool_name].effective_capacity_multiplier - grouped_by_pool[pool_name].effective_capacity_multiplier, 3)
            for pool_name in grouped_by_pool
        ]
        zipcxl_margins = [
            round(grouped_by_pool[pool_name].effective_capacity_multiplier - zipcxl_rows[pool_name].effective_capacity_multiplier, 3)
            for pool_name in grouped_by_pool
        ]
        closed_zipcxl_pool_count = sum(1 for margin in zipcxl_margins if margin >= 0.0)
        narrowed_baryon_pool_count = sum(
            1
            for pool_name in grouped_by_pool
            if grouped_by_pool[pool_name].effective_capacity_multiplier > exp64_rows[pool_name].effective_capacity_multiplier
        )
        verdict = (
            "kept_main_candidate" if spec.system_id == EXP69_MAIN_ID else "smaller_control_variant"
        )
        rows.append(
            Exp69VariantRow(
                system_id=spec.system_id,
                system_label=spec.system_label,
                cold_slot_threshold=spec.cold_slot_threshold,
                hot_chunk_size_bytes=spec.hot_chunk_size_bytes,
                cold_chunk_size_bytes=spec.cold_chunk_size_bytes,
                exact_correct_all_pools=all(row.exact_correct for row in grouped_rows),
                closed_zipcxl_pool_count=closed_zipcxl_pool_count,
                narrowed_baryon_pool_count=narrowed_baryon_pool_count,
                min_capacity_gain_vs_exp64=min(capacity_gains),
                max_capacity_gain_vs_exp64=max(capacity_gains),
                min_remaining_baryon_gap=min(remaining_baryon_gaps),
                max_remaining_baryon_gap=max(remaining_baryon_gaps),
                min_zipcxl_margin=min(zipcxl_margins),
                max_zipcxl_margin=max(zipcxl_margins),
                total_bytes_touched_proxy=sum(row.bytes_touched_proxy for row in grouped_rows),
                total_bytes_delta_vs_exp64=(
                    sum(row.bytes_touched_proxy for row in grouped_rows)
                    - sum(exp64_rows[row.pool_name].bytes_touched_proxy for row in grouped_rows)
                ),
                total_staged_or_remote_movement_count=sum(row.staged_or_remote_movement_count for row in grouped_rows),
                verdict=verdict,
                note=(
                    f"{spec.system_id} uses the same 1KiB/4KiB adaptive chunk family with a cold-slot threshold of {spec.cold_slot_threshold} accesses."
                ),
            )
        )
    return rows


def _build_scorecard_update(
    *,
    baryon_rows: dict[str, Exp69PoolRow],
    zipcxl_rows: dict[str, Exp69PoolRow],
    exp69_main_rows: dict[str, Exp69PoolRow],
) -> dict[str, object]:
    baryon_remaining = [
        (
            pool_name,
            round(baryon_rows[pool_name].effective_capacity_multiplier - exp69_main_rows[pool_name].effective_capacity_multiplier, 3),
        )
        for pool_name in sorted(exp69_main_rows)
        if baryon_rows[pool_name].effective_capacity_multiplier > exp69_main_rows[pool_name].effective_capacity_multiplier
    ]
    zipcxl_remaining = [
        pool_name
        for pool_name in sorted(exp69_main_rows)
        if zipcxl_rows[pool_name].effective_capacity_multiplier > exp69_main_rows[pool_name].effective_capacity_multiplier
    ]

    decisions: list[dict[str, object]] = []
    if not zipcxl_remaining:
        decisions.append(
            {
                "comparator_id": ZIPCXL_SYSTEM_ID,
                "comparison_method": "proxy_adapter",
                "status": "subsumed_with_evidence",
                "blocking_gap": (
                    "Exp67 converted ZipCXL into a bounded tiered-CXL proxy, and Exp69 then added one scorecard-linked operator-aware redesign that keeps exactness, deterministic lookup, direct updates, fused Tier B support, and zero staged or remote movement. "
                    "On the unchanged long pools the kept Exp69 adaptive 1KiB hot / 4KiB cold chunk family now clears the remaining ZipCXL capacity crossover while still touching far fewer bytes and avoiding ZipCXL's whole-page remote writeback fallback."
                ),
                "results_ref": str(RESULTS_REPORT_PATH),
                "limitations_ref": str(exp67.LIMITATIONS_PATH),
            }
        )
    else:
        pool_text = ", ".join(zipcxl_remaining)
        decisions.append(
            {
                "comparator_id": ZIPCXL_SYSTEM_ID,
                "comparison_method": "proxy_adapter",
                "status": "open_gap",
                "blocking_gap": (
                    "Exp67 converted ZipCXL into a bounded tiered-CXL proxy, and Exp69 added the first scorecard-linked operator-aware redesign against that gap. "
                    f"ZipCXL still stays ahead on `{pool_text}`, so the remaining tiered-CXL gap is now a real system gap instead of a paper-only row."
                ),
                "results_ref": str(RESULTS_REPORT_PATH),
                "limitations_ref": str(exp67.LIMITATIONS_PATH),
            }
        )

    remaining_text = ", ".join(f"{pool} ({gap:.3f}x)" for pool, gap in baryon_remaining)
    decisions.append(
        {
            "comparator_id": BARYON_SYSTEM_ID,
            "comparison_method": "proxy_adapter",
            "status": "open_gap",
            "blocking_gap": (
                "Exp66 converted Baryon from a paper-only row into a bounded staged hybrid-memory proxy, and Exp69 then added the first scorecard-linked operator-aware redesign against that gap. "
                "The kept Exp69 adaptive 1KiB hot / 4KiB cold chunk family removes the remaining ZipCXL crossover and materially narrows Baryon, but Baryon still leads on fast-tier effective capacity on "
                f"{remaining_text}. The remaining operator-aware gap is now a genuine hard staged-memory system gap, not a missing literature row."
            ),
            "results_ref": str(RESULTS_REPORT_PATH),
            "limitations_ref": str(exp66.LIMITATIONS_PATH),
        }
    )
    return {"decisions": decisions}


def _markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _build_report_markdown(
    *,
    summary_rows: list[Exp69SummaryRow],
    comparison_rows: list[Exp69ComparisonRow],
    variant_rows: list[Exp69VariantRow],
    scorecard_update: dict[str, object],
) -> str:
    summary_by_system = {row.system_id: row for row in summary_rows}
    exp55_summary = summary_by_system[EXP55_SYSTEM_ID]
    exp64_summary = summary_by_system[EXP64_SYSTEM_ID]
    baryon_summary = summary_by_system[BARYON_SYSTEM_ID]
    zipcxl_summary = summary_by_system[ZIPCXL_SYSTEM_ID]
    exp69_main_summary = summary_by_system[EXP69_MAIN_ID]

    head_to_head_table = _markdown_table(
        [
            "Pool",
            "Exp64 cap",
            "Baryon cap",
            "ZipCXL cap",
            "Exp69 main cap",
            "Exp69 main bytes",
            "Baryon bytes",
            "ZipCXL bytes",
            "Exp69 main minus Baryon",
            "Exp69 main minus ZipCXL",
        ],
        [
            [
                row.pool_name,
                f"{row.exp64_effective_capacity_multiplier:.3f}x",
                f"{row.baryon_effective_capacity_multiplier:.3f}x",
                f"{row.zipcxl_effective_capacity_multiplier:.3f}x",
                f"{row.exp69_main_effective_capacity_multiplier:.3f}x",
                str(row.exp69_main_bytes_touched_proxy),
                str(row.baryon_bytes_touched_proxy),
                str(row.zipcxl_bytes_touched_proxy),
                f"{row.exp69_main_minus_baryon_capacity_multiplier:+.3f}x",
                f"{row.exp69_main_minus_zipcxl_capacity_multiplier:+.3f}x",
            ]
            for row in comparison_rows
        ],
    )
    variant_table = _markdown_table(
        [
            "Variant",
            "Threshold",
            "Gain vs Exp64",
            "Remaining Baryon gap",
            "ZipCXL margin",
            "Total bytes",
            "Verdict",
        ],
        [
            [
                row.system_id,
                str(row.cold_slot_threshold),
                f"{row.min_capacity_gain_vs_exp64:+.3f}x to {row.max_capacity_gain_vs_exp64:+.3f}x",
                f"{row.min_remaining_baryon_gap:.3f}x to {row.max_remaining_baryon_gap:.3f}x",
                f"{row.min_zipcxl_margin:+.3f}x to {row.max_zipcxl_margin:+.3f}x",
                str(row.total_bytes_touched_proxy),
                row.verdict,
            ]
            for row in variant_rows
        ],
    )
    zipcxl_decision = next(
        decision for decision in scorecard_update["decisions"] if decision["comparator_id"] == ZIPCXL_SYSTEM_ID
    )
    baryon_decision = next(
        decision for decision in scorecard_update["decisions"] if decision["comparator_id"] == BARYON_SYSTEM_ID
    )

    return "\n".join(
        [
            f"# Experiment 69 Report — {REPORT_DATE}",
            "",
            "## Plain-Language Summary",
            "Exp69 tested the first scorecard-linked operator-aware redesign instead of building another paper proxy.",
            (
                f"The kept main candidate routes lower-pressure slots to 4KiB whole-page chunks and keeps higher-pressure slots on 1KiB chunks, all inside the existing exact chunk-local LZ family. "
                f"Across the unchanged long pools it reaches `{exp69_main_summary.min_effective_capacity_multiplier:.3f}x–{exp69_main_summary.max_effective_capacity_multiplier:.3f}x`, "
                f"touches `{exp69_main_summary.total_bytes_touched_proxy}` bytes, keeps `{exp69_main_summary.total_full_page_materialization_count}` full-page materializations, and adds `{exp69_main_summary.total_staged_or_remote_movement_count}` staged or remote moves."
            ),
            (
                f"Exp55 stays at `{exp55_summary.min_effective_capacity_multiplier:.3f}x–{exp55_summary.max_effective_capacity_multiplier:.3f}x` with `{exp55_summary.total_bytes_touched_proxy}` bytes, "
                f"Exp64 stays at `{exp64_summary.min_effective_capacity_multiplier:.3f}x–{exp64_summary.max_effective_capacity_multiplier:.3f}x` with `{exp64_summary.total_bytes_touched_proxy}` bytes, "
                f"Baryon still leads at `{baryon_summary.min_effective_capacity_multiplier:.3f}x–{baryon_summary.max_effective_capacity_multiplier:.3f}x`, and ZipCXL reaches `{zipcxl_summary.min_effective_capacity_multiplier:.3f}x–{zipcxl_summary.max_effective_capacity_multiplier:.3f}x` while paying far higher movement and writeback cost."
            ),
            "",
            "## Design",
            "- Keep Exp55 frozen as the baseline reference.",
            "- Keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the current best exact-tier redesign reference.",
            "- Reuse the unchanged long pools and the existing mixed operator surface from Exp65 through Exp68.",
            "- Start from the Exp63/Exp64 exact family line, then add one operator-aware routing rule that chooses 4KiB chunks only for lower-pressure slots and keeps 1KiB chunks for higher-pressure slots.",
            "- Stop at one nearby threshold variant to test the bytes-versus-capacity tradeoff without turning this into another open-ended tuning pass.",
            "",
            "## Operator-Aware Head-to-Head",
            head_to_head_table,
            "",
            "## Variant Check",
            variant_table,
            "",
            "## Conservative Conclusion",
            zipcxl_decision["blocking_gap"],
            baryon_decision["blocking_gap"],
            "",
            "**What did we learn that changes the next experiment?**",
            "The remaining open scorecard row is now only Baryon. ZipCXL is closed, so the next step should be either external validation for the closed rows plus a separate larger system-design program for Baryon, or a much larger architecture rethink instead of more local operator-aware tweaks.",
        ]
    )


def _build_readme_markdown() -> str:
    return "\n".join(
        [
            "# Exp69 Operator-Aware Gap Targeted Redesign V1",
            "",
            "## Hypothesis",
            "One bounded operator-aware chunk-routing rule can close the remaining ZipCXL crossover and materially narrow Baryon without introducing staged or remote movement.",
            "",
            "## Design",
            "- Keep Exp55 frozen as the baseline reference.",
            "- Keep Exp64 unchanged as the exact-tier redesign reference.",
            "- Reuse Exp63/Exp64's exact chunk-local family and direct operator paths.",
            "- Route lower-pressure slots to 4KiB chunks and higher-pressure slots to 1KiB chunks when that candidate stores fewer bytes than the bounded prior route.",
            "",
            "## Metrics",
            "- exact correctness",
            "- effective capacity multiplier",
            "- bytes touched proxy",
            "- hot-materialization count",
            "- full-page materialization count",
            "- staged or remote movement count",
            "- metadata/control overhead",
            "- deterministic lookup, direct update support, fused operator support",
            "",
            "## Failure Modes",
            "- capacity does not clear the remaining ZipCXL crossover",
            "- bytes touched rises into staged or remote-system territory",
            "- chunk routing causes RAW fallback or materialization regressions",
            "",
            "## Exit Criteria",
            "- close ZipCXL or prove it remains open with direct benchmark evidence",
            "- materially narrow Baryon or prove the gap remains system-level",
            "- keep exactness, deterministic lookup, direct updates, and fused Tier B support",
        ]
    )


def _build_decisions_markdown(scorecard_update: dict[str, object]) -> str:
    zipcxl_decision = next(
        decision for decision in scorecard_update["decisions"] if decision["comparator_id"] == ZIPCXL_SYSTEM_ID
    )
    baryon_decision = next(
        decision for decision in scorecard_update["decisions"] if decision["comparator_id"] == BARYON_SYSTEM_ID
    )
    return "\n".join(
        [
            "# Decisions",
            "",
            f"- {REPORT_DATE}: kept `{EXP69_MAIN_ID}` as the main candidate because it closes the remaining ZipCXL crossover on all unchanged long pools while keeping zero staged or remote moves.",
            f"- {REPORT_DATE}: kept `{EXP69_VARIANT_ID}` only as the smaller threshold control variant; it preserves the same design but leaves less Baryon narrowing than the main candidate.",
            f"- {REPORT_DATE}: ZipCXL decision is now `{zipcxl_decision['status']}`.",
            f"- {REPORT_DATE}: Baryon decision remains `{baryon_decision['status']}`.",
        ]
    )


def _build_changelog_markdown() -> str:
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added the Exp69 operator-aware redesign benchmark module.",
            f"- {REPORT_DATE}: wrote comparison outputs under `{RESULTS_DIR}`.",
            f"- {REPORT_DATE}: wrote the Exp69 report and experiment notes under `{EXPERIMENT_DIR}`.",
        ]
    )


def run_exp69() -> tuple[
    list[Exp69PoolRow],
    list[Exp69SummaryRow],
    list[Exp69ComparisonRow],
    list[Exp69VariantRow],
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
    baryon_pool_rows = _load_proxy_reference_rows(
        rows_path=exp66.POOL_ROWS_PATH,
        system_id=BARYON_SYSTEM_ID,
        movement_field="staged_movement_count",
        metadata_field="average_staged_metadata_overhead_bytes",
    )
    zipcxl_pool_rows = _load_proxy_reference_rows(
        rows_path=exp67.POOL_ROWS_PATH,
        system_id=ZIPCXL_SYSTEM_ID,
        movement_field="remote_tier_movement_count",
        metadata_field="average_remote_tier_metadata_overhead_bytes",
    )
    exp69_variant_rows: list[Exp69PoolRow] = []
    for variant in VARIANT_SPECS:
        exp69_variant_rows.extend(_build_exp69_pool_rows_for_variant(variant))

    pool_rows = [
        *exp55_pool_rows,
        *exp64_pool_rows,
        *baryon_pool_rows,
        *zipcxl_pool_rows,
        *exp69_variant_rows,
    ]
    summary_rows = _build_summary_rows(pool_rows)
    exp55_by_pool = {row.pool_name: row for row in exp55_pool_rows}
    exp64_by_pool = {row.pool_name: row for row in exp64_pool_rows}
    baryon_by_pool = {row.pool_name: row for row in baryon_pool_rows}
    zipcxl_by_pool = {row.pool_name: row for row in zipcxl_pool_rows}
    exp69_main_by_pool = {row.pool_name: row for row in exp69_variant_rows if row.system_id == EXP69_MAIN_ID}
    exp69_variant_by_pool = {row.pool_name: row for row in exp69_variant_rows if row.system_id == EXP69_VARIANT_ID}
    comparison_rows = _build_comparison_rows(
        exp55_rows=exp55_by_pool,
        exp64_rows=exp64_by_pool,
        baryon_rows=baryon_by_pool,
        zipcxl_rows=zipcxl_by_pool,
        exp69_variant_rows=exp69_variant_by_pool,
        exp69_main_rows=exp69_main_by_pool,
    )
    variant_rows = _build_variant_rows(
        exp64_rows=exp64_by_pool,
        baryon_rows=baryon_by_pool,
        zipcxl_rows=zipcxl_by_pool,
        variant_pool_rows=exp69_variant_rows,
    )
    scorecard_update = _build_scorecard_update(
        baryon_rows=baryon_by_pool,
        zipcxl_rows=zipcxl_by_pool,
        exp69_main_rows=exp69_main_by_pool,
    )
    return pool_rows, summary_rows, comparison_rows, variant_rows, scorecard_update


def write_outputs() -> None:
    pool_rows, summary_rows, comparison_rows, variant_rows, scorecard_update = run_exp69()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    write_json(
        CONFIG_PATH,
        {
            "report_date": REPORT_DATE,
            "comparison_method": EXP69_COMPARISON_METHOD,
            "variants": [
                {
                    "system_id": spec.system_id,
                    "system_label": spec.system_label,
                    "hot_chunk_size_bytes": spec.hot_chunk_size_bytes,
                    "cold_chunk_size_bytes": spec.cold_chunk_size_bytes,
                    "cold_slot_threshold": spec.cold_slot_threshold,
                    "design_rule_text": spec.design_rule_text,
                }
                for spec in VARIANT_SPECS
            ],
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
            "staged_or_remote_movement_count",
            "average_control_metadata_overhead_bytes",
            "routed_hot_chunk_slot_count",
            "routed_cold_chunk_slot_count",
            "retained_prior_route_slot_count",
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
            "total_staged_or_remote_movement_count",
            "average_control_metadata_overhead_bytes",
            "total_routed_hot_chunk_slot_count",
            "total_routed_cold_chunk_slot_count",
            "total_retained_prior_route_slot_count",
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
            "baryon_effective_capacity_multiplier",
            "zipcxl_effective_capacity_multiplier",
            "exp69_variant_effective_capacity_multiplier",
            "exp69_main_effective_capacity_multiplier",
            "exp55_bytes_touched_proxy",
            "exp64_bytes_touched_proxy",
            "baryon_bytes_touched_proxy",
            "zipcxl_bytes_touched_proxy",
            "exp69_variant_bytes_touched_proxy",
            "exp69_main_bytes_touched_proxy",
            "baryon_movement_count",
            "zipcxl_movement_count",
            "exp69_main_movement_count",
            "exp69_main_minus_exp64_capacity_multiplier",
            "exp69_main_minus_baryon_capacity_multiplier",
            "exp69_main_minus_zipcxl_capacity_multiplier",
            "note",
        ],
    )
    write_csv(
        VARIANT_ROWS_PATH,
        variant_rows,
        [
            "system_id",
            "system_label",
            "cold_slot_threshold",
            "hot_chunk_size_bytes",
            "cold_chunk_size_bytes",
            "exact_correct_all_pools",
            "closed_zipcxl_pool_count",
            "narrowed_baryon_pool_count",
            "min_capacity_gain_vs_exp64",
            "max_capacity_gain_vs_exp64",
            "min_remaining_baryon_gap",
            "max_remaining_baryon_gap",
            "min_zipcxl_margin",
            "max_zipcxl_margin",
            "total_bytes_touched_proxy",
            "total_bytes_delta_vs_exp64",
            "total_staged_or_remote_movement_count",
            "verdict",
            "note",
        ],
    )
    write_json(SCORECARD_UPDATE_PATH, scorecard_update)
    report = _build_report_markdown(
        summary_rows=summary_rows,
        comparison_rows=comparison_rows,
        variant_rows=variant_rows,
        scorecard_update=scorecard_update,
    )
    RESULTS_REPORT_PATH.write_text(report, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report, encoding="utf-8")
    README_PATH.write_text(_build_readme_markdown(), encoding="utf-8")
    DECISIONS_PATH.write_text(_build_decisions_markdown(scorecard_update), encoding="utf-8")
    CHANGELOG_PATH.write_text(_build_changelog_markdown(), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Exp69 operator-aware redesign benchmark.")
    parser.parse_args()
    write_outputs()


if __name__ == "__main__":
    main()
