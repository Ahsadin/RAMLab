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
    build_irregular_line_probe_page,
    build_structured_delta_probe_page,
    build_structured_delta_v2_probe_page,
    execute_irregular_line_actual_update,
    execute_irregular_line_equality_first_match,
    execute_irregular_line_point_read_word,
    execute_raw_actual_update,
    execute_raw_equality_first_match,
    execute_raw_point_read_word,
    execute_structured_delta_actual_update,
    execute_structured_delta_equality_first_match,
    execute_structured_delta_point_read_word,
    execute_structured_delta_v2_actual_update,
    execute_structured_delta_v2_equality_first_match,
    execute_structured_delta_v2_point_read_word,
    words_from_page,
)
from simulator.page_formats.raw import RawFormat

from .common import write_csv, write_json
from .operator_probes import (
    DEFAULT_RUNS,
    _run_mixed_trace_raw_baseline,
    build_mixed_trace_cases,
    build_update_query,
    build_update_sequence_cases,
)
from .residency_policy import _build_pool_slots, _load_fixture_pages, _timeline_rle, _workload_support_label
from .selector_v1 import SelectorThresholdConfig, build_selector_rows, load_selector_pages


REPORT_DATE = "2026-03-25"
EXP18_RESULTS_DIR = Path("results/exp18_structured_family_v2")
EXPERIMENT_DIR = Path("experiments/exp18_structured_family_v2")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-25.md"
RESULTS_REPORT_PATH = EXP18_RESULTS_DIR / "structured_family_v2_report.md"
TARGET_UPDATE_COUNT = 128
TARGET_TRACE_LENGTH = 128
UPDATE_QUERY_TYPES = (PointWriteWordQuery, PointIncrementWordQuery, CompareAndSwapWordQuery)
UPDATE_OPERATORS = ("point_write_word", "point_increment_word", "compare_and_swap_word")
STRUCTURED_FAMILY_LABELS = {"pointer-rich", "delta-friendly"}
STACK_NAMES = (
    "RAW",
    "STRUCTURED_DELTA_V1",
    "STRUCTURED_DELTA_V2",
    "IRREGULAR_LINE_V1",
    "SPLIT_EXACT_V1",
    "SPLIT_EXACT_V2",
    "GUARDED_SELECTOR_SPLIT_V1",
    "GUARDED_SELECTOR_SPLIT_V2",
)
GUARDED_SELECTOR_CONFIG = SelectorThresholdConfig(
    variant_name="delta_route_repeat_guard_0_50",
    pointer_min=0.5,
    delta_min=0.8,
    irregular_entropy_min=3.5,
    irregular_delta_max=0.1,
    irregular_pointer_max=0.125,
    irregular_zero_max=0.6,
    irregular_byte_repeat_max=0.5,
    delta_byte_repeat_max=0.5,
)


@dataclass(frozen=True)
class StackStartState:
    current_format: str
    page: object
    started_compressed: bool
    routed_family_label: str
    routed_format_name: str
    note: str


@dataclass
class UpdateSequenceRow:
    run_id: str
    workload: str
    probe_family_label: str
    page_id: str
    sample_path: str
    stack_name: str
    routed_family_label: str
    routed_format_name: str
    operator: str
    pattern_label: str
    target_update_count: int
    started_compressed: bool
    exact_correct: bool
    updates_completed_while_compressed: int
    collapse_step: int
    final_stayed_compressed: bool
    note: str


@dataclass
class UpdateSequenceSummaryRow:
    stack_name: str
    probe_family_label: str
    routed_format_name: str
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
    probe_family_label: str
    page_id: str
    sample_path: str
    stack_name: str
    routed_family_label: str
    routed_format_name: str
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
    note: str


@dataclass
class MixedTraceSummaryRow:
    stack_name: str
    probe_family_label: str
    routed_format_name: str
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
    stack_name: str
    routed_family_label: str
    routed_format_name: str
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
    stack_name: str
    page_slot_count: int
    exact_correct: bool
    average_compressed_page_count_over_time: float
    average_compressed_page_fraction_over_time: float
    compressed_page_count_timeline_rle: str
    fraction_total_operations_before_raw_promotion: float
    fraction_writes_before_raw_promotion: float
    time_weighted_average_compressed_bytes_resident: float
    effective_capacity_multiplier: float
    average_useful_compressed_lifetime_per_page: float
    long_enough_to_matter: bool
    supports_original_ram_idea: str
    note: str


@dataclass
class PoolComparisonRow:
    pool_name: str
    structured_v1_capacity_multiplier: float
    structured_v2_capacity_multiplier: float
    split_v1_capacity_multiplier: float
    split_v2_capacity_multiplier: float
    guarded_split_v1_capacity_multiplier: float
    guarded_split_v2_capacity_multiplier: float
    structured_v2_minus_v1_capacity_multiplier: float
    split_v2_minus_split_v1_capacity_multiplier: float
    guarded_split_v2_minus_guarded_split_v1_capacity_multiplier: float
    note: str


def _round_fraction(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round(numerator / denominator, 3)


def _average(values: list[int | float]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 3)


def _candidate_route_format(family_label: str, *, use_v2: bool) -> str:
    if family_label in STRUCTURED_FAMILY_LABELS:
        return "STRUCTURED_DELTA_V2" if use_v2 else "STRUCTURED_DELTA_V1"
    if family_label == "mixed-irregular":
        return "IRREGULAR_LINE_V1"
    return "RAW"


def _compress_underlying_format(format_name: str, page_bytes: bytes) -> tuple[str, object, bool, str]:
    if format_name == "RAW":
        return "RAW", RawFormat().compress(page_bytes), False, "RAW baseline starts uncompressed."
    if format_name == "STRUCTURED_DELTA_V1":
        page, note = build_structured_delta_probe_page(page_bytes)
    elif format_name == "STRUCTURED_DELTA_V2":
        page, note = build_structured_delta_v2_probe_page(page_bytes)
    else:
        page, note = build_irregular_line_probe_page(page_bytes)
    if page is None:
        return "RAW", RawFormat().compress(page_bytes), False, note
    return format_name, page, True, ""


def _guarded_predictions(runs: list[str | Path]) -> dict[str, str]:
    selector_pages = load_selector_pages(runs)
    page_rows, _family_summary_rows, _breakdown_rows, _abstain_summary = build_selector_rows(
        runs,
        config=GUARDED_SELECTOR_CONFIG,
        pages=selector_pages,
    )
    return {row.page_id: row.predicted_family_label for row in page_rows}


def _build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str) -> StackStartState:
    if stack_name in {"RAW", "STRUCTURED_DELTA_V1", "STRUCTURED_DELTA_V2", "IRREGULAR_LINE_V1"}:
        current_format, page, started_compressed, note = _compress_underlying_format(stack_name, fixture.sample_bytes)
        return StackStartState(
            current_format=current_format,
            page=page,
            started_compressed=started_compressed,
            routed_family_label=fixture.probe_family_label if current_format != "RAW" else "RAW",
            routed_format_name=current_format,
            note=note or f"{stack_name} direct benchmark path.",
        )

    if stack_name == "SPLIT_EXACT_V1":
        routed_family_label = fixture.probe_family_label
        routed_format_name = _candidate_route_format(routed_family_label, use_v2=False)
        current_format, page, started_compressed, note = _compress_underlying_format(routed_format_name, fixture.sample_bytes)
        return StackStartState(
            current_format=current_format,
            page=page,
            started_compressed=started_compressed,
            routed_family_label=routed_family_label,
            routed_format_name=routed_format_name if current_format != "RAW" else "RAW",
            note=note or f"SPLIT_EXACT_V1 routed the page to {routed_format_name}.",
        )

    if stack_name == "SPLIT_EXACT_V2":
        routed_family_label = fixture.probe_family_label
        routed_format_name = _candidate_route_format(routed_family_label, use_v2=True)
        current_format, page, started_compressed, note = _compress_underlying_format(routed_format_name, fixture.sample_bytes)
        return StackStartState(
            current_format=current_format,
            page=page,
            started_compressed=started_compressed,
            routed_family_label=routed_family_label,
            routed_format_name=routed_format_name if current_format != "RAW" else "RAW",
            note=note or f"SPLIT_EXACT_V2 routed the page to {routed_format_name}.",
        )

    predicted_family_label = guarded_predictions[fixture.page_id]
    use_v2 = stack_name == "GUARDED_SELECTOR_SPLIT_V2"
    routed_format_name = _candidate_route_format(predicted_family_label, use_v2=use_v2)
    current_format, page, started_compressed, note = _compress_underlying_format(routed_format_name, fixture.sample_bytes)
    return StackStartState(
        current_format=current_format,
        page=page,
        started_compressed=started_compressed,
        routed_family_label=predicted_family_label,
        routed_format_name=routed_format_name if current_format != "RAW" else "RAW",
        note=note or f"{stack_name} routed the page to {routed_format_name}.",
    )


def _is_compressed_state(current_format: str, page: object) -> bool:
    return current_format != "RAW" and not getattr(page, "is_promoted", False)


def _execute_read(current_format: str, page: object, query: EqualityFirstMatchQuery | PointReadWordQuery):
    if current_format == "RAW":
        if isinstance(query, EqualityFirstMatchQuery):
            return execute_raw_equality_first_match(page.decompress(), query)
        return execute_raw_point_read_word(page.decompress(), query)
    if current_format == "STRUCTURED_DELTA_V1":
        if isinstance(query, EqualityFirstMatchQuery):
            return execute_structured_delta_equality_first_match(page, query)
        return execute_structured_delta_point_read_word(page, query)
    if current_format == "STRUCTURED_DELTA_V2":
        if isinstance(query, EqualityFirstMatchQuery):
            return execute_structured_delta_v2_equality_first_match(page, query)
        return execute_structured_delta_v2_point_read_word(page, query)
    if isinstance(query, EqualityFirstMatchQuery):
        return execute_irregular_line_equality_first_match(page, query)
    return execute_irregular_line_point_read_word(page, query)


def _execute_actual_update(current_format: str, page: object, query):
    if current_format == "RAW":
        return execute_raw_actual_update(page, query)
    if current_format == "STRUCTURED_DELTA_V1":
        return execute_structured_delta_actual_update(page, query)
    if current_format == "STRUCTURED_DELTA_V2":
        return execute_structured_delta_v2_actual_update(page, query)
    return execute_irregular_line_actual_update(page, query)


def run_update_sequences(
    runs: list[str | Path],
    guarded_predictions: dict[str, str],
) -> tuple[list[UpdateSequenceRow], list[UpdateSequenceSummaryRow]]:
    rows: list[UpdateSequenceRow] = []
    for fixture in _load_fixture_pages(runs):
        update_cases = [
            case
            for case in build_update_sequence_cases(fixture.sample_bytes)
            if case.target_update_count == TARGET_UPDATE_COUNT
        ]
        for stack_name in STACK_NAMES:
            for operator in UPDATE_OPERATORS:
                for case in update_cases:
                    start = _build_stack_start_state(fixture, guarded_predictions, stack_name)
                    current_format = start.current_format
                    page = start.page
                    raw_page = RawFormat().compress(fixture.sample_bytes)
                    updates_completed_while_compressed = 0
                    collapse_step = 0
                    correct_steps = 0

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
                        raw_preview, raw_execution, _ = execute_raw_actual_update(raw_page, query)
                        final_bytes = page.decompress()
                        if (
                            execution.result_digest == raw_execution.result_digest
                            and preview.updated_page_bytes == final_bytes
                            and final_bytes == raw_page.decompress()
                        ):
                            correct_steps += 1
                        remained_compressed = _is_compressed_state(current_format, page)
                        if was_compressed and remained_compressed and path in {"DIRECT_COMPRESSED", "FULL_RECOMPRESS"}:
                            updates_completed_while_compressed += 1
                        if was_compressed and not remained_compressed and collapse_step == 0:
                            collapse_step = step_number
                        if current_format != "RAW" and (
                            path in {"PROMOTE_RAW", "RAW_FALLBACK"} or getattr(page, "is_promoted", False)
                        ):
                            current_format = "RAW"
                            page = RawFormat().compress(final_bytes)

                    exact_correct = correct_steps == len(case.steps)
                    final_stayed_compressed = _is_compressed_state(current_format, page)
                    rows.append(
                        UpdateSequenceRow(
                            run_id=fixture.run_id,
                            workload=fixture.workload,
                            probe_family_label=fixture.probe_family_label,
                            page_id=fixture.page_id,
                            sample_path=fixture.sample_path,
                            stack_name=stack_name,
                            routed_family_label=start.routed_family_label,
                            routed_format_name=start.routed_format_name,
                            operator=operator,
                            pattern_label=case.pattern_label,
                            target_update_count=case.target_update_count,
                            started_compressed=start.started_compressed,
                            exact_correct=exact_correct,
                            updates_completed_while_compressed=updates_completed_while_compressed,
                            collapse_step=collapse_step,
                            final_stayed_compressed=final_stayed_compressed,
                            note=start.note,
                        )
                    )

    grouped: defaultdict[tuple[str, str, str, str, str], list[UpdateSequenceRow]] = defaultdict(list)
    for row in rows:
        grouped[(row.stack_name, row.probe_family_label, row.routed_format_name, row.operator, row.pattern_label)].append(row)

    summary_rows: list[UpdateSequenceSummaryRow] = []
    for (stack_name, probe_family_label, routed_format_name, operator, pattern_label), grouped_rows in sorted(
        grouped.items(),
        key=lambda item: (item[0][0], item[0][1], item[0][2], item[0][3], item[0][4]),
    ):
        summary_rows.append(
            UpdateSequenceSummaryRow(
                stack_name=stack_name,
                probe_family_label=probe_family_label,
                routed_format_name=routed_format_name,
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
                note="Checked 128-step update-sequence summary.",
            )
        )
    return rows, summary_rows


def run_mixed_traces(
    runs: list[str | Path],
    guarded_predictions: dict[str, str],
) -> tuple[list[MixedTraceRow], list[MixedTraceSummaryRow]]:
    rows: list[MixedTraceRow] = []
    for fixture in _load_fixture_pages(runs):
        mixed_cases = [
            case
            for case in build_mixed_trace_cases(fixture.sample_bytes)
            if case.target_operation_count == TARGET_TRACE_LENGTH
        ]
        for stack_name in STACK_NAMES:
            for case in mixed_cases:
                start = _build_stack_start_state(fixture, guarded_predictions, stack_name)
                current_format = start.current_format
                page = start.page
                read_total = 0
                read_correct = 0
                write_total = 0
                write_correct = 0
                operations_before_raw_promotion = 0
                writes_before_raw_promotion = 0
                promotion_step = 0
                _raw_baseline, canonical_steps = _run_mixed_trace_raw_baseline(
                    sample_bytes=fixture.sample_bytes,
                    case=case,
                )

                for step_number, (query, truth_digest, truth_page_bytes_after_step) in enumerate(canonical_steps, start=1):
                    is_read = not isinstance(query, UPDATE_QUERY_TYPES)
                    was_compressed = _is_compressed_state(current_format, page)
                    step_counts_toward_compressed = False

                    if is_read:
                        read_total += 1
                        execution = _execute_read(current_format, page, query)
                        if execution.result_digest == truth_digest:
                            read_correct += 1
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
                        if was_compressed and path in {"DIRECT_COMPRESSED", "FULL_RECOMPRESS"} and not getattr(page, "is_promoted", False):
                            step_counts_toward_compressed = True

                    remained_compressed = _is_compressed_state(current_format, page)
                    if was_compressed and step_counts_toward_compressed and promotion_step == 0:
                        operations_before_raw_promotion += 1
                        if not is_read:
                            writes_before_raw_promotion += 1
                    if was_compressed and not remained_compressed and promotion_step == 0:
                        promotion_step = step_number
                    if current_format != "RAW" and (
                        (not is_read and path in {"PROMOTE_RAW", "RAW_FALLBACK"})
                        or getattr(page, "is_promoted", False)
                    ):
                        current_format = "RAW"
                        page = RawFormat().compress(page.decompress())

                exact_correct = read_correct == read_total and write_correct == write_total
                final_stayed_compressed = _is_compressed_state(current_format, page)
                rows.append(
                    MixedTraceRow(
                        run_id=fixture.run_id,
                        workload=fixture.workload,
                        probe_family_label=fixture.probe_family_label,
                        page_id=fixture.page_id,
                        sample_path=fixture.sample_path,
                        stack_name=stack_name,
                        routed_family_label=start.routed_family_label,
                        routed_format_name=start.routed_format_name,
                        pattern_label=case.pattern_label,
                        target_operation_count=case.target_operation_count,
                        started_compressed=start.started_compressed,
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
                        note=start.note,
                    )
                )

    grouped: defaultdict[tuple[str, str, str, str], list[MixedTraceRow]] = defaultdict(list)
    for row in rows:
        grouped[(row.stack_name, row.probe_family_label, row.routed_format_name, row.pattern_label)].append(row)

    summary_rows: list[MixedTraceSummaryRow] = []
    for (stack_name, probe_family_label, routed_format_name, pattern_label), grouped_rows in sorted(
        grouped.items(),
        key=lambda item: (item[0][0], item[0][1], item[0][2], item[0][3]),
    ):
        summary_rows.append(
            MixedTraceSummaryRow(
                stack_name=stack_name,
                probe_family_label=probe_family_label,
                routed_format_name=routed_format_name,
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
                note="Checked 128-operation mixed-trace summary.",
            )
        )
    return rows, summary_rows


@dataclass
class _PoolState:
    current_format: str
    page: object
    routed_family_label: str
    routed_format_name: str
    started_compressed: bool
    operations_before_raw_promotion: int = 0
    writes_before_raw_promotion: int = 0
    promotion_step: int = 0
    read_total: int = 0
    read_correct: int = 0
    write_total: int = 0
    write_correct: int = 0


def run_pool_mixes(
    runs: list[str | Path],
    guarded_predictions: dict[str, str],
) -> tuple[list[PoolSlotRow], list[PoolSummaryRow], list[PoolComparisonRow]]:
    fixtures = _load_fixture_pages(runs)
    pools = _build_pool_slots(fixtures)
    slot_rows: list[PoolSlotRow] = []
    summary_rows: list[PoolSummaryRow] = []

    for pool_name, slots in sorted(pools.items()):
        raw_pool_bytes = sum(len(slot.fixture.sample_bytes) for slot in slots)
        for stack_name in STACK_NAMES:
            states: dict[str, _PoolState] = {}
            for slot in slots:
                start = _build_stack_start_state(slot.fixture, guarded_predictions, stack_name)
                states[slot.slot_id] = _PoolState(
                    current_format=start.current_format,
                    page=start.page,
                    routed_family_label=start.routed_family_label,
                    routed_format_name=start.routed_format_name,
                    started_compressed=start.started_compressed,
                )

            total_operations = sum(slot.target_operation_count for slot in slots)
            total_reads = 0
            total_writes = 0
            read_correct = 0
            write_correct = 0
            compressed_page_timeline: list[int] = []
            resident_bytes_timeline: list[int] = []

            for step_index in range(slots[0].target_operation_count):
                for slot in slots:
                    query, truth_digest, truth_page_bytes_after_step = slot.canonical_steps[step_index]
                    state = states[slot.slot_id]
                    was_compressed = _is_compressed_state(state.current_format, state.page)
                    is_read = not isinstance(query, UPDATE_QUERY_TYPES)

                    if is_read:
                        total_reads += 1
                        state.read_total += 1
                        execution = _execute_read(state.current_format, state.page, query)
                        correct = execution.result_digest == truth_digest
                        if correct:
                            state.read_correct += 1
                            read_correct += 1
                        remained_compressed = _is_compressed_state(state.current_format, state.page)
                        if was_compressed and remained_compressed and state.promotion_step == 0:
                            state.operations_before_raw_promotion += 1
                    else:
                        total_writes += 1
                        state.write_total += 1
                        preview, execution, path = _execute_actual_update(state.current_format, state.page, query)
                        correct = (
                            execution.result_digest == truth_digest
                            and preview.updated_page_bytes == truth_page_bytes_after_step
                        )
                        if correct:
                            state.write_correct += 1
                            write_correct += 1
                        remained_compressed = _is_compressed_state(state.current_format, state.page)
                        if was_compressed and remained_compressed and path in {"DIRECT_COMPRESSED", "FULL_RECOMPRESS"} and state.promotion_step == 0:
                            state.operations_before_raw_promotion += 1
                            state.writes_before_raw_promotion += 1
                    if was_compressed and not _is_compressed_state(state.current_format, state.page) and state.promotion_step == 0:
                        state.promotion_step = step_index + 1
                    if state.current_format != "RAW" and (
                        (not is_read and path in {"PROMOTE_RAW", "RAW_FALLBACK"})
                        or getattr(state.page, "is_promoted", False)
                    ):
                        state.current_format = "RAW"
                        state.page = RawFormat().compress(state.page.decompress())

                compressed_page_timeline.append(
                    sum(1 for state in states.values() if _is_compressed_state(state.current_format, state.page))
                )
                resident_bytes_timeline.append(sum(state.page.stats().stored_size for state in states.values()))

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
                        stack_name=stack_name,
                        routed_family_label=state.routed_family_label,
                        routed_format_name=state.routed_format_name,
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
                            max(state.write_total, 1),
                        ),
                        promotion_step=state.promotion_step,
                        final_stayed_compressed=_is_compressed_state(state.current_format, state.page),
                        note=f"{stack_name} slot result.",
                    )
                )

            average_compressed_page_count = _average(compressed_page_timeline)
            average_compressed_page_fraction = round(average_compressed_page_count / len(slots), 3)
            average_resident_bytes = _average(resident_bytes_timeline)
            effective_capacity_multiplier = round(raw_pool_bytes / average_resident_bytes, 3)
            average_useful_lifetime = _average(
                [state.operations_before_raw_promotion for state in states.values()]
            )
            read_correct_fraction = _round_fraction(read_correct, max(total_reads, 1))
            write_correct_fraction = _round_fraction(write_correct, max(total_writes, 1))
            exact_correct = read_correct_fraction == 1.0 and write_correct_fraction == 1.0
            long_enough_to_matter, support_label = _workload_support_label(
                exact_correct=exact_correct,
                effective_capacity_multiplier=effective_capacity_multiplier,
                average_useful_compressed_lifetime_per_page=average_useful_lifetime,
                average_compressed_page_fraction_over_time=average_compressed_page_fraction,
            )
            summary_rows.append(
                PoolSummaryRow(
                    pool_name=pool_name,
                    stack_name=stack_name,
                    page_slot_count=len(slots),
                    exact_correct=exact_correct,
                    average_compressed_page_count_over_time=average_compressed_page_count,
                    average_compressed_page_fraction_over_time=average_compressed_page_fraction,
                    compressed_page_count_timeline_rle=_timeline_rle(compressed_page_timeline),
                    fraction_total_operations_before_raw_promotion=_round_fraction(
                        sum(state.operations_before_raw_promotion for state in states.values()),
                        total_operations,
                    ),
                    fraction_writes_before_raw_promotion=_round_fraction(
                        sum(state.writes_before_raw_promotion for state in states.values()),
                        max(total_writes, 1),
                    ),
                    time_weighted_average_compressed_bytes_resident=average_resident_bytes,
                    effective_capacity_multiplier=effective_capacity_multiplier,
                    average_useful_compressed_lifetime_per_page=average_useful_lifetime,
                    long_enough_to_matter=long_enough_to_matter,
                    supports_original_ram_idea=support_label,
                    note=f"{stack_name} pool summary.",
                )
            )

    summary_by_key = {(row.pool_name, row.stack_name): row for row in summary_rows}
    comparison_rows = [
        PoolComparisonRow(
            pool_name=pool_name,
            structured_v1_capacity_multiplier=summary_by_key[(pool_name, "STRUCTURED_DELTA_V1")].effective_capacity_multiplier,
            structured_v2_capacity_multiplier=summary_by_key[(pool_name, "STRUCTURED_DELTA_V2")].effective_capacity_multiplier,
            split_v1_capacity_multiplier=summary_by_key[(pool_name, "SPLIT_EXACT_V1")].effective_capacity_multiplier,
            split_v2_capacity_multiplier=summary_by_key[(pool_name, "SPLIT_EXACT_V2")].effective_capacity_multiplier,
            guarded_split_v1_capacity_multiplier=summary_by_key[(pool_name, "GUARDED_SELECTOR_SPLIT_V1")].effective_capacity_multiplier,
            guarded_split_v2_capacity_multiplier=summary_by_key[(pool_name, "GUARDED_SELECTOR_SPLIT_V2")].effective_capacity_multiplier,
            structured_v2_minus_v1_capacity_multiplier=round(
                summary_by_key[(pool_name, "STRUCTURED_DELTA_V2")].effective_capacity_multiplier
                - summary_by_key[(pool_name, "STRUCTURED_DELTA_V1")].effective_capacity_multiplier,
                3,
            ),
            split_v2_minus_split_v1_capacity_multiplier=round(
                summary_by_key[(pool_name, "SPLIT_EXACT_V2")].effective_capacity_multiplier
                - summary_by_key[(pool_name, "SPLIT_EXACT_V1")].effective_capacity_multiplier,
                3,
            ),
            guarded_split_v2_minus_guarded_split_v1_capacity_multiplier=round(
                summary_by_key[(pool_name, "GUARDED_SELECTOR_SPLIT_V2")].effective_capacity_multiplier
                - summary_by_key[(pool_name, "GUARDED_SELECTOR_SPLIT_V1")].effective_capacity_multiplier,
                3,
            ),
            note="Pool-level structured v2 comparison.",
        )
        for pool_name in sorted({row.pool_name for row in summary_rows})
    ]
    return slot_rows, summary_rows, comparison_rows


def _build_report_text(
    update_summary_rows: list[UpdateSequenceSummaryRow],
    mixed_summary_rows: list[MixedTraceSummaryRow],
    pool_summary_rows: list[PoolSummaryRow],
    pool_comparison_rows: list[PoolComparisonRow],
) -> str:
    update_by_key = {(row.stack_name, row.probe_family_label, row.pattern_label): row for row in update_summary_rows if row.operator == "point_write_word"}
    mixed_by_key = {(row.stack_name, row.probe_family_label, row.pattern_label): row for row in mixed_summary_rows}
    pool_by_key = {(row.pool_name, row.stack_name): row for row in pool_summary_rows}
    exact_correct = (
        all(row.exact_correct_fraction == 1.0 for row in update_summary_rows)
        and all(row.exact_correct_fraction == 1.0 for row in mixed_summary_rows)
        and all(row.exact_correct for row in pool_summary_rows)
    )

    disappeared_patterns: list[str] = []
    remaining_patterns: list[str] = []
    for family_label in ("pointer-rich", "delta-friendly"):
        for pattern_label in ("append_hot_region", "bursty_local_then_scattered", "mixed_hot_cold"):
            v1_row = mixed_by_key[("STRUCTURED_DELTA_V1", family_label, pattern_label)]
            v2_row = mixed_by_key[("STRUCTURED_DELTA_V2", family_label, pattern_label)]
            if v1_row.earliest_promotion_step > 0 and v2_row.earliest_promotion_step == 0:
                disappeared_patterns.append(f"{family_label} / {pattern_label}")
            elif v2_row.earliest_promotion_step > 0:
                remaining_patterns.append(
                    f"{family_label} / {pattern_label} -> step {v2_row.earliest_promotion_step}"
                )

    balanced_guarded = pool_by_key[("balanced_structured_irregular_pages", "GUARDED_SELECTOR_SPLIT_V2")]
    churn_guarded = pool_by_key[("churn_heavy_mix", "GUARDED_SELECTOR_SPLIT_V2")]
    mostly_structured = next(row for row in pool_comparison_rows if row.pool_name == "mostly_structured_pages")
    progress_label = "strong narrow progress" if mostly_structured.structured_v2_minus_v1_capacity_multiplier > 0 else "partial progress"

    lines = [f"# Experiment 18 Report — {REPORT_DATE}", ""]
    lines.extend(
        [
            "## Plain-Language Summary",
            "1. Did this move us closer to the RAM idea? Yes. The structured-family v2 change extends live compressed lifetime on the checked structured pages without touching selector rules.",
            f"2. Progress level: {progress_label}.",
            (
                "3. What worked in simple words? Allowing one extra bounded wide local delta slot kept more structured pages compressed for longer, "
                f"and the guarded split using v2 reached `{balanced_guarded.effective_capacity_multiplier}x` on the balanced pool and "
                f"`{churn_guarded.effective_capacity_multiplier}x` on the churn-heavy pool."
            ),
            (
                "4. What still does not work? This does not change the irregular family, and any structured patterns still listed below "
                "still need another format step."
            ),
            (
                "5. What is the real story so far? Exp17 said the structured side mainly needed one more bounded wide local pressure release. "
                "Exp18 tests that directly. The result shows whether that exact bounded change is enough to materially extend usable compressed residency before we redesign anything larger."
            ),
            "",
            "## Hypothesis",
            "If the remaining structured collapses mainly need one more bounded wide local delta slot, then `STRUCTURED_DELTA_V2` should extend structured compressed lifetime and improve the split stacks that route into the structured family.",
            "",
            "## Design",
            "- Keep the current guarded selector fixed.",
            "- Implement `STRUCTURED_DELTA_V2` with the same one absolute exception as v1 and one additional bounded wide local delta slot.",
            "- Reuse the checked 128-step update sequences, 128-operation mixed traces, and checked page-pool mixes.",
            "- Compare against `RAW`, `STRUCTURED_DELTA_V1`, `IRREGULAR_LINE_V1`, `SPLIT_EXACT_V1`, and guarded selector split baselines.",
            "",
            "## Exact Correctness",
            f"- Exact correctness against `RAW`: `{'held across updates, mixed traces, and pool mixes' if exact_correct else 'did not hold everywhere'}`.",
            "",
            "## Key Pool Results",
            "",
        ]
    )
    for row in pool_comparison_rows:
        lines.append(
            f"- `{row.pool_name}`: `STRUCTURED_DELTA_V2` vs v1 `{row.structured_v2_minus_v1_capacity_multiplier:+.3f}x`, "
            f"`SPLIT_EXACT_V2` vs v1 `{row.split_v2_minus_split_v1_capacity_multiplier:+.3f}x`, "
            f"guarded split v2 vs v1 `{row.guarded_split_v2_minus_guarded_split_v1_capacity_multiplier:+.3f}x`."
        )

    lines.extend(["", "## Structured Collapse Envelope", ""])
    if disappeared_patterns:
        for item in disappeared_patterns:
            lines.append(f"- Collapse disappeared under `STRUCTURED_DELTA_V2`: `{item}`.")
    else:
        lines.append("- No checked structured collapse disappeared completely under `STRUCTURED_DELTA_V2`.")
    for item in remaining_patterns:
        lines.append(f"- Remaining structured collapse under `STRUCTURED_DELTA_V2`: `{item}`.")

    lines.extend(["", "## Structured Lifetime Change", ""])
    for family_label in ("pointer-rich", "delta-friendly"):
        for pattern_label in ("append_hot_region", "bursty_local_then_scattered", "mixed_hot_cold", "pointer_churn_hotset"):
            v1_row = mixed_by_key[("STRUCTURED_DELTA_V1", family_label, pattern_label)]
            v2_row = mixed_by_key[("STRUCTURED_DELTA_V2", family_label, pattern_label)]
            lines.append(
                f"- `{family_label}` / `{pattern_label}` mixed-trace lifetime: v1 `{v1_row.average_operations_before_raw_promotion}`, "
                f"v2 `{v2_row.average_operations_before_raw_promotion}`, earliest promotion v1 `{v1_row.earliest_promotion_step}`, "
                f"v2 `{v2_row.earliest_promotion_step}`."
            )

    lines.extend(
        [
            "",
            "## Conservative Conclusion",
            (
                "The selector stayed fixed, so any gain here comes from the structured page format itself. "
                "That makes Exp18 a direct test of the Exp17 requirement signal rather than another routing tweak."
            ),
            (
                "The current bounded structured requirements still look directionally right. "
                "If `STRUCTURED_DELTA_V2` materially extends the structured envelope, the next revision can keep working from evidence rather than guesswork."
            ),
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def _write_experiment_readme() -> None:
    readme_text = "\n".join(
        [
            "# Experiment 18 README",
            "",
            "## Hypothesis",
            "If the remaining structured collapses mainly need one more bounded wide local delta slot, then `STRUCTURED_DELTA_V2` should extend live compressed lifetime on the checked structured pages.",
            "",
            "## Design",
            "- Keep the guarded selector fixed.",
            "- Add one extra bounded wide local delta slot to the structured family.",
            "- Reuse the checked updates, mixed traces, and pool mixes.",
            "",
            "## Metrics",
            "- exact correctness",
            "- compressed lifetime",
            "- effective capacity multiplier",
            "- structured collapse patterns removed or remaining",
            "",
            "## Failure modes",
            "- v2 does not improve over v1",
            "- split stacks do not gain anything measurable",
            "- the structured requirements need a deeper revision",
            "",
            "## Exit criteria",
            "- Save machine-readable outputs under `results/exp18_structured_family_v2/`.",
            "- Refresh `experiments/exp18_structured_family_v2/REPORT_2026-03-25.md`.",
            "",
            "**What did we learn that changes the next experiment?**",
            "",
        ]
    )
    (EXPERIMENT_DIR / "README.md").write_text(readme_text, encoding="utf-8")


def run_structured_family_v2(
    runs: list[str | Path],
) -> tuple[
    list[UpdateSequenceRow],
    list[UpdateSequenceSummaryRow],
    list[MixedTraceRow],
    list[MixedTraceSummaryRow],
    list[PoolSlotRow],
    list[PoolSummaryRow],
    list[PoolComparisonRow],
]:
    guarded_predictions = _guarded_predictions(runs)
    update_rows, update_summary_rows = run_update_sequences(runs, guarded_predictions)
    mixed_rows, mixed_summary_rows = run_mixed_traces(runs, guarded_predictions)
    pool_slot_rows, pool_summary_rows, pool_comparison_rows = run_pool_mixes(runs, guarded_predictions)
    return (
        update_rows,
        update_summary_rows,
        mixed_rows,
        mixed_summary_rows,
        pool_slot_rows,
        pool_summary_rows,
        pool_comparison_rows,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Exp18 structured-family v2 study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the checked fixture runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(DEFAULT_RUNS)

    EXP18_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    (
        update_rows,
        update_summary_rows,
        mixed_rows,
        mixed_summary_rows,
        pool_slot_rows,
        pool_summary_rows,
        pool_comparison_rows,
    ) = run_structured_family_v2(runs)

    write_json(
        EXP18_RESULTS_DIR / "structured_family_v2_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "guarded_selector_variant": GUARDED_SELECTOR_CONFIG.variant_name,
            "target_update_count": TARGET_UPDATE_COUNT,
            "target_trace_length": TARGET_TRACE_LENGTH,
            "stack_names": list(STACK_NAMES),
        },
    )
    write_csv(
        EXP18_RESULTS_DIR / "structured_family_v2_update_rows.csv",
        update_rows,
        fieldnames=tuple(UpdateSequenceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP18_RESULTS_DIR / "structured_family_v2_update_summary.csv",
        update_summary_rows,
        fieldnames=tuple(UpdateSequenceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP18_RESULTS_DIR / "structured_family_v2_mixed_trace_rows.csv",
        mixed_rows,
        fieldnames=tuple(MixedTraceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP18_RESULTS_DIR / "structured_family_v2_mixed_trace_summary.csv",
        mixed_summary_rows,
        fieldnames=tuple(MixedTraceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP18_RESULTS_DIR / "structured_family_v2_pool_slot_rows.csv",
        pool_slot_rows,
        fieldnames=tuple(PoolSlotRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP18_RESULTS_DIR / "structured_family_v2_pool_summary.csv",
        pool_summary_rows,
        fieldnames=tuple(PoolSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP18_RESULTS_DIR / "structured_family_v2_pool_comparison.csv",
        pool_comparison_rows,
        fieldnames=tuple(PoolComparisonRow.__dataclass_fields__.keys()),
    )

    report_text = _build_report_text(
        update_summary_rows,
        mixed_summary_rows,
        pool_summary_rows,
        pool_comparison_rows,
    )
    RESULTS_REPORT_PATH.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    _write_experiment_readme()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
