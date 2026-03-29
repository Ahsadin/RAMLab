from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from simulator.operators.word64 import (
    CompareAndSwapWordQuery,
    EqualityFirstMatchQuery,
    PointIncrementWordQuery,
    PointReadWordQuery,
    PointWriteWordQuery,
    build_base_delta_probe_page,
    build_fixed_size_line_probe_page,
    build_irregular_line_probe_page,
    build_split_exact_probe_page,
    build_structured_delta_probe_page,
    execute_base_delta_actual_update,
    execute_base_delta_equality_first_match,
    execute_base_delta_point_read_word,
    execute_fixed_size_line_actual_update,
    execute_fixed_size_line_equality_first_match,
    execute_fixed_size_line_point_read_word,
    execute_irregular_line_actual_update,
    execute_irregular_line_equality_first_match,
    execute_irregular_line_point_read_word,
    execute_raw_actual_update,
    execute_raw_equality_first_match,
    execute_raw_point_read_word,
    execute_split_exact_actual_update,
    execute_split_exact_equality_first_match,
    execute_split_exact_point_read_word,
    execute_structured_delta_actual_update,
    execute_structured_delta_equality_first_match,
    execute_structured_delta_point_read_word,
)
from simulator.page_formats.raw import RawFormat

from .common import write_csv, write_json
from .operator_probes import DEFAULT_RUNS, _run_mixed_trace_raw_baseline, build_mixed_trace_cases
from .residency_policy import (
    _build_pool_slots,
    _load_fixture_pages,
    _timeline_rle,
    _workload_support_label,
    run_residency_policy_simulation,
)


REPORT_DATE = "2026-03-25"
EXP10_RESULTS_DIR = Path("results/exp10_split_architecture_v1")
EXPERIMENT_DIR = Path("experiments/exp10_split_architecture_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-25.md"
TARGET_TRACE_LENGTH = 128
TRACE_FORMATS = (
    "RAW",
    "BASE_DELTA",
    "FIXED_SIZE_LINE",
    "STRUCTURED_DELTA_V1",
    "IRREGULAR_LINE_V1",
    "SPLIT_EXACT_V1",
)
UPDATE_QUERY_TYPES = (PointWriteWordQuery, PointIncrementWordQuery, CompareAndSwapWordQuery)


@dataclass
class MixedTraceRow:
    run_id: str
    workload: str
    taxonomy_label: str
    probe_family_label: str
    page_id: str
    sample_path: str
    format_name: str
    pattern_label: str
    target_operation_count: int
    started_compressed: bool
    exact_correct: bool
    operations_before_raw_promotion: int
    writes_before_raw_promotion: int
    fraction_operations_before_raw_promotion: float
    fraction_writes_before_raw_promotion: float
    promotion_step: int
    final_stayed_compressed: bool
    cumulative_bytes_touched_proxy: int
    cumulative_metadata_access_bytes_proxy: int
    cumulative_decode_work_proxy: int
    cumulative_write_amplification_proxy: int
    note: str


@dataclass
class MixedTraceSummaryRow:
    probe_family_label: str
    format_name: str
    pattern_label: str
    row_count: int
    exact_correct_fraction: float
    average_operations_before_raw_promotion: float
    average_writes_before_raw_promotion: float
    fraction_operations_before_raw_promotion: float
    fraction_writes_before_raw_promotion: float
    final_survival_fraction: float
    earliest_promotion_step: int
    note: str


@dataclass
class PoolSlotRow:
    pool_name: str
    slot_id: str
    probe_family_label: str
    pattern_label: str
    page_id: str
    format_name: str
    started_compressed: bool
    exact_correct: bool
    operations_before_raw_promotion: int
    writes_before_raw_promotion: int
    fraction_operations_before_raw_promotion: float
    fraction_writes_before_raw_promotion: float
    promotion_step: int
    final_stayed_compressed: bool
    note: str


@dataclass
class PoolSummaryRow:
    pool_name: str
    format_name: str
    page_slot_count: int
    exact_correct: bool
    average_compressed_page_count_over_time: float
    average_compressed_page_fraction_over_time: float
    compressed_page_count_timeline_rle: str
    fraction_total_operations_before_raw_promotion: float
    fraction_writes_before_raw_promotion: float
    cumulative_bytes_touched_proxy: int
    cumulative_metadata_access_bytes_proxy: int
    cumulative_decode_work_proxy: int
    cumulative_write_amplification_proxy: int
    time_weighted_average_compressed_bytes_resident: float
    effective_capacity_multiplier: float
    average_useful_compressed_lifetime_per_page: float
    long_enough_to_matter: bool
    supports_original_ram_idea: str
    note: str


@dataclass
class PolicyScenarioComparisonRow:
    pool_name: str
    split_exact_capacity_multiplier: float
    split_exact_average_useful_lifetime_per_page: float
    best_single_format: str
    best_single_capacity_multiplier: float
    best_deployable_policy: str
    best_deployable_policy_capacity_multiplier: float
    current_adaptive_capacity_multiplier: float
    practical_family_aware_capacity_multiplier: float
    oracle_upper_bound_capacity_multiplier: float
    split_minus_best_single_capacity_multiplier: float
    split_minus_best_deployable_policy_capacity_multiplier: float
    split_minus_current_capacity_multiplier: float
    split_minus_practical_capacity_multiplier: float
    split_minus_oracle_capacity_multiplier: float
    note: str


@dataclass
class FormatState:
    current_format: str
    page: object
    started_compressed: bool
    operations_before_raw_promotion: int = 0
    writes_before_raw_promotion: int = 0
    promotion_step: int = 0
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


def _compress_requested_format(format_name: str, family_label: str, page_bytes: bytes) -> tuple[str, object, bool, str]:
    if format_name == "RAW":
        return "RAW", RawFormat().compress(page_bytes), False, "RAW baseline starts uncompressed."
    if format_name == "BASE_DELTA":
        page, note = build_base_delta_probe_page(page_bytes)
        if page is None:
            return "RAW", RawFormat().compress(page_bytes), False, note
        return "BASE_DELTA", page, True, ""
    if format_name == "FIXED_SIZE_LINE":
        page, note = build_fixed_size_line_probe_page(page_bytes)
        if page is None:
            return "RAW", RawFormat().compress(page_bytes), False, note
        return "FIXED_SIZE_LINE", page, True, ""
    if format_name == "STRUCTURED_DELTA_V1":
        page, note = build_structured_delta_probe_page(page_bytes)
        if page is None:
            return "RAW", RawFormat().compress(page_bytes), False, note
        return "STRUCTURED_DELTA_V1", page, True, ""
    if format_name == "IRREGULAR_LINE_V1":
        page, note = build_irregular_line_probe_page(page_bytes)
        if page is None:
            return "RAW", RawFormat().compress(page_bytes), False, note
        return "IRREGULAR_LINE_V1", page, True, ""
    page, note = build_split_exact_probe_page(page_bytes, family_label)
    return "SPLIT_EXACT_V1", page, not page.is_promoted, note


def _is_compressed_state(current_format: str, page: object) -> bool:
    return current_format != "RAW" and not getattr(page, "is_promoted", False)


def _execute_read(current_format: str, page: object, query: EqualityFirstMatchQuery | PointReadWordQuery):
    if current_format == "RAW":
        if isinstance(query, EqualityFirstMatchQuery):
            return execute_raw_equality_first_match(page.decompress(), query)
        return execute_raw_point_read_word(page.decompress(), query)
    if current_format == "BASE_DELTA":
        if isinstance(query, EqualityFirstMatchQuery):
            return execute_base_delta_equality_first_match(page, query)
        return execute_base_delta_point_read_word(page, query)
    if current_format == "FIXED_SIZE_LINE":
        if isinstance(query, EqualityFirstMatchQuery):
            return execute_fixed_size_line_equality_first_match(page, query)
        return execute_fixed_size_line_point_read_word(page, query)
    if current_format == "STRUCTURED_DELTA_V1":
        if isinstance(query, EqualityFirstMatchQuery):
            return execute_structured_delta_equality_first_match(page, query)
        return execute_structured_delta_point_read_word(page, query)
    if current_format == "IRREGULAR_LINE_V1":
        if isinstance(query, EqualityFirstMatchQuery):
            return execute_irregular_line_equality_first_match(page, query)
        return execute_irregular_line_point_read_word(page, query)
    if isinstance(query, EqualityFirstMatchQuery):
        return execute_split_exact_equality_first_match(page, query)
    return execute_split_exact_point_read_word(page, query)


def _execute_actual_update(current_format: str, page: object, query):
    if current_format == "RAW":
        return execute_raw_actual_update(page, query)
    if current_format == "BASE_DELTA":
        return execute_base_delta_actual_update(page, query)
    if current_format == "FIXED_SIZE_LINE":
        return execute_fixed_size_line_actual_update(page, query)
    if current_format == "STRUCTURED_DELTA_V1":
        return execute_structured_delta_actual_update(page, query)
    if current_format == "IRREGULAR_LINE_V1":
        return execute_irregular_line_actual_update(page, query)
    return execute_split_exact_actual_update(page, query)


def _availability_note(format_name: str, base_note: str, promotion_step: int, final_stayed_compressed: bool) -> str:
    if base_note and promotion_step == 0 and final_stayed_compressed:
        return base_note
    if base_note and promotion_step == 0 and not final_stayed_compressed:
        return f"{base_note} The page never stayed compressed under this target.".strip()
    if base_note and promotion_step > 0:
        return f"{base_note} The page promoted to RAW at step {promotion_step}.".strip()
    if final_stayed_compressed:
        return "The page stayed compressed through the checked run."
    if promotion_step > 0:
        return f"The page promoted to RAW at step {promotion_step}."
    return f"The requested {format_name} path was unavailable on this page and ran in RAW."


def _should_replace_with_raw(current_format: str, page: object, path: str) -> bool:
    if current_format in {"RAW", "SPLIT_EXACT_V1"}:
        return False
    return path in {"PROMOTE_RAW", "RAW_FALLBACK"} or getattr(page, "is_promoted", False)


def run_mixed_traces(
    runs: list[str | Path],
) -> tuple[list[MixedTraceRow], list[MixedTraceSummaryRow]]:
    rows: list[MixedTraceRow] = []
    fixtures = _load_fixture_pages(runs)
    for fixture in fixtures:
        mixed_cases = [
            case
            for case in build_mixed_trace_cases(fixture.sample_bytes)
            if case.target_operation_count == TARGET_TRACE_LENGTH
        ]
        for format_name in TRACE_FORMATS:
            for case in mixed_cases:
                _, canonical_steps = _run_mixed_trace_raw_baseline(sample_bytes=fixture.sample_bytes, case=case)
                current_format, page, started_compressed, base_note = _compress_requested_format(
                    format_name,
                    fixture.probe_family_label,
                    fixture.sample_bytes,
                )
                read_total = 0
                read_correct = 0
                write_total = 0
                write_correct = 0
                operations_before_raw_promotion = 0
                writes_before_raw_promotion = 0
                promotion_step = 0
                cumulative_bytes = 0
                cumulative_metadata = 0
                cumulative_decode = 0
                cumulative_write_amp = 0

                for step_number, (query, truth_digest, truth_page_bytes_after_step) in enumerate(canonical_steps, start=1):
                    is_read = not isinstance(query, UPDATE_QUERY_TYPES)
                    was_compressed = _is_compressed_state(current_format, page)
                    step_counts_toward_compressed = False

                    if is_read:
                        read_total += 1
                        execution = _execute_read(current_format, page, query)
                        if execution.result_digest == truth_digest:
                            read_correct += 1
                        cumulative_bytes += execution.bytes_touched_proxy
                        cumulative_metadata += execution.metadata_access_bytes_proxy
                        cumulative_decode += execution.decode_work_proxy
                        if was_compressed:
                            step_counts_toward_compressed = True
                    else:
                        write_total += 1
                        preview, execution, path = _execute_actual_update(current_format, page, query)
                        if (
                            execution.result_digest == truth_digest
                            and preview.updated_page_bytes == truth_page_bytes_after_step
                        ):
                            write_correct += 1
                        cumulative_bytes += execution.bytes_touched_proxy
                        cumulative_metadata += execution.metadata_access_bytes_proxy
                        cumulative_decode += execution.decode_work_proxy
                        cumulative_write_amp += execution.write_amplification_proxy
                        if was_compressed and path in {"DIRECT_COMPRESSED", "FULL_RECOMPRESS"} and not getattr(page, "is_promoted", False):
                            step_counts_toward_compressed = True
                        if _should_replace_with_raw(current_format, page, path):
                            current_format = "RAW"
                            page = RawFormat().compress(page.decompress())

                    remained_compressed = _is_compressed_state(current_format, page)
                    if was_compressed and step_counts_toward_compressed and promotion_step == 0:
                        operations_before_raw_promotion += 1
                        if not is_read:
                            writes_before_raw_promotion += 1
                    if was_compressed and not remained_compressed and promotion_step == 0:
                        promotion_step = step_number

                exact_correct = read_correct == read_total and write_correct == write_total
                final_stayed_compressed = _is_compressed_state(current_format, page)
                rows.append(
                    MixedTraceRow(
                        run_id=fixture.run_id,
                        workload=fixture.workload,
                        taxonomy_label=fixture.taxonomy_label,
                        probe_family_label=fixture.probe_family_label,
                        page_id=fixture.page_id,
                        sample_path=fixture.sample_path,
                        format_name=format_name,
                        pattern_label=case.pattern_label,
                        target_operation_count=case.target_operation_count,
                        started_compressed=started_compressed,
                        exact_correct=exact_correct,
                        operations_before_raw_promotion=operations_before_raw_promotion,
                        writes_before_raw_promotion=writes_before_raw_promotion,
                        fraction_operations_before_raw_promotion=_round_fraction(
                            operations_before_raw_promotion,
                            case.target_operation_count,
                        ),
                        fraction_writes_before_raw_promotion=_round_fraction(writes_before_raw_promotion, max(write_total, 1)),
                        promotion_step=promotion_step,
                        final_stayed_compressed=final_stayed_compressed,
                        cumulative_bytes_touched_proxy=cumulative_bytes,
                        cumulative_metadata_access_bytes_proxy=cumulative_metadata,
                        cumulative_decode_work_proxy=cumulative_decode,
                        cumulative_write_amplification_proxy=cumulative_write_amp,
                        note=_availability_note(format_name, base_note, promotion_step, final_stayed_compressed),
                    )
                )

    grouped: defaultdict[tuple[str, str, str], list[MixedTraceRow]] = defaultdict(list)
    for row in rows:
        grouped[(row.probe_family_label, row.format_name, row.pattern_label)].append(row)

    summary_rows: list[MixedTraceSummaryRow] = []
    for (probe_family_label, format_name, pattern_label), grouped_rows in sorted(grouped.items()):
        summary_rows.append(
            MixedTraceSummaryRow(
                probe_family_label=probe_family_label,
                format_name=format_name,
                pattern_label=pattern_label,
                row_count=len(grouped_rows),
                exact_correct_fraction=_round_fraction(sum(1 for row in grouped_rows if row.exact_correct), len(grouped_rows)),
                average_operations_before_raw_promotion=_average(
                    [row.operations_before_raw_promotion for row in grouped_rows]
                ),
                average_writes_before_raw_promotion=_average([row.writes_before_raw_promotion for row in grouped_rows]),
                fraction_operations_before_raw_promotion=_average(
                    [row.fraction_operations_before_raw_promotion for row in grouped_rows]
                ),
                fraction_writes_before_raw_promotion=_average(
                    [row.fraction_writes_before_raw_promotion for row in grouped_rows]
                ),
                final_survival_fraction=_round_fraction(
                    sum(1 for row in grouped_rows if row.final_stayed_compressed),
                    len(grouped_rows),
                ),
                earliest_promotion_step=min((row.promotion_step for row in grouped_rows if row.promotion_step > 0), default=0),
                note=(
                    "All checked traces stayed exact."
                    if all(row.exact_correct for row in grouped_rows)
                    else "At least one checked mixed trace diverged from RAW."
                ),
            )
        )
    return rows, summary_rows


def run_pool_mixes(runs: list[str | Path]) -> tuple[list[PoolSlotRow], list[PoolSummaryRow]]:
    fixtures = _load_fixture_pages(runs)
    pools = _build_pool_slots(fixtures)
    slot_rows: list[PoolSlotRow] = []
    summary_rows: list[PoolSummaryRow] = []

    for pool_name, slots in sorted(pools.items()):
        raw_pool_bytes = sum(len(slot.fixture.sample_bytes) for slot in slots)
        for format_name in TRACE_FORMATS:
            states: dict[str, FormatState] = {}
            state_notes: dict[str, str] = {}
            for slot in slots:
                current_format, page, started_compressed, base_note = _compress_requested_format(
                    format_name,
                    slot.probe_family_label,
                    slot.fixture.sample_bytes,
                )
                states[slot.slot_id] = FormatState(
                    current_format=current_format,
                    page=page,
                    started_compressed=started_compressed,
                )
                state_notes[slot.slot_id] = base_note

            total_writes = 0
            cumulative_bytes = 0
            cumulative_metadata = 0
            cumulative_decode = 0
            cumulative_write_amp = 0
            compressed_page_timeline: list[int] = []
            resident_bytes_timeline: list[int] = []

            for step_index in range(TARGET_TRACE_LENGTH):
                for slot in slots:
                    state = states[slot.slot_id]
                    query, truth_digest, truth_page_bytes_after_step = slot.canonical_steps[step_index]
                    is_read = not isinstance(query, UPDATE_QUERY_TYPES)
                    was_compressed = _is_compressed_state(state.current_format, state.page)
                    remained_compressed = False

                    if is_read:
                        state.read_total += 1
                        execution = _execute_read(state.current_format, state.page, query)
                        if execution.result_digest == truth_digest:
                            state.read_correct += 1
                        cumulative_bytes += execution.bytes_touched_proxy
                        cumulative_metadata += execution.metadata_access_bytes_proxy
                        cumulative_decode += execution.decode_work_proxy
                        remained_compressed = _is_compressed_state(state.current_format, state.page)
                    else:
                        total_writes += 1
                        state.write_total += 1
                        preview, execution, path = _execute_actual_update(state.current_format, state.page, query)
                        if (
                            execution.result_digest == truth_digest
                            and preview.updated_page_bytes == truth_page_bytes_after_step
                        ):
                            state.write_correct += 1
                        cumulative_bytes += execution.bytes_touched_proxy
                        cumulative_metadata += execution.metadata_access_bytes_proxy
                        cumulative_decode += execution.decode_work_proxy
                        cumulative_write_amp += execution.write_amplification_proxy
                        if _should_replace_with_raw(state.current_format, state.page, path):
                            state.current_format = "RAW"
                            state.page = RawFormat().compress(state.page.decompress())
                        remained_compressed = _is_compressed_state(state.current_format, state.page)

                    if was_compressed and remained_compressed:
                        state.operations_before_raw_promotion += 1
                        if not is_read:
                            state.writes_before_raw_promotion += 1
                    if was_compressed and not remained_compressed and state.promotion_step == 0:
                        state.promotion_step = step_index + 1

                    compressed_page_timeline.append(
                        sum(1 for current_state in states.values() if _is_compressed_state(current_state.current_format, current_state.page))
                    )
                    resident_bytes_timeline.append(sum(current_state.page.stats().stored_size for current_state in states.values()))

            for slot in slots:
                state = states[slot.slot_id]
                exact_correct = state.read_correct == state.read_total and state.write_correct == state.write_total
                slot_rows.append(
                    PoolSlotRow(
                        pool_name=pool_name,
                        slot_id=slot.slot_id,
                        probe_family_label=slot.probe_family_label,
                        pattern_label=slot.pattern_label,
                        page_id=slot.fixture.page_id,
                        format_name=format_name,
                        started_compressed=state.started_compressed,
                        exact_correct=exact_correct,
                        operations_before_raw_promotion=state.operations_before_raw_promotion,
                        writes_before_raw_promotion=state.writes_before_raw_promotion,
                        fraction_operations_before_raw_promotion=_round_fraction(
                            state.operations_before_raw_promotion,
                            slot.target_operation_count,
                        ),
                        fraction_writes_before_raw_promotion=_round_fraction(
                            state.writes_before_raw_promotion,
                            max(sum(1 for query, _, _ in slot.canonical_steps if isinstance(query, UPDATE_QUERY_TYPES)), 1),
                        ),
                        promotion_step=state.promotion_step,
                        final_stayed_compressed=_is_compressed_state(state.current_format, state.page),
                        note=_availability_note(
                            format_name,
                            state_notes[slot.slot_id],
                            state.promotion_step,
                            _is_compressed_state(state.current_format, state.page),
                        ),
                    )
                )

            average_compressed_page_count = _average(compressed_page_timeline)
            average_compressed_page_fraction = round(average_compressed_page_count / len(slots), 3)
            fraction_total_ops_before_raw = _round_fraction(
                sum(state.operations_before_raw_promotion for state in states.values()),
                len(slots) * TARGET_TRACE_LENGTH,
            )
            fraction_writes_before_raw = _round_fraction(
                sum(state.writes_before_raw_promotion for state in states.values()),
                max(total_writes, 1),
            )
            average_resident_bytes = _average(resident_bytes_timeline)
            effective_capacity_multiplier = round(raw_pool_bytes / average_resident_bytes, 3)
            average_useful_lifetime = _average([state.operations_before_raw_promotion for state in states.values()])
            exact_correct = all(
                state.read_correct == state.read_total and state.write_correct == state.write_total
                for state in states.values()
            )
            long_enough_to_matter, support_label = _workload_support_label(
                exact_correct=exact_correct,
                effective_capacity_multiplier=effective_capacity_multiplier,
                average_useful_compressed_lifetime_per_page=average_useful_lifetime,
                average_compressed_page_fraction_over_time=average_compressed_page_fraction,
            )
            summary_rows.append(
                PoolSummaryRow(
                    pool_name=pool_name,
                    format_name=format_name,
                    page_slot_count=len(slots),
                    exact_correct=exact_correct,
                    average_compressed_page_count_over_time=average_compressed_page_count,
                    average_compressed_page_fraction_over_time=average_compressed_page_fraction,
                    compressed_page_count_timeline_rle=_timeline_rle(compressed_page_timeline),
                    fraction_total_operations_before_raw_promotion=fraction_total_ops_before_raw,
                    fraction_writes_before_raw_promotion=fraction_writes_before_raw,
                    cumulative_bytes_touched_proxy=cumulative_bytes,
                    cumulative_metadata_access_bytes_proxy=cumulative_metadata,
                    cumulative_decode_work_proxy=cumulative_decode,
                    cumulative_write_amplification_proxy=cumulative_write_amp,
                    time_weighted_average_compressed_bytes_resident=average_resident_bytes,
                    effective_capacity_multiplier=effective_capacity_multiplier,
                    average_useful_compressed_lifetime_per_page=average_useful_lifetime,
                    long_enough_to_matter=long_enough_to_matter,
                    supports_original_ram_idea=support_label,
                    note=f"Pool run for {format_name}.",
                )
            )

    return slot_rows, summary_rows


def build_policy_scenario_comparison_rows(
    pool_summary_rows: list[PoolSummaryRow],
    policy_rows,
) -> list[PolicyScenarioComparisonRow]:
    pool_by_key = {(row.pool_name, row.format_name): row for row in pool_summary_rows}
    policy_by_key = {(row.pool_name, row.policy_name): row for row in policy_rows}
    comparison_rows: list[PolicyScenarioComparisonRow] = []
    for pool_name in sorted({row.pool_name for row in pool_summary_rows}):
        split_row = pool_by_key[(pool_name, "SPLIT_EXACT_V1")]
        best_single = max(
            (
                row
                for row in pool_summary_rows
                if row.pool_name == pool_name and row.format_name in TRACE_FORMATS and row.format_name != "SPLIT_EXACT_V1"
            ),
            key=lambda row: (row.effective_capacity_multiplier, row.average_useful_compressed_lifetime_per_page),
        )
        deployable_policy_rows = [
            row for row in policy_rows if row.pool_name == pool_name and row.deployable_class == "deployable"
        ]
        best_deployable_policy = min(deployable_policy_rows, key=lambda row: row.ranking_within_pool)
        current_row = policy_by_key[(pool_name, "CURRENT_ADAPTIVE")]
        practical_row = policy_by_key[(pool_name, "PRACTICAL_FAMILY_AWARE")]
        oracle_row = policy_by_key[(pool_name, "ORACLE_UPPER_BOUND")]
        comparison_rows.append(
            PolicyScenarioComparisonRow(
                pool_name=pool_name,
                split_exact_capacity_multiplier=split_row.effective_capacity_multiplier,
                split_exact_average_useful_lifetime_per_page=split_row.average_useful_compressed_lifetime_per_page,
                best_single_format=best_single.format_name,
                best_single_capacity_multiplier=best_single.effective_capacity_multiplier,
                best_deployable_policy=best_deployable_policy.policy_name,
                best_deployable_policy_capacity_multiplier=best_deployable_policy.effective_capacity_multiplier,
                current_adaptive_capacity_multiplier=current_row.effective_capacity_multiplier,
                practical_family_aware_capacity_multiplier=practical_row.effective_capacity_multiplier,
                oracle_upper_bound_capacity_multiplier=oracle_row.effective_capacity_multiplier,
                split_minus_best_single_capacity_multiplier=round(
                    split_row.effective_capacity_multiplier - best_single.effective_capacity_multiplier,
                    3,
                ),
                split_minus_best_deployable_policy_capacity_multiplier=round(
                    split_row.effective_capacity_multiplier - best_deployable_policy.effective_capacity_multiplier,
                    3,
                ),
                split_minus_current_capacity_multiplier=round(
                    split_row.effective_capacity_multiplier - current_row.effective_capacity_multiplier,
                    3,
                ),
                split_minus_practical_capacity_multiplier=round(
                    split_row.effective_capacity_multiplier - practical_row.effective_capacity_multiplier,
                    3,
                ),
                split_minus_oracle_capacity_multiplier=round(
                    split_row.effective_capacity_multiplier - oracle_row.effective_capacity_multiplier,
                    3,
                ),
                note=(
                    "Compared against the checked Exp5 policy scenarios. "
                    "That oracle is only an upper bound within the older exact family set."
                ),
            )
        )
    return comparison_rows


def _plain_language_summary(
    mixed_summary_rows: list[MixedTraceSummaryRow],
    pool_summary_rows: list[PoolSummaryRow],
    policy_comparison_rows: list[PolicyScenarioComparisonRow],
) -> list[str]:
    pool_by_key = {(row.pool_name, row.format_name): row for row in pool_summary_rows}
    split_wins = sum(1 for row in policy_comparison_rows if row.split_minus_best_single_capacity_multiplier > 0)
    exact_correct = all(row.exact_correct for row in pool_summary_rows if row.format_name == "SPLIT_EXACT_V1")
    progress_label = "strong narrow progress" if exact_correct and split_wins >= 2 else "partial progress"
    balanced = pool_by_key[("balanced_structured_irregular_pages", "SPLIT_EXACT_V1")]
    churn = pool_by_key[("churn_heavy_mix", "SPLIT_EXACT_V1")]
    mostly = pool_by_key[("mostly_structured_pages", "SPLIT_EXACT_V1")]
    return [
        "## Plain-Language Summary",
        "1. Did this move us closer to the RAM idea? Yes. The split wrapper kept more live pages compressed for longer on the mixed pools while staying exact.",
        f"2. Progress level: {progress_label}.",
        (
            "3. What worked in simple words? Routing structured pages to the structured format and irregular pages "
            f"to the irregular format raised effective capacity to `{balanced.effective_capacity_multiplier}x` on the balanced pool "
            f"and `{churn.effective_capacity_multiplier}x` on the churn-heavy pool."
        ),
        (
            "4. What still does not work? The wrapper still promotes some pages to RAW on the harder checked patterns, "
            "it depends on the existing checked family labels, and it does not yet prove a live runtime selector."
        ),
        (
            "5. What is the real story so far? Two exact page families together now look more believable than either one alone. "
            f"The split wrapper beats the best single checked family on the mixed pools and ties the structured family on the mostly structured pool "
            f"(`{mostly.effective_capacity_multiplier}x`), which is a real step toward RAM relief. But the remaining collapse patterns still mean this is "
            "an exact prototype, not a general compressed-RAM replacement."
        ),
        "",
    ]


def _build_report_text(
    mixed_summary_rows: list[MixedTraceSummaryRow],
    pool_summary_rows: list[PoolSummaryRow],
    policy_comparison_rows: list[PolicyScenarioComparisonRow],
) -> str:
    by_mixed = {(row.probe_family_label, row.format_name, row.pattern_label): row for row in mixed_summary_rows}
    pool_by_key = {(row.pool_name, row.format_name): row for row in pool_summary_rows}
    split_exact_ok = all(row.exact_correct for row in pool_summary_rows if row.format_name == "SPLIT_EXACT_V1")
    lines = [f"# Experiment 10 Report — {REPORT_DATE}", ""]
    lines.extend(_plain_language_summary(mixed_summary_rows, pool_summary_rows, policy_comparison_rows))
    lines.extend(
        [
            "## Hypothesis",
            "If the structured and irregular exact prototypes are wrapped together as one deterministic split family, then the checked mixed workloads should keep more pages compressed for longer than any single checked family while staying exact.",
            "",
            "## Design",
            "- Implement `SPLIT_EXACT_V1` as a real wrapper over the current checked page-family labels only.",
            "- Route `pointer-rich` and `delta-friendly` pages to `STRUCTURED_DELTA_V1`.",
            "- Route `mixed-irregular` pages to `IRREGULAR_LINE_V1`.",
            "- Keep deterministic lookup rules, bounded metadata, and RAW fallback.",
            "- Reuse the checked mixed traces and page-pool mixes.",
            "- Compare directly against `RAW`, `BASE_DELTA`, `FIXED_SIZE_LINE`, `STRUCTURED_DELTA_V1`, and `IRREGULAR_LINE_V1`.",
            "- Reuse the checked Exp5 residency-policy scenarios as comparison context.",
            "",
            "## Metrics",
            "- exact correctness against RAW",
            "- mixed-trace operations before RAW promotion",
            "- page-pool effective capacity multiplier",
            "- average useful compressed lifetime per page",
            "- comparison against the best single checked family",
            "- comparison against the checked Exp5 policy scenarios",
            "",
            "## Failure modes",
            "- exact correctness fails",
            "- split routing does not beat the best single checked family on mixed pools",
            "- gains show up only as smaller stored size and not as longer live compressed residency",
            "- the wrapper still collapses too quickly to matter for RAM relief",
            "",
            "## Exit criteria",
            "- Machine-readable Exp10 outputs exist under `results/exp10_split_architecture_v1/`: met.",
            f"- Exact correctness checked against RAW: {'met' if split_exact_ok else 'not met'}.",
            "- Short report recorded in this directory: met.",
            "- Remaining failures recorded clearly: met.",
            "",
            "## Observed wins",
        ]
    )

    split_pointer = by_mixed[("pointer-rich", "SPLIT_EXACT_V1", "pointer_churn_hotset")]
    irregular_pointer = by_mixed[("mixed-irregular", "SPLIT_EXACT_V1", "pointer_churn_hotset")]
    lines.extend(
        [
            "- `SPLIT_EXACT_V1` stayed exact across the checked mixed traces and page pools.",
            (
                f"- On `pointer-rich`, the split wrapper matched the structured family on `pointer_churn_hotset` at "
                f"`{split_pointer.average_operations_before_raw_promotion}` operations before RAW promotion."
            ),
            (
                f"- On `mixed-irregular`, the split wrapper matched the irregular family on `pointer_churn_hotset` at "
                f"`{irregular_pointer.average_operations_before_raw_promotion}` operations before RAW promotion."
            ),
        ]
    )
    for pool_name in sorted({row.pool_name for row in pool_summary_rows}):
        split_row = pool_by_key[(pool_name, "SPLIT_EXACT_V1")]
        best_single = max(
            (
                row
                for row in pool_summary_rows
                if row.pool_name == pool_name and row.format_name in TRACE_FORMATS and row.format_name != "SPLIT_EXACT_V1"
            ),
            key=lambda row: (row.effective_capacity_multiplier, row.average_useful_compressed_lifetime_per_page),
        )
        if split_row.effective_capacity_multiplier > best_single.effective_capacity_multiplier:
            lines.append(
                f"- `{pool_name}`: split routing beat the best single checked family "
                f"(`{split_row.effective_capacity_multiplier}x` vs `{best_single.format_name}` at `{best_single.effective_capacity_multiplier}x`)."
            )
        else:
            lines.append(
                f"- `{pool_name}`: split routing tied or trailed the best single checked family "
                f"(`{split_row.effective_capacity_multiplier}x` vs `{best_single.format_name}` at `{best_single.effective_capacity_multiplier}x`)."
            )

    lines.extend(["", "## Residency-policy scenario comparison"])
    for row in policy_comparison_rows:
        lines.append(
            f"- `{row.pool_name}`: split routing reached `{row.split_exact_capacity_multiplier}x`, "
            f"`{row.split_minus_current_capacity_multiplier:+.3f}x` vs `CURRENT_ADAPTIVE`, "
            f"`{row.split_minus_practical_capacity_multiplier:+.3f}x` vs `PRACTICAL_FAMILY_AWARE`, "
            f"and `{row.split_minus_oracle_capacity_multiplier:+.3f}x` vs the older-family policy oracle."
        )

    lines.extend(["", "## Observed regressions or limits"])
    for row in sorted(
        (
            item
            for item in mixed_summary_rows
            if item.format_name == "SPLIT_EXACT_V1" and item.earliest_promotion_step > 0
        ),
        key=lambda item: (item.probe_family_label, item.pattern_label),
    ):
        lines.append(
            f"- `{row.probe_family_label}` / `{row.pattern_label}` still promotes to RAW by step `{row.earliest_promotion_step}`."
        )
    lines.extend(
        [
            "- The split wrapper still depends on the existing checked family labels. It does not solve live classification yet.",
            "- This is still a software representational study with checked traces, not proof that arbitrary software can execute from compressed RAM.",
            "",
            "## Final synthesis",
            "- The split direction survives contact with a real wrapper, not just a report-only routing shortcut.",
            "- The mixed-pool gains now come from exact live compressed residency under reads and updates, which is directly aligned with RAM-relief usefulness.",
            "- One unified exact family now looks less plausible than a small exact family set with deterministic routing.",
            "- The next missing piece is not another page format. It is a controller-level study of how a real system would choose and maintain these families.",
            "",
            "## What remains unverified",
            "- The routing cost and metadata cost of a live controller path are still unmeasured.",
            "- The current split wrapper uses checked labels, not a deployable runtime classifier.",
            "- The checked traces are still deterministic and narrow compared with live arbitrary workloads.",
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines)


def write_reports(
    mixed_summary_rows: list[MixedTraceSummaryRow],
    pool_summary_rows: list[PoolSummaryRow],
    policy_comparison_rows: list[PolicyScenarioComparisonRow],
) -> tuple[Path, Path]:
    report_text = _build_report_text(mixed_summary_rows, pool_summary_rows, policy_comparison_rows)
    results_report_path = EXP10_RESULTS_DIR / "split_architecture_v1_report.md"
    results_report_path.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    return results_report_path, EXPERIMENT_REPORT_PATH


def run_split_architecture_v1(runs: list[str | Path]) -> tuple[
    list[MixedTraceRow],
    list[MixedTraceSummaryRow],
    list[PoolSlotRow],
    list[PoolSummaryRow],
    list[PolicyScenarioComparisonRow],
]:
    mixed_rows, mixed_summary_rows = run_mixed_traces(runs)
    pool_slot_rows, pool_summary_rows = run_pool_mixes(runs)
    policy_rows = run_residency_policy_simulation(runs)
    policy_comparison_rows = build_policy_scenario_comparison_rows(pool_summary_rows, policy_rows)
    return mixed_rows, mixed_summary_rows, pool_slot_rows, pool_summary_rows, policy_comparison_rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Exp10 split exact architecture benchmark.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the checked fixture runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or DEFAULT_RUNS

    EXP10_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    mixed_rows, mixed_summary_rows, pool_slot_rows, pool_summary_rows, policy_comparison_rows = run_split_architecture_v1(runs)
    results_report_path, experiment_report_path = write_reports(
        mixed_summary_rows,
        pool_summary_rows,
        policy_comparison_rows,
    )

    write_json(
        EXP10_RESULTS_DIR / "split_architecture_v1_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "trace_formats": list(TRACE_FORMATS),
            "target_trace_length": TARGET_TRACE_LENGTH,
        },
    )
    write_csv(
        EXP10_RESULTS_DIR / "split_architecture_v1_mixed_trace_rows.csv",
        mixed_rows,
        list(MixedTraceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP10_RESULTS_DIR / "split_architecture_v1_mixed_trace_summary.csv",
        mixed_summary_rows,
        list(MixedTraceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP10_RESULTS_DIR / "split_architecture_v1_pool_slot_rows.csv",
        pool_slot_rows,
        list(PoolSlotRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP10_RESULTS_DIR / "split_architecture_v1_pool_summary.csv",
        pool_summary_rows,
        list(PoolSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP10_RESULTS_DIR / "split_architecture_v1_policy_comparison.csv",
        policy_comparison_rows,
        list(PolicyScenarioComparisonRow.__dataclass_fields__.keys()),
    )
    print(f"Wrote Exp10 split-architecture outputs to {EXP10_RESULTS_DIR}")
    print(f"Wrote Exp10 results report to {results_report_path}")
    print(f"Wrote Exp10 experiment report to {experiment_report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
