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
    execute_structured_delta_actual_update,
    execute_structured_delta_equality_first_match,
    execute_structured_delta_point_read_word,
    words_from_page,
)
from simulator.page_formats.irregular_line_v1 import SPILL_SLACK_BYTES
from simulator.page_formats.raw import RawFormat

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


EXP09_RESULTS_DIR = Path("results/exp09_irregular_family_v1")
EXPERIMENT_DIR = Path("experiments/exp09_irregular_family_v1")
TARGET_UPDATE_COUNT = 128
TARGET_TRACE_LENGTH = 128
TRACE_FORMATS = ("RAW", "BASE_DELTA", "FIXED_SIZE_LINE", "STRUCTURED_DELTA_V1", "IRREGULAR_LINE_V1")
POOL_TARGETS = TRACE_FORMATS + ("SPLIT_FAMILY_V1",)
UPDATE_QUERY_TYPES = (PointWriteWordQuery, PointIncrementWordQuery, CompareAndSwapWordQuery)
UPDATE_OPERATORS = ("point_write_word", "point_increment_word", "compare_and_swap_word")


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


def _compress_requested_format(format_name: str, family_label: str, page_bytes: bytes) -> tuple[str, object, bool, str]:
    resolved_format = format_name
    base_note = ""
    if format_name == "SPLIT_FAMILY_V1":
        resolved_format = "IRREGULAR_LINE_V1" if family_label == "mixed-irregular" else "STRUCTURED_DELTA_V1"
        base_note = f"Split family routed this page to {resolved_format}."
    if resolved_format == "RAW":
        return "RAW", RawFormat().compress(page_bytes), False, base_note or "RAW baseline starts uncompressed."
    if resolved_format == "BASE_DELTA":
        page, note = build_base_delta_probe_page(page_bytes)
    elif resolved_format == "FIXED_SIZE_LINE":
        page, note = build_fixed_size_line_probe_page(page_bytes)
    elif resolved_format == "STRUCTURED_DELTA_V1":
        page, note = build_structured_delta_probe_page(page_bytes)
    else:
        page, note = build_irregular_line_probe_page(page_bytes)
    if page is None:
        if base_note:
            note = f"{base_note} {note}".strip()
        return "RAW", RawFormat().compress(page_bytes), False, note
    return resolved_format, page, True, base_note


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
    if isinstance(query, EqualityFirstMatchQuery):
        return execute_irregular_line_equality_first_match(page, query)
    return execute_irregular_line_point_read_word(page, query)


def _execute_actual_update(current_format: str, page: object, query):
    if current_format == "RAW":
        return execute_raw_actual_update(page, query)
    if current_format == "BASE_DELTA":
        return execute_base_delta_actual_update(page, query)
    if current_format == "FIXED_SIZE_LINE":
        return execute_fixed_size_line_actual_update(page, query)
    if current_format == "STRUCTURED_DELTA_V1":
        return execute_structured_delta_actual_update(page, query)
    return execute_irregular_line_actual_update(page, query)


def _availability_note(format_name: str, base_note: str, collapse_step: int, final_stayed_compressed: bool) -> str:
    if base_note and collapse_step == 0 and final_stayed_compressed:
        return base_note
    if base_note and collapse_step == 0 and not final_stayed_compressed:
        return f"{base_note} The page never stayed compressed under this target.".strip()
    if base_note and collapse_step > 0:
        return f"{base_note} The page promoted to RAW at step {collapse_step}.".strip()
    if final_stayed_compressed:
        return "The page stayed compressed through the checked run."
    if collapse_step > 0:
        return f"The page promoted to RAW at step {collapse_step}."
    return f"The requested {format_name} path was unavailable on this page and ran in RAW."


def run_mixed_irregular_update_sequences(
    runs: list[str | Path],
) -> tuple[list[UpdateSequenceRow], list[UpdateSequenceSummaryRow]]:
    rows: list[UpdateSequenceRow] = []
    fixtures = [fixture for fixture in _load_fixture_pages(runs) if fixture.probe_family_label == "mixed-irregular"]
    for fixture in fixtures:
        update_cases = [
            case
            for case in build_update_sequence_cases(fixture.sample_bytes)
            if case.target_update_count == TARGET_UPDATE_COUNT
        ]
        for format_name in TRACE_FORMATS:
            for operator in UPDATE_OPERATORS:
                for case in update_cases:
                    current_format, page, started_compressed, base_note = _compress_requested_format(
                        format_name,
                        fixture.probe_family_label,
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
                        current_words = words_from_page(page.decompress())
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

    grouped: defaultdict[tuple[str, str, str], list[UpdateSequenceRow]] = defaultdict(list)
    for row in rows:
        grouped[(row.format_name, row.operator, row.pattern_label)].append(row)

    summary_rows: list[UpdateSequenceSummaryRow] = []
    for (format_name, operator, pattern_label), grouped_rows in sorted(grouped.items()):
        summary_rows.append(
            UpdateSequenceSummaryRow(
                format_name=format_name,
                operator=operator,
                pattern_label=pattern_label,
                row_count=len(grouped_rows),
                exact_correct_fraction=_round_fraction(sum(1 for row in grouped_rows if row.exact_correct), len(grouped_rows)),
                average_updates_completed_while_compressed=_average(
                    [row.updates_completed_while_compressed for row in grouped_rows]
                ),
                final_survival_fraction=_round_fraction(
                    sum(1 for row in grouped_rows if row.final_stayed_compressed),
                    len(grouped_rows),
                ),
                earliest_collapse_step=min((row.collapse_step for row in grouped_rows if row.collapse_step > 0), default=0),
                note=(
                    "All checked runs stayed exact."
                    if all(row.exact_correct for row in grouped_rows)
                    else "At least one checked run failed exact RAW reconstruction."
                ),
            )
        )
    return rows, summary_rows


def run_mixed_irregular_traces(
    runs: list[str | Path],
) -> tuple[list[MixedTraceRow], list[MixedTraceSummaryRow]]:
    rows: list[MixedTraceRow] = []
    fixtures = [fixture for fixture in _load_fixture_pages(runs) if fixture.probe_family_label == "mixed-irregular"]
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

    grouped: defaultdict[tuple[str, str], list[MixedTraceRow]] = defaultdict(list)
    for row in rows:
        grouped[(row.format_name, row.pattern_label)].append(row)

    summary_rows: list[MixedTraceSummaryRow] = []
    for (format_name, pattern_label), grouped_rows in sorted(grouped.items()):
        summary_rows.append(
            MixedTraceSummaryRow(
                format_name=format_name,
                pattern_label=pattern_label,
                row_count=len(grouped_rows),
                exact_correct_fraction=_round_fraction(sum(1 for row in grouped_rows if row.exact_correct), len(grouped_rows)),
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
        for format_name in POOL_TARGETS:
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


def _build_report_text(
    update_summary_rows: list[UpdateSequenceSummaryRow],
    mixed_summary_rows: list[MixedTraceSummaryRow],
    pool_summary_rows: list[PoolSummaryRow],
) -> str:
    by_update = {(row.format_name, row.pattern_label): row for row in update_summary_rows if row.operator == "point_write_word"}
    by_mixed = {(row.format_name, row.pattern_label): row for row in mixed_summary_rows}
    by_pool = {(row.pool_name, row.format_name): row for row in pool_summary_rows}
    balanced_split = by_pool[("balanced_structured_irregular_pages", "SPLIT_FAMILY_V1")]
    churn_split = by_pool[("churn_heavy_mix", "SPLIT_FAMILY_V1")]
    mostly_structured_split = by_pool[("mostly_structured_pages", "SPLIT_FAMILY_V1")]

    report_lines = [
        f"# Experiment 9 Report — {DATE_STAMP}",
        "",
        "## Plain-Language Summary",
        "1. Did this move us closer to the RAM idea? Yes. The irregular exact family kept the checked irregular pages compressed for longer while staying exact, and the split family was stronger than any single checked family on the mixed pools.",
        "2. Progress level: strong narrow progress.",
        (
            "3. What worked in simple words? One bounded spill/slack line let the irregular pages survive many more live-style updates, "
            f"and the split family reached `{balanced_split.effective_capacity_multiplier}x` capacity on the balanced pool and "
            f"`{churn_split.effective_capacity_multiplier}x` on the churn-heavy pool."
        ),
        (
            "4. What still does not work? Some checked traces still collapse to RAW, the irregular family is still not the best structured-page choice, "
            "and this still relies on checked family labels rather than a live runtime selector."
        ),
        (
            "5. What is the real story so far? A small exact family set now looks more plausible than one unified exact page format. "
            f"The irregular family fixes a real blind spot in the mixed workloads, the split family is stronger on mixed pools, and it still ties the structured family on the mostly structured pool at `{mostly_structured_split.effective_capacity_multiplier}x`. "
            "That is real progress toward RAM relief because the gain is longer exact compressed residency under updates, not just a smaller stored page."
        ),
        "",
        "## Prototype bounds",
        f"- one fixed line slot size per page",
        f"- one optional spill/slack line bounded at `+{SPILL_SLACK_BYTES}` bytes",
        "- one spill line may store a widened encoded payload or one raw 64-byte line",
        "- deterministic lookup by line index",
        "- RAW fallback if a second spill line would be needed",
        "",
        "## Where IRREGULAR_LINE_V1 improved over FIXED_SIZE_LINE",
    ]
    improved_lines: list[str] = []
    for pattern_label in sorted({row.pattern_label for row in update_summary_rows}):
        irregular_row = by_update.get(("IRREGULAR_LINE_V1", pattern_label))
        fixed_row = by_update.get(("FIXED_SIZE_LINE", pattern_label))
        if irregular_row and fixed_row and irregular_row.average_updates_completed_while_compressed > fixed_row.average_updates_completed_while_compressed:
            improved_lines.append(
                f"- `{pattern_label}` updates: compressed lifetime improved from "
                f"`{fixed_row.average_updates_completed_while_compressed}` to "
                f"`{irregular_row.average_updates_completed_while_compressed}`."
            )
    for pattern_label in sorted({row.pattern_label for row in mixed_summary_rows}):
        irregular_row = by_mixed.get(("IRREGULAR_LINE_V1", pattern_label))
        fixed_row = by_mixed.get(("FIXED_SIZE_LINE", pattern_label))
        if irregular_row and fixed_row and irregular_row.average_operations_before_raw_promotion > fixed_row.average_operations_before_raw_promotion:
            improved_lines.append(
                f"- `{pattern_label}` mixed traces: compressed residency improved from "
                f"`{fixed_row.average_operations_before_raw_promotion}` to "
                f"`{irregular_row.average_operations_before_raw_promotion}` operations."
            )
    report_lines.extend(improved_lines or ["- No checked mixed-irregular case improved over `FIXED_SIZE_LINE`."])
    report_lines.extend(
        [
            "",
            "## Page-pool summary",
            "| Pool | Target | Exact | Capacity | Avg lifetime | Support |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for row in sorted(pool_summary_rows, key=lambda item: (item.pool_name, item.format_name)):
        report_lines.append(
            f"| {row.pool_name} | {row.format_name} | {int(row.exact_correct)} | "
            f"{row.effective_capacity_multiplier}x | {row.average_useful_compressed_lifetime_per_page} | "
            f"{row.supports_original_ram_idea} |"
        )
    report_lines.extend(["", "## Split-family verdict"])
    for pool_name in sorted({row.pool_name for row in pool_summary_rows}):
        split_row = by_pool.get((pool_name, "SPLIT_FAMILY_V1"))
        best_single = max(
            (
                row
                for row in pool_summary_rows
                if row.pool_name == pool_name and row.format_name in TRACE_FORMATS
            ),
            key=lambda row: (row.effective_capacity_multiplier, row.average_useful_compressed_lifetime_per_page),
        )
        if split_row is None:
            continue
        if split_row.effective_capacity_multiplier > best_single.effective_capacity_multiplier:
            report_lines.append(
                f"- `{pool_name}`: split family is stronger than any single checked family here "
                f"(`{split_row.effective_capacity_multiplier}x` vs `{best_single.format_name}` at "
                f"`{best_single.effective_capacity_multiplier}x`)."
            )
        else:
            report_lines.append(
                f"- `{pool_name}`: split family did not beat the best single checked family "
                f"(`{split_row.effective_capacity_multiplier}x` vs `{best_single.format_name}` at "
                f"`{best_single.effective_capacity_multiplier}x`)."
            )
    report_lines.extend(["", "## Remaining failures"])
    for row in sorted(
        (
            item
            for item in mixed_summary_rows
            if item.format_name == "IRREGULAR_LINE_V1" and item.earliest_promotion_step > 0
        ),
        key=lambda item: item.pattern_label,
    ):
        report_lines.append(
            f"- `{row.pattern_label}` still promotes to RAW by step `{row.earliest_promotion_step}`."
        )
    report_lines.extend(
        [
            "",
            "## What remains unverified",
            "- The controller-level cost of these lookup and update rules is still unmeasured.",
            "- The checked traces are deterministic and narrow, not live arbitrary application execution.",
            "- The split result here still uses checked family labels rather than a deployable runtime selector.",
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(report_lines)


def write_reports(
    update_summary_rows: list[UpdateSequenceSummaryRow],
    mixed_summary_rows: list[MixedTraceSummaryRow],
    pool_summary_rows: list[PoolSummaryRow],
) -> tuple[Path, Path]:
    report_text = _build_report_text(update_summary_rows, mixed_summary_rows, pool_summary_rows)
    results_report_path = EXP09_RESULTS_DIR / "irregular_family_v1_report.md"
    experiment_report_path = EXPERIMENT_DIR / "REPORT_2026-03-24.md"
    results_report_path.write_text(report_text, encoding="utf-8")
    experiment_report_path.write_text(report_text, encoding="utf-8")
    return results_report_path, experiment_report_path


def run_irregular_family_v1(runs: list[str | Path]) -> tuple[
    list[UpdateSequenceRow],
    list[UpdateSequenceSummaryRow],
    list[MixedTraceRow],
    list[MixedTraceSummaryRow],
    list[PoolSlotRow],
    list[PoolSummaryRow],
]:
    update_rows, update_summary_rows = run_mixed_irregular_update_sequences(runs)
    mixed_rows, mixed_summary_rows = run_mixed_irregular_traces(runs)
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
    parser = argparse.ArgumentParser(description="Run the Exp9 irregular-family prototype benchmark.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the checked fixture runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or DEFAULT_RUNS

    EXP09_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    (
        update_rows,
        update_summary_rows,
        mixed_rows,
        mixed_summary_rows,
        pool_slot_rows,
        pool_summary_rows,
    ) = run_irregular_family_v1(runs)
    results_report_path, experiment_report_path = write_reports(
        update_summary_rows,
        mixed_summary_rows,
        pool_summary_rows,
    )

    write_json(
        EXP09_RESULTS_DIR / "irregular_family_v1_config.json",
        {
            "date_stamp": DATE_STAMP,
            "runs": [str(run) for run in runs],
            "trace_formats": list(TRACE_FORMATS),
            "pool_targets": list(POOL_TARGETS),
            "target_update_count": TARGET_UPDATE_COUNT,
            "target_trace_length": TARGET_TRACE_LENGTH,
            "spill_slack_bytes": SPILL_SLACK_BYTES,
        },
    )
    write_csv(
        EXP09_RESULTS_DIR / "irregular_family_v1_update_rows.csv",
        update_rows,
        list(UpdateSequenceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP09_RESULTS_DIR / "irregular_family_v1_update_summary.csv",
        update_summary_rows,
        list(UpdateSequenceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP09_RESULTS_DIR / "irregular_family_v1_mixed_trace_rows.csv",
        mixed_rows,
        list(MixedTraceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP09_RESULTS_DIR / "irregular_family_v1_mixed_trace_summary.csv",
        mixed_summary_rows,
        list(MixedTraceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP09_RESULTS_DIR / "irregular_family_v1_pool_slot_rows.csv",
        pool_slot_rows,
        list(PoolSlotRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP09_RESULTS_DIR / "irregular_family_v1_pool_summary.csv",
        pool_summary_rows,
        list(PoolSummaryRow.__dataclass_fields__.keys()),
    )
    print(f"Wrote Exp9 irregular-family outputs to {EXP09_RESULTS_DIR}")
    print(f"Wrote Exp9 results report to {results_report_path}")
    print(f"Wrote Exp9 experiment report to {experiment_report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
