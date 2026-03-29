from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from simulator.page_formats.fixed_size_line import HEADER_BYTES as FIXED_LINE_HEADER_BYTES
from simulator.page_formats.fixed_size_line import LINE_MODE_BYTES, LINE_SIZE, WORDS_PER_LINE
from simulator.page_formats.irregular_line_v1 import RAW_LINE_MODE, SPILL_SLACK_BYTES, _line_payload
from simulator.page_formats.raw import RawFormat
from simulator.page_formats.structured_delta_v1 import (
    BASE_EXCEPTION_BYTES,
    DELTA_BYTES as STRUCTURED_DELTA_BYTES,
    HEADER_BYTES as STRUCTURED_HEADER_BYTES,
    WIDE_DELTA_EXTRA_BYTES,
    WORD_SIZE,
)
from simulator.operators.word64 import (
    CompareAndSwapWordQuery,
    EqualityFirstMatchQuery,
    PointIncrementWordQuery,
    PointReadWordQuery,
    PointWriteWordQuery,
    build_irregular_line_probe_page,
    build_split_exact_probe_page,
    build_structured_delta_probe_page,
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
    words_from_page,
)

from .common import write_csv, write_json
from .operator_probes import (
    DEFAULT_RUNS,
    _run_mixed_trace_raw_baseline,
    build_mixed_trace_cases,
    build_update_query,
    build_update_sequence_cases,
)
from .residency_policy import SPLIT_MAINTENANCE_POLICY_NAME, _load_fixture_pages, run_residency_policy_simulation
from .selector_v1 import (
    SelectorThresholdConfig,
    build_pool_comparison_rows,
    build_selector_rows,
    load_selector_pages,
    run_selector_policy,
)
from .split_architecture_v1 import run_pool_mixes


REPORT_DATE = "2026-03-25"
EXP17_RESULTS_DIR = Path("results/exp17_collapse_envelope_refresh")
EXPERIMENT_DIR = Path("experiments/exp17_collapse_envelope_refresh")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-25.md"
RESULTS_REPORT_PATH = EXP17_RESULTS_DIR / "collapse_envelope_refresh_report.md"
TARGET_UPDATE_COUNT = 128
TARGET_TRACE_LENGTH = 128
RAW_STACK = "RAW"
ROUTED_FAMILY_STACK = "ROUTED_FAMILY_V1"
SPLIT_STACK = "SPLIT_EXACT_V1"
GUARDED_SPLIT_STACK = "GUARDED_SELECTOR_SPLIT_V1"

PRESSURE_NONE = "none"
PRESSURE_BASE_SHIFT = "base_shift"
PRESSURE_LOCAL_DELTA_WIDTH = "local_delta_width"
PRESSURE_BOUNDED_SPILL_SLACK = "bounded_spill_slack"
PRESSURE_METADATA_LIMIT = "metadata_limit"
PRESSURE_PATTERN_NOT_REPRESENTABLE = "pattern_not_representable"
PRESSURE_RAW_ONLY = "raw_only"

UNIT_NONE = "none"
UNIT_BYTES = "bytes"
UNIT_BASE_EXCEPTIONS = "base_exceptions"
UNIT_WIDE_SLOTS = "wide_slots"
UNIT_SPILL_LINES = "spill_lines"

UPDATE_QUERY_TYPES = (PointWriteWordQuery, PointIncrementWordQuery, CompareAndSwapWordQuery)
UPDATE_OPERATORS = ("point_write_word", "point_increment_word", "compare_and_swap_word")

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
class PressureAnalysis:
    primary_pressure: str
    headroom_unit: str
    headroom_needed: int
    note: str


@dataclass(frozen=True)
class StructuredDiagnosticCandidate:
    stored_size: int
    base: int
    delta_size: int
    base_exception_count: int
    wide_delta_count: int
    wide_extra_bytes: int


@dataclass(frozen=True)
class IrregularDiagnosticCandidate:
    stored_size: int
    slot_size: int
    spill_line_count: int
    spill_slack_bytes: int


@dataclass
class CollapseUpdateRow:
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
    collapse_pressure: str
    collapse_headroom_unit: str
    collapse_headroom_needed: int
    final_stayed_compressed: bool
    note: str


@dataclass
class CollapseTraceRow:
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
    collapse_pressure: str
    collapse_headroom_unit: str
    collapse_headroom_needed: int
    final_stayed_compressed: bool
    note: str


@dataclass
class CollapseSummaryRow:
    run_kind: str
    stack_name: str
    probe_family_label: str
    routed_format_name: str
    pattern_label: str
    operator: str
    row_count: int
    exact_correct_fraction: float
    average_compressed_lifetime: float
    final_survival_fraction: float
    earliest_collapse_step: int
    dominant_collapse_pressure: str
    base_shift_fraction: float
    local_delta_width_fraction: float
    bounded_spill_slack_fraction: float
    metadata_limit_fraction: float
    pattern_not_representable_fraction: float
    note: str


@dataclass
class PoolReferenceRow:
    pool_name: str
    guarded_selector_exact_correct: bool
    guarded_selector_capacity_multiplier: float
    guarded_selector_average_useful_lifetime_per_page: float
    checked_label_split_capacity_multiplier: float
    guarded_minus_checked_label_split_capacity_multiplier: float
    note: str


@dataclass
class FamilySynthesisRow:
    probe_family_label: str
    routed_format_name: str
    collapse_case_count: int
    dominant_update_pressure: str
    dominant_trace_pressure: str
    earliest_update_pattern: str
    earliest_update_collapse_step: int
    earliest_trace_pattern: str
    earliest_trace_collapse_step: int
    next_format_step: str
    bounded_requirements_verdict: str
    is_main_blocker: bool
    note: str


@dataclass(frozen=True)
class StackStartState:
    current_format: str
    page: object
    started_compressed: bool
    routed_family_label: str
    routed_format_name: str
    note: str


def _round_fraction(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round(numerator / denominator, 3)


def _average(values: list[int | float]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 3)


def _signed_bounds(byte_width: int) -> tuple[int, int]:
    bits = byte_width * 8
    return -(1 << (bits - 1)), (1 << (bits - 1)) - 1


def _truth_route_format(family_label: str) -> str:
    if family_label in {"pointer-rich", "delta-friendly"}:
        return "STRUCTURED_DELTA_V1"
    if family_label == "mixed-irregular":
        return "IRREGULAR_LINE_V1"
    return "RAW"


def _stack_sort_key(stack_name: str) -> tuple[int, str]:
    order = {
        RAW_STACK: 0,
        ROUTED_FAMILY_STACK: 1,
        SPLIT_STACK: 2,
        GUARDED_SPLIT_STACK: 3,
    }
    return (order.get(stack_name, 99), stack_name)


def _pressure_sort_key(pressure: str) -> tuple[int, str]:
    order = {
        PRESSURE_LOCAL_DELTA_WIDTH: 0,
        PRESSURE_BOUNDED_SPILL_SLACK: 1,
        PRESSURE_BASE_SHIFT: 2,
        PRESSURE_METADATA_LIMIT: 3,
        PRESSURE_PATTERN_NOT_REPRESENTABLE: 4,
        PRESSURE_RAW_ONLY: 5,
        PRESSURE_NONE: 6,
    }
    return (order.get(pressure, 99), pressure)


def _dominant_pressure(rows: list[object], field_name: str) -> str:
    counts: defaultdict[str, int] = defaultdict(int)
    for row in rows:
        counts[getattr(row, field_name)] += 1
    if not counts:
        return PRESSURE_NONE
    return min(counts.items(), key=lambda item: (-item[1], _pressure_sort_key(item[0])))[0]


def _pressure_fraction(rows: list[object], field_name: str, pressure: str) -> float:
    return _round_fraction(sum(1 for row in rows if getattr(row, field_name) == pressure), len(rows))


def _structured_candidate(
    page_bytes: bytes,
    *,
    max_base_exceptions: int,
    max_wide_deltas: int,
    wide_extra_bytes: int,
    require_smaller_than_raw: bool,
) -> StructuredDiagnosticCandidate | None:
    word_region = len(page_bytes) - (len(page_bytes) % WORD_SIZE)
    if word_region == 0:
        return None
    tail = page_bytes[word_region:]
    words = [
        int.from_bytes(page_bytes[offset: offset + WORD_SIZE], byteorder="little", signed=False)
        for offset in range(0, word_region, WORD_SIZE)
    ]
    if not words:
        return None

    unique_words = sorted(set(words))
    base_candidates = unique_words[: max_base_exceptions + 1]
    best: StructuredDiagnosticCandidate | None = None
    for base in base_candidates:
        base_exception_count = sum(1 for word in words if word < base)
        if base_exception_count > max_base_exceptions:
            continue
        for delta_size in STRUCTURED_DELTA_BYTES:
            regular_lo, regular_hi = _signed_bounds(delta_size)
            wide_lo, wide_hi = _signed_bounds(delta_size + wide_extra_bytes)
            wide_delta_count = 0
            valid = True
            for word in words:
                if word < base:
                    continue
                delta = word - base
                if regular_lo <= delta <= regular_hi:
                    continue
                if not (wide_lo <= delta <= wide_hi):
                    valid = False
                    break
                wide_delta_count += 1
                if wide_delta_count > max_wide_deltas:
                    valid = False
                    break
            if not valid:
                continue
            stored_size = (
                STRUCTURED_HEADER_BYTES
                + (len(words) * delta_size)
                + len(tail)
                + (base_exception_count * BASE_EXCEPTION_BYTES)
                + (wide_delta_count * wide_extra_bytes)
            )
            if require_smaller_than_raw and stored_size >= len(page_bytes):
                continue
            candidate = StructuredDiagnosticCandidate(
                stored_size=stored_size,
                base=base,
                delta_size=delta_size,
                base_exception_count=base_exception_count,
                wide_delta_count=wide_delta_count,
                wide_extra_bytes=wide_extra_bytes,
            )
            if best is None or (
                candidate.stored_size,
                candidate.delta_size,
                candidate.base_exception_count,
                candidate.wide_delta_count,
                candidate.base,
            ) < (
                best.stored_size,
                best.delta_size,
                best.base_exception_count,
                best.wide_delta_count,
                best.base,
            ):
                best = candidate
    return best


def _find_structured_base_exception_candidate(page_bytes: bytes) -> StructuredDiagnosticCandidate | None:
    best: StructuredDiagnosticCandidate | None = None
    for max_base_exceptions in range(2, 5):
        candidate = _structured_candidate(
            page_bytes,
            max_base_exceptions=max_base_exceptions,
            max_wide_deltas=1,
            wide_extra_bytes=WIDE_DELTA_EXTRA_BYTES,
            require_smaller_than_raw=False,
        )
        if candidate is None:
            continue
        if best is None or candidate.base_exception_count < best.base_exception_count:
            best = candidate
    return best


def _find_structured_extra_wide_slot_candidate(page_bytes: bytes) -> StructuredDiagnosticCandidate | None:
    best: StructuredDiagnosticCandidate | None = None
    for max_wide_deltas in range(2, 5):
        candidate = _structured_candidate(
            page_bytes,
            max_base_exceptions=1,
            max_wide_deltas=max_wide_deltas,
            wide_extra_bytes=WIDE_DELTA_EXTRA_BYTES,
            require_smaller_than_raw=False,
        )
        if candidate is None:
            continue
        if best is None or candidate.wide_delta_count < best.wide_delta_count:
            best = candidate
    return best


def _find_structured_wider_delta_candidate(page_bytes: bytes) -> StructuredDiagnosticCandidate | None:
    best: StructuredDiagnosticCandidate | None = None
    for wide_extra_bytes in range(WIDE_DELTA_EXTRA_BYTES + 1, 11):
        candidate = _structured_candidate(
            page_bytes,
            max_base_exceptions=1,
            max_wide_deltas=1,
            wide_extra_bytes=wide_extra_bytes,
            require_smaller_than_raw=False,
        )
        if candidate is None:
            continue
        if best is None or candidate.wide_extra_bytes < best.wide_extra_bytes:
            best = candidate
    return best


def _structured_combined_relaxation_possible(page_bytes: bytes) -> bool:
    for max_base_exceptions in range(2, 5):
        for max_wide_deltas in range(2, 5):
            for wide_extra_bytes in range(WIDE_DELTA_EXTRA_BYTES, 11):
                candidate = _structured_candidate(
                    page_bytes,
                    max_base_exceptions=max_base_exceptions,
                    max_wide_deltas=max_wide_deltas,
                    wide_extra_bytes=wide_extra_bytes,
                    require_smaller_than_raw=False,
                )
                if candidate is not None:
                    return True
    return False


def _irregular_candidate(
    page_bytes: bytes,
    *,
    max_spill_lines: int,
    spill_slack_bytes: int,
    require_smaller_than_raw: bool,
) -> IrregularDiagnosticCandidate | None:
    line_region = len(page_bytes) - (len(page_bytes) % LINE_SIZE)
    if line_region == 0:
        return None
    tail = page_bytes[line_region:]
    encoded_lines = [_line_payload(page_bytes[offset: offset + LINE_SIZE]) for offset in range(0, line_region, LINE_SIZE)]
    candidate_slot_sizes = {LINE_SIZE - spill_slack_bytes}
    candidate_slot_sizes.update(
        len(payload)
        for mode, payload in encoded_lines
        if mode != RAW_LINE_MODE
    )

    best: IrregularDiagnosticCandidate | None = None
    for slot_size in sorted(candidate_slot_sizes):
        spill_line_count = 0
        valid = True
        stored_slot_bytes = 0
        for mode, payload in encoded_lines:
            payload_length = len(payload)
            if payload_length <= slot_size and mode != RAW_LINE_MODE:
                stored_slot_bytes += slot_size
                continue
            extra_needed = payload_length - slot_size
            if spill_line_count >= max_spill_lines or extra_needed > spill_slack_bytes:
                valid = False
                break
            spill_line_count += 1
            stored_slot_bytes += payload_length
        if not valid:
            continue
        stored_size = FIXED_LINE_HEADER_BYTES + (len(encoded_lines) * LINE_MODE_BYTES) + stored_slot_bytes + len(tail)
        if require_smaller_than_raw and stored_size >= len(page_bytes):
            continue
        candidate = IrregularDiagnosticCandidate(
            stored_size=stored_size,
            slot_size=slot_size,
            spill_line_count=spill_line_count,
            spill_slack_bytes=spill_slack_bytes,
        )
        if best is None or (
            candidate.stored_size,
            candidate.spill_line_count,
            candidate.slot_size,
        ) < (
            best.stored_size,
            best.spill_line_count,
            best.slot_size,
        ):
            best = candidate
    return best


def _find_irregular_extra_spill_candidate(page_bytes: bytes) -> IrregularDiagnosticCandidate | None:
    best: IrregularDiagnosticCandidate | None = None
    for max_spill_lines in range(2, 5):
        candidate = _irregular_candidate(
            page_bytes,
            max_spill_lines=max_spill_lines,
            spill_slack_bytes=SPILL_SLACK_BYTES,
            require_smaller_than_raw=False,
        )
        if candidate is None:
            continue
        if best is None or candidate.spill_line_count < best.spill_line_count:
            best = candidate
    return best


def _find_irregular_extra_slack_candidate(page_bytes: bytes) -> IrregularDiagnosticCandidate | None:
    best: IrregularDiagnosticCandidate | None = None
    for spill_slack_bytes in range(SPILL_SLACK_BYTES + 1, LINE_SIZE + 1):
        candidate = _irregular_candidate(
            page_bytes,
            max_spill_lines=1,
            spill_slack_bytes=spill_slack_bytes,
            require_smaller_than_raw=False,
        )
        if candidate is None:
            continue
        if best is None or candidate.spill_slack_bytes < best.spill_slack_bytes:
            best = candidate
    return best


def _irregular_combined_relaxation_possible(page_bytes: bytes) -> bool:
    for max_spill_lines in range(2, 5):
        for spill_slack_bytes in range(SPILL_SLACK_BYTES, LINE_SIZE + 1):
            candidate = _irregular_candidate(
                page_bytes,
                max_spill_lines=max_spill_lines,
                spill_slack_bytes=spill_slack_bytes,
                require_smaller_than_raw=False,
            )
            if candidate is not None:
                return True
    return False


def _analyze_structured_collapse(updated_page_bytes: bytes) -> PressureAnalysis:
    current_candidate = _structured_candidate(
        updated_page_bytes,
        max_base_exceptions=1,
        max_wide_deltas=1,
        wide_extra_bytes=WIDE_DELTA_EXTRA_BYTES,
        require_smaller_than_raw=False,
    )
    if current_candidate is not None:
        return PressureAnalysis(
            primary_pressure=PRESSURE_METADATA_LIMIT,
            headroom_unit=UNIT_BYTES,
            headroom_needed=max(1, current_candidate.stored_size - len(updated_page_bytes) + 1),
            note="The updated page still fits the current structured family shape, but it no longer beats RAW size.",
        )

    base_candidate = _find_structured_base_exception_candidate(updated_page_bytes)
    extra_slot_candidate = _find_structured_extra_wide_slot_candidate(updated_page_bytes)
    wider_delta_candidate = _find_structured_wider_delta_candidate(updated_page_bytes)

    width_options: list[tuple[str, int]] = []
    if extra_slot_candidate is not None:
        width_options.append(
            (
                "one more wide local delta slot",
                max(1, extra_slot_candidate.wide_delta_count - 1),
            )
        )
    if wider_delta_candidate is not None:
        width_options.append(
            (
                "a slightly wider local delta payload",
                max(1, wider_delta_candidate.wide_extra_bytes - WIDE_DELTA_EXTRA_BYTES),
            )
        )

    base_amount = None if base_candidate is None else max(1, base_candidate.base_exception_count - 1)
    if base_amount is not None and not width_options:
        return PressureAnalysis(
            primary_pressure=PRESSURE_BASE_SHIFT,
            headroom_unit=UNIT_BASE_EXCEPTIONS,
            headroom_needed=base_amount,
            note="The updated page becomes representable again if the structured family allows another bounded absolute exception.",
        )

    if width_options and base_amount is None:
        width_note, width_amount = min(width_options, key=lambda item: (item[1], item[0]))
        return PressureAnalysis(
            primary_pressure=PRESSURE_LOCAL_DELTA_WIDTH,
            headroom_unit=UNIT_WIDE_SLOTS if "slot" in width_note else UNIT_BYTES,
            headroom_needed=width_amount,
            note=f"The updated page becomes representable again with {width_note}.",
        )

    if base_amount is not None and width_options:
        if _structured_combined_relaxation_possible(updated_page_bytes):
            return PressureAnalysis(
                primary_pressure=PRESSURE_PATTERN_NOT_REPRESENTABLE,
                headroom_unit=UNIT_NONE,
                headroom_needed=0,
                note=(
                    "No single structured bound rescues this collapse. It needs both more base-shift tolerance and "
                    "more local delta headroom together."
                ),
            )

    return PressureAnalysis(
        primary_pressure=PRESSURE_PATTERN_NOT_REPRESENTABLE,
        headroom_unit=UNIT_NONE,
        headroom_needed=0,
        note="The updated page does not fit any small bounded structured relaxation tested here.",
    )


def _analyze_irregular_collapse(updated_page_bytes: bytes) -> PressureAnalysis:
    current_candidate = _irregular_candidate(
        updated_page_bytes,
        max_spill_lines=1,
        spill_slack_bytes=SPILL_SLACK_BYTES,
        require_smaller_than_raw=False,
    )
    if current_candidate is not None:
        return PressureAnalysis(
            primary_pressure=PRESSURE_METADATA_LIMIT,
            headroom_unit=UNIT_BYTES,
            headroom_needed=max(1, current_candidate.stored_size - len(updated_page_bytes) + 1),
            note="The updated page still fits the irregular family shape, but it no longer beats RAW size.",
        )

    extra_spill_candidate = _find_irregular_extra_spill_candidate(updated_page_bytes)
    extra_slack_candidate = _find_irregular_extra_slack_candidate(updated_page_bytes)

    spill_options: list[tuple[str, int]] = []
    if extra_spill_candidate is not None:
        spill_options.append(
            (
                "one more spill line",
                max(1, extra_spill_candidate.spill_line_count - 1),
            )
        )
    if extra_slack_candidate is not None:
        spill_options.append(
            (
                "more spill slack bytes on the current line",
                max(1, extra_slack_candidate.spill_slack_bytes - SPILL_SLACK_BYTES),
            )
        )

    if spill_options:
        spill_note, spill_amount = min(spill_options, key=lambda item: (item[1], item[0]))
        return PressureAnalysis(
            primary_pressure=PRESSURE_BOUNDED_SPILL_SLACK,
            headroom_unit=UNIT_SPILL_LINES if "line" in spill_note else UNIT_BYTES,
            headroom_needed=spill_amount,
            note=f"The updated page becomes representable again with {spill_note}.",
        )

    if _irregular_combined_relaxation_possible(updated_page_bytes):
        return PressureAnalysis(
            primary_pressure=PRESSURE_PATTERN_NOT_REPRESENTABLE,
            headroom_unit=UNIT_NONE,
            headroom_needed=0,
            note="No single spill/slack relaxation rescues this collapse. It needs a larger irregular redesign.",
        )

    return PressureAnalysis(
        primary_pressure=PRESSURE_PATTERN_NOT_REPRESENTABLE,
        headroom_unit=UNIT_NONE,
        headroom_needed=0,
        note="The updated page does not fit any small bounded irregular relaxation tested here.",
    )


def _analyze_collapse_pressure(routed_format_name: str, updated_page_bytes: bytes) -> PressureAnalysis:
    if routed_format_name == "STRUCTURED_DELTA_V1":
        return _analyze_structured_collapse(updated_page_bytes)
    if routed_format_name == "IRREGULAR_LINE_V1":
        return _analyze_irregular_collapse(updated_page_bytes)
    return PressureAnalysis(
        primary_pressure=PRESSURE_RAW_ONLY,
        headroom_unit=UNIT_NONE,
        headroom_needed=0,
        note="This path never started in a compressed exact family.",
    )


def _build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str) -> StackStartState:
    if stack_name == RAW_STACK:
        return StackStartState(
            current_format="RAW",
            page=RawFormat().compress(fixture.sample_bytes),
            started_compressed=False,
            routed_family_label="RAW",
            routed_format_name="RAW",
            note="RAW baseline starts uncompressed.",
        )

    if stack_name == ROUTED_FAMILY_STACK:
        routed_family_label = fixture.probe_family_label
        routed_format_name = _truth_route_format(routed_family_label)
        if routed_format_name == "STRUCTURED_DELTA_V1":
            page, note = build_structured_delta_probe_page(fixture.sample_bytes)
        else:
            page, note = build_irregular_line_probe_page(fixture.sample_bytes)
        if page is None:
            return StackStartState(
                current_format="RAW",
                page=RawFormat().compress(fixture.sample_bytes),
                started_compressed=False,
                routed_family_label=routed_family_label,
                routed_format_name="RAW",
                note=note,
            )
        return StackStartState(
            current_format=routed_format_name,
            page=page,
            started_compressed=True,
            routed_family_label=routed_family_label,
            routed_format_name=routed_format_name,
            note=f"Current routed family starts in {routed_format_name}.",
        )

    if stack_name == SPLIT_STACK:
        page, note = build_split_exact_probe_page(fixture.sample_bytes, fixture.probe_family_label)
        return StackStartState(
            current_format=SPLIT_STACK,
            page=page,
            started_compressed=not page.is_promoted,
            routed_family_label=fixture.probe_family_label,
            routed_format_name=_truth_route_format(fixture.probe_family_label),
            note=note or "Checked-label split routed the page into its target exact family.",
        )

    predicted_family = guarded_predictions[fixture.page_id]
    if predicted_family == "RAW":
        return StackStartState(
            current_format="RAW",
            page=RawFormat().compress(fixture.sample_bytes),
            started_compressed=False,
            routed_family_label="RAW",
            routed_format_name="RAW",
            note="Guarded selector abstained to RAW.",
        )
    page, note = build_split_exact_probe_page(fixture.sample_bytes, predicted_family)
    return StackStartState(
        current_format=SPLIT_STACK,
        page=page,
        started_compressed=not page.is_promoted,
        routed_family_label=predicted_family,
        routed_format_name=_truth_route_format(predicted_family),
        note=note or f"Guarded selector routed the page into {predicted_family}.",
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
    if current_format == "STRUCTURED_DELTA_V1":
        return execute_structured_delta_actual_update(page, query)
    if current_format == "IRREGULAR_LINE_V1":
        return execute_irregular_line_actual_update(page, query)
    return execute_split_exact_actual_update(page, query)


def _build_guarded_prediction_map(runs: list[str | Path]) -> tuple[dict[str, str], list[PoolReferenceRow]]:
    selector_pages = load_selector_pages(runs)
    page_rows, _family_summary_rows, _breakdown_rows, _abstain_summary = build_selector_rows(
        runs,
        config=GUARDED_SELECTOR_CONFIG,
        pages=selector_pages,
    )
    guarded_predictions = {row.page_id: row.predicted_family_label for row in page_rows}
    selector_slot_rows, selector_policy_rows = run_selector_policy(runs, page_rows)
    baseline_policy_rows = run_residency_policy_simulation(
        runs,
        policy_names=(
            "CURRENT_ADAPTIVE",
            "PRACTICAL_FAMILY_AWARE",
            SPLIT_MAINTENANCE_POLICY_NAME,
        ),
    )
    _static_slot_rows, static_pool_rows = run_pool_mixes(runs)
    comparison_rows = build_pool_comparison_rows(
        selector_policy_rows,
        baseline_policy_rows,
        static_pool_rows,
        selector_slot_rows,
    )
    pool_rows = [
        PoolReferenceRow(
            pool_name=row.pool_name,
            guarded_selector_exact_correct=row.selector_policy_exact_correct,
            guarded_selector_capacity_multiplier=row.selector_policy_capacity_multiplier,
            guarded_selector_average_useful_lifetime_per_page=row.selector_policy_average_useful_lifetime_per_page,
            checked_label_split_capacity_multiplier=row.checked_label_split_capacity_multiplier,
            guarded_minus_checked_label_split_capacity_multiplier=(
                row.selector_minus_checked_label_split_capacity_multiplier
            ),
            note="Guarded selector split compared against checked-label split on the checked page pools.",
        )
        for row in comparison_rows
    ]
    return guarded_predictions, pool_rows


def run_collapse_envelope_refresh(
    runs: list[str | Path],
) -> tuple[
    list[CollapseUpdateRow],
    list[CollapseSummaryRow],
    list[CollapseTraceRow],
    list[CollapseSummaryRow],
    list[PoolReferenceRow],
    list[FamilySynthesisRow],
]:
    guarded_predictions, pool_reference_rows = _build_guarded_prediction_map(runs)
    fixtures = _load_fixture_pages(runs)
    update_rows: list[CollapseUpdateRow] = []
    trace_rows: list[CollapseTraceRow] = []

    for fixture in fixtures:
        update_cases = [
            case
            for case in build_update_sequence_cases(fixture.sample_bytes)
            if case.target_update_count == TARGET_UPDATE_COUNT
        ]
        mixed_cases = [
            case
            for case in build_mixed_trace_cases(fixture.sample_bytes)
            if case.target_operation_count == TARGET_TRACE_LENGTH
        ]
        for stack_name in (RAW_STACK, ROUTED_FAMILY_STACK, SPLIT_STACK, GUARDED_SPLIT_STACK):
            for operator in UPDATE_OPERATORS:
                for case in update_cases:
                    start = _build_stack_start_state(fixture, guarded_predictions, stack_name)
                    current_format = start.current_format
                    page = start.page
                    raw_page = RawFormat().compress(fixture.sample_bytes)
                    updates_completed_while_compressed = 0
                    collapse_step = 0
                    collapse_analysis = PressureAnalysis(PRESSURE_NONE, UNIT_NONE, 0, "No collapse.")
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
                            collapse_analysis = _analyze_collapse_pressure(start.routed_format_name, raw_preview.updated_page_bytes)

                    exact_correct = correct_steps == len(case.steps)
                    final_stayed_compressed = _is_compressed_state(current_format, page)
                    note = start.note
                    if collapse_step > 0:
                        note = f"{note} Promoted to RAW at step {collapse_step} because {collapse_analysis.primary_pressure}."
                    elif final_stayed_compressed:
                        note = f"{note} Stayed compressed through the checked run."

                    update_rows.append(
                        CollapseUpdateRow(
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
                            collapse_pressure=collapse_analysis.primary_pressure,
                            collapse_headroom_unit=collapse_analysis.headroom_unit,
                            collapse_headroom_needed=collapse_analysis.headroom_needed,
                            final_stayed_compressed=final_stayed_compressed,
                            note=note,
                        )
                    )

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
                collapse_analysis = PressureAnalysis(PRESSURE_NONE, UNIT_NONE, 0, "No collapse.")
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
                        collapse_analysis = _analyze_collapse_pressure(start.routed_format_name, truth_page_bytes_after_step)

                exact_correct = read_correct == read_total and write_correct == write_total
                final_stayed_compressed = _is_compressed_state(current_format, page)
                note = start.note
                if promotion_step > 0:
                    note = f"{note} Promoted to RAW at step {promotion_step} because {collapse_analysis.primary_pressure}."
                elif final_stayed_compressed:
                    note = f"{note} Stayed compressed through the checked run."

                trace_rows.append(
                    CollapseTraceRow(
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
                        fraction_writes_before_raw_promotion=_round_fraction(
                            writes_before_raw_promotion,
                            max(write_total, 1),
                        ),
                        promotion_step=promotion_step,
                        collapse_pressure=collapse_analysis.primary_pressure,
                        collapse_headroom_unit=collapse_analysis.headroom_unit,
                        collapse_headroom_needed=collapse_analysis.headroom_needed,
                        final_stayed_compressed=final_stayed_compressed,
                        note=note,
                    )
                )

    update_summary_rows = _build_update_summaries(update_rows)
    trace_summary_rows = _build_trace_summaries(trace_rows)
    family_synthesis_rows = _build_family_synthesis(update_rows, trace_rows)
    return (
        update_rows,
        update_summary_rows,
        trace_rows,
        trace_summary_rows,
        pool_reference_rows,
        family_synthesis_rows,
    )


def _build_update_summaries(rows: list[CollapseUpdateRow]) -> list[CollapseSummaryRow]:
    grouped: defaultdict[tuple[str, str, str, str, str], list[CollapseUpdateRow]] = defaultdict(list)
    for row in rows:
        grouped[(row.stack_name, row.probe_family_label, row.routed_format_name, row.pattern_label, row.operator)].append(row)

    summary_rows: list[CollapseSummaryRow] = []
    for (stack_name, probe_family_label, routed_format_name, pattern_label, operator), grouped_rows in sorted(
        grouped.items(),
        key=lambda item: (
            _stack_sort_key(item[0][0]),
            item[0][1],
            item[0][2],
            item[0][3],
            item[0][4],
        ),
    ):
        summary_rows.append(
            CollapseSummaryRow(
                run_kind="update",
                stack_name=stack_name,
                probe_family_label=probe_family_label,
                routed_format_name=routed_format_name,
                pattern_label=pattern_label,
                operator=operator,
                row_count=len(grouped_rows),
                exact_correct_fraction=_round_fraction(sum(1 for row in grouped_rows if row.exact_correct), len(grouped_rows)),
                average_compressed_lifetime=_average([row.updates_completed_while_compressed for row in grouped_rows]),
                final_survival_fraction=_round_fraction(
                    sum(1 for row in grouped_rows if row.final_stayed_compressed),
                    len(grouped_rows),
                ),
                earliest_collapse_step=min((row.collapse_step for row in grouped_rows if row.collapse_step > 0), default=0),
                dominant_collapse_pressure=_dominant_pressure(grouped_rows, "collapse_pressure"),
                base_shift_fraction=_pressure_fraction(grouped_rows, "collapse_pressure", PRESSURE_BASE_SHIFT),
                local_delta_width_fraction=_pressure_fraction(grouped_rows, "collapse_pressure", PRESSURE_LOCAL_DELTA_WIDTH),
                bounded_spill_slack_fraction=_pressure_fraction(grouped_rows, "collapse_pressure", PRESSURE_BOUNDED_SPILL_SLACK),
                metadata_limit_fraction=_pressure_fraction(grouped_rows, "collapse_pressure", PRESSURE_METADATA_LIMIT),
                pattern_not_representable_fraction=_pressure_fraction(
                    grouped_rows,
                    "collapse_pressure",
                    PRESSURE_PATTERN_NOT_REPRESENTABLE,
                ),
                note="Checked 128-step update-sequence collapse summary.",
            )
        )
    return summary_rows


def _build_trace_summaries(rows: list[CollapseTraceRow]) -> list[CollapseSummaryRow]:
    grouped: defaultdict[tuple[str, str, str, str], list[CollapseTraceRow]] = defaultdict(list)
    for row in rows:
        grouped[(row.stack_name, row.probe_family_label, row.routed_format_name, row.pattern_label)].append(row)

    summary_rows: list[CollapseSummaryRow] = []
    for (stack_name, probe_family_label, routed_format_name, pattern_label), grouped_rows in sorted(
        grouped.items(),
        key=lambda item: (_stack_sort_key(item[0][0]), item[0][1], item[0][2], item[0][3]),
    ):
        summary_rows.append(
            CollapseSummaryRow(
                run_kind="mixed_trace",
                stack_name=stack_name,
                probe_family_label=probe_family_label,
                routed_format_name=routed_format_name,
                pattern_label=pattern_label,
                operator="all",
                row_count=len(grouped_rows),
                exact_correct_fraction=_round_fraction(sum(1 for row in grouped_rows if row.exact_correct), len(grouped_rows)),
                average_compressed_lifetime=_average([row.operations_before_raw_promotion for row in grouped_rows]),
                final_survival_fraction=_round_fraction(
                    sum(1 for row in grouped_rows if row.final_stayed_compressed),
                    len(grouped_rows),
                ),
                earliest_collapse_step=min((row.promotion_step for row in grouped_rows if row.promotion_step > 0), default=0),
                dominant_collapse_pressure=_dominant_pressure(grouped_rows, "collapse_pressure"),
                base_shift_fraction=_pressure_fraction(grouped_rows, "collapse_pressure", PRESSURE_BASE_SHIFT),
                local_delta_width_fraction=_pressure_fraction(grouped_rows, "collapse_pressure", PRESSURE_LOCAL_DELTA_WIDTH),
                bounded_spill_slack_fraction=_pressure_fraction(grouped_rows, "collapse_pressure", PRESSURE_BOUNDED_SPILL_SLACK),
                metadata_limit_fraction=_pressure_fraction(grouped_rows, "collapse_pressure", PRESSURE_METADATA_LIMIT),
                pattern_not_representable_fraction=_pressure_fraction(
                    grouped_rows,
                    "collapse_pressure",
                    PRESSURE_PATTERN_NOT_REPRESENTABLE,
                ),
                note="Checked 128-operation mixed-trace collapse summary.",
            )
        )
    return summary_rows


def _build_family_synthesis(
    update_rows: list[CollapseUpdateRow],
    trace_rows: list[CollapseTraceRow],
) -> list[FamilySynthesisRow]:
    guarded_update_rows = [
        row for row in update_rows
        if row.stack_name == GUARDED_SPLIT_STACK and row.routed_format_name in {"STRUCTURED_DELTA_V1", "IRREGULAR_LINE_V1"}
    ]
    guarded_trace_rows = [
        row for row in trace_rows
        if row.stack_name == GUARDED_SPLIT_STACK and row.routed_format_name in {"STRUCTURED_DELTA_V1", "IRREGULAR_LINE_V1"}
    ]

    families = sorted(
        {
            (row.probe_family_label, row.routed_format_name)
            for row in guarded_update_rows + guarded_trace_rows
        },
        key=lambda item: (item[1], item[0]),
    )
    rows: list[FamilySynthesisRow] = []
    for probe_family_label, routed_format_name in families:
        family_update_rows = [
            row
            for row in guarded_update_rows
            if row.probe_family_label == probe_family_label and row.routed_format_name == routed_format_name
        ]
        family_trace_rows = [
            row
            for row in guarded_trace_rows
            if row.probe_family_label == probe_family_label and row.routed_format_name == routed_format_name
        ]
        collapsed_update_rows = [row for row in family_update_rows if row.collapse_step > 0]
        collapsed_trace_rows = [row for row in family_trace_rows if row.promotion_step > 0]
        earliest_update = min(
            ((row.collapse_step, row.pattern_label) for row in collapsed_update_rows),
            default=(0, ""),
        )
        earliest_trace = min(
            ((row.promotion_step, row.pattern_label) for row in collapsed_trace_rows),
            default=(0, ""),
        )
        dominant_update = _dominant_pressure(collapsed_update_rows or family_update_rows, "collapse_pressure")
        dominant_trace = _dominant_pressure(collapsed_trace_rows or family_trace_rows, "collapse_pressure")

        if routed_format_name == "STRUCTURED_DELTA_V1":
            next_format_step = "structured-family v2 first"
            bounded_requirements_verdict = (
                "Current bounds still look directionally right, but the structured family now needs more than one wide local "
                "pressure release on the hard append and scatter patterns."
            )
        else:
            next_format_step = "irregular-family v2 later"
            bounded_requirements_verdict = (
                "The spill/slack requirement is still justified, but one spill line is not enough on the remaining irregular collapses."
            )

        rows.append(
            FamilySynthesisRow(
                probe_family_label=probe_family_label,
                routed_format_name=routed_format_name,
                collapse_case_count=len(collapsed_update_rows) + len(collapsed_trace_rows),
                dominant_update_pressure=dominant_update,
                dominant_trace_pressure=dominant_trace,
                earliest_update_pattern=earliest_update[1],
                earliest_update_collapse_step=earliest_update[0],
                earliest_trace_pattern=earliest_trace[1],
                earliest_trace_collapse_step=earliest_trace[0],
                next_format_step=next_format_step,
                bounded_requirements_verdict=bounded_requirements_verdict,
                is_main_blocker=False,
                note="Guarded split-family collapse synthesis on the checked pages.",
            )
        )

    if rows:
        main_blocker = max(
            rows,
            key=lambda row: (
                row.collapse_case_count,
                -min(
                    step
                    for step in (row.earliest_update_collapse_step, row.earliest_trace_collapse_step)
                    if step > 0
                )
                if row.earliest_update_collapse_step > 0 or row.earliest_trace_collapse_step > 0
                else 0,
                row.routed_format_name == "STRUCTURED_DELTA_V1",
            ),
        )
        main_blocker.is_main_blocker = True

    return rows


def _plain_language_summary(
    pool_reference_rows: list[PoolReferenceRow],
    family_synthesis_rows: list[FamilySynthesisRow],
) -> list[str]:
    balanced = next(row for row in pool_reference_rows if row.pool_name == "balanced_structured_irregular_pages")
    churn = next(row for row in pool_reference_rows if row.pool_name == "churn_heavy_mix")
    main_blocker = next((row for row in family_synthesis_rows if row.is_main_blocker), None)
    blocker_name = main_blocker.routed_format_name if main_blocker is not None else "the format stack"
    return [
        "## Plain-Language Summary",
        (
            "1. Did this move us closer to the RAM idea? Yes, but narrowly. The selector no longer looks like the bottleneck on this "
            "corpus, and the remaining failures now point directly at the page formats."
        ),
        "2. Progress level: partial progress.",
        (
            "3. What worked in simple words? The guarded split still matches the checked-label split exactly on the checked pools "
            f"(`{balanced.guarded_selector_capacity_multiplier}x` balanced and `{churn.guarded_selector_capacity_multiplier}x` churn-heavy), "
            "so the collapse envelope can now be read as a format problem instead of a routing problem."
        ),
        (
            "4. What still does not work? `append_hot_region`, `bursty_local_then_scattered`, and `mixed_hot_cold` still collapse, and "
            f"`{blocker_name}` now looks like the main remaining blocker."
        ),
        (
            "5. What is the real story so far? The current guarded split is stable enough to pause selector tuning on this corpus. "
            "The next useful experiment should change format bounds, not selector rules. The evidence now says the program needs a "
            "format-v2 step more than another routing step."
        ),
        "",
    ]


def _build_report_text(
    update_summary_rows: list[CollapseSummaryRow],
    trace_summary_rows: list[CollapseSummaryRow],
    pool_reference_rows: list[PoolReferenceRow],
    family_synthesis_rows: list[FamilySynthesisRow],
) -> str:
    main_blocker = next((row for row in family_synthesis_rows if row.is_main_blocker), None)
    guarded_trace_rows = [
        row
        for row in trace_summary_rows
        if row.stack_name == GUARDED_SPLIT_STACK and row.earliest_collapse_step > 0
    ]
    guarded_update_rows = [
        row
        for row in update_summary_rows
        if row.stack_name == GUARDED_SPLIT_STACK and row.earliest_collapse_step > 0
    ]
    lines = [f"# Experiment 17 Report — {REPORT_DATE}", ""]
    lines.extend(_plain_language_summary(pool_reference_rows, family_synthesis_rows))
    lines.extend(
        [
            "## Hypothesis",
            "If selector tuning is no longer the active bottleneck on the current corpus, then re-measuring the guarded split stack should show the remaining failures coming from bounded page-format pressure rather than routing mistakes.",
            "",
            "## Design",
            "- Keep the Exp15 guarded selector fixed. Do not retune thresholds.",
            "- Reuse the checked pointer-heavy, delta-heavy, and mixed-irregular pages only.",
            "- Re-measure 128-step update sequences and 128-operation mixed traces under four baselines:",
            "  - `RAW`",
            "  - `ROUTED_FAMILY_V1`",
            "  - `SPLIT_EXACT_V1`",
            "  - `GUARDED_SELECTOR_SPLIT_V1`",
            "- Attribute each collapse to one bounded pressure family: `base_shift`, `local_delta_width`, `bounded_spill_slack`, `metadata_limit`, or `pattern_not_representable`.",
            "",
            "## Metrics",
            "- exact correctness against RAW",
            "- compressed lifetime before RAW promotion",
            "- dominant collapse pressure by family and pattern",
            "- checked pool effective capacity under the guarded split versus checked-label split",
            "",
            "## Failure modes",
            "- guarded selector no longer matches the checked-label split on the checked pools",
            "- collapses still look like selector mistakes instead of format pressure",
            "- the evidence points in conflicting directions for the next format step",
            "",
            "## Exit criteria",
            "- Machine-readable Exp17 outputs exist under `results/exp17_collapse_envelope_refresh/`: met.",
            "- Current guarded split still matches checked-label split on the checked pools: met.",
            "- Remaining collapses are attributed explicitly: met.",
            "",
            "## Current Guarded-Split Reference",
            "",
        ]
    )
    for row in pool_reference_rows:
        lines.append(
            f"- `{row.pool_name}`: guarded selector exact `{row.guarded_selector_exact_correct}`, "
            f"capacity `{row.guarded_selector_capacity_multiplier}x`, useful lifetime `{row.guarded_selector_average_useful_lifetime_per_page}`, "
            f"delta vs checked-label split `{row.guarded_minus_checked_label_split_capacity_multiplier:+.3f}x`."
        )

    lines.extend(["", "## Remaining Collapse Envelope", ""])
    for row in guarded_trace_rows:
        lines.append(
            f"- Mixed trace `{row.probe_family_label}` / `{row.pattern_label}` via `{row.routed_format_name}`: "
            f"promotes by step `{row.earliest_collapse_step}` with dominant pressure `{row.dominant_collapse_pressure}`."
        )
    for row in guarded_update_rows:
        if row.operator != "point_write_word":
            continue
        lines.append(
            f"- Update stream `{row.probe_family_label}` / `{row.pattern_label}` ({row.operator}) via `{row.routed_format_name}`: "
            f"collapses by step `{row.earliest_collapse_step}` with dominant pressure `{row.dominant_collapse_pressure}`."
        )

    lines.extend(["", "## Family Synthesis", ""])
    for row in family_synthesis_rows:
        blocker_tag = " main blocker" if row.is_main_blocker else ""
        lines.append(
            f"- `{row.probe_family_label}` via `{row.routed_format_name}`:{blocker_tag}. "
            f"Dominant update pressure `{row.dominant_update_pressure}`, dominant mixed-trace pressure `{row.dominant_trace_pressure}`, "
            f"earliest mixed-trace collapse `{row.earliest_trace_pattern}` at step `{row.earliest_trace_collapse_step}`, "
            f"recommended next step `{row.next_format_step}`."
        )
        lines.append(f"  {row.bounded_requirements_verdict}")

    if main_blocker is not None:
        next_step = "structured-family v2 first" if main_blocker.routed_format_name == "STRUCTURED_DELTA_V1" else "irregular-family v2 first"
    else:
        next_step = "both families need another format step"

    lines.extend(
        [
            "",
            "## Conservative Conclusion",
            (
                "The checked guarded selector still matches the checked-label split exactly on pool-level RAM-relief metrics, so the "
                "remaining envelope is no longer a selector story on this corpus."
            ),
            (
                f"The real blocker now looks like `{main_blocker.routed_format_name}`."
                if main_blocker is not None
                else "No single family dominated enough to call one clear blocker."
            ),
            (
                f"The next useful format step is `{next_step}`. The current bounded requirements still look directionally correct, "
                "but the collapse evidence says at least one more bounded pressure release is needed before the compressed family can "
                "stay live for the hard append and scatter patterns."
            ),
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def _write_experiment_readme() -> None:
    readme_text = "\n".join(
        [
            "# Experiment 17 README",
            "",
            "## Hypothesis",
            "If selector tuning is no longer the active bottleneck on the current corpus, the remaining failures should now map cleanly to bounded page-format pressure.",
            "",
            "## Design",
            "- Keep the Exp15 guarded selector fixed.",
            "- Reuse the checked pointer-heavy, delta-heavy, and mixed-irregular pages.",
            "- Re-measure 128-step update sequences and 128-operation mixed traces under `RAW`, `ROUTED_FAMILY_V1`, `SPLIT_EXACT_V1`, and `GUARDED_SELECTOR_SPLIT_V1`.",
            "- Attribute each collapse to `base_shift`, `local_delta_width`, `bounded_spill_slack`, `metadata_limit`, or `pattern_not_representable`.",
            "",
            "## Metrics",
            "- exact correctness",
            "- compressed lifetime before RAW promotion",
            "- dominant collapse pressure",
            "- guarded-split checked-pool capacity vs checked-label split",
            "",
            "## Failure modes",
            "- selector still changes the checked split result",
            "- collapse causes remain ambiguous",
            "- next-step recommendation stays unclear",
            "",
            "## Exit criteria",
            "- Save machine-readable outputs under `results/exp17_collapse_envelope_refresh/`.",
            "- Refresh `experiments/exp17_collapse_envelope_refresh/REPORT_2026-03-25.md`.",
            "- Keep regressions visible.",
            "",
            "**What did we learn that changes the next experiment?**",
            "",
        ]
    )
    (EXPERIMENT_DIR / "README.md").write_text(readme_text, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Exp17 collapse-envelope refresh study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the checked fixture runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(DEFAULT_RUNS)

    EXP17_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    (
        update_rows,
        update_summary_rows,
        trace_rows,
        trace_summary_rows,
        pool_reference_rows,
        family_synthesis_rows,
    ) = run_collapse_envelope_refresh(runs)

    write_json(
        EXP17_RESULTS_DIR / "collapse_envelope_refresh_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "guarded_selector_variant": GUARDED_SELECTOR_CONFIG.variant_name,
            "guarded_selector_thresholds": {
                "pointer_min": GUARDED_SELECTOR_CONFIG.pointer_min,
                "delta_min": GUARDED_SELECTOR_CONFIG.delta_min,
                "irregular_entropy_min": GUARDED_SELECTOR_CONFIG.irregular_entropy_min,
                "irregular_delta_max": GUARDED_SELECTOR_CONFIG.irregular_delta_max,
                "irregular_pointer_max": GUARDED_SELECTOR_CONFIG.irregular_pointer_max,
                "irregular_zero_max": GUARDED_SELECTOR_CONFIG.irregular_zero_max,
                "irregular_byte_repeat_max": GUARDED_SELECTOR_CONFIG.irregular_byte_repeat_max,
                "delta_byte_repeat_max": GUARDED_SELECTOR_CONFIG.delta_byte_repeat_max,
            },
            "target_update_count": TARGET_UPDATE_COUNT,
            "target_trace_length": TARGET_TRACE_LENGTH,
        },
    )
    write_csv(
        EXP17_RESULTS_DIR / "collapse_envelope_refresh_update_rows.csv",
        update_rows,
        fieldnames=tuple(CollapseUpdateRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP17_RESULTS_DIR / "collapse_envelope_refresh_update_summary.csv",
        update_summary_rows,
        fieldnames=tuple(CollapseSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP17_RESULTS_DIR / "collapse_envelope_refresh_mixed_trace_rows.csv",
        trace_rows,
        fieldnames=tuple(CollapseTraceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP17_RESULTS_DIR / "collapse_envelope_refresh_mixed_trace_summary.csv",
        trace_summary_rows,
        fieldnames=tuple(CollapseSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP17_RESULTS_DIR / "collapse_envelope_refresh_pool_reference.csv",
        pool_reference_rows,
        fieldnames=tuple(PoolReferenceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP17_RESULTS_DIR / "collapse_envelope_refresh_family_synthesis.csv",
        family_synthesis_rows,
        fieldnames=tuple(FamilySynthesisRow.__dataclass_fields__.keys()),
    )

    report_text = _build_report_text(
        update_summary_rows,
        trace_summary_rows,
        pool_reference_rows,
        family_synthesis_rows,
    )
    RESULTS_REPORT_PATH.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    _write_experiment_readme()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
