from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from simulator.page_formats.base_delta import (
    DELTA_BYTES as BASE_DELTA_DELTA_BYTES,
    HEADER_BYTES as BASE_DELTA_HEADER_BYTES,
    BaseDeltaEncoding,
)
from simulator.page_formats.fixed_size_line import (
    HEADER_BYTES as FIXED_SIZE_LINE_HEADER_BYTES,
    LINE_MODE_BYTES,
    LINE_SIZE,
    LINE_WORD_SIZE,
    WORDS_PER_LINE,
    FixedSizeLineEncoding,
    _encode_line,
)
from simulator.page_formats.raw import RawFormat
from simulator.operators.word64 import (
    CompareAndSwapWordQuery,
    EqualityFirstMatchQuery,
    PointIncrementWordQuery,
    PointReadWordQuery,
    PointWriteWordQuery,
    _fixed_size_line_line_words,
    _words_to_bytes,
    build_base_delta_probe_page,
    build_fixed_size_line_probe_page,
    execute_base_delta_actual_update,
    execute_base_delta_direct_update,
    execute_fixed_size_line_actual_update,
    execute_fixed_size_line_direct_update,
    execute_raw_actual_update,
    preview_update,
    words_from_page,
)

from .common import write_csv, write_json
from .operator_probes import DATE_STAMP, DEFAULT_RUNS, build_update_query, build_update_sequence_cases
from .residency_policy import (
    FAMILY_AWARE_RECOMPRESS_BUDGET,
    POOL_DEFINITIONS,
    _build_initial_state,
    _build_pool_slots,
    _choose_practical_repack_target,
    _execute_read,
    _is_compressed_state,
    _is_read_query,
    _load_fixture_pages,
    _page_current_bytes,
)


EXP06_RESULTS_DIR = Path("results/exp06_mutation_gap")
EXPERIMENT_DIR = Path("experiments/exp06_mutation_gap")
RESIDENCY_POLICIES = ("CURRENT_ADAPTIVE", "PRACTICAL_FAMILY_AWARE")
TARGET_SEQUENCE_LENGTH = 128

CAUSE_NONE = "none"
CAUSE_BASE_SHIFT = "base_shift_invalidation"
CAUSE_DELTA_OVERFLOW = "delta_width_overflow"
CAUSE_FIXED_SLOT_OVERFLOW = "fixed_line_slot_overflow"
CAUSE_METADATA_BOUND = "metadata_bound_hit"
CAUSE_RECOMPRESS_BUDGET = "recompress_budget_exhaustion"
CAUSE_RAW_ONLY = "already_incompressible_or_raw_only"
CAUSE_POLICY_MISSED_DIRECT = "policy_missed_direct_update"

SCOPE_NONE = "none"
SCOPE_FORMAT = "format-level"
SCOPE_POLICY = "policy-level"

HEADROOM_NONE = "not_applicable"
HEADROOM_BYTES = "bytes"
HEADROOM_RECOMPRESS = "recompress_events"
HEADROOM_POLICY = "policy_fix"

CAUSE_COLUMNS = (
    CAUSE_BASE_SHIFT,
    CAUSE_DELTA_OVERFLOW,
    CAUSE_FIXED_SLOT_OVERFLOW,
    CAUSE_METADATA_BOUND,
    CAUSE_RECOMPRESS_BUDGET,
    CAUSE_RAW_ONLY,
    CAUSE_POLICY_MISSED_DIRECT,
)


@dataclass(frozen=True)
class FailureAnalysis:
    primary_cause: str
    cause_scope: str
    underlying_format_cause: str
    headroom_kind: str
    headroom_needed: int
    note: str


@dataclass
class MutationGapUpdateRow:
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
    exact_correct: bool
    final_correct_vs_raw: bool
    first_failure_step: int
    first_failure_cause: str
    first_failure_scope: str
    first_failure_headroom_kind: str
    first_failure_headroom_needed: int
    collapse_step: int
    collapse_cause: str
    collapse_scope: str
    collapse_headroom_kind: str
    collapse_headroom_needed: int
    final_stayed_compressed: bool
    policy_alone_exhausted: bool
    format_change_justified: bool
    note: str


@dataclass
class MutationGapUpdateSummaryRow:
    probe_family_label: str
    format_name: str
    pattern_label: str
    row_count: int
    exact_correct_fraction: float
    dominant_first_failure_cause: str
    average_first_failure_step: float
    average_collapse_step: float
    collapse_base_shift_invalidation_fraction: float
    collapse_delta_width_overflow_fraction: float
    collapse_fixed_line_slot_overflow_fraction: float
    collapse_metadata_bound_hit_fraction: float
    collapse_recompress_budget_exhaustion_fraction: float
    collapse_already_incompressible_or_raw_only_fraction: float
    collapse_policy_missed_direct_update_fraction: float
    minimum_headroom_kind: str
    minimum_headroom_needed: int
    policy_alone_exhausted: bool
    format_change_justified: bool
    note: str


@dataclass
class MutationGapResidencyRow:
    pool_name: str
    policy_name: str
    slot_id: str
    probe_family_label: str
    pattern_label: str
    page_id: str
    format_name_at_first_failure: str
    format_name_at_collapse: str
    exact_correct: bool
    read_correct_fraction: float
    write_correct_fraction: float
    first_failure_step: int
    first_failure_cause: str
    first_failure_scope: str
    first_failure_headroom_kind: str
    first_failure_headroom_needed: int
    collapse_step: int
    collapse_cause: str
    collapse_scope: str
    collapse_headroom_kind: str
    collapse_headroom_needed: int
    final_stayed_compressed: bool
    policy_alone_exhausted: bool
    format_change_justified: bool
    note: str


@dataclass
class MutationGapResidencySummaryRow:
    pool_name: str
    policy_name: str
    slot_count: int
    exact_correct_fraction: float
    dominant_first_failure_cause: str
    average_first_failure_step: float
    average_collapse_step: float
    collapse_base_shift_invalidation_fraction: float
    collapse_delta_width_overflow_fraction: float
    collapse_fixed_line_slot_overflow_fraction: float
    collapse_metadata_bound_hit_fraction: float
    collapse_recompress_budget_exhaustion_fraction: float
    collapse_already_incompressible_or_raw_only_fraction: float
    collapse_policy_missed_direct_update_fraction: float
    minimum_headroom_kind: str
    minimum_headroom_needed: int
    policy_alone_exhausted: bool
    format_change_justified: bool
    note: str


@dataclass
class MutationGapFamilySynthesisRow:
    probe_family_label: str
    dominant_gap_cause: str
    dominant_gap_scope: str
    minimum_headroom_pattern: str
    minimum_headroom_kind: str
    minimum_headroom_needed: int
    future_format_requirement: str
    policy_alone_exhausted: bool
    note: str


def _round_fraction(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round(numerator / denominator, 3)


def _average_int(values: list[int]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 3)


def _signed_bounds(byte_width: int) -> tuple[int, int]:
    bits = byte_width * 8
    return -(1 << (bits - 1)), (1 << (bits - 1)) - 1


def _required_signed_width(value: int) -> int:
    for width in (1, 2, 4, 8):
        lo, hi = _signed_bounds(width)
        if lo <= value <= hi:
            return width
    return 8


def _no_failure_analysis() -> FailureAnalysis:
    return FailureAnalysis(
        primary_cause=CAUSE_NONE,
        cause_scope=SCOPE_NONE,
        underlying_format_cause=CAUSE_NONE,
        headroom_kind=HEADROOM_NONE,
        headroom_needed=0,
        note="No failure on this step.",
    )


def _raw_only_analysis(note: str) -> FailureAnalysis:
    return FailureAnalysis(
        primary_cause=CAUSE_RAW_ONLY,
        cause_scope=SCOPE_FORMAT,
        underlying_format_cause=CAUSE_RAW_ONLY,
        headroom_kind=HEADROOM_NONE,
        headroom_needed=0,
        note=note,
    )


def _policy_missed_direct_analysis() -> FailureAnalysis:
    return FailureAnalysis(
        primary_cause=CAUSE_POLICY_MISSED_DIRECT,
        cause_scope=SCOPE_POLICY,
        underlying_format_cause=CAUSE_NONE,
        headroom_kind=HEADROOM_POLICY,
        headroom_needed=1,
        note="The practical policy missed a real direct compressed update and fell back too early.",
    )


def _recompress_budget_analysis(underlying: FailureAnalysis) -> FailureAnalysis:
    return FailureAnalysis(
        primary_cause=CAUSE_RECOMPRESS_BUDGET,
        cause_scope=SCOPE_POLICY,
        underlying_format_cause=underlying.primary_cause,
        headroom_kind=HEADROOM_RECOMPRESS,
        headroom_needed=1,
        note=(
            "The page still needed another non-direct compressed rescue step, but the practical policy had already "
            f"used its {FAMILY_AWARE_RECOMPRESS_BUDGET}-recompress budget."
        ),
    )


def _best_base_delta_candidate(page_bytes: bytes) -> BaseDeltaEncoding | None:
    if len(page_bytes) % 8 != 0:
        return None
    words = words_from_page(page_bytes)
    if not words:
        return None
    base = min(words)
    deltas = [word - base for word in words]
    best: BaseDeltaEncoding | None = None
    for delta_size in BASE_DELTA_DELTA_BYTES:
        lo, hi = _signed_bounds(delta_size)
        if not all(lo <= delta <= hi for delta in deltas):
            continue
        candidate = BaseDeltaEncoding(
            word_size=8,
            base=base,
            delta_size=delta_size,
            deltas=deltas,
            tail=b"",
            stored_size=BASE_DELTA_HEADER_BYTES + len(deltas) * delta_size,
        )
        if best is None or candidate.stored_size < best.stored_size:
            best = candidate
    return best


def _best_fixed_size_line_candidate(page_bytes: bytes) -> FixedSizeLineEncoding | None:
    if len(page_bytes) % LINE_SIZE != 0:
        return None
    line_payloads: list[tuple[int, bytes]] = []
    slot_candidates: set[int] = set()
    for offset in range(0, len(page_bytes), LINE_SIZE):
        encoded = _encode_line(page_bytes[offset: offset + LINE_SIZE])
        if encoded is None:
            return None
        line_payloads.append(encoded)
        slot_candidates.add(len(encoded[1]))
    best: FixedSizeLineEncoding | None = None
    for slot_size in sorted(slot_candidates):
        if any(len(payload) > slot_size for _, payload in line_payloads):
            continue
        line_count = len(line_payloads)
        metadata_bytes = FIXED_SIZE_LINE_HEADER_BYTES + (line_count * LINE_MODE_BYTES)
        stored_size = metadata_bytes + (line_count * slot_size)
        candidate = FixedSizeLineEncoding(
            slot_size=slot_size,
            line_modes=[mode for mode, _ in line_payloads],
            slots=[payload.ljust(slot_size, b"\x00") for _, payload in line_payloads],
            tail=b"",
            stored_size=stored_size,
            metadata_bytes=metadata_bytes,
        )
        if best is None or candidate.stored_size < best.stored_size:
            best = candidate
    return best


def _analyze_base_delta_failure(page, query, preview) -> FailureAnalysis:
    if page is None or page.is_promoted or page._encoding is None:
        return _raw_only_analysis("BASE_DELTA is already unavailable on this page.")
    if not preview.changed:
        return _no_failure_analysis()

    encoding = page._encoding
    logical_index = query.logical_index
    current_delta = encoding.deltas[logical_index]
    zero_count = sum(1 for delta in encoding.deltas if delta == 0)
    next_value = preview.read_back_word
    unique_base_overwrite = current_delta == 0 and zero_count <= 1 and next_value != encoding.base
    if next_value < encoding.base or unique_base_overwrite:
        return FailureAnalysis(
            primary_cause=CAUSE_BASE_SHIFT,
            cause_scope=SCOPE_FORMAT,
            underlying_format_cause=CAUSE_BASE_SHIFT,
            headroom_kind=HEADROOM_BYTES,
            headroom_needed=8,
            note="The update would have to move or duplicate the local base value before deltas can stay valid.",
        )

    next_delta = next_value - encoding.base
    required_delta_size = _required_signed_width(next_delta)
    candidate = _best_base_delta_candidate(preview.updated_page_bytes)
    if required_delta_size > encoding.delta_size:
        if candidate is not None and candidate.stored_size >= len(preview.updated_page_bytes):
            return FailureAnalysis(
                primary_cause=CAUSE_METADATA_BOUND,
                cause_scope=SCOPE_FORMAT,
                underlying_format_cause=CAUSE_DELTA_OVERFLOW,
                headroom_kind=HEADROOM_BYTES,
                headroom_needed=max(1, candidate.stored_size - len(preview.updated_page_bytes) + 1),
                note="A wider delta encoding exists, but it stops paying for itself versus RAW.",
            )
        return FailureAnalysis(
            primary_cause=CAUSE_DELTA_OVERFLOW,
            cause_scope=SCOPE_FORMAT,
            underlying_format_cause=CAUSE_DELTA_OVERFLOW,
            headroom_kind=HEADROOM_BYTES,
            headroom_needed=max(1, min(required_delta_size, 8) - encoding.delta_size),
            note="The updated value no longer fits in the current per-word delta width.",
        )
    if candidate is not None and candidate.stored_size >= len(preview.updated_page_bytes):
        return FailureAnalysis(
            primary_cause=CAUSE_METADATA_BOUND,
            cause_scope=SCOPE_FORMAT,
            underlying_format_cause=CAUSE_METADATA_BOUND,
            headroom_kind=HEADROOM_BYTES,
            headroom_needed=max(1, candidate.stored_size - len(preview.updated_page_bytes) + 1),
            note="The page is still encodable, but the bounded metadata and payload now cost at least as much as RAW.",
        )
    return _no_failure_analysis()


def _analyze_fixed_size_line_failure(page, query, preview) -> FailureAnalysis:
    if page is None or page.is_promoted or page._encoding is None:
        return _raw_only_analysis("FIXED_SIZE_LINE is already unavailable on this page.")
    if not preview.changed:
        return _no_failure_analysis()

    encoding = page._encoding
    logical_index = query.logical_index
    line_index = logical_index // WORDS_PER_LINE
    word_index = logical_index % WORDS_PER_LINE
    line_words = _fixed_size_line_line_words(page, line_index)
    line_words[word_index] = preview.read_back_word
    line_payload = _encode_line(_words_to_bytes(line_words))
    if line_payload is None:
        return FailureAnalysis(
            primary_cause=CAUSE_FIXED_SLOT_OVERFLOW,
            cause_scope=SCOPE_FORMAT,
            underlying_format_cause=CAUSE_FIXED_SLOT_OVERFLOW,
            headroom_kind=HEADROOM_BYTES,
            headroom_needed=max(1, LINE_SIZE - encoding.slot_size),
            note="The rewritten line no longer fits any bounded delta payload inside the current fixed slot.",
        )
    _, payload = line_payload
    if len(payload) > encoding.slot_size:
        return FailureAnalysis(
            primary_cause=CAUSE_FIXED_SLOT_OVERFLOW,
            cause_scope=SCOPE_FORMAT,
            underlying_format_cause=CAUSE_FIXED_SLOT_OVERFLOW,
            headroom_kind=HEADROOM_BYTES,
            headroom_needed=len(payload) - encoding.slot_size,
            note="The rewritten line remains encodable, but it needs a larger local slot.",
        )
    candidate = _best_fixed_size_line_candidate(preview.updated_page_bytes)
    if candidate is not None and candidate.stored_size >= len(preview.updated_page_bytes):
        return FailureAnalysis(
            primary_cause=CAUSE_METADATA_BOUND,
            cause_scope=SCOPE_FORMAT,
            underlying_format_cause=CAUSE_METADATA_BOUND,
            headroom_kind=HEADROOM_BYTES,
            headroom_needed=max(1, candidate.stored_size - len(preview.updated_page_bytes) + 1),
            note="The updated page is still line-encodable, but the total slot and metadata cost no longer beats RAW.",
        )
    return _no_failure_analysis()


def analyze_update_failure(format_name: str, page, query, preview) -> FailureAnalysis:
    if format_name == "BASE_DELTA":
        return _analyze_base_delta_failure(page, query, preview)
    if format_name == "FIXED_SIZE_LINE":
        return _analyze_fixed_size_line_failure(page, query, preview)
    return _raw_only_analysis("The page is already operating in RAW fallback.")


def _build_probe_page(format_name: str, page_bytes: bytes):
    if format_name == "BASE_DELTA":
        return build_base_delta_probe_page(page_bytes)[0]
    return build_fixed_size_line_probe_page(page_bytes)[0]


def _execute_actual_update(format_name: str, page, query):
    if format_name == "BASE_DELTA":
        return execute_base_delta_actual_update(page, query)
    return execute_fixed_size_line_actual_update(page, query)


def _direct_possible(format_name: str, page, query, preview) -> bool:
    if format_name == "BASE_DELTA":
        return execute_base_delta_direct_update(page, query, preview) is not None
    return execute_fixed_size_line_direct_update(page, query, preview) is not None


def _cause_fraction(rows: list[object], field_name: str, cause: str) -> float:
    return _round_fraction(sum(1 for row in rows if getattr(row, field_name) == cause), len(rows))


def _dominant_cause(rows: list[object], field_name: str) -> str:
    counts: defaultdict[str, int] = defaultdict(int)
    for row in rows:
        counts[getattr(row, field_name)] += 1
    if not counts:
        return CAUSE_NONE
    return min(
        counts.items(),
        key=lambda item: (-item[1], item[0]),
    )[0]


def _minimum_headroom(rows: list[object], cause_field: str, kind_field: str, amount_field: str) -> tuple[str, int]:
    candidates = [
        (getattr(row, kind_field), getattr(row, amount_field))
        for row in rows
        if getattr(row, cause_field) != CAUSE_NONE and getattr(row, amount_field) > 0
    ]
    if not candidates:
        return HEADROOM_NONE, 0
    kind, amount = min(candidates, key=lambda item: (item[1], item[0]))
    return kind, amount


def _policy_exhausted_from_rows(rows: list[object], collapse_field: str) -> bool:
    format_like = sum(
        1
        for row in rows
        if getattr(row, collapse_field) in {
            CAUSE_BASE_SHIFT,
            CAUSE_DELTA_OVERFLOW,
            CAUSE_FIXED_SLOT_OVERFLOW,
            CAUSE_METADATA_BOUND,
            CAUSE_RAW_ONLY,
        }
    )
    policy_like = sum(
        1
        for row in rows
        if getattr(row, collapse_field) in {CAUSE_RECOMPRESS_BUDGET, CAUSE_POLICY_MISSED_DIRECT}
    )
    return format_like > 0 and format_like >= policy_like


def _format_requirement_from_family(family_label: str, dominant_cause: str) -> str:
    if dominant_cause == CAUSE_BASE_SHIFT:
        return "Need bounded local exception or base-shift tolerance on structured words."
    if dominant_cause == CAUSE_DELTA_OVERFLOW:
        return "Need bounded wider local deltas or a second compact width tier."
    if dominant_cause == CAUSE_FIXED_SLOT_OVERFLOW:
        return "Need bounded per-line slack or compact spill handling without full page repack."
    if dominant_cause == CAUSE_METADATA_BOUND:
        return "Need tighter bounded metadata so rescued pages still beat RAW."
    if dominant_cause == CAUSE_RAW_ONLY:
        if family_label == "mixed-irregular":
            return "Need a different exact family for irregular pages, because BASE_DELTA is unavailable from the start."
        return "Need a family that keeps more pages compressible after updates."
    if dominant_cause in {CAUSE_RECOMPRESS_BUDGET, CAUSE_POLICY_MISSED_DIRECT}:
        return "Need policy changes first, before defining a new format requirement."
    return "No new requirement signal from this checked slice."


def run_update_mutation_gap(
    runs: list[str | Path],
) -> tuple[list[MutationGapUpdateRow], list[MutationGapUpdateSummaryRow]]:
    update_rows: list[MutationGapUpdateRow] = []
    fixtures = _load_fixture_pages(runs)
    fixtures_by_page = {fixture.page_id: fixture for fixture in fixtures}

    for fixture in fixtures_by_page.values():
        run_id = fixture.run_id
        workload = fixture.workload
        taxonomy_label = fixture.taxonomy_label
        family_label = fixture.probe_family_label
        sample_bytes = fixture.sample_bytes
        sequence_cases = [
            case for case in build_update_sequence_cases(sample_bytes) if case.target_update_count == TARGET_SEQUENCE_LENGTH
        ]
        for format_name in ("BASE_DELTA", "FIXED_SIZE_LINE"):
            for operator in ("point_write_word", "point_increment_word", "compare_and_swap_word"):
                starting_page = _build_probe_page(format_name, sample_bytes)
                for sequence_case in sequence_cases:
                    if starting_page is None:
                        update_rows.append(
                            MutationGapUpdateRow(
                                run_id=run_id,
                                workload=workload,
                                taxonomy_label=taxonomy_label,
                                probe_family_label=family_label,
                                page_id=fixture.page_id,
                                sample_path=fixture.sample_path,
                                format_name=format_name,
                                operator=operator,
                                pattern_label=sequence_case.pattern_label,
                                target_update_count=sequence_case.target_update_count,
                                exact_correct=False,
                                final_correct_vs_raw=False,
                                first_failure_step=1,
                                first_failure_cause=CAUSE_RAW_ONLY,
                                first_failure_scope=SCOPE_FORMAT,
                                first_failure_headroom_kind=HEADROOM_NONE,
                                first_failure_headroom_needed=0,
                                collapse_step=1,
                                collapse_cause=CAUSE_RAW_ONLY,
                                collapse_scope=SCOPE_FORMAT,
                                collapse_headroom_kind=HEADROOM_NONE,
                                collapse_headroom_needed=0,
                                final_stayed_compressed=False,
                                policy_alone_exhausted=True,
                                format_change_justified=True,
                                note=f"{format_name} is unavailable on this page before the sequence starts.",
                            )
                        )
                        continue

                    raw_page = RawFormat().compress(sample_bytes)
                    sequence_page = _build_probe_page(format_name, sample_bytes)
                    first_failure_step = 0
                    first_failure_analysis = _no_failure_analysis()
                    collapse_step = 0
                    collapse_analysis = _no_failure_analysis()
                    correct_steps = 0
                    executed_steps = 0

                    for step_number, step in enumerate(sequence_case.steps, start=1):
                        current_bytes = sequence_page.decompress()
                        current_words = words_from_page(current_bytes)
                        query = build_update_query(
                            current_words,
                            operator=operator,
                            logical_index=step.logical_index,
                            value_case=step.value_case,
                        )
                        preview = preview_update(current_bytes, query)
                        failure_analysis = analyze_update_failure(format_name, sequence_page, query, preview)
                        actual_preview, actual_execution, actual_path = _execute_actual_update(
                            format_name,
                            sequence_page,
                            query,
                        )
                        _, raw_execution, _ = execute_raw_actual_update(raw_page, query)
                        final_bytes = sequence_page.decompress()
                        raw_bytes = raw_page.decompress()
                        correct_step = (
                            actual_execution.result_digest == raw_execution.result_digest
                            and actual_preview.updated_page_bytes == final_bytes
                            and final_bytes == raw_bytes
                        )
                        correct_steps += 1 if correct_step else 0
                        executed_steps = step_number

                        if first_failure_step == 0 and actual_path != "DIRECT_COMPRESSED":
                            first_failure_step = step_number
                            first_failure_analysis = (
                                failure_analysis
                                if failure_analysis.primary_cause != CAUSE_NONE
                                else _raw_only_analysis("The page left bounded compressed mutation without a narrower local cause.")
                            )

                        if (actual_path in {"PROMOTE_RAW", "RAW_FALLBACK"} or sequence_page.is_promoted) and collapse_step == 0:
                            collapse_step = step_number
                            collapse_analysis = (
                                failure_analysis
                                if failure_analysis.primary_cause != CAUSE_NONE
                                else _raw_only_analysis("The page promoted to RAW without a narrower retained cause.")
                            )
                            break

                    exact_correct = executed_steps > 0 and correct_steps == executed_steps
                    final_correct_vs_raw = sequence_page.decompress() == raw_page.decompress()
                    if first_failure_step == 0:
                        first_failure_analysis = _no_failure_analysis()
                    if collapse_step == 0:
                        collapse_analysis = _no_failure_analysis()
                    policy_alone_exhausted = first_failure_analysis.cause_scope != SCOPE_POLICY and (
                        first_failure_analysis.primary_cause != CAUSE_NONE
                    )
                    update_rows.append(
                        MutationGapUpdateRow(
                            run_id=run_id,
                            workload=workload,
                            taxonomy_label=taxonomy_label,
                            probe_family_label=family_label,
                            page_id=fixture.page_id,
                            sample_path=fixture.sample_path,
                            format_name=format_name,
                            operator=operator,
                            pattern_label=sequence_case.pattern_label,
                            target_update_count=sequence_case.target_update_count,
                            exact_correct=exact_correct,
                            final_correct_vs_raw=final_correct_vs_raw,
                            first_failure_step=first_failure_step,
                            first_failure_cause=first_failure_analysis.primary_cause,
                            first_failure_scope=first_failure_analysis.cause_scope,
                            first_failure_headroom_kind=first_failure_analysis.headroom_kind,
                            first_failure_headroom_needed=first_failure_analysis.headroom_needed,
                            collapse_step=collapse_step,
                            collapse_cause=collapse_analysis.primary_cause,
                            collapse_scope=collapse_analysis.cause_scope,
                            collapse_headroom_kind=collapse_analysis.headroom_kind,
                            collapse_headroom_needed=collapse_analysis.headroom_needed,
                            final_stayed_compressed=not sequence_page.is_promoted,
                            policy_alone_exhausted=policy_alone_exhausted,
                            format_change_justified=policy_alone_exhausted and first_failure_analysis.primary_cause != CAUSE_NONE,
                            note=first_failure_analysis.note if first_failure_step > 0 else "The page stayed in bounded compressed mutation through the checked sequence.",
                        )
                    )

    summary_rows: list[MutationGapUpdateSummaryRow] = []
    grouped: defaultdict[tuple[str, str, str], list[MutationGapUpdateRow]] = defaultdict(list)
    for row in update_rows:
        grouped[(row.probe_family_label, row.format_name, row.pattern_label)].append(row)

    for (family_label, format_name, pattern_label), rows in sorted(grouped.items()):
        first_failure_steps = [row.first_failure_step for row in rows if row.first_failure_step > 0]
        collapse_steps = [row.collapse_step for row in rows if row.collapse_step > 0]
        min_headroom_kind, min_headroom_needed = _minimum_headroom(
            rows,
            "first_failure_cause",
            "first_failure_headroom_kind",
            "first_failure_headroom_needed",
        )
        dominant_cause = _dominant_cause(
            [row for row in rows if row.first_failure_cause != CAUSE_NONE] or rows,
            "first_failure_cause",
        )
        policy_exhausted = _policy_exhausted_from_rows(rows, "collapse_cause")
        summary_rows.append(
            MutationGapUpdateSummaryRow(
                probe_family_label=family_label,
                format_name=format_name,
                pattern_label=pattern_label,
                row_count=len(rows),
                exact_correct_fraction=_round_fraction(sum(1 for row in rows if row.exact_correct), len(rows)),
                dominant_first_failure_cause=dominant_cause,
                average_first_failure_step=_average_int(first_failure_steps),
                average_collapse_step=_average_int(collapse_steps),
                collapse_base_shift_invalidation_fraction=_cause_fraction(rows, "collapse_cause", CAUSE_BASE_SHIFT),
                collapse_delta_width_overflow_fraction=_cause_fraction(rows, "collapse_cause", CAUSE_DELTA_OVERFLOW),
                collapse_fixed_line_slot_overflow_fraction=_cause_fraction(rows, "collapse_cause", CAUSE_FIXED_SLOT_OVERFLOW),
                collapse_metadata_bound_hit_fraction=_cause_fraction(rows, "collapse_cause", CAUSE_METADATA_BOUND),
                collapse_recompress_budget_exhaustion_fraction=_cause_fraction(rows, "collapse_cause", CAUSE_RECOMPRESS_BUDGET),
                collapse_already_incompressible_or_raw_only_fraction=_cause_fraction(rows, "collapse_cause", CAUSE_RAW_ONLY),
                collapse_policy_missed_direct_update_fraction=_cause_fraction(rows, "collapse_cause", CAUSE_POLICY_MISSED_DIRECT),
                minimum_headroom_kind=min_headroom_kind,
                minimum_headroom_needed=min_headroom_needed,
                policy_alone_exhausted=policy_exhausted,
                format_change_justified=policy_exhausted and dominant_cause not in {CAUSE_NONE, CAUSE_POLICY_MISSED_DIRECT},
                note="Update-sequence mutation gap summary on the checked 128-update traces.",
            )
        )

    return update_rows, summary_rows


@dataclass
class _ResidencyTracker:
    slot_id: str
    family_label: str
    pattern_label: str
    page_id: str
    first_failure_step: int = 0
    first_failure_analysis: FailureAnalysis = _no_failure_analysis()
    first_failure_format_name: str = ""
    collapse_step: int = 0
    collapse_analysis: FailureAnalysis = _no_failure_analysis()
    collapse_format_name: str = ""
    read_total: int = 0
    read_correct: int = 0
    write_total: int = 0
    write_correct: int = 0


def _simulate_actual_on_copy(format_name: str, page_bytes: bytes, query) -> str:
    page = _build_probe_page(format_name, page_bytes)
    if page is None:
        return "UNAVAILABLE"
    _, _, actual_path = _execute_actual_update(format_name, page, query)
    return actual_path


def run_residency_mutation_gap(
    runs: list[str | Path],
) -> tuple[list[MutationGapResidencyRow], list[MutationGapResidencySummaryRow]]:
    fixtures = _load_fixture_pages(runs)
    pools = _build_pool_slots(fixtures)
    residency_rows: list[MutationGapResidencyRow] = []

    for pool_name, slots in pools.items():
        for policy_name in RESIDENCY_POLICIES:
            states = {slot.slot_id: _build_initial_state(slot, policy_name) for slot in slots}
            trackers = {
                slot.slot_id: _ResidencyTracker(
                    slot_id=slot.slot_id,
                    family_label=slot.probe_family_label,
                    pattern_label=slot.pattern_label,
                    page_id=slot.fixture.page_id,
                )
                for slot in slots
            }

            for step_index in range(TARGET_SEQUENCE_LENGTH):
                for slot in slots:
                    local_step = step_index + 1
                    tracker = trackers[slot.slot_id]
                    state = states[slot.slot_id]
                    query, truth_digest, truth_page_bytes_after_step = slot.canonical_steps[step_index]
                    is_read = _is_read_query(query)

                    if is_read:
                        if state.raw_terminal:
                            execution = _execute_read("RAW", state.page, query)
                        else:
                            execution = _execute_read(state.format_name, state.page, query)
                        tracker.read_total += 1
                        tracker.read_correct += 1 if execution.result_digest == truth_digest else 0
                        continue

                    tracker.write_total += 1
                    if state.raw_terminal:
                        preview, execution, _ = execute_raw_actual_update(state.page, query)
                        tracker.write_correct += 1 if (
                            execution.result_digest == truth_digest
                            and preview.updated_page_bytes == truth_page_bytes_after_step
                        ) else 0
                        if tracker.first_failure_step == 0:
                            tracker.first_failure_step = local_step
                            tracker.first_failure_analysis = _raw_only_analysis(
                                "The page had already fallen back to RAW before this mixed-trace write."
                            )
                            tracker.first_failure_format_name = "RAW"
                        if tracker.collapse_step == 0:
                            tracker.collapse_step = local_step
                            tracker.collapse_analysis = tracker.first_failure_analysis
                            tracker.collapse_format_name = "RAW"
                        continue

                    current_format = state.format_name
                    current_bytes = _page_current_bytes(state)
                    preview = preview_update(current_bytes, query)
                    format_failure = analyze_update_failure(current_format, state.page, query, preview)

                    if policy_name == "CURRENT_ADAPTIVE":
                        actual_preview, actual_execution, actual_path = _execute_actual_update(current_format, state.page, query)
                        tracker.write_correct += 1 if (
                            actual_execution.result_digest == truth_digest
                            and actual_preview.updated_page_bytes == truth_page_bytes_after_step
                        ) else 0
                        if tracker.first_failure_step == 0 and actual_path != "DIRECT_COMPRESSED":
                            tracker.first_failure_step = local_step
                            tracker.first_failure_analysis = (
                                format_failure
                                if format_failure.primary_cause != CAUSE_NONE
                                else _raw_only_analysis("The page left bounded compressed mutation without a narrower retained cause.")
                            )
                            tracker.first_failure_format_name = current_format
                        if actual_path == "FULL_RECOMPRESS":
                            state.recompress_count += 1
                        if actual_path == "PROMOTE_RAW" or getattr(state.page, "is_promoted", False):
                            if tracker.collapse_step == 0:
                                tracker.collapse_step = local_step
                                tracker.collapse_analysis = (
                                    format_failure
                                    if format_failure.primary_cause != CAUSE_NONE
                                    else _raw_only_analysis("The current adaptive path promoted to RAW.")
                                )
                                tracker.collapse_format_name = current_format
                            state.format_name = "RAW"
                            state.page = RawFormat().compress(_page_current_bytes(state))
                            state.raw_terminal = True
                            state.raw_promotion_count += 1
                    else:
                        direct_possible = _direct_possible(current_format, state.page, query, preview)
                        if direct_possible:
                            actual_preview, actual_execution, _ = _execute_actual_update(current_format, state.page, query)
                            tracker.write_correct += 1 if (
                                actual_execution.result_digest == truth_digest
                                and actual_preview.updated_page_bytes == truth_page_bytes_after_step
                            ) else 0
                            continue

                        missed_direct = _simulate_actual_on_copy(current_format, current_bytes, query) == "DIRECT_COMPRESSED"
                        non_direct_analysis = _policy_missed_direct_analysis() if missed_direct else format_failure
                        if tracker.first_failure_step == 0:
                            tracker.first_failure_step = local_step
                            tracker.first_failure_analysis = non_direct_analysis
                            tracker.first_failure_format_name = current_format

                        raw_preview, raw_execution, _ = execute_raw_actual_update(RawFormat().compress(current_bytes), query)
                        tracker.write_correct += 1 if (
                            raw_execution.result_digest == truth_digest
                            and raw_preview.updated_page_bytes == truth_page_bytes_after_step
                        ) else 0

                        if state.recompress_count >= FAMILY_AWARE_RECOMPRESS_BUDGET:
                            if tracker.collapse_step == 0:
                                tracker.collapse_step = local_step
                                tracker.collapse_analysis = _recompress_budget_analysis(format_failure)
                                tracker.collapse_format_name = current_format
                            state.format_name = "RAW"
                            state.page = RawFormat().compress(truth_page_bytes_after_step)
                            state.raw_terminal = True
                            state.raw_promotion_count += 1
                            continue

                        next_format_name, next_page = _choose_practical_repack_target(slot, state, truth_page_bytes_after_step)
                        if next_format_name == "RAW":
                            if tracker.collapse_step == 0:
                                tracker.collapse_step = local_step
                                tracker.collapse_analysis = (
                                    format_failure
                                    if format_failure.primary_cause != CAUSE_NONE
                                    else _raw_only_analysis("The practical policy found no exact compressed rescue target.")
                                )
                                tracker.collapse_format_name = current_format
                            state.format_name = "RAW"
                            state.page = next_page
                            state.raw_terminal = True
                            state.raw_promotion_count += 1
                            continue

                        state.format_name = next_format_name
                        state.page = next_page
                        state.raw_terminal = False
                        state.recompress_count += 1

            for slot in slots:
                tracker = trackers[slot.slot_id]
                state = states[slot.slot_id]
                exact_correct = (
                    tracker.read_correct == tracker.read_total
                    and tracker.write_correct == tracker.write_total
                    and tracker.write_total > 0
                )
                if tracker.first_failure_step == 0:
                    tracker.first_failure_analysis = _no_failure_analysis()
                if tracker.collapse_step == 0:
                    tracker.collapse_analysis = _no_failure_analysis()
                policy_alone_exhausted = tracker.collapse_analysis.cause_scope != SCOPE_POLICY and (
                    tracker.collapse_analysis.primary_cause != CAUSE_NONE
                )
                residency_rows.append(
                    MutationGapResidencyRow(
                        pool_name=pool_name,
                        policy_name=policy_name,
                        slot_id=slot.slot_id,
                        probe_family_label=slot.probe_family_label,
                        pattern_label=slot.pattern_label,
                        page_id=slot.fixture.page_id,
                        format_name_at_first_failure=tracker.first_failure_format_name or state.format_name,
                        format_name_at_collapse=tracker.collapse_format_name or state.format_name,
                        exact_correct=exact_correct,
                        read_correct_fraction=_round_fraction(tracker.read_correct, tracker.read_total),
                        write_correct_fraction=_round_fraction(tracker.write_correct, tracker.write_total),
                        first_failure_step=tracker.first_failure_step,
                        first_failure_cause=tracker.first_failure_analysis.primary_cause,
                        first_failure_scope=tracker.first_failure_analysis.cause_scope,
                        first_failure_headroom_kind=tracker.first_failure_analysis.headroom_kind,
                        first_failure_headroom_needed=tracker.first_failure_analysis.headroom_needed,
                        collapse_step=tracker.collapse_step,
                        collapse_cause=tracker.collapse_analysis.primary_cause,
                        collapse_scope=tracker.collapse_analysis.cause_scope,
                        collapse_headroom_kind=tracker.collapse_analysis.headroom_kind,
                        collapse_headroom_needed=tracker.collapse_analysis.headroom_needed,
                        final_stayed_compressed=_is_compressed_state(state),
                        policy_alone_exhausted=policy_alone_exhausted,
                        format_change_justified=policy_alone_exhausted and tracker.collapse_analysis.primary_cause != CAUSE_NONE,
                        note=tracker.collapse_analysis.note if tracker.collapse_step > 0 else "The page pool slot stayed compressed through the checked mixed trace.",
                    )
                )

    summary_rows: list[MutationGapResidencySummaryRow] = []
    grouped: defaultdict[tuple[str, str], list[MutationGapResidencyRow]] = defaultdict(list)
    for row in residency_rows:
        grouped[(row.pool_name, row.policy_name)].append(row)

    for (pool_name, policy_name), rows in sorted(grouped.items()):
        first_failure_steps = [row.first_failure_step for row in rows if row.first_failure_step > 0]
        collapse_steps = [row.collapse_step for row in rows if row.collapse_step > 0]
        min_headroom_kind, min_headroom_needed = _minimum_headroom(
            rows,
            "collapse_cause",
            "collapse_headroom_kind",
            "collapse_headroom_needed",
        )
        dominant_cause = _dominant_cause(
            [row for row in rows if row.first_failure_cause != CAUSE_NONE] or rows,
            "first_failure_cause",
        )
        policy_exhausted = _policy_exhausted_from_rows(rows, "collapse_cause")
        summary_rows.append(
            MutationGapResidencySummaryRow(
                pool_name=pool_name,
                policy_name=policy_name,
                slot_count=len(rows),
                exact_correct_fraction=_round_fraction(sum(1 for row in rows if row.exact_correct), len(rows)),
                dominant_first_failure_cause=dominant_cause,
                average_first_failure_step=_average_int(first_failure_steps),
                average_collapse_step=_average_int(collapse_steps),
                collapse_base_shift_invalidation_fraction=_cause_fraction(rows, "collapse_cause", CAUSE_BASE_SHIFT),
                collapse_delta_width_overflow_fraction=_cause_fraction(rows, "collapse_cause", CAUSE_DELTA_OVERFLOW),
                collapse_fixed_line_slot_overflow_fraction=_cause_fraction(rows, "collapse_cause", CAUSE_FIXED_SLOT_OVERFLOW),
                collapse_metadata_bound_hit_fraction=_cause_fraction(rows, "collapse_cause", CAUSE_METADATA_BOUND),
                collapse_recompress_budget_exhaustion_fraction=_cause_fraction(rows, "collapse_cause", CAUSE_RECOMPRESS_BUDGET),
                collapse_already_incompressible_or_raw_only_fraction=_cause_fraction(rows, "collapse_cause", CAUSE_RAW_ONLY),
                collapse_policy_missed_direct_update_fraction=_cause_fraction(rows, "collapse_cause", CAUSE_POLICY_MISSED_DIRECT),
                minimum_headroom_kind=min_headroom_kind,
                minimum_headroom_needed=min_headroom_needed,
                policy_alone_exhausted=policy_exhausted,
                format_change_justified=policy_exhausted and dominant_cause not in {CAUSE_NONE, CAUSE_POLICY_MISSED_DIRECT},
                note="Multi-page mixed-trace residency summary for the checked page-pool mix.",
            )
        )

    return residency_rows, summary_rows


def build_family_synthesis(
    update_summary_rows: list[MutationGapUpdateSummaryRow],
    residency_summary_rows: list[MutationGapResidencySummaryRow],
) -> list[MutationGapFamilySynthesisRow]:
    rows: list[MutationGapFamilySynthesisRow] = []
    by_family: defaultdict[str, list[MutationGapUpdateSummaryRow]] = defaultdict(list)
    for row in update_summary_rows:
        by_family[row.probe_family_label].append(row)

    practical_rows = [row for row in residency_summary_rows if row.policy_name == "PRACTICAL_FAMILY_AWARE"]
    practical_policy_exhausted = all(row.policy_alone_exhausted for row in practical_rows) if practical_rows else True

    for family_label, family_rows in sorted(by_family.items()):
        dominant_row = min(
            family_rows,
            key=lambda row: (
                row.dominant_first_failure_cause == CAUSE_NONE,
                row.average_first_failure_step if row.average_first_failure_step > 0 else 10**9,
                row.pattern_label,
                row.format_name,
            ),
        )
        min_headroom_row = min(
            family_rows,
            key=lambda row: (
                row.minimum_headroom_needed if row.minimum_headroom_needed > 0 else 10**9,
                row.pattern_label,
                row.format_name,
            ),
        )
        rows.append(
            MutationGapFamilySynthesisRow(
                probe_family_label=family_label,
                dominant_gap_cause=dominant_row.dominant_first_failure_cause,
                dominant_gap_scope=SCOPE_FORMAT
                if dominant_row.dominant_first_failure_cause not in {CAUSE_NONE, CAUSE_POLICY_MISSED_DIRECT}
                else (SCOPE_POLICY if dominant_row.dominant_first_failure_cause == CAUSE_POLICY_MISSED_DIRECT else SCOPE_NONE),
                minimum_headroom_pattern=f"{min_headroom_row.format_name}:{min_headroom_row.pattern_label}",
                minimum_headroom_kind=min_headroom_row.minimum_headroom_kind,
                minimum_headroom_needed=min_headroom_row.minimum_headroom_needed,
                future_format_requirement=_format_requirement_from_family(
                    family_label,
                    dominant_row.dominant_first_failure_cause,
                ),
                policy_alone_exhausted=practical_policy_exhausted and dominant_row.dominant_first_failure_cause != CAUSE_POLICY_MISSED_DIRECT,
                note="Family-level mutation-tolerance synthesis over the checked update sequences and page-pool mixes.",
            )
        )
    return rows


def _build_report(
    update_summary_rows: list[MutationGapUpdateSummaryRow],
    residency_summary_rows: list[MutationGapResidencySummaryRow],
    family_rows: list[MutationGapFamilySynthesisRow],
) -> str:
    policy_dominant_rows = [
        row
        for row in residency_summary_rows
        if row.dominant_first_failure_cause in {CAUSE_RECOMPRESS_BUDGET, CAUSE_POLICY_MISSED_DIRECT}
    ]
    lines = [
        "# Experiment 6 Mutation Gap Report",
        "",
        "This experiment measures why the current exact pages leave useful compressed mutation, so the next format requirements come from observed collapse causes rather than guesswork.",
        "",
        "## Update-path summary",
        "",
        "| Family | Format | Pattern | Exact | First failure | Avg first failure step | Avg collapse step | Min headroom | Policy exhausted |",
        "| --- | --- | --- | --- | --- | ---: | ---: | --- | --- |",
    ]
    for row in update_summary_rows:
        lines.append(
            f"| {row.probe_family_label} | {row.format_name} | {row.pattern_label} | {row.exact_correct_fraction:.3f} | "
            f"{row.dominant_first_failure_cause} | {row.average_first_failure_step:.1f} | {row.average_collapse_step:.1f} | "
            f"{row.minimum_headroom_needed} {row.minimum_headroom_kind} | {'yes' if row.policy_alone_exhausted else 'no'} |"
        )

    lines.extend(["", "## Residency summary", "", "| Pool | Policy | Exact | First failure | Avg first failure step | Avg collapse step | Min headroom | Policy exhausted |", "| --- | --- | --- | --- | ---: | ---: | --- | --- |"])
    for row in residency_summary_rows:
        lines.append(
            f"| {row.pool_name} | {row.policy_name} | {row.exact_correct_fraction:.3f} | {row.dominant_first_failure_cause} | "
            f"{row.average_first_failure_step:.1f} | {row.average_collapse_step:.1f} | "
            f"{row.minimum_headroom_needed} {row.minimum_headroom_kind} | {'yes' if row.policy_alone_exhausted else 'no'} |"
        )

    lines.extend(["", "## Final synthesis", ""])
    for row in family_rows:
        lines.append(
            f"- `{row.probe_family_label}`: dominant gap `{row.dominant_gap_cause}` ({row.dominant_gap_scope}); smallest helpful bounded headroom on the checked corpus was `{row.minimum_headroom_needed}` `{row.minimum_headroom_kind}` in `{row.minimum_headroom_pattern}`."
        )
        lines.append(f"- `{row.probe_family_label}`: {row.future_format_requirement}")
    if not policy_dominant_rows:
        lines.append("- No checked page-pool mix was dominated by `recompress_budget_exhaustion` or `policy_missed_direct_update`; the collapse signal stayed format-level.")

    lines.extend(
        [
            "",
            "## Conservative conclusion",
            "If the same one or two format-level causes dominate both the per-page update sequences and the workload-level pool mixes, then policy headroom is largely exhausted for the current exact families. If policy-only causes dominate instead, the next step should stay in the policy layer.",
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def _build_experiment_report(
    update_summary_rows: list[MutationGapUpdateSummaryRow],
    residency_summary_rows: list[MutationGapResidencySummaryRow],
    family_rows: list[MutationGapFamilySynthesisRow],
) -> str:
    practical_rows = [row for row in residency_summary_rows if row.policy_name == "PRACTICAL_FAMILY_AWARE"]
    format_dominant = [row for row in family_rows if row.dominant_gap_scope == SCOPE_FORMAT]
    policy_dominant_rows = [
        row
        for row in residency_summary_rows
        if row.dominant_first_failure_cause in {CAUSE_RECOMPRESS_BUDGET, CAUSE_POLICY_MISSED_DIRECT}
    ]

    lines = [
        f"# Experiment 6 Report — {DATE_STAMP}",
        "",
        "## Hypothesis",
        "If one or two mutation-tolerance failures dominate across page families and page-pool mixes, then the next stage should define exact format requirements around those failures instead of guessing blindly.",
        "",
        "## Design",
        "- Reuse the checked-in `pointer-rich`, `delta-friendly`, and `mixed-irregular` pages from the current exact-only corpus.",
        f"- Reuse the existing 128-step trace-shaped update patterns and the Exp5 page-pool mixes: `{', '.join(POOL_DEFINITIONS.keys())}`.",
        "- Classify why a page first leaves bounded compressed mutation and why it later collapses to RAW.",
        "- Keep `BASE_DELTA` and `FIXED_SIZE_LINE` as the only compressed targets.",
        "- Treat recompress-budget exhaustion and missed direct updates as policy-level causes; treat base shifts, delta width, slot overflow, metadata limits, and RAW-only starts as format-level causes.",
        "",
        "## Metrics",
        "- exact correctness against RAW",
        "- first failure cause",
        "- collapse step",
        "- collapse fractions by cause",
        "- minimum bounded headroom estimate that would likely have prevented some collapses",
        "- whether policy alone looks exhausted",
        "",
        "## Failure modes",
        "- collapse causes stay diffuse and inconsistent",
        "- policy-only causes dominate",
        "- exact correctness fails",
        "",
        "## Exit criteria",
        "- Machine-readable Exp6 outputs exist under `results/exp06_mutation_gap/`: met.",
        "- Short report recorded in this directory: met.",
        "- Exact correctness checked against RAW: met.",
        "",
        "## Observed wins",
    ]
    if format_dominant:
        for row in format_dominant:
            lines.append(
                f"- `{row.probe_family_label}`: a dominant format-level gap emerged as `{row.dominant_gap_cause}`, which is specific enough to guide the next format requirements."
            )
    else:
        lines.append("- No stable format-level dominant cause emerged from the checked corpus.")

    lines.extend(["", "## Observed regressions"])
    for row in practical_rows:
        lines.append(
            f"- `{row.pool_name}` / practical policy: dominant first failure `{row.dominant_first_failure_cause}`; policy exhausted `{row.policy_alone_exhausted}`."
        )
    if not policy_dominant_rows:
        lines.append("- No checked page-pool mix was dominated by a policy-only cause, so policy headroom looks secondary here.")

    lines.extend(
        [
            "",
            "## Final synthesis",
            "- Dominant format-level causes mean the next bottleneck is no longer just policy selection.",
            "- If `policy_missed_direct_update` appears, there is still some policy cleanup headroom, but only as a secondary issue unless it dominates.",
            "- The headroom estimates here are analysis only; they are not a new format proposal.",
            "",
            "## What remains modeled or unverified",
            "- These are still synthetic trace-shaped updates over saved pages, not live traces.",
            "- Slack estimates are conservative local approximations, not hardware cost models.",
            "- No result here justifies a claim about arbitrary software executing from compressed RAM.",
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def write_outputs(
    *,
    runs: list[str | Path],
    update_rows: list[MutationGapUpdateRow],
    update_summary_rows: list[MutationGapUpdateSummaryRow],
    residency_rows: list[MutationGapResidencyRow],
    residency_summary_rows: list[MutationGapResidencySummaryRow],
    family_rows: list[MutationGapFamilySynthesisRow],
) -> tuple[Path, ...]:
    EXP06_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    config_path = EXP06_RESULTS_DIR / "mutation_gap_config.json"
    update_rows_path = EXP06_RESULTS_DIR / "mutation_gap_update_rows.csv"
    update_summary_path = EXP06_RESULTS_DIR / "mutation_gap_update_summary.csv"
    residency_rows_path = EXP06_RESULTS_DIR / "mutation_gap_residency_rows.csv"
    residency_summary_path = EXP06_RESULTS_DIR / "mutation_gap_residency_summary.csv"
    family_synthesis_path = EXP06_RESULTS_DIR / "mutation_gap_family_synthesis.csv"
    report_path = EXP06_RESULTS_DIR / "mutation_gap_report.md"
    experiment_report_path = EXPERIMENT_DIR / f"REPORT_{DATE_STAMP}.md"

    write_json(
        config_path,
        {
            "command": "python -m benchmarks.realworld.mutation_gap",
            "runs": [str(run) for run in runs],
            "target_update_sequence_length": TARGET_SEQUENCE_LENGTH,
            "residency_policies": list(RESIDENCY_POLICIES),
            "page_pool_mixes": {
                pool_name: [
                    {"family": family_label, "pattern": pattern_label}
                    for family_label, pattern_label in spec
                ]
                for pool_name, spec in POOL_DEFINITIONS.items()
            },
            "failure_causes": {
                CAUSE_BASE_SHIFT: "Changing the local value would require the base to move or duplicate.",
                CAUSE_DELTA_OVERFLOW: "The updated value no longer fits in the current bounded delta width.",
                CAUSE_FIXED_SLOT_OVERFLOW: "The updated line no longer fits in the current fixed slot.",
                CAUSE_METADATA_BOUND: "The updated page still encodes, but the bounded metadata/payload no longer beats RAW.",
                CAUSE_RECOMPRESS_BUDGET: "The practical policy ran out of allowed rescue recompress events.",
                CAUSE_RAW_ONLY: "The page is already RAW-only or never had a viable compressed path.",
                CAUSE_POLICY_MISSED_DIRECT: "The policy missed a real direct compressed update and repacked too early.",
            },
            "headroom_estimation_rules": {
                CAUSE_BASE_SHIFT: "8 local bytes for one absolute exception/base override estimate.",
                CAUSE_DELTA_OVERFLOW: "Extra local delta bytes needed for the touched word.",
                CAUSE_FIXED_SLOT_OVERFLOW: "Extra slot bytes needed for the touched line.",
                CAUSE_METADATA_BOUND: "Extra bounded page bytes needed to stay below the RAW cutoff.",
                CAUSE_RECOMPRESS_BUDGET: "One extra recompress credit.",
                CAUSE_RAW_ONLY: "No bounded local headroom estimate within the current family.",
                CAUSE_POLICY_MISSED_DIRECT: "Policy fix, not extra headroom.",
            },
        },
    )
    write_csv(update_rows_path, update_rows, list(update_rows[0].__dataclass_fields__.keys()))
    write_csv(update_summary_path, update_summary_rows, list(update_summary_rows[0].__dataclass_fields__.keys()))
    write_csv(residency_rows_path, residency_rows, list(residency_rows[0].__dataclass_fields__.keys()))
    write_csv(residency_summary_path, residency_summary_rows, list(residency_summary_rows[0].__dataclass_fields__.keys()))
    write_csv(family_synthesis_path, family_rows, list(family_rows[0].__dataclass_fields__.keys()))
    report_path.write_text(_build_report(update_summary_rows, residency_summary_rows, family_rows), encoding="utf-8")
    experiment_report_path.write_text(
        _build_experiment_report(update_summary_rows, residency_summary_rows, family_rows),
        encoding="utf-8",
    )
    return (
        config_path,
        update_rows_path,
        update_summary_path,
        residency_rows_path,
        residency_summary_path,
        family_synthesis_path,
        report_path,
        experiment_report_path,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run Exp6 mutation-tolerance gap analysis.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        help="Run id under data/traces/ or a direct trace-run path. Repeat for multiple runs. Defaults to the checked-in pointer, delta, and mixed irregular runs.",
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    runs = args.runs or list(DEFAULT_RUNS)
    update_rows, update_summary_rows = run_update_mutation_gap(runs)
    residency_rows, residency_summary_rows = run_residency_mutation_gap(runs)
    family_rows = build_family_synthesis(update_summary_rows, residency_summary_rows)
    for path in write_outputs(
        runs=runs,
        update_rows=update_rows,
        update_summary_rows=update_summary_rows,
        residency_rows=residency_rows,
        residency_summary_rows=residency_summary_rows,
        family_rows=family_rows,
    ):
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
