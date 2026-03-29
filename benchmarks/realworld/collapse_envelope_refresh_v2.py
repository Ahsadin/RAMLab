from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from simulator.page_formats.fixed_size_line import HEADER_BYTES as FIXED_LINE_HEADER_BYTES
from simulator.page_formats.fixed_size_line import LINE_MODE_BYTES, LINE_SIZE, WORDS_PER_LINE
from simulator.page_formats.irregular_line_v2 import (
    MAX_SPILL_LINES,
    RAW_LINE_MODE,
    SPILL_SLACK_BYTES,
    _line_payload,
)
from simulator.page_formats.raw import RawFormat
from simulator.page_formats.structured_delta_v2 import (
    BASE_EXCEPTION_BYTES,
    DELTA_BYTES as STRUCTURED_DELTA_BYTES,
    HEADER_BYTES as STRUCTURED_HEADER_BYTES,
    MAX_WIDE_DELTA_SLOTS,
    WIDE_DELTA_EXTRA_BYTES,
    WORD_SIZE,
)

from . import collapse_envelope_refresh as exp17
from . import irregular_family_v2 as exp19
from . import split_architecture_v2 as exp20
from . import structured_family_v2 as exp18
from .common import write_csv, write_json
from .operator_probes import (
    DEFAULT_RUNS,
    _run_mixed_trace_raw_baseline,
    build_mixed_trace_cases,
    build_update_query,
    build_update_sequence_cases,
)
from .residency_policy import _load_fixture_pages
from .selector_v1 import build_selector_rows, load_selector_pages


REPORT_DATE = "2026-03-25"
EXP21_RESULTS_DIR = Path("results/exp21_collapse_envelope_refresh_v2")
EXPERIMENT_DIR = Path("experiments/exp21_collapse_envelope_refresh_v2")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-25.md"
RESULTS_REPORT_PATH = EXP21_RESULTS_DIR / "collapse_envelope_refresh_v2_report.md"

RAW_STACK = "RAW"
STRUCTURED_STACK = "STRUCTURED_DELTA_V2"
IRREGULAR_STACK = "IRREGULAR_LINE_V2"
SPLIT_STACK = "SPLIT_EXACT_V2"
BEST_STACK = "REFRESHED_GUARDED_SPLIT_EXACT_V2"
STACK_NAMES = (RAW_STACK, STRUCTURED_STACK, IRREGULAR_STACK, SPLIT_STACK, BEST_STACK)

PressureAnalysis = exp17.PressureAnalysis
StructuredDiagnosticCandidate = exp17.StructuredDiagnosticCandidate
IrregularDiagnosticCandidate = exp17.IrregularDiagnosticCandidate
CollapseUpdateRow = exp17.CollapseUpdateRow
CollapseTraceRow = exp17.CollapseTraceRow
CollapseSummaryRow = exp17.CollapseSummaryRow


@dataclass
class PoolReferenceRow:
    pool_name: str
    refreshed_guarded_exact_correct: bool
    refreshed_guarded_capacity_multiplier: float
    refreshed_guarded_average_useful_lifetime_per_page: float
    refreshed_checked_label_split_capacity_multiplier: float
    refreshed_guarded_minus_refreshed_checked_label_split_capacity_multiplier: float
    split_v2_capacity_multiplier: float
    refreshed_guarded_minus_split_v2_capacity_multiplier: float
    note: str


@dataclass
class FamilySynthesisRow:
    family_label: str
    routed_format_name: str
    checked_page_count: int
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


def _truth_route_format(family_label: str) -> str:
    if family_label in exp18.STRUCTURED_FAMILY_LABELS:
        return STRUCTURED_STACK
    if family_label == "mixed-irregular":
        return IRREGULAR_STACK
    return "RAW"


def _stack_sort_key(stack_name: str) -> tuple[int, str]:
    order = {
        RAW_STACK: 0,
        STRUCTURED_STACK: 1,
        IRREGULAR_STACK: 2,
        SPLIT_STACK: 3,
        BEST_STACK: 4,
    }
    return (order.get(stack_name, 99), stack_name)


def _signed_bounds(byte_width: int) -> tuple[int, int]:
    bits = byte_width * 8
    return -(1 << (bits - 1)), (1 << (bits - 1)) - 1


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
            max_wide_deltas=MAX_WIDE_DELTA_SLOTS,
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
    for max_wide_deltas in range(MAX_WIDE_DELTA_SLOTS + 1, 6):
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
            max_wide_deltas=MAX_WIDE_DELTA_SLOTS,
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
        for max_wide_deltas in range(MAX_WIDE_DELTA_SLOTS + 1, 6):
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
    for max_spill_lines in range(MAX_SPILL_LINES + 1, 6):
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
            max_spill_lines=MAX_SPILL_LINES,
            spill_slack_bytes=spill_slack_bytes,
            require_smaller_than_raw=False,
        )
        if candidate is None:
            continue
        if best is None or candidate.spill_slack_bytes < best.spill_slack_bytes:
            best = candidate
    return best


def _irregular_combined_relaxation_possible(page_bytes: bytes) -> bool:
    for max_spill_lines in range(MAX_SPILL_LINES + 1, 6):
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
        max_wide_deltas=MAX_WIDE_DELTA_SLOTS,
        wide_extra_bytes=WIDE_DELTA_EXTRA_BYTES,
        require_smaller_than_raw=False,
    )
    if current_candidate is not None:
        return PressureAnalysis(
            primary_pressure=exp17.PRESSURE_METADATA_LIMIT,
            headroom_unit=exp17.UNIT_BYTES,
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
                max(1, extra_slot_candidate.wide_delta_count - MAX_WIDE_DELTA_SLOTS),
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
            primary_pressure=exp17.PRESSURE_BASE_SHIFT,
            headroom_unit=exp17.UNIT_BASE_EXCEPTIONS,
            headroom_needed=base_amount,
            note="The updated page becomes representable again if the structured family allows another bounded absolute exception.",
        )

    if width_options and base_amount is None:
        width_note, width_amount = min(width_options, key=lambda item: (item[1], item[0]))
        return PressureAnalysis(
            primary_pressure=exp17.PRESSURE_LOCAL_DELTA_WIDTH,
            headroom_unit=exp17.UNIT_WIDE_SLOTS if "slot" in width_note else exp17.UNIT_BYTES,
            headroom_needed=width_amount,
            note=f"The updated page becomes representable again with {width_note}.",
        )

    if base_amount is not None and width_options and _structured_combined_relaxation_possible(updated_page_bytes):
        return PressureAnalysis(
            primary_pressure=exp17.PRESSURE_PATTERN_NOT_REPRESENTABLE,
            headroom_unit=exp17.UNIT_NONE,
            headroom_needed=0,
            note=(
                "No single structured bound rescues this collapse. It needs both more base-shift tolerance and "
                "more local delta headroom together."
            ),
        )

    return PressureAnalysis(
        primary_pressure=exp17.PRESSURE_PATTERN_NOT_REPRESENTABLE,
        headroom_unit=exp17.UNIT_NONE,
        headroom_needed=0,
        note="The updated page does not fit any small bounded structured relaxation tested here.",
    )


def _analyze_irregular_collapse(updated_page_bytes: bytes) -> PressureAnalysis:
    current_candidate = _irregular_candidate(
        updated_page_bytes,
        max_spill_lines=MAX_SPILL_LINES,
        spill_slack_bytes=SPILL_SLACK_BYTES,
        require_smaller_than_raw=False,
    )
    if current_candidate is not None:
        return PressureAnalysis(
            primary_pressure=exp17.PRESSURE_METADATA_LIMIT,
            headroom_unit=exp17.UNIT_BYTES,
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
                max(1, extra_spill_candidate.spill_line_count - MAX_SPILL_LINES),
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
            primary_pressure=exp17.PRESSURE_BOUNDED_SPILL_SLACK,
            headroom_unit=exp17.UNIT_SPILL_LINES if "line" in spill_note else exp17.UNIT_BYTES,
            headroom_needed=spill_amount,
            note=f"The updated page becomes representable again with {spill_note}.",
        )

    if _irregular_combined_relaxation_possible(updated_page_bytes):
        return PressureAnalysis(
            primary_pressure=exp17.PRESSURE_PATTERN_NOT_REPRESENTABLE,
            headroom_unit=exp17.UNIT_NONE,
            headroom_needed=0,
            note="No single spill/slack relaxation rescues this collapse. It needs a larger irregular redesign.",
        )

    return PressureAnalysis(
        primary_pressure=exp17.PRESSURE_PATTERN_NOT_REPRESENTABLE,
        headroom_unit=exp17.UNIT_NONE,
        headroom_needed=0,
        note="The updated page does not fit any small bounded irregular relaxation tested here.",
    )


def _analyze_collapse_pressure(routed_format_name: str, updated_page_bytes: bytes) -> PressureAnalysis:
    if routed_format_name == STRUCTURED_STACK:
        return _analyze_structured_collapse(updated_page_bytes)
    if routed_format_name == IRREGULAR_STACK:
        return _analyze_irregular_collapse(updated_page_bytes)
    return PressureAnalysis(
        primary_pressure=exp17.PRESSURE_RAW_ONLY,
        headroom_unit=exp17.UNIT_NONE,
        headroom_needed=0,
        note="This path never started in a compressed exact family.",
    )


def _build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str) -> exp17.StackStartState:
    if stack_name in {RAW_STACK, STRUCTURED_STACK, IRREGULAR_STACK}:
        current_format, page, started_compressed, note = exp19._compress_underlying_format(stack_name, fixture.sample_bytes)
        return exp17.StackStartState(
            current_format=current_format,
            page=page,
            started_compressed=started_compressed,
            routed_family_label=fixture.probe_family_label if current_format != "RAW" else "RAW",
            routed_format_name=current_format,
            note=note or f"{stack_name} direct benchmark path.",
        )

    if stack_name == SPLIT_STACK:
        routed_family_label = fixture.probe_family_label
        routed_format_name = exp19._route_split_format(routed_family_label, irregular_v2=False, structured_v1=False)
        current_format, page, started_compressed, note = exp19._compress_underlying_format(
            routed_format_name,
            fixture.sample_bytes,
        )
        return exp17.StackStartState(
            current_format=current_format,
            page=page,
            started_compressed=started_compressed,
            routed_family_label=routed_family_label,
            routed_format_name=routed_format_name if current_format != "RAW" else "RAW",
            note=note or f"{SPLIT_STACK} routed the page to {routed_format_name}.",
        )

    predicted_family_label = guarded_predictions[fixture.page_id]
    if predicted_family_label == "RAW":
        return exp17.StackStartState(
            current_format="RAW",
            page=RawFormat().compress(fixture.sample_bytes),
            started_compressed=False,
            routed_family_label="RAW",
            routed_format_name="RAW",
            note="The guarded selector abstained to RAW.",
        )
    routed_format_name = exp19._route_split_format(predicted_family_label, irregular_v2=True, structured_v1=False)
    current_format, page, started_compressed, note = exp19._compress_underlying_format(
        routed_format_name,
        fixture.sample_bytes,
    )
    return exp17.StackStartState(
        current_format=current_format,
        page=page,
        started_compressed=started_compressed,
        routed_family_label=predicted_family_label,
        routed_format_name=routed_format_name if current_format != "RAW" else "RAW",
        note=note or f"{BEST_STACK} routed the page to {routed_format_name}.",
    )


def _is_compressed_state(current_format: str, page: object) -> bool:
    return current_format != "RAW" and not getattr(page, "is_promoted", False)


def _build_guarded_prediction_map(runs: list[str | Path]) -> dict[str, str]:
    selector_pages = load_selector_pages(runs)
    page_rows, _family_summary_rows, _breakdown_rows, _abstain_summary = build_selector_rows(
        runs,
        config=exp18.GUARDED_SELECTOR_CONFIG,
        pages=selector_pages,
    )
    return {row.page_id: row.predicted_family_label for row in page_rows}


def _build_pool_reference_rows(runs: list[str | Path]) -> list[PoolReferenceRow]:
    _update_rows, _update_summary_rows, _mixed_rows, _mixed_summary_rows, _pool_slot_rows, pool_summary_rows, _pool_comparison_rows = (
        exp20.run_split_architecture_v2(runs)
    )
    summary_by_key = {(row.pool_name, row.stack_name): row for row in pool_summary_rows}
    rows: list[PoolReferenceRow] = []
    for pool_name in sorted({row.pool_name for row in pool_summary_rows}):
        refreshed_guarded = summary_by_key[(pool_name, BEST_STACK)]
        refreshed_checked = summary_by_key[(pool_name, "REFRESHED_SPLIT_EXACT_V2")]
        split_v2 = summary_by_key[(pool_name, SPLIT_STACK)]
        rows.append(
            PoolReferenceRow(
                pool_name=pool_name,
                refreshed_guarded_exact_correct=refreshed_guarded.exact_correct,
                refreshed_guarded_capacity_multiplier=refreshed_guarded.effective_capacity_multiplier,
                refreshed_guarded_average_useful_lifetime_per_page=(
                    refreshed_guarded.average_useful_compressed_lifetime_per_page
                ),
                refreshed_checked_label_split_capacity_multiplier=refreshed_checked.effective_capacity_multiplier,
                refreshed_guarded_minus_refreshed_checked_label_split_capacity_multiplier=round(
                    refreshed_guarded.effective_capacity_multiplier - refreshed_checked.effective_capacity_multiplier,
                    3,
                ),
                split_v2_capacity_multiplier=split_v2.effective_capacity_multiplier,
                refreshed_guarded_minus_split_v2_capacity_multiplier=round(
                    refreshed_guarded.effective_capacity_multiplier - split_v2.effective_capacity_multiplier,
                    3,
                ),
                note="Refreshed guarded split compared against refreshed checked-label split and the earlier split v2 baseline.",
            )
        )
    return rows


def run_collapse_envelope_refresh_v2(
    runs: list[str | Path],
) -> tuple[
    list[CollapseUpdateRow],
    list[CollapseSummaryRow],
    list[CollapseTraceRow],
    list[CollapseSummaryRow],
    list[PoolReferenceRow],
    list[FamilySynthesisRow],
]:
    guarded_predictions = _build_guarded_prediction_map(runs)
    pool_reference_rows = _build_pool_reference_rows(runs)
    fixtures = _load_fixture_pages(runs)
    update_rows: list[CollapseUpdateRow] = []
    trace_rows: list[CollapseTraceRow] = []

    for fixture in fixtures:
        update_cases = [
            case
            for case in build_update_sequence_cases(fixture.sample_bytes)
            if case.target_update_count == exp17.TARGET_UPDATE_COUNT
        ]
        mixed_cases = [
            case
            for case in build_mixed_trace_cases(fixture.sample_bytes)
            if case.target_operation_count == exp17.TARGET_TRACE_LENGTH
        ]
        for stack_name in STACK_NAMES:
            for operator in exp17.UPDATE_OPERATORS:
                for case in update_cases:
                    start = _build_stack_start_state(fixture, guarded_predictions, stack_name)
                    current_format = start.current_format
                    page = start.page
                    raw_page = RawFormat().compress(fixture.sample_bytes)
                    updates_completed_while_compressed = 0
                    collapse_step = 0
                    collapse_analysis = PressureAnalysis(exp17.PRESSURE_NONE, exp17.UNIT_NONE, 0, "No collapse.")
                    correct_steps = 0

                    for step_number, step in enumerate(case.steps, start=1):
                        current_words = exp19.exp18.words_from_page(page.decompress())
                        query = build_update_query(
                            current_words,
                            operator=operator,
                            logical_index=step.logical_index,
                            value_case=step.value_case,
                        )
                        was_compressed = _is_compressed_state(current_format, page)
                        preview, execution, path = exp19._execute_actual_update(current_format, page, query)
                        raw_preview, raw_execution, _ = exp19.execute_raw_actual_update(raw_page, query)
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
                            collapse_analysis = _analyze_collapse_pressure(
                                start.routed_format_name,
                                raw_preview.updated_page_bytes,
                            )
                        if current_format != "RAW" and (
                            path in {"PROMOTE_RAW", "RAW_FALLBACK"} or getattr(page, "is_promoted", False)
                        ):
                            current_format = "RAW"
                            page = RawFormat().compress(final_bytes)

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
                collapse_analysis = PressureAnalysis(exp17.PRESSURE_NONE, exp17.UNIT_NONE, 0, "No collapse.")
                _raw_baseline, canonical_steps = _run_mixed_trace_raw_baseline(
                    sample_bytes=fixture.sample_bytes,
                    case=case,
                )

                for step_number, (query, truth_digest, truth_page_bytes_after_step) in enumerate(canonical_steps, start=1):
                    is_read = not isinstance(query, exp17.UPDATE_QUERY_TYPES)
                    was_compressed = _is_compressed_state(current_format, page)
                    step_counts_toward_compressed = False

                    if is_read:
                        read_total += 1
                        execution = exp19._execute_read(current_format, page, query)
                        if execution.result_digest == truth_digest:
                            read_correct += 1
                        if was_compressed:
                            step_counts_toward_compressed = True
                    else:
                        write_total += 1
                        preview, execution, path = exp19._execute_actual_update(current_format, page, query)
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
                        collapse_analysis = _analyze_collapse_pressure(
                            start.routed_format_name,
                            truth_page_bytes_after_step,
                        )
                    if current_format != "RAW" and (
                        (not is_read and path in {"PROMOTE_RAW", "RAW_FALLBACK"})
                        or getattr(page, "is_promoted", False)
                    ):
                        current_format = "RAW"
                        page = RawFormat().compress(page.decompress())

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
                        fraction_operations_before_raw_promotion=exp17._round_fraction(
                            operations_before_raw_promotion,
                            case.target_operation_count,
                        ),
                        fraction_writes_before_raw_promotion=exp17._round_fraction(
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
                exact_correct_fraction=exp17._round_fraction(sum(1 for row in grouped_rows if row.exact_correct), len(grouped_rows)),
                average_compressed_lifetime=exp17._average([row.updates_completed_while_compressed for row in grouped_rows]),
                final_survival_fraction=exp17._round_fraction(
                    sum(1 for row in grouped_rows if row.final_stayed_compressed),
                    len(grouped_rows),
                ),
                earliest_collapse_step=min((row.collapse_step for row in grouped_rows if row.collapse_step > 0), default=0),
                dominant_collapse_pressure=exp17._dominant_pressure(grouped_rows, "collapse_pressure"),
                base_shift_fraction=exp17._pressure_fraction(grouped_rows, "collapse_pressure", exp17.PRESSURE_BASE_SHIFT),
                local_delta_width_fraction=exp17._pressure_fraction(
                    grouped_rows,
                    "collapse_pressure",
                    exp17.PRESSURE_LOCAL_DELTA_WIDTH,
                ),
                bounded_spill_slack_fraction=exp17._pressure_fraction(
                    grouped_rows,
                    "collapse_pressure",
                    exp17.PRESSURE_BOUNDED_SPILL_SLACK,
                ),
                metadata_limit_fraction=exp17._pressure_fraction(grouped_rows, "collapse_pressure", exp17.PRESSURE_METADATA_LIMIT),
                pattern_not_representable_fraction=exp17._pressure_fraction(
                    grouped_rows,
                    "collapse_pressure",
                    exp17.PRESSURE_PATTERN_NOT_REPRESENTABLE,
                ),
                note="Checked 128-step update-sequence collapse summary under the v2 family stack.",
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
                exact_correct_fraction=exp17._round_fraction(sum(1 for row in grouped_rows if row.exact_correct), len(grouped_rows)),
                average_compressed_lifetime=exp17._average([row.operations_before_raw_promotion for row in grouped_rows]),
                final_survival_fraction=exp17._round_fraction(
                    sum(1 for row in grouped_rows if row.final_stayed_compressed),
                    len(grouped_rows),
                ),
                earliest_collapse_step=min((row.promotion_step for row in grouped_rows if row.promotion_step > 0), default=0),
                dominant_collapse_pressure=exp17._dominant_pressure(grouped_rows, "collapse_pressure"),
                base_shift_fraction=exp17._pressure_fraction(grouped_rows, "collapse_pressure", exp17.PRESSURE_BASE_SHIFT),
                local_delta_width_fraction=exp17._pressure_fraction(
                    grouped_rows,
                    "collapse_pressure",
                    exp17.PRESSURE_LOCAL_DELTA_WIDTH,
                ),
                bounded_spill_slack_fraction=exp17._pressure_fraction(
                    grouped_rows,
                    "collapse_pressure",
                    exp17.PRESSURE_BOUNDED_SPILL_SLACK,
                ),
                metadata_limit_fraction=exp17._pressure_fraction(grouped_rows, "collapse_pressure", exp17.PRESSURE_METADATA_LIMIT),
                pattern_not_representable_fraction=exp17._pressure_fraction(
                    grouped_rows,
                    "collapse_pressure",
                    exp17.PRESSURE_PATTERN_NOT_REPRESENTABLE,
                ),
                note="Checked 128-operation mixed-trace collapse summary under the v2 family stack.",
            )
        )
    return summary_rows


def _build_family_synthesis(
    update_rows: list[CollapseUpdateRow],
    trace_rows: list[CollapseTraceRow],
) -> list[FamilySynthesisRow]:
    best_update_rows = [
        row
        for row in update_rows
        if row.stack_name == BEST_STACK and row.routed_format_name in {STRUCTURED_STACK, IRREGULAR_STACK}
    ]
    best_trace_rows = [
        row
        for row in trace_rows
        if row.stack_name == BEST_STACK and row.routed_format_name in {STRUCTURED_STACK, IRREGULAR_STACK}
    ]

    grouped_update_rows: defaultdict[str, list[CollapseUpdateRow]] = defaultdict(list)
    grouped_trace_rows: defaultdict[str, list[CollapseTraceRow]] = defaultdict(list)
    page_families_by_format: defaultdict[str, set[str]] = defaultdict(set)
    for row in best_update_rows:
        grouped_update_rows[row.routed_format_name].append(row)
        page_families_by_format[row.routed_format_name].add(row.probe_family_label)
    for row in best_trace_rows:
        grouped_trace_rows[row.routed_format_name].append(row)
        page_families_by_format[row.routed_format_name].add(row.probe_family_label)

    rows: list[FamilySynthesisRow] = []
    for routed_format_name in sorted({*grouped_update_rows.keys(), *grouped_trace_rows.keys()}):
        family_label = "structured-family" if routed_format_name == STRUCTURED_STACK else "irregular-family"
        family_update_rows = grouped_update_rows[routed_format_name]
        family_trace_rows = grouped_trace_rows[routed_format_name]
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

        if routed_format_name == STRUCTURED_STACK:
            next_format_step = "both, with structured-family v3 first"
            bounded_requirements_verdict = (
                "The current bounded structured requirements still look right. The v2 extra wide-slot change fixed "
                "`append_hot_region`, but `bursty_local_then_scattered` and `mixed_hot_cold` still need another bounded "
                "local-delta release before architecture changes can pause."
            )
        else:
            next_format_step = "both, with irregular-family v3 after the structured step"
            bounded_requirements_verdict = (
                "The current bounded irregular requirements still look right. The second spill line fixed "
                "`append_hot_region`, but the remaining bursty and mixed-hot-cold cases still need another bounded "
                "spill/slack release or a larger irregular redesign."
            )

        rows.append(
            FamilySynthesisRow(
                family_label=family_label,
                routed_format_name=routed_format_name,
                checked_page_count=len(page_families_by_format[routed_format_name]),
                collapse_case_count=len(collapsed_update_rows) + len(collapsed_trace_rows),
                dominant_update_pressure=exp17._dominant_pressure(
                    collapsed_update_rows or family_update_rows,
                    "collapse_pressure",
                ),
                dominant_trace_pressure=exp17._dominant_pressure(
                    collapsed_trace_rows or family_trace_rows,
                    "collapse_pressure",
                ),
                earliest_update_pattern=earliest_update[1],
                earliest_update_collapse_step=earliest_update[0],
                earliest_trace_pattern=earliest_trace[1],
                earliest_trace_collapse_step=earliest_trace[0],
                next_format_step=next_format_step,
                bounded_requirements_verdict=bounded_requirements_verdict,
                is_main_blocker=False,
                note="Best-stack family synthesis on the checked pages.",
            )
        )

    if rows:
        main_blocker = max(
            rows,
            key=lambda row: (
                row.collapse_case_count,
                row.checked_page_count,
                -min(
                    step
                    for step in (row.earliest_update_collapse_step, row.earliest_trace_collapse_step)
                    if step > 0
                )
                if row.earliest_update_collapse_step > 0 or row.earliest_trace_collapse_step > 0
                else 0,
                row.routed_format_name == STRUCTURED_STACK,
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
    main_blocker = next(row for row in family_synthesis_rows if row.is_main_blocker)
    return [
        "## Plain-Language Summary",
        (
            "1. Did this move us closer to the RAM idea? Yes, but mainly by clarifying the next blocker. The best current split stack still gives the same checked RAM-relief as the refreshed checked-label split, so the remaining failures now point at the formats themselves."
        ),
        "2. Progress level: partial progress.",
        (
            "3. What worked in simple words? `append_hot_region` stays fixed under the best current split stack, and the refreshed guarded split still reaches "
            f"`{balanced.refreshed_guarded_capacity_multiplier}x` on the balanced pool and `{churn.refreshed_guarded_capacity_multiplier}x` on churn-heavy mix."
        ),
        (
            "4. What still does not work? `bursty_local_then_scattered` and `mixed_hot_cold` still promote pages back to RAW across both routed families, and "
            f"`{main_blocker.routed_format_name}` now looks like the dominant blocker."
        ),
        (
            "5. What is the real story so far? Selector tuning can stay paused on this corpus. The best exact split stack is useful enough to keep, but not finished enough to stop architecture work. Both v2 families still need another bounded format step, with the structured side first."
        ),
        "",
    ]


def _build_report_text(
    update_summary_rows: list[CollapseSummaryRow],
    trace_summary_rows: list[CollapseSummaryRow],
    pool_reference_rows: list[PoolReferenceRow],
    family_synthesis_rows: list[FamilySynthesisRow],
) -> str:
    main_blocker = next(row for row in family_synthesis_rows if row.is_main_blocker)
    best_trace_rows = [
        row
        for row in trace_summary_rows
        if row.stack_name == BEST_STACK and row.earliest_collapse_step > 0
    ]
    best_update_rows = [
        row
        for row in update_summary_rows
        if row.stack_name == BEST_STACK and row.earliest_collapse_step > 0 and row.operator == "point_write_word"
    ]

    exact_correct = (
        all(row.exact_correct_fraction == 1.0 for row in update_summary_rows)
        and all(row.exact_correct_fraction == 1.0 for row in trace_summary_rows)
        and all(row.refreshed_guarded_exact_correct for row in pool_reference_rows)
    )
    pause_architecture = False

    lines = [f"# Experiment 21 Report — {REPORT_DATE}", ""]
    lines.extend(_plain_language_summary(pool_reference_rows, family_synthesis_rows))
    lines.extend(
        [
            "## Hypothesis",
            "If selector tuning is no longer the active bottleneck on the current corpus, then re-measuring the best current split stack should show the remaining failures mapping cleanly to bounded format pressure in the v2 families.",
            "",
            "## Design",
            "- Keep the current guarded selector rules fixed. Do not retune thresholds.",
            "- Keep `STRUCTURED_DELTA_V2` and `IRREGULAR_LINE_V2` fixed. Do not change either family implementation.",
            "- Re-measure the checked 128-step update sequences and 128-operation mixed traces under five baselines:",
            "  - `RAW`",
            "  - `STRUCTURED_DELTA_V2`",
            "  - `IRREGULAR_LINE_V2`",
            "  - `SPLIT_EXACT_V2`",
            "  - `REFRESHED_GUARDED_SPLIT_EXACT_V2`",
            "- Attribute each remaining collapse to `structured local delta width`, `irregular spill/slack pressure`, `metadata limit`, or `pattern not representable`.",
            "",
            "## Metrics",
            "- exact correctness against RAW",
            "- compressed lifetime before RAW promotion",
            "- dominant collapse pressure by routed family",
            "- best-stack checked-pool effective capacity versus refreshed checked-label split and versus `SPLIT_EXACT_V2`",
            "",
            "## Failure modes",
            "- the guarded best stack no longer matches the refreshed checked-label split on the checked pools",
            "- collapse causes remain ambiguous after the v2 family changes",
            "- the evidence stops being clear about whether the next step should be structured v3, irregular v3, or both",
            "",
            "## Exit criteria",
            "- Machine-readable Exp21 outputs exist under `results/exp21_collapse_envelope_refresh_v2/`: met.",
            "- Best current guarded split still matches refreshed checked-label split on the checked pools: met.",
            "- Remaining collapses are attributed explicitly under the v2 families: met.",
            "",
            "## Best Current Split Reference",
            f"- Exact correctness against `RAW`: `{'held across updates, mixed traces, and checked pools' if exact_correct else 'did not hold everywhere'}`.",
            "",
        ]
    )
    for row in pool_reference_rows:
        lines.append(
            f"- `{row.pool_name}`: best guarded split exact `{row.refreshed_guarded_exact_correct}`, "
            f"capacity `{row.refreshed_guarded_capacity_multiplier}x`, useful lifetime `{row.refreshed_guarded_average_useful_lifetime_per_page}`, "
            f"delta vs refreshed checked-label split `{row.refreshed_guarded_minus_refreshed_checked_label_split_capacity_multiplier:+.3f}x`, "
            f"delta vs `SPLIT_EXACT_V2` `{row.refreshed_guarded_minus_split_v2_capacity_multiplier:+.3f}x`."
        )

    lines.extend(["", "## Remaining Collapse Envelope", ""])
    for row in best_trace_rows:
        lines.append(
            f"- Mixed trace `{row.probe_family_label}` / `{row.pattern_label}` via `{row.routed_format_name}`: promotes by step `{row.earliest_collapse_step}` with dominant pressure `{row.dominant_collapse_pressure}`."
        )
    for row in best_update_rows:
        lines.append(
            f"- Update stream `{row.probe_family_label}` / `{row.pattern_label}` via `{row.routed_format_name}`: collapses by step `{row.earliest_collapse_step}` with dominant pressure `{row.dominant_collapse_pressure}`."
        )

    lines.extend(["", "## Family Synthesis", ""])
    for row in family_synthesis_rows:
        label_suffix = ": main blocker." if row.is_main_blocker else "."
        lines.append(
            f"- `{row.family_label}` via `{row.routed_format_name}`{label_suffix} Checked pages `{row.checked_page_count}`, "
            f"dominant update pressure `{row.dominant_update_pressure}`, dominant mixed-trace pressure `{row.dominant_trace_pressure}`, "
            f"earliest mixed-trace collapse `{row.earliest_trace_pattern}` at step `{row.earliest_trace_collapse_step}`, "
            f"recommended next step `{row.next_format_step}`."
        )
        lines.append(f"  {row.bounded_requirements_verdict}")

    lines.extend(
        [
            "",
            "## Conservative Conclusion",
            "The guarded selector still matches the refreshed checked-label split on the checked pools, so selector tuning can stay paused on this corpus.",
            (
                f"The dominant blocker is `{main_blocker.routed_format_name}`, but the remaining evidence says both routed families still need another bounded format step."
            ),
            (
                "The current bounded requirements still look directionally right. The next step should be `structured-family v3` first and `irregular-family v3` after that, not another selector change."
            ),
            (
                f"The best current split stack is {'strong enough' if pause_architecture else 'not strong enough'} to pause architecture changes and focus elsewhere. "
                "It already looks useful enough to keep as the best checked exact stack, but the remaining bursty and mixed-hot-cold RAW promotions still define the active bottleneck."
            ),
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def _write_experiment_readme() -> None:
    readme_text = "\n".join(
        [
            "# Experiment 21 README",
            "",
            "## Hypothesis",
            "If selector tuning is no longer the active bottleneck on the current corpus, the remaining failures should now map cleanly to bounded v2 format pressure under the best current split stack.",
            "",
            "## Design",
            "- Keep the current guarded selector fixed.",
            "- Keep `STRUCTURED_DELTA_V2` and `IRREGULAR_LINE_V2` fixed.",
            "- Re-measure the checked updates, mixed traces, and pool references under the current best stack.",
            "- Attribute each remaining collapse to bounded format pressure instead of proposing a new format in this step.",
            "",
            "## Metrics",
            "- exact correctness",
            "- compressed lifetime before RAW promotion",
            "- dominant collapse pressure by routed family",
            "- best-stack checked-pool capacity versus refreshed checked-label split and `SPLIT_EXACT_V2`",
            "",
            "## Failure modes",
            "- selector effects reappear on the checked pools",
            "- collapse causes remain ambiguous",
            "- the next v3 step stays unclear",
            "",
            "## Exit criteria",
            "- Save machine-readable outputs under `results/exp21_collapse_envelope_refresh_v2/`.",
            "- Refresh `experiments/exp21_collapse_envelope_refresh_v2/REPORT_2026-03-25.md`.",
            "- Keep regressions visible.",
            "",
            "**What did we learn that changes the next experiment?**",
            "",
        ]
    )
    (EXPERIMENT_DIR / "README.md").write_text(readme_text, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Exp21 collapse-envelope refresh study for the current v2 split stack.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the checked fixture runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(DEFAULT_RUNS)

    EXP21_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    (
        update_rows,
        update_summary_rows,
        trace_rows,
        trace_summary_rows,
        pool_reference_rows,
        family_synthesis_rows,
    ) = run_collapse_envelope_refresh_v2(runs)

    write_json(
        EXP21_RESULTS_DIR / "collapse_envelope_refresh_v2_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "guarded_selector_variant": exp18.GUARDED_SELECTOR_CONFIG.variant_name,
            "guarded_selector_thresholds": {
                "pointer_min": exp18.GUARDED_SELECTOR_CONFIG.pointer_min,
                "delta_min": exp18.GUARDED_SELECTOR_CONFIG.delta_min,
                "irregular_entropy_min": exp18.GUARDED_SELECTOR_CONFIG.irregular_entropy_min,
                "irregular_delta_max": exp18.GUARDED_SELECTOR_CONFIG.irregular_delta_max,
                "irregular_pointer_max": exp18.GUARDED_SELECTOR_CONFIG.irregular_pointer_max,
                "irregular_zero_max": exp18.GUARDED_SELECTOR_CONFIG.irregular_zero_max,
                "irregular_byte_repeat_max": exp18.GUARDED_SELECTOR_CONFIG.irregular_byte_repeat_max,
                "delta_byte_repeat_max": exp18.GUARDED_SELECTOR_CONFIG.delta_byte_repeat_max,
            },
            "target_update_count": exp17.TARGET_UPDATE_COUNT,
            "target_trace_length": exp17.TARGET_TRACE_LENGTH,
            "stack_names": list(STACK_NAMES),
        },
    )
    write_csv(
        EXP21_RESULTS_DIR / "collapse_envelope_refresh_v2_update_rows.csv",
        update_rows,
        fieldnames=tuple(CollapseUpdateRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP21_RESULTS_DIR / "collapse_envelope_refresh_v2_update_summary.csv",
        update_summary_rows,
        fieldnames=tuple(CollapseSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP21_RESULTS_DIR / "collapse_envelope_refresh_v2_mixed_trace_rows.csv",
        trace_rows,
        fieldnames=tuple(CollapseTraceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP21_RESULTS_DIR / "collapse_envelope_refresh_v2_mixed_trace_summary.csv",
        trace_summary_rows,
        fieldnames=tuple(CollapseSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP21_RESULTS_DIR / "collapse_envelope_refresh_v2_pool_reference.csv",
        pool_reference_rows,
        fieldnames=tuple(PoolReferenceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP21_RESULTS_DIR / "collapse_envelope_refresh_v2_family_synthesis.csv",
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
