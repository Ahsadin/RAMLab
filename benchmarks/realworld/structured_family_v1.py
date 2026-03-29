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
    build_structured_delta_probe_page,
    execute_base_delta_actual_update,
    execute_base_delta_equality_first_match,
    execute_base_delta_point_read_word,
    execute_fixed_size_line_actual_update,
    execute_fixed_size_line_equality_first_match,
    execute_fixed_size_line_point_read_word,
    execute_raw_actual_update,
    execute_raw_equality_first_match,
    execute_raw_point_read_word,
    execute_structured_delta_actual_update,
    execute_structured_delta_equality_first_match,
    execute_structured_delta_point_read_word,
    words_from_page,
)
from simulator.page_formats.raw import RawFormat
from simulator.page_formats.structured_delta_v1 import (
    BASE_EXCEPTION_BYTES,
    WIDE_DELTA_EXTRA_BYTES,
)

from .common import write_csv, write_json
from .operator_probes import (
    DATE_STAMP,
    DEFAULT_RUNS,
    _run_mixed_trace_raw_baseline,
    build_mixed_trace_cases,
    build_update_query,
    build_update_sequence_cases,
)
from .residency_policy import (
    _build_pool_slots,
    _timeline_rle,
    _workload_support_label,
    _load_fixture_pages,
)


EXP08_RESULTS_DIR = Path("results/exp08_structured_family_v1")
EXPERIMENT_DIR = Path("experiments/exp08_structured_family_v1")
TARGET_UPDATE_COUNT = 128
TARGET_TRACE_LENGTH = 128
TARGET_FORMATS = ("RAW", "BASE_DELTA", "FIXED_SIZE_LINE", "STRUCTURED_DELTA_V1")
UPDATE_OPERATORS = ("point_write_word", "point_increment_word", "compare_and_swap_word")
UPDATE_QUERY_TYPES = (PointWriteWordQuery, PointIncrementWordQuery, CompareAndSwapWordQuery)


@dataclass
class UpdateSequenceRow:
    run_id: str
    workload: str
    taxonomy_label: str
    probe_family_label: str
    page_id: str
    sample_path: str
    format_name: str
    operator: str
    pattern_label: str
    target_update_count: int
    started_compressed: bool
    exact_correct: bool
    updates_completed_while_compressed: int
    collapse_step: int
    final_stayed_compressed: bool
    cumulative_bytes_touched_proxy: int
    cumulative_metadata_access_bytes_proxy: int
    cumulative_decode_work_proxy: int
    cumulative_write_amplification_proxy: int
    note: str


@dataclass
class UpdateSequenceSummaryRow:
    probe_family_label: str
    format_name: str
    operator: str
    pattern_label: str
    row_count: int
    exact_correct_fraction: float
    average_updates_completed_while_compressed: float
    final_survival_fraction: float
    earliest_collapse_step: int
    note: str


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


def _compress_requested_format(format_name: str, page_bytes: bytes) -> tuple[str, object, bool, str]:
    if format_name == "RAW":
        return "RAW", RawFormat().compress(page_bytes), False, "RAW baseline starts uncompressed."
    if format_name == "BASE_DELTA":
        page, note = build_base_delta_probe_page(page_bytes)
    elif format_name == "FIXED_SIZE_LINE":
        page, note = build_fixed_size_line_probe_page(page_bytes)
    else:
        page, note = build_structured_delta_probe_page(page_bytes)
    if page is None:
        return "RAW", RawFormat().compress(page_bytes), False, note
    return format_name, page, True, ""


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
    if isinstance(query, EqualityFirstMatchQuery):
        return execute_structured_delta_equality_first_match(page, query)
    return execute_structured_delta_point_read_word(page, query)


def _execute_actual_update(current_format: str, page: object, query):
    if current_format == "RAW":
        return execute_raw_actual_update(page, query)
    if current_format == "BASE_DELTA":
        return execute_base_delta_actual_update(page, query)
    if current_format == "FIXED_SIZE_LINE":
        return execute_fixed_size_line_actual_update(page, query)
    return execute_structured_delta_actual_update(page, query)


def _availability_note(format_name: str, base_note: str, collapse_step: int, final_stayed_compressed: bool) -> str:
    if base_note:
        return base_note
    if final_stayed_compressed:
        return "The page stayed compressed through the checked run."
    if collapse_step > 0:
        return f"The page promoted to RAW at step {collapse_step}."
    return f"The requested {format_name} path was unavailable on this page and ran in RAW."


def run_update_sequences(runs: list[str | Path]) -> tuple[list[UpdateSequenceRow], list[UpdateSequenceSummaryRow]]:
    rows: list[UpdateSequenceRow] = []
    for fixture in _load_fixture_pages(runs):
        update_cases = [
            case
            for case in build_update_sequence_cases(fixture.sample_bytes)
            if case.target_update_count == TARGET_UPDATE_COUNT
        ]
        for format_name in TARGET_FORMATS:
            for operator in UPDATE_OPERATORS:
                for case in update_cases:
                    current_format, page, started_compressed, base_note = _compress_requested_format(
                        format_name,
                        fixture.sample_bytes,
                    )
                    raw_page = RawFormat().compress(fixture.sample_bytes)
                    updates_completed_while_compressed = 0
                    collapse_step = 0
                    correct_steps = 0
                    cumulative_bytes = 0
                    cumulative_metadata = 0
                    cumulative_decode = 0
                    cumulative_write_amp = 0

                    for step_number, step in enumerate(case.steps, start=1):
                        current_bytes = page.decompress()
                        current_words = words_from_page(current_bytes)
                        query = build_update_query(
                            current_words,
                            operator=operator,
                            logical_index=step.logical_index,
                            value_case=step.value_case,
                        )
                        was_compressed = _is_compressed_state(current_format, page)
                        preview, execution, path = _execute_actual_update(current_format, page, query)
                        _, raw_execution, _ = execute_raw_actual_update(raw_page, query)
                        final_bytes = page.decompress()
                        raw_bytes = raw_page.decompress()
                        if (
                            execution.result_digest == raw_execution.result_digest
                            and preview.updated_page_bytes == final_bytes
                            and final_bytes == raw_bytes
                        ):
                            correct_steps += 1
                        cumulative_bytes += execution.bytes_touched_proxy
                        cumulative_metadata += execution.metadata_access_bytes_proxy
                        cumulative_decode += execution.decode_work_proxy
                        cumulative_write_amp += execution.write_amplification_proxy

                        remained_compressed = _is_compressed_state(current_format, page)
                        if was_compressed and remained_compressed and path in {"DIRECT_COMPRESSED", "FULL_RECOMPRESS"}:
                            updates_completed_while_compressed += 1
                        if was_compressed and not remained_compressed and collapse_step == 0:
                            collapse_step = step_number
                        if current_format != "RAW" and (path in {"PROMOTE_RAW", "RAW_FALLBACK"} or getattr(page, "is_promoted", False)):
                            current_format = "RAW"
                            page = RawFormat().compress(final_bytes)

                    final_stayed_compressed = _is_compressed_state(current_format, page)
                    rows.append(
                        UpdateSequenceRow(
                            run_id=fixture.run_id,
                            workload=fixture.workload,
                            taxonomy_label=fixture.taxonomy_label,
                            probe_family_label=fixture.probe_family_label,
                            page_id=fixture.page_id,
                            sample_path=fixture.sample_path,
                            format_name=format_name,
                            operator=operator,
                            pattern_label=case.pattern_label,
                            target_update_count=case.target_update_count,
                            started_compressed=started_compressed,
                            exact_correct=correct_steps == case.target_update_count,
                            updates_completed_while_compressed=updates_completed_while_compressed,
                            collapse_step=collapse_step,
                            final_stayed_compressed=final_stayed_compressed,
                            cumulative_bytes_touched_proxy=cumulative_bytes,
                            cumulative_metadata_access_bytes_proxy=cumulative_metadata,
                            cumulative_decode_work_proxy=cumulative_decode,
                            cumulative_write_amplification_proxy=cumulative_write_amp,
                            note=_availability_note(format_name, base_note, collapse_step, final_stayed_compressed),
                        )
                    )

    grouped: defaultdict[tuple[str, str, str, str], list[UpdateSequenceRow]] = defaultdict(list)
    for row in rows:
        grouped[(row.probe_family_label, row.format_name, row.operator, row.pattern_label)].append(row)

    summary_rows: list[UpdateSequenceSummaryRow] = []
    for (family_label, format_name, operator, pattern_label), grouped_rows in sorted(grouped.items()):
        collapse_steps = [row.collapse_step for row in grouped_rows if row.collapse_step > 0]
        summary_rows.append(
            UpdateSequenceSummaryRow(
                probe_family_label=family_label,
                format_name=format_name,
                operator=operator,
                pattern_label=pattern_label,
                row_count=len(grouped_rows),
                exact_correct_fraction=_round_fraction(
                    sum(1 for row in grouped_rows if row.exact_correct),
                    len(grouped_rows),
                ),
                average_updates_completed_while_compressed=_average(
                    [row.updates_completed_while_compressed for row in grouped_rows]
                ),
                final_survival_fraction=_round_fraction(
                    sum(1 for row in grouped_rows if row.final_stayed_compressed),
                    len(grouped_rows),
                ),
                earliest_collapse_step=min(collapse_steps, default=0),
                note=(
                    "All checked runs stayed exact."
                    if all(row.exact_correct for row in grouped_rows)
                    else "At least one checked run failed exact RAW reconstruction."
                ),
            )
        )
    return rows, summary_rows


def run_mixed_traces(runs: list[str | Path]) -> tuple[list[MixedTraceRow], list[MixedTraceSummaryRow]]:
    rows: list[MixedTraceRow] = []
    for fixture in _load_fixture_pages(runs):
        mixed_cases = [
            case
            for case in build_mixed_trace_cases(fixture.sample_bytes)
            if case.target_operation_count == TARGET_TRACE_LENGTH
        ]
        for format_name in TARGET_FORMATS:
            for case in mixed_cases:
                _, canonical_steps = _run_mixed_trace_raw_baseline(
                    sample_bytes=fixture.sample_bytes,
                    case=case,
                )
                current_format, page, started_compressed, base_note = _compress_requested_format(
                    format_name,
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
                        if was_compressed and current_format != "RAW":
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
                        if current_format != "RAW" and (path in {"PROMOTE_RAW", "RAW_FALLBACK"} or getattr(page, "is_promoted", False)):
                            current_format = "RAW"
                            page = RawFormat().compress(page.decompress())
                            if promotion_step == 0:
                                promotion_step = step_number

                    if was_compressed and step_counts_toward_compressed and promotion_step == 0:
                        operations_before_raw_promotion += 1
                        if not is_read:
                            writes_before_raw_promotion += 1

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
    for (family_label, format_name, pattern_label), grouped_rows in sorted(grouped.items()):
        summary_rows.append(
            MixedTraceSummaryRow(
                probe_family_label=family_label,
                format_name=format_name,
                pattern_label=pattern_label,
                row_count=len(grouped_rows),
                exact_correct_fraction=_round_fraction(
                    sum(1 for row in grouped_rows if row.exact_correct),
                    len(grouped_rows),
                ),
                average_operations_before_raw_promotion=_average(
                    [row.operations_before_raw_promotion for row in grouped_rows]
                ),
                average_writes_before_raw_promotion=_average(
                    [row.writes_before_raw_promotion for row in grouped_rows]
                ),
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
                earliest_promotion_step=min(
                    (row.promotion_step for row in grouped_rows if row.promotion_step > 0),
                    default=0,
                ),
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
        for format_name in TARGET_FORMATS:
            states: dict[str, FormatState] = {}
            state_notes: dict[str, str] = {}
            for slot in slots:
                current_format, page, started_compressed, base_note = _compress_requested_format(
                    format_name,
                    slot.fixture.sample_bytes,
                )
                states[slot.slot_id] = FormatState(
                    current_format=current_format,
                    page=page,
                    started_compressed=started_compressed,
                )
                state_notes[slot.slot_id] = base_note

            total_reads = 0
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
                        total_reads += 1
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
                        if state.current_format != "RAW" and (path in {"PROMOTE_RAW", "RAW_FALLBACK"} or getattr(state.page, "is_promoted", False)):
                            state.current_format = "RAW"
                            state.page = RawFormat().compress(state.page.decompress())
                            if state.promotion_step == 0:
                                state.promotion_step = step_index + 1
                        remained_compressed = _is_compressed_state(state.current_format, state.page)

                    if was_compressed and remained_compressed:
                        state.operations_before_raw_promotion += 1
                        if not is_read:
                            state.writes_before_raw_promotion += 1

                    compressed_page_timeline.append(
                        sum(1 for current_state in states.values() if _is_compressed_state(current_state.current_format, current_state.page))
                    )
                    resident_bytes_timeline.append(sum(current_state.page.stats().stored_size for current_state in states.values()))

            for slot in slots:
                state = states[slot.slot_id]
                exact_correct = (
                    state.read_correct == state.read_total and state.write_correct == state.write_total
                )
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
                            max(
                                sum(1 for query, _, _ in slot.canonical_steps if isinstance(query, UPDATE_QUERY_TYPES)),
                                1,
                            ),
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
                    note=f"Fixed-format pool run for {format_name}.",
                )
            )

    return slot_rows, summary_rows


def _structured_vs_base_delta_lines(
    update_summary_rows: list[UpdateSequenceSummaryRow],
    mixed_summary_rows: list[MixedTraceSummaryRow],
    pool_summary_rows: list[PoolSummaryRow],
) -> list[str]:
    lines: list[str] = []
    structured_updates = [
        row
        for row in update_summary_rows
        if row.format_name == "STRUCTURED_DELTA_V1"
        and row.probe_family_label in {"pointer-rich", "delta-friendly"}
    ]
    base_updates = {
        (row.probe_family_label, row.operator, row.pattern_label): row
        for row in update_summary_rows
        if row.format_name == "BASE_DELTA"
    }
    for row in structured_updates:
        base_row = base_updates.get((row.probe_family_label, row.operator, row.pattern_label))
        if base_row is None:
            continue
        if row.average_updates_completed_while_compressed > base_row.average_updates_completed_while_compressed:
            lines.append(
                f"- `{row.probe_family_label}` / `{row.operator}` / `{row.pattern_label}`: "
                f"`STRUCTURED_DELTA_V1` extended compressed updates from "
                f"`{base_row.average_updates_completed_while_compressed}` to "
                f"`{row.average_updates_completed_while_compressed}`."
            )

    mixed_structured = {
        (row.probe_family_label, row.pattern_label): row
        for row in mixed_summary_rows
        if row.format_name == "STRUCTURED_DELTA_V1"
    }
    mixed_base = {
        (row.probe_family_label, row.pattern_label): row
        for row in mixed_summary_rows
        if row.format_name == "BASE_DELTA"
    }
    for key, row in sorted(mixed_structured.items()):
        base_row = mixed_base.get(key)
        if base_row is None:
            continue
        if row.average_operations_before_raw_promotion > base_row.average_operations_before_raw_promotion:
            lines.append(
                f"- `{row.probe_family_label}` / `{row.pattern_label}` mixed traces: "
                f"compressed residency improved from `{base_row.average_operations_before_raw_promotion}` to "
                f"`{row.average_operations_before_raw_promotion}` operations."
            )

    pool_by_key = {(row.pool_name, row.format_name): row for row in pool_summary_rows}
    for pool_name in sorted({row.pool_name for row in pool_summary_rows}):
        structured_row = pool_by_key[(pool_name, "STRUCTURED_DELTA_V1")]
        base_row = pool_by_key[(pool_name, "BASE_DELTA")]
        if structured_row.effective_capacity_multiplier > base_row.effective_capacity_multiplier:
            lines.append(
                f"- `{pool_name}` pool: effective capacity improved from "
                f"`{base_row.effective_capacity_multiplier}x` to `{structured_row.effective_capacity_multiplier}x`."
            )
    return lines


def write_report(
    update_summary_rows: list[UpdateSequenceSummaryRow],
    mixed_summary_rows: list[MixedTraceSummaryRow],
    pool_summary_rows: list[PoolSummaryRow],
) -> Path:
    report_lines = [
        f"# Experiment 8 Structured Family V1 Report — {DATE_STAMP}",
        "",
        "## Prototype bounds",
        f"- one bounded local absolute exception: `{BASE_EXCEPTION_BYTES}` bytes",
        f"- one bounded wider local delta slot: `+{WIDE_DELTA_EXTRA_BYTES}` bytes beyond the local compact delta width",
        "- deterministic lookup order: absolute exception first, then wider local delta, then regular delta array",
        "- RAW fallback remains mandatory when the bounded layout no longer fits or stops beating RAW",
        "",
        "## Where the prototype improved over BASE_DELTA",
    ]
    report_lines.extend(_structured_vs_base_delta_lines(update_summary_rows, mixed_summary_rows, pool_summary_rows) or [
        "- No checked structured case improved over `BASE_DELTA`."
    ])
    report_lines.extend(
        [
            "",
            "## Page-pool summary",
            "| Pool | Format | Exact | Capacity | Avg lifetime | Support |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for row in sorted(pool_summary_rows, key=lambda item: (item.pool_name, item.format_name)):
        report_lines.append(
            f"| {row.pool_name} | {row.format_name} | {int(row.exact_correct)} | "
            f"{row.effective_capacity_multiplier}x | {row.average_useful_compressed_lifetime_per_page} | "
            f"{row.supports_original_ram_idea} |"
        )
    report_lines.extend(
        [
            "",
            "## Remaining failures",
        ]
    )
    for row in sorted(
        (
            item
            for item in mixed_summary_rows
            if item.format_name == "STRUCTURED_DELTA_V1" and item.earliest_promotion_step > 0
        ),
        key=lambda item: (item.probe_family_label, item.pattern_label),
    ):
        report_lines.append(
            f"- `{row.probe_family_label}` / `{row.pattern_label}` still promotes to RAW by step `{row.earliest_promotion_step}`."
        )
    report_lines.extend(
        [
            "",
            "## What did we learn that changes the next experiment?",
            "The structured prototype is now real enough to test directly. If the checked structured gains persist but mixed-irregular pages still start or fall back to RAW, the next step should keep this structured family and build the separate irregular family instead of forcing unification.",
            "",
        ]
    )
    report_path = EXP08_RESULTS_DIR / "structured_family_v1_report.md"
    report_path.write_text("\n".join(report_lines), encoding="utf-8")
    return report_path


def run_structured_family_v1(runs: list[str | Path]) -> tuple[
    list[UpdateSequenceRow],
    list[UpdateSequenceSummaryRow],
    list[MixedTraceRow],
    list[MixedTraceSummaryRow],
    list[PoolSlotRow],
    list[PoolSummaryRow],
]:
    update_rows, update_summary_rows = run_update_sequences(runs)
    mixed_rows, mixed_summary_rows = run_mixed_traces(runs)
    pool_slot_rows, pool_summary_rows = run_pool_mixes(runs)
    return (
        update_rows,
        update_summary_rows,
        mixed_rows,
        mixed_summary_rows,
        pool_slot_rows,
        pool_summary_rows,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Exp8 structured-family prototype benchmark.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the checked fixture runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or DEFAULT_RUNS

    EXP08_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    (
        update_rows,
        update_summary_rows,
        mixed_rows,
        mixed_summary_rows,
        pool_slot_rows,
        pool_summary_rows,
    ) = run_structured_family_v1(runs)
    report_path = write_report(update_summary_rows, mixed_summary_rows, pool_summary_rows)

    write_json(
        EXP08_RESULTS_DIR / "structured_family_v1_config.json",
        {
            "date_stamp": DATE_STAMP,
            "runs": [str(run) for run in runs],
            "formats": list(TARGET_FORMATS),
            "target_update_count": TARGET_UPDATE_COUNT,
            "target_trace_length": TARGET_TRACE_LENGTH,
            "base_exception_bytes": BASE_EXCEPTION_BYTES,
            "wider_local_delta_extra_bytes": WIDE_DELTA_EXTRA_BYTES,
            "pool_names": sorted({row.pool_name for row in pool_summary_rows}),
        },
    )
    write_csv(
        EXP08_RESULTS_DIR / "structured_family_v1_update_rows.csv",
        update_rows,
        list(UpdateSequenceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP08_RESULTS_DIR / "structured_family_v1_update_summary.csv",
        update_summary_rows,
        list(UpdateSequenceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP08_RESULTS_DIR / "structured_family_v1_mixed_trace_rows.csv",
        mixed_rows,
        list(MixedTraceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP08_RESULTS_DIR / "structured_family_v1_mixed_trace_summary.csv",
        mixed_summary_rows,
        list(MixedTraceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP08_RESULTS_DIR / "structured_family_v1_pool_slot_rows.csv",
        pool_slot_rows,
        list(PoolSlotRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP08_RESULTS_DIR / "structured_family_v1_pool_summary.csv",
        pool_summary_rows,
        list(PoolSummaryRow.__dataclass_fields__.keys()),
    )
    print(f"Wrote Exp8 structured-family outputs to {EXP08_RESULTS_DIR}")
    print(f"Wrote Exp8 structured-family report to {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
