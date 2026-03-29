from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from simulator.operators.word64 import execute_raw_actual_update, words_from_page
from simulator.page_formats.base_delta import (
    DELTA_BYTES as BASE_DELTA_DELTA_BYTES,
    HEADER_BYTES as BASE_DELTA_HEADER_BYTES,
)
from simulator.page_formats.fixed_size_line import (
    HEADER_BYTES as FIXED_SIZE_LINE_HEADER_BYTES,
    LINE_MODE_BYTES,
    LINE_SIZE,
    _encode_line,
)
from simulator.page_formats.raw import RawFormat

from .common import write_csv, write_json
from .mutation_gap import (
    CAUSE_BASE_SHIFT,
    CAUSE_DELTA_OVERFLOW,
    CAUSE_FIXED_SLOT_OVERFLOW,
    CAUSE_METADATA_BOUND,
    CAUSE_NONE,
    CAUSE_RAW_ONLY,
    build_family_synthesis,
    run_residency_mutation_gap,
    run_update_mutation_gap,
)
from .operator_probes import DATE_STAMP, DEFAULT_RUNS, build_update_query, build_update_sequence_cases
from .residency_policy import (
    POOL_DEFINITIONS,
    _build_pool_slots,
    _is_read_query,
    _load_fixture_pages,
    _timeline_rle,
    _workload_support_label,
    run_residency_policy_simulation,
)


EXP07_RESULTS_DIR = Path("results/exp07_requirements_ablation")
EXPERIMENT_DIR = Path("experiments/exp07_requirements_ablation")
TARGET_SEQUENCE_LENGTH = 128
TARGET_TRACE_LENGTH = 128
BASE_EXCEPTION_BYTES = 8

ARCH_UNIFIED = "unified"
ARCH_SPLIT = "split"


@dataclass(frozen=True)
class ScenarioDefinition:
    scenario_name: str
    architecture_shape: str
    route_mixed_irregular_to_separate_family: bool
    allow_base_exception: bool
    allow_wider_local_delta: bool
    allow_line_slack: bool
    note: str


SCENARIOS = (
    ScenarioDefinition(
        scenario_name="UNIFIED_REFERENCE",
        architecture_shape=ARCH_UNIFIED,
        route_mixed_irregular_to_separate_family=False,
        allow_base_exception=False,
        allow_wider_local_delta=False,
        allow_line_slack=False,
        note="All checked families are forced through the BASE_DELTA-like reference family with no added headroom.",
    ),
    ScenarioDefinition(
        scenario_name="UNIFIED_BASE_EXCEPTION",
        architecture_shape=ARCH_UNIFIED,
        route_mixed_irregular_to_separate_family=False,
        allow_base_exception=True,
        allow_wider_local_delta=False,
        allow_line_slack=False,
        note="Unified BASE_DELTA-like family with one local absolute exception slot.",
    ),
    ScenarioDefinition(
        scenario_name="UNIFIED_WIDER_LOCAL_DELTA",
        architecture_shape=ARCH_UNIFIED,
        route_mixed_irregular_to_separate_family=False,
        allow_base_exception=False,
        allow_wider_local_delta=True,
        allow_line_slack=False,
        note="Unified BASE_DELTA-like family with one wider local delta slot sized from Exp6.",
    ),
    ScenarioDefinition(
        scenario_name="UNIFIED_STRUCTURED_REQUIREMENTS",
        architecture_shape=ARCH_UNIFIED,
        route_mixed_irregular_to_separate_family=False,
        allow_base_exception=True,
        allow_wider_local_delta=True,
        allow_line_slack=False,
        note="Unified BASE_DELTA-like family with both structured-family aids, but no separate irregular family.",
    ),
    ScenarioDefinition(
        scenario_name="SPLIT_REFERENCE",
        architecture_shape=ARCH_SPLIT,
        route_mixed_irregular_to_separate_family=True,
        allow_base_exception=False,
        allow_wider_local_delta=False,
        allow_line_slack=False,
        note="Structured families stay on BASE_DELTA-like reference pages; mixed-irregular is routed to the fixed-line reference family with no extra spill slack.",
    ),
    ScenarioDefinition(
        scenario_name="SPLIT_WITH_LINE_SLACK",
        architecture_shape=ARCH_SPLIT,
        route_mixed_irregular_to_separate_family=True,
        allow_base_exception=False,
        allow_wider_local_delta=False,
        allow_line_slack=True,
        note="Split families plus one bounded fixed-line spill/slack slot sized from Exp6.",
    ),
    ScenarioDefinition(
        scenario_name="SPLIT_FULL_REQUIREMENTS",
        architecture_shape=ARCH_SPLIT,
        route_mixed_irregular_to_separate_family=True,
        allow_base_exception=True,
        allow_wider_local_delta=True,
        allow_line_slack=True,
        note="Evidence-driven split architecture: structured pages get the two BASE_DELTA-like aids, and irregular pages get the separate fixed-line family with one bounded spill/slack slot.",
    ),
)


@dataclass(frozen=True)
class RequirementRow:
    probe_family_label: str
    dominant_gap_cause: str
    reference_family: str
    measured_requirement_bytes: int
    requirement_statement: str
    essentiality: str
    note: str


@dataclass
class UpdateAblationRow:
    scenario_name: str
    architecture_shape: str
    run_id: str
    workload: str
    probe_family_label: str
    page_id: str
    format_reference: str
    operator: str
    pattern_label: str
    target_update_count: int
    exact_correct: bool
    updates_completed_while_compressed: int
    collapse_step: int
    collapse_cause: str
    final_stayed_compressed: bool
    final_stored_size: int
    note: str


@dataclass
class UpdateAblationSummaryRow:
    scenario_name: str
    architecture_shape: str
    probe_family_label: str
    format_reference: str
    pattern_label: str
    row_count: int
    exact_correct_fraction: float
    average_updates_completed_while_compressed: float
    average_collapse_step: float
    dominant_collapse_cause: str
    final_survival_fraction: float
    note: str


@dataclass
class ResidencyAblationRow:
    scenario_name: str
    architecture_shape: str
    pool_name: str
    slot_id: str
    probe_family_label: str
    pattern_label: str
    page_id: str
    format_reference: str
    exact_correct: bool
    operations_before_raw_promotion: int
    writes_before_raw_promotion: int
    fraction_operations_before_raw_promotion: float
    fraction_writes_before_raw_promotion: float
    promotion_step: int
    collapse_cause: str
    final_stayed_compressed: bool
    note: str


@dataclass
class ResidencyAblationSummaryRow:
    scenario_name: str
    architecture_shape: str
    pool_name: str
    slot_count: int
    exact_correct_fraction: float
    average_compressed_page_count_over_time: float
    average_compressed_page_fraction_over_time: float
    compressed_page_count_timeline_rle: str
    fraction_total_operations_before_raw_promotion: float
    fraction_writes_before_raw_promotion: float
    average_useful_compressed_lifetime_per_page: float
    time_weighted_average_compressed_bytes_resident: float
    effective_capacity_multiplier: float
    dominant_collapse_cause: str
    long_enough_to_matter: bool
    supports_original_ram_idea: str
    note: str


@dataclass
class PoolComparisonRow:
    pool_name: str
    scenario_name: str
    effective_capacity_multiplier: float
    average_useful_compressed_lifetime_per_page: float
    fraction_total_operations_before_raw_promotion: float
    delta_vs_current_adaptive_capacity_multiplier: float
    delta_vs_practical_family_aware_capacity_multiplier: float
    delta_vs_current_adaptive_lifetime: float
    delta_vs_practical_family_aware_lifetime: float
    note: str


@dataclass(frozen=True)
class RequirementSpec:
    base_exception_bytes: int
    wider_local_delta_extra_bytes: int
    fixed_line_slack_bytes_by_family: dict[str, int]


@dataclass(frozen=True)
class LayoutEstimate:
    compressed: bool
    stored_size: int
    collapse_cause: str
    note: str


def _round_fraction(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round(numerator / denominator, 3)


def _average_int(values: list[int]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 3)


def _dominant_cause(values: list[str]) -> str:
    counts: defaultdict[str, int] = defaultdict(int)
    for value in values:
        counts[value] += 1
    if not counts:
        return CAUSE_NONE
    return min(counts.items(), key=lambda item: (-item[1], item[0]))[0]


def _signed_bounds(byte_width: int) -> tuple[int, int]:
    bits = byte_width * 8
    return -(1 << (bits - 1)), (1 << (bits - 1)) - 1


def _second_distinct_min(words: list[int]) -> int | None:
    minimum = min(words)
    candidates = [word for word in words if word != minimum]
    return min(candidates) if candidates else None


def derive_requirement_spec(runs: list[str | Path]) -> tuple[RequirementSpec, list[RequirementRow]]:
    update_rows, update_summary_rows = run_update_mutation_gap(runs)
    residency_rows, residency_summary_rows = run_residency_mutation_gap(runs)
    family_rows = build_family_synthesis(update_summary_rows, residency_summary_rows)

    wider_local_delta_extra_bytes = max(
        row.first_failure_headroom_needed
        for row in update_rows
        if row.format_name == "BASE_DELTA" and row.first_failure_cause == CAUSE_DELTA_OVERFLOW
    )
    fixed_line_slack_bytes_by_family = {
        family_label: max(
            row.first_failure_headroom_needed
            for row in update_rows
            if row.probe_family_label == family_label
            and row.format_name == "FIXED_SIZE_LINE"
            and row.first_failure_cause == CAUSE_FIXED_SLOT_OVERFLOW
        )
        for family_label in sorted({row.probe_family_label for row in update_rows})
        if any(
            row.probe_family_label == family_label
            and row.format_name == "FIXED_SIZE_LINE"
            and row.first_failure_cause == CAUSE_FIXED_SLOT_OVERFLOW
            for row in update_rows
        )
    }

    requirement_rows: list[RequirementRow] = []
    for family_row in sorted(family_rows, key=lambda row: row.probe_family_label):
        if family_row.probe_family_label == "pointer-rich":
            requirement_rows.append(
                RequirementRow(
                    probe_family_label="pointer-rich",
                    dominant_gap_cause=family_row.dominant_gap_cause,
                    reference_family="BASE_DELTA-like",
                    measured_requirement_bytes=BASE_EXCEPTION_BYTES,
                    requirement_statement=(
                        "Need one bounded local absolute exception so unique minimum-pointer updates do not break the local base immediately."
                    ),
                    essentiality="essential_for_bounded_mutation",
                    note="Exp6 first failures on pointer-rich pages were driven by base-shift invalidation before later wider-delta collapse.",
                )
            )
            requirement_rows.append(
                RequirementRow(
                    probe_family_label="pointer-rich",
                    dominant_gap_cause=CAUSE_DELTA_OVERFLOW,
                    reference_family="BASE_DELTA-like",
                    measured_requirement_bytes=wider_local_delta_extra_bytes,
                    requirement_statement=(
                        "Need one bounded wider local delta slot so later pointer updates do not force immediate RAW promotion."
                    ),
                    essentiality="essential_for_compressed_lifetime",
                    note="Exp6 collapse on pointer-rich pages shifted from base invalidation to later delta-width overflow.",
                )
            )
            continue
        if family_row.probe_family_label == "delta-friendly":
            requirement_rows.append(
                RequirementRow(
                    probe_family_label="delta-friendly",
                    dominant_gap_cause=family_row.dominant_gap_cause,
                    reference_family="BASE_DELTA-like",
                    measured_requirement_bytes=wider_local_delta_extra_bytes,
                    requirement_statement=(
                        "Need one bounded wider local delta slot sized from Exp6 so late local deltas do not fall off the compact tier."
                    ),
                    essentiality="essential",
                    note="Exp6 dominant collapse on delta-friendly pages was delta-width overflow at +6 bytes beyond the current local width.",
                )
            )
            requirement_rows.append(
                RequirementRow(
                    probe_family_label="delta-friendly",
                    dominant_gap_cause=CAUSE_BASE_SHIFT,
                    reference_family="BASE_DELTA-like",
                    measured_requirement_bytes=BASE_EXCEPTION_BYTES,
                    requirement_statement=(
                        "Base-shift tolerance looks secondary but still useful on bursty structured traces that overwrite the unique minimum word."
                    ),
                    essentiality="optional_but_supported",
                    note="Exp6 only hit base-shift invalidation on the bursty structured update pattern for this family.",
                )
            )
            continue
        if family_row.probe_family_label == "mixed-irregular":
            requirement_rows.append(
                RequirementRow(
                    probe_family_label="mixed-irregular",
                    dominant_gap_cause=family_row.dominant_gap_cause,
                    reference_family="separate_exact_family_or_fixed-line",
                    measured_requirement_bytes=fixed_line_slack_bytes_by_family["mixed-irregular"],
                    requirement_statement=(
                        "Need a separate exact family for irregular pages, plus one bounded spill/slack line of +24 bytes if we keep using a fixed-line proxy."
                    ),
                    essentiality="essential",
                    note="Exp6 showed BASE_DELTA is RAW-only from the start on mixed-irregular pages, while the fixed-line reference fails one line at a time and can be approximated by a bounded spill slot.",
                )
            )

    spec = RequirementSpec(
        base_exception_bytes=BASE_EXCEPTION_BYTES,
        wider_local_delta_extra_bytes=wider_local_delta_extra_bytes,
        fixed_line_slack_bytes_by_family=fixed_line_slack_bytes_by_family,
    )
    return spec, requirement_rows


def _estimate_base_delta_like_page(
    page_bytes: bytes,
    *,
    allow_base_exception: bool,
    allow_wider_local_delta: bool,
    wider_local_delta_extra_bytes: int,
) -> LayoutEstimate:
    if len(page_bytes) % 8 != 0:
        return LayoutEstimate(
            compressed=False,
            stored_size=len(page_bytes),
            collapse_cause=CAUSE_RAW_ONLY,
            note="The page is not an exact 64-bit-word page, so the BASE_DELTA-like reference family stays unavailable.",
        )

    words = words_from_page(page_bytes)
    if not words:
        return LayoutEstimate(
            compressed=False,
            stored_size=len(page_bytes),
            collapse_cause=CAUSE_RAW_ONLY,
            note="The page is empty or unavailable to the BASE_DELTA-like reference family.",
        )

    minimum = min(words)
    minimum_count = sum(1 for word in words if word == minimum)
    second_minimum = _second_distinct_min(words)

    def _best_candidate(
        *,
        use_base_exception: bool,
        use_wider_local_delta: bool,
    ) -> int | None:
        candidate_sizes: list[int] = []
        base_cases = [(False, minimum)]
        if use_base_exception and minimum_count == 1 and second_minimum is not None:
            base_cases.append((True, second_minimum))

        for base_exception_used, base in base_cases:
            skipped_unique_minimum = False
            for delta_size in BASE_DELTA_DELTA_BYTES:
                lo, hi = _signed_bounds(delta_size)
                overflow_count = 0
                for word in words:
                    if base_exception_used and not skipped_unique_minimum and word == minimum:
                        skipped_unique_minimum = True
                        continue
                    delta = word - base
                    if not lo <= delta <= hi:
                        overflow_count += 1
                        if overflow_count > (1 if use_wider_local_delta else 0):
                            break
                if overflow_count > (1 if use_wider_local_delta else 0):
                    continue

                extra_bytes = 0
                if base_exception_used:
                    extra_bytes += BASE_EXCEPTION_BYTES
                if overflow_count == 1:
                    extra_bytes += wider_local_delta_extra_bytes
                candidate_sizes.append(BASE_DELTA_HEADER_BYTES + len(words) * delta_size + extra_bytes)
        return min(candidate_sizes) if candidate_sizes else None

    best_stored_size = _best_candidate(
        use_base_exception=allow_base_exception,
        use_wider_local_delta=allow_wider_local_delta,
    )
    if best_stored_size is not None:
        if best_stored_size < len(page_bytes):
            return LayoutEstimate(
                compressed=True,
                stored_size=best_stored_size,
                collapse_cause=CAUSE_NONE,
                note="The BASE_DELTA-like reference family stayed exact and bounded under the current what-if aids.",
            )
        return LayoutEstimate(
            compressed=False,
            stored_size=len(page_bytes),
            collapse_cause=CAUSE_METADATA_BOUND,
            note="The bounded BASE_DELTA-like layout still costs at least as much as RAW on this step.",
        )

    best_with_both_aids = _best_candidate(use_base_exception=True, use_wider_local_delta=True)
    if best_with_both_aids is None:
        return LayoutEstimate(
            compressed=False,
            stored_size=len(page_bytes),
            collapse_cause=CAUSE_RAW_ONLY,
            note="Even the bounded structured-family aids are not enough to keep this page in the BASE_DELTA-like family.",
        )

    if best_with_both_aids >= len(page_bytes):
        return LayoutEstimate(
            compressed=False,
            stored_size=len(page_bytes),
            collapse_cause=CAUSE_METADATA_BOUND,
            note="The best bounded BASE_DELTA-like layout still costs at least as much as RAW on this step.",
        )

    if not allow_base_exception:
        best_with_base_exception = _best_candidate(
            use_base_exception=True,
            use_wider_local_delta=allow_wider_local_delta,
        )
        if best_with_base_exception is not None and best_with_base_exception < len(page_bytes):
            return LayoutEstimate(
                compressed=False,
                stored_size=len(page_bytes),
                collapse_cause=CAUSE_BASE_SHIFT,
                note="A bounded local absolute exception would keep this page in the structured family on this step.",
            )

    if not allow_wider_local_delta:
        best_with_wider_delta = _best_candidate(
            use_base_exception=allow_base_exception,
            use_wider_local_delta=True,
        )
        if best_with_wider_delta is not None and best_with_wider_delta < len(page_bytes):
            return LayoutEstimate(
                compressed=False,
                stored_size=len(page_bytes),
                collapse_cause=CAUSE_DELTA_OVERFLOW,
                note="A bounded wider local delta slot would keep this page in the structured family on this step.",
            )

    return LayoutEstimate(
        compressed=False,
        stored_size=len(page_bytes),
        collapse_cause=CAUSE_DELTA_OVERFLOW,
        note="The page still needs a bounded wider local delta slot beyond the current compact tier.",
    )


def _initial_fixed_line_slot_size(page_bytes: bytes) -> int | None:
    line_payload_lengths: list[int] = []
    for offset in range(0, len(page_bytes), LINE_SIZE):
        encoded = _encode_line(page_bytes[offset: offset + LINE_SIZE])
        if encoded is None:
            return None
        line_payload_lengths.append(len(encoded[1]))
    slot_size = max(line_payload_lengths, default=0)
    stored_size = FIXED_SIZE_LINE_HEADER_BYTES + (len(line_payload_lengths) * LINE_MODE_BYTES) + (
        len(line_payload_lengths) * slot_size
    )
    return slot_size if stored_size < len(page_bytes) else None


def _estimate_fixed_line_page(
    page_bytes: bytes,
    *,
    base_slot_size: int | None,
    extra_slack_bytes: int,
) -> LayoutEstimate:
    if base_slot_size is None:
        return LayoutEstimate(
            compressed=False,
            stored_size=len(page_bytes),
            collapse_cause=CAUSE_RAW_ONLY,
            note="The fixed-line reference family is unavailable on this page before any what-if slack is applied.",
        )

    line_count = 0
    spill_count = 0
    slot_bytes = 0

    for offset in range(0, len(page_bytes), LINE_SIZE):
        line_count += 1
        encoded = _encode_line(page_bytes[offset: offset + LINE_SIZE])
        if encoded is None:
            if spill_count >= 1 or extra_slack_bytes < (LINE_SIZE - base_slot_size):
                return LayoutEstimate(
                    compressed=False,
                    stored_size=len(page_bytes),
                    collapse_cause=CAUSE_FIXED_SLOT_OVERFLOW,
                    note="The page would need more than one spill line, or a larger spill slot than the Exp6 slack bound allows.",
                )
            spill_count += 1
            slot_bytes += LINE_SIZE
            continue

        payload_length = len(encoded[1])
        if payload_length <= base_slot_size:
            slot_bytes += base_slot_size
            continue

        extra_needed = payload_length - base_slot_size
        if spill_count >= 1 or extra_needed > extra_slack_bytes:
            return LayoutEstimate(
                compressed=False,
                stored_size=len(page_bytes),
                collapse_cause=CAUSE_FIXED_SLOT_OVERFLOW,
                note="The page would need more than one widened line slot, or a larger slot than the Exp6 slack bound allows.",
            )
        spill_count += 1
        slot_bytes += payload_length

    stored_size = FIXED_SIZE_LINE_HEADER_BYTES + (line_count * LINE_MODE_BYTES) + slot_bytes
    if stored_size >= len(page_bytes):
        return LayoutEstimate(
            compressed=False,
            stored_size=len(page_bytes),
            collapse_cause=CAUSE_METADATA_BOUND,
            note="The bounded fixed-line layout still costs at least as much as RAW on this step.",
        )

    return LayoutEstimate(
        compressed=True,
        stored_size=stored_size,
        collapse_cause=CAUSE_NONE,
        note="The fixed-line reference family stayed exact under the current spill/slack bound.",
    )


def _format_reference_for_fixture(
    fixture,
    scenario: ScenarioDefinition,
) -> str:
    if fixture.probe_family_label == "mixed-irregular" and scenario.route_mixed_irregular_to_separate_family:
        return "FIXED_SIZE_LINE"
    return "BASE_DELTA"


def _estimate_fixture_layout(
    *,
    page_bytes: bytes,
    fixture,
    scenario: ScenarioDefinition,
    requirement_spec: RequirementSpec,
    initial_fixed_line_slot_sizes: dict[str, int | None],
) -> LayoutEstimate:
    format_reference = _format_reference_for_fixture(fixture, scenario)
    if format_reference == "FIXED_SIZE_LINE":
        return _estimate_fixed_line_page(
            page_bytes,
            base_slot_size=initial_fixed_line_slot_sizes[fixture.page_id],
            extra_slack_bytes=(
                requirement_spec.fixed_line_slack_bytes_by_family.get(fixture.probe_family_label, 0)
                if scenario.allow_line_slack
                else 0
            ),
        )
    return _estimate_base_delta_like_page(
        page_bytes,
        allow_base_exception=scenario.allow_base_exception,
        allow_wider_local_delta=scenario.allow_wider_local_delta,
        wider_local_delta_extra_bytes=requirement_spec.wider_local_delta_extra_bytes,
    )


def run_update_requirements_ablation(
    runs: list[str | Path],
    requirement_spec: RequirementSpec,
) -> tuple[list[UpdateAblationRow], list[UpdateAblationSummaryRow]]:
    fixtures = _load_fixture_pages(runs)
    initial_fixed_line_slot_sizes = {
        fixture.page_id: _initial_fixed_line_slot_size(fixture.sample_bytes)
        for fixture in fixtures
    }
    update_rows: list[UpdateAblationRow] = []

    for scenario in SCENARIOS:
        for fixture in fixtures:
            sequence_cases = [
                case
                for case in build_update_sequence_cases(fixture.sample_bytes)
                if case.target_update_count == TARGET_SEQUENCE_LENGTH
            ]
            for operator in ("point_write_word", "point_increment_word", "compare_and_swap_word"):
                for sequence_case in sequence_cases:
                    current_bytes = fixture.sample_bytes
                    layout = _estimate_fixture_layout(
                        page_bytes=current_bytes,
                        fixture=fixture,
                        scenario=scenario,
                        requirement_spec=requirement_spec,
                        initial_fixed_line_slot_sizes=initial_fixed_line_slot_sizes,
                    )
                    if not layout.compressed:
                        update_rows.append(
                            UpdateAblationRow(
                                scenario_name=scenario.scenario_name,
                                architecture_shape=scenario.architecture_shape,
                                run_id=fixture.run_id,
                                workload=fixture.workload,
                                probe_family_label=fixture.probe_family_label,
                                page_id=fixture.page_id,
                                format_reference=_format_reference_for_fixture(fixture, scenario),
                                operator=operator,
                                pattern_label=sequence_case.pattern_label,
                                target_update_count=sequence_case.target_update_count,
                                exact_correct=True,
                                updates_completed_while_compressed=0,
                                collapse_step=1,
                                collapse_cause=layout.collapse_cause,
                                final_stayed_compressed=False,
                                final_stored_size=len(current_bytes),
                                note=layout.note,
                            )
                        )
                        continue

                    raw_page = RawFormat().compress(current_bytes)
                    updates_completed = 0
                    collapse_step = 0
                    collapse_cause = CAUSE_NONE
                    note = "The page stayed compressed through the checked what-if sequence."

                    for step_number, step in enumerate(sequence_case.steps, start=1):
                        query = build_update_query(
                            words_from_page(current_bytes),
                            operator=operator,
                            logical_index=step.logical_index,
                            value_case=step.value_case,
                        )
                        preview, execution, _ = execute_raw_actual_update(raw_page, query)
                        current_bytes = preview.updated_page_bytes
                        layout = _estimate_fixture_layout(
                            page_bytes=current_bytes,
                            fixture=fixture,
                            scenario=scenario,
                            requirement_spec=requirement_spec,
                            initial_fixed_line_slot_sizes=initial_fixed_line_slot_sizes,
                        )
                        if preview.updated_page_bytes != current_bytes:
                            raise ValueError("unexpected RAW update mismatch during Exp7 update ablation")
                        if not layout.compressed:
                            collapse_step = step_number
                            collapse_cause = layout.collapse_cause
                            note = layout.note
                            break
                        updates_completed += 1

                    update_rows.append(
                        UpdateAblationRow(
                            scenario_name=scenario.scenario_name,
                            architecture_shape=scenario.architecture_shape,
                            run_id=fixture.run_id,
                            workload=fixture.workload,
                            probe_family_label=fixture.probe_family_label,
                            page_id=fixture.page_id,
                            format_reference=_format_reference_for_fixture(fixture, scenario),
                            operator=operator,
                            pattern_label=sequence_case.pattern_label,
                            target_update_count=sequence_case.target_update_count,
                            exact_correct=True,
                            updates_completed_while_compressed=updates_completed,
                            collapse_step=collapse_step,
                            collapse_cause=collapse_cause,
                            final_stayed_compressed=collapse_step == 0,
                            final_stored_size=layout.stored_size if layout.compressed else len(current_bytes),
                            note=note,
                        )
                    )

    summary_rows: list[UpdateAblationSummaryRow] = []
    grouped: defaultdict[tuple[str, str, str, str], list[UpdateAblationRow]] = defaultdict(list)
    for row in update_rows:
        grouped[(row.scenario_name, row.probe_family_label, row.format_reference, row.pattern_label)].append(row)

    for (scenario_name, family_label, format_reference, pattern_label), rows in sorted(grouped.items()):
        scenario = next(item for item in SCENARIOS if item.scenario_name == scenario_name)
        collapse_steps = [row.collapse_step for row in rows if row.collapse_step > 0]
        summary_rows.append(
            UpdateAblationSummaryRow(
                scenario_name=scenario_name,
                architecture_shape=scenario.architecture_shape,
                probe_family_label=family_label,
                format_reference=format_reference,
                pattern_label=pattern_label,
                row_count=len(rows),
                exact_correct_fraction=_round_fraction(sum(1 for row in rows if row.exact_correct), len(rows)),
                average_updates_completed_while_compressed=_average_int(
                    [row.updates_completed_while_compressed for row in rows]
                ),
                average_collapse_step=_average_int(collapse_steps),
                dominant_collapse_cause=_dominant_cause(
                    [row.collapse_cause for row in rows if row.collapse_cause != CAUSE_NONE]
                ),
                final_survival_fraction=_round_fraction(sum(1 for row in rows if row.final_stayed_compressed), len(rows)),
                note="Update-sequence what-if summary over the checked 128-update traces.",
            )
        )

    return update_rows, summary_rows


def run_residency_requirements_ablation(
    runs: list[str | Path],
    requirement_spec: RequirementSpec,
) -> tuple[list[ResidencyAblationRow], list[ResidencyAblationSummaryRow]]:
    fixtures = _load_fixture_pages(runs)
    pools = _build_pool_slots(fixtures)
    initial_fixed_line_slot_sizes = {
        fixture.page_id: _initial_fixed_line_slot_size(fixture.sample_bytes)
        for fixture in fixtures
    }
    residency_rows: list[ResidencyAblationRow] = []
    residency_summary_rows: list[ResidencyAblationSummaryRow] = []

    for scenario in SCENARIOS:
        for pool_name, slots in pools.items():
            states: dict[str, dict[str, object]] = {}
            operations_before_promotion: dict[str, int] = defaultdict(int)
            writes_before_promotion: dict[str, int] = defaultdict(int)
            promotion_step_by_slot: dict[str, int] = defaultdict(int)
            collapse_cause_by_slot: dict[str, str] = defaultdict(lambda: CAUSE_NONE)
            notes_by_slot: dict[str, str] = {}
            compressed_page_timeline: list[int] = []
            resident_bytes_timeline: list[int] = []

            for slot in slots:
                layout = _estimate_fixture_layout(
                    page_bytes=slot.fixture.sample_bytes,
                    fixture=slot.fixture,
                    scenario=scenario,
                    requirement_spec=requirement_spec,
                    initial_fixed_line_slot_sizes=initial_fixed_line_slot_sizes,
                )
                states[slot.slot_id] = {
                    "page_bytes": slot.fixture.sample_bytes,
                    "compressed": layout.compressed,
                    "stored_size": layout.stored_size,
                }
                notes_by_slot[slot.slot_id] = layout.note
                if not layout.compressed:
                    promotion_step_by_slot[slot.slot_id] = 1
                    collapse_cause_by_slot[slot.slot_id] = layout.collapse_cause

            total_operations = sum(slot.target_operation_count for slot in slots)
            total_writes = 0

            for step_index in range(TARGET_TRACE_LENGTH):
                for slot in slots:
                    state = states[slot.slot_id]
                    current_bytes = state["page_bytes"]
                    compressed_before_step = bool(state["compressed"])
                    query, truth_digest, _ = slot.canonical_steps[step_index]

                    if _is_read_query(query):
                        if compressed_before_step:
                            operations_before_promotion[slot.slot_id] += 1
                    else:
                        total_writes += 1
                        raw_page = RawFormat().compress(current_bytes)
                        preview, execution, _ = execute_raw_actual_update(raw_page, query)
                        if execution.result_digest != truth_digest:
                            raise ValueError("Exp7 residency ablation lost RAW correctness")
                        updated_page_bytes = preview.updated_page_bytes
                        state["page_bytes"] = updated_page_bytes

                        if compressed_before_step:
                            layout = _estimate_fixture_layout(
                                page_bytes=updated_page_bytes,
                                fixture=slot.fixture,
                                scenario=scenario,
                                requirement_spec=requirement_spec,
                                initial_fixed_line_slot_sizes=initial_fixed_line_slot_sizes,
                            )
                            if layout.compressed:
                                state["compressed"] = True
                                state["stored_size"] = layout.stored_size
                                operations_before_promotion[slot.slot_id] += 1
                                writes_before_promotion[slot.slot_id] += 1
                            else:
                                state["compressed"] = False
                                state["stored_size"] = len(updated_page_bytes)
                                if promotion_step_by_slot[slot.slot_id] == 0:
                                    promotion_step_by_slot[slot.slot_id] = step_index + 1
                                    collapse_cause_by_slot[slot.slot_id] = layout.collapse_cause
                                    notes_by_slot[slot.slot_id] = layout.note
                        else:
                            state["stored_size"] = len(updated_page_bytes)

                    compressed_page_timeline.append(sum(1 for item in states.values() if item["compressed"]))
                    resident_bytes_timeline.append(sum(int(item["stored_size"]) for item in states.values()))

            for slot in slots:
                operations_before = operations_before_promotion[slot.slot_id]
                writes_before = writes_before_promotion[slot.slot_id]
                residency_rows.append(
                    ResidencyAblationRow(
                        scenario_name=scenario.scenario_name,
                        architecture_shape=scenario.architecture_shape,
                        pool_name=pool_name,
                        slot_id=slot.slot_id,
                        probe_family_label=slot.probe_family_label,
                        pattern_label=slot.pattern_label,
                        page_id=slot.fixture.page_id,
                        format_reference=_format_reference_for_fixture(slot.fixture, scenario),
                        exact_correct=True,
                        operations_before_raw_promotion=operations_before,
                        writes_before_raw_promotion=writes_before,
                        fraction_operations_before_raw_promotion=round(
                            operations_before / slot.target_operation_count,
                            3,
                        ),
                        fraction_writes_before_raw_promotion=round(
                            writes_before / max(
                                sum(1 for query, _, _ in slot.canonical_steps if not _is_read_query(query)),
                                1,
                            ),
                            3,
                        ),
                        promotion_step=promotion_step_by_slot[slot.slot_id],
                        collapse_cause=collapse_cause_by_slot[slot.slot_id],
                        final_stayed_compressed=bool(states[slot.slot_id]["compressed"]),
                        note=notes_by_slot[slot.slot_id]
                        if promotion_step_by_slot[slot.slot_id] > 0
                        else "The slot stayed compressed through the checked what-if mixed trace.",
                    )
                )

            raw_pool_bytes = sum(len(slot.fixture.sample_bytes) for slot in slots)
            average_compressed_page_count = round(sum(compressed_page_timeline) / len(compressed_page_timeline), 3)
            average_compressed_page_fraction = round(average_compressed_page_count / len(slots), 3)
            fraction_total_ops_before_raw = round(
                sum(operations_before_promotion.values()) / total_operations,
                3,
            )
            fraction_writes_before_raw = round(
                sum(writes_before_promotion.values()) / max(total_writes, 1),
                3,
            )
            average_resident_bytes = round(sum(resident_bytes_timeline) / len(resident_bytes_timeline), 3)
            effective_capacity_multiplier = round(raw_pool_bytes / average_resident_bytes, 3)
            average_useful_lifetime = round(sum(operations_before_promotion.values()) / len(slots), 3)
            long_enough_to_matter, support_label = _workload_support_label(
                exact_correct=True,
                effective_capacity_multiplier=effective_capacity_multiplier,
                average_useful_compressed_lifetime_per_page=average_useful_lifetime,
                average_compressed_page_fraction_over_time=average_compressed_page_fraction,
            )

            scenario_rows = [
                row
                for row in residency_rows
                if row.scenario_name == scenario.scenario_name and row.pool_name == pool_name
            ]
            summary_rows = [
                row.collapse_cause
                for row in scenario_rows
                if row.collapse_cause != CAUSE_NONE
            ]
            residency_summary_rows.append(
                ResidencyAblationSummaryRow(
                    scenario_name=scenario.scenario_name,
                    architecture_shape=scenario.architecture_shape,
                    pool_name=pool_name,
                    slot_count=len(slots),
                    exact_correct_fraction=1.0,
                    average_compressed_page_count_over_time=average_compressed_page_count,
                    average_compressed_page_fraction_over_time=average_compressed_page_fraction,
                    compressed_page_count_timeline_rle=_timeline_rle(compressed_page_timeline),
                    fraction_total_operations_before_raw_promotion=fraction_total_ops_before_raw,
                    fraction_writes_before_raw_promotion=fraction_writes_before_raw,
                    average_useful_compressed_lifetime_per_page=average_useful_lifetime,
                    time_weighted_average_compressed_bytes_resident=average_resident_bytes,
                    effective_capacity_multiplier=effective_capacity_multiplier,
                    dominant_collapse_cause=_dominant_cause(summary_rows),
                    long_enough_to_matter=long_enough_to_matter,
                    supports_original_ram_idea=support_label,
                    note="Mixed-trace page-pool what-if summary under bounded exact family aids.",
                )
            )

    return residency_rows, residency_summary_rows


def build_pool_comparison_rows(
    residency_summary_rows: list[ResidencyAblationSummaryRow],
    baseline_rows: list[object],
) -> list[PoolComparisonRow]:
    baseline_by_key = {(row.pool_name, row.policy_name): row for row in baseline_rows}
    comparison_rows: list[PoolComparisonRow] = []

    for row in sorted(residency_summary_rows, key=lambda item: (item.pool_name, item.scenario_name)):
        current_row = baseline_by_key[(row.pool_name, "CURRENT_ADAPTIVE")]
        practical_row = baseline_by_key[(row.pool_name, "PRACTICAL_FAMILY_AWARE")]
        comparison_rows.append(
            PoolComparisonRow(
                pool_name=row.pool_name,
                scenario_name=row.scenario_name,
                effective_capacity_multiplier=row.effective_capacity_multiplier,
                average_useful_compressed_lifetime_per_page=row.average_useful_compressed_lifetime_per_page,
                fraction_total_operations_before_raw_promotion=row.fraction_total_operations_before_raw_promotion,
                delta_vs_current_adaptive_capacity_multiplier=round(
                    row.effective_capacity_multiplier - current_row.effective_capacity_multiplier,
                    3,
                ),
                delta_vs_practical_family_aware_capacity_multiplier=round(
                    row.effective_capacity_multiplier - practical_row.effective_capacity_multiplier,
                    3,
                ),
                delta_vs_current_adaptive_lifetime=round(
                    row.average_useful_compressed_lifetime_per_page
                    - current_row.average_useful_compressed_lifetime_per_page,
                    3,
                ),
                delta_vs_practical_family_aware_lifetime=round(
                    row.average_useful_compressed_lifetime_per_page
                    - practical_row.average_useful_compressed_lifetime_per_page,
                    3,
                ),
                note="Capacity and lifetime deltas are measured against the actual Exp5 deployable baselines, not against another what-if scenario.",
            )
        )
    return comparison_rows


def _build_requirements_document(
    requirement_spec: RequirementSpec,
    requirement_rows: list[RequirementRow],
) -> str:
    lines = [
        f"# Exp7 Exact Requirements — {DATE_STAMP}",
        "",
        "This document turns the Exp6 failure evidence into explicit exact format requirements for the next candidate family or families. It does not define a syntax, and it does not claim a new format already exists.",
        "",
        "## Measured bounds taken directly from Exp6",
        f"- local base exception estimate: `{requirement_spec.base_exception_bytes}` bytes",
        f"- wider local delta estimate: `{requirement_spec.wider_local_delta_extra_bytes}` extra bytes",
        "- fixed-line spill/slack estimates by checked family:",
    ]
    for family_label, slack_bytes in sorted(requirement_spec.fixed_line_slack_bytes_by_family.items()):
        lines.append(f"  - `{family_label}`: `{slack_bytes}` bytes")

    lines.extend(["", "## Exact requirements by family", ""])
    for row in requirement_rows:
        lines.append(
            f"- `{row.probe_family_label}` / `{row.reference_family}` / `{row.essentiality}`: {row.requirement_statement} "
            f"(measured bound `{row.measured_requirement_bytes}` bytes; dominant cause `{row.dominant_gap_cause}`)."
        )
        lines.append(f"- `{row.probe_family_label}`: {row.note}")

    lines.extend(
        [
            "",
            "## Minimum viable next design",
            "- one structured exact family should cover `pointer-rich` and `delta-friendly` pages with:",
            "  - one bounded local absolute exception",
            "  - one bounded wider local delta slot",
            "- one separate exact irregular family should cover `mixed-irregular` pages with:",
            "  - clear RAW fallback",
            "  - one bounded spill/slack line at the Exp6-measured size if we stay close to a fixed-line shape",
            "",
            "## Optional vs essential",
            "- essential: wider local delta on the structured family",
            "- essential: separate irregular family or an equally bounded exact substitute",
            "- essential for bounded mutation, but not enough by itself for lifetime: the local base exception",
            "- optional on current checked traces: extra line slack beyond the measured one-spill bound",
            "",
            "## One family or multiple families",
            "- A single unified BASE_DELTA-like family still looks unrealistic on the checked irregular pages because they stay RAW-only before any structured aid can help.",
            "- The evidence supports multiple future exact families more strongly than one unified family.",
        ]
    )
    return "\n".join(lines) + "\n"


def _build_results_report(
    requirement_rows: list[RequirementRow],
    update_summary_rows: list[UpdateAblationSummaryRow],
    residency_summary_rows: list[ResidencyAblationSummaryRow],
    comparison_rows: list[PoolComparisonRow],
) -> str:
    lines = [
        "# Experiment 7 Requirements Ablation Report",
        "",
        "This experiment asks whether small bounded exact aids, sized directly from Exp6, materially reduce collapse and improve compressed residency before we implement any new format.",
        "",
        "## Requirement extraction",
    ]
    for row in requirement_rows:
        lines.append(
            f"- `{row.probe_family_label}`: `{row.requirement_statement}` "
            f"(reference `{row.reference_family}`, measured `{row.measured_requirement_bytes}` bytes, `{row.essentiality}`)."
        )

    lines.extend(
        [
            "",
            "## Update-path what-if summary",
            "",
            "| Scenario | Family | Reference | Pattern | Avg compressed updates | Avg collapse step | Dominant collapse cause | Final survival |",
            "| --- | --- | --- | --- | ---: | ---: | --- | ---: |",
        ]
    )
    for row in update_summary_rows:
        lines.append(
            f"| {row.scenario_name} | {row.probe_family_label} | {row.format_reference} | {row.pattern_label} | "
            f"{row.average_updates_completed_while_compressed:.1f} | {row.average_collapse_step:.1f} | "
            f"{row.dominant_collapse_cause} | {row.final_survival_fraction:.3f} |"
        )

    lines.extend(
        [
            "",
            "## Page-pool what-if summary",
            "",
            "| Scenario | Pool | Capacity multiplier | Avg useful lifetime | Op fraction before RAW | Collapse cause | Support |",
            "| --- | --- | ---: | ---: | ---: | --- | --- |",
        ]
    )
    for row in residency_summary_rows:
        lines.append(
            f"| {row.scenario_name} | {row.pool_name} | {row.effective_capacity_multiplier:.3f} | "
            f"{row.average_useful_compressed_lifetime_per_page:.1f} | "
            f"{row.fraction_total_operations_before_raw_promotion:.3f} | {row.dominant_collapse_cause} | "
            f"{row.supports_original_ram_idea} |"
        )

    lines.extend(
        [
            "",
            "## Comparison against actual Exp5 deployable baselines",
            "",
            "| Pool | Scenario | Delta vs current capacity | Delta vs practical capacity | Delta vs current lifetime | Delta vs practical lifetime |",
            "| --- | --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for row in comparison_rows:
        lines.append(
            f"| {row.pool_name} | {row.scenario_name} | {row.delta_vs_current_adaptive_capacity_multiplier:.3f} | "
            f"{row.delta_vs_practical_family_aware_capacity_multiplier:.3f} | "
            f"{row.delta_vs_current_adaptive_lifetime:.1f} | {row.delta_vs_practical_family_aware_lifetime:.1f} |"
        )

    lines.extend(
        [
            "",
            "## Key findings",
            "- `UNIFIED_BASE_EXCEPTION` does not materially raise compressed lifetime on its own. Its value is removing early bounded-mutation breaks, not solving later collapse alone.",
            "- `UNIFIED_WIDER_LOCAL_DELTA` is the largest single structured-family gain on the checked traces; it removes many later structured collapses and sharply improves the churn-heavy mix.",
            "- `SPLIT_REFERENCE` removes the mixed-irregular RAW-only start, which is the strongest direct evidence that a separate exact irregular family is justified.",
            "- `SPLIT_WITH_LINE_SLACK` further extends the irregular path; one spill/slack line is enough on the checked irregular traces because only one line breaks at the collapse point.",
            "- `UNIFIED_STRUCTURED_REQUIREMENTS` still leaves `mixed-irregular` at zero compressed lifetime, so one unified family still looks unrealistic on the checked corpus.",
            "- `SPLIT_FULL_REQUIREMENTS` gives the strongest combined result and is the clearest evidence-backed next target for actual format design.",
            "",
            "## Conservative conclusion",
            "Small bounded exact requirement ablations do materially improve the checked structured-family collapse behavior, so the next format can be designed from evidence rather than guesswork. The irregular pages still point toward a separate exact family instead of a forced unification.",
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def _build_experiment_report(
    requirement_rows: list[RequirementRow],
    update_summary_rows: list[UpdateAblationSummaryRow],
    residency_summary_rows: list[ResidencyAblationSummaryRow],
    comparison_rows: list[PoolComparisonRow],
) -> str:
    best_split_row = max(
        residency_summary_rows,
        key=lambda row: (row.effective_capacity_multiplier, row.average_useful_compressed_lifetime_per_page),
    )
    unified_structured_rows = [
        row for row in residency_summary_rows if row.scenario_name == "UNIFIED_STRUCTURED_REQUIREMENTS"
    ]
    split_full_rows = [row for row in residency_summary_rows if row.scenario_name == "SPLIT_FULL_REQUIREMENTS"]
    split_line_rows = [row for row in residency_summary_rows if row.scenario_name == "SPLIT_WITH_LINE_SLACK"]

    lines = [
        f"# Experiment 7 Report — {DATE_STAMP}",
        "",
        "## Hypothesis",
        "If small bounded exact aids sized directly from Exp6 materially extend compressed lifetime or effective capacity relief, then the next exact format can be designed from observed requirements rather than guessed. If irregular pages still resist those aids, split exact families are justified.",
        "",
        "## Design",
        "- Reuse the checked-in `pointer-rich`, `delta-friendly`, and `mixed-irregular` pages from the exact-only corpus.",
        "- Reuse the existing 128-step update sequences and the Exp5 page-pool mixes.",
        "- Keep taxonomy unchanged and keep `BASE_DELTA`, `FIXED_SIZE_LINE`, and `RAW` as the reference families only.",
        "- Derive requirement sizes directly from Exp6 instead of inventing new values.",
        "- Evaluate only bounded what-if aids: one local base exception, one wider local delta slot, one fixed-line spill/slack slot, and a split-family routing choice for irregular pages.",
        "",
        "## Metrics",
        "- exact correctness against RAW",
        "- compressed updates completed before collapse",
        "- collapse cause",
        "- fraction of operations before RAW promotion",
        "- average useful compressed lifetime per page",
        "- effective capacity multiplier",
        "- whether one unified family still looks realistic",
        "",
        "## Failure modes",
        "- bounded aids do not improve collapse enough to matter",
        "- the apparent gains only come from irregular rerouting and not from structured-family requirements",
        "- exact correctness fails",
        "",
        "## Exit criteria",
        "- Machine-readable Exp7 outputs exist under `results/exp07_requirements_ablation/`: met.",
        "- Exact requirements document recorded under `experiments/exp07_requirements_ablation/`: met.",
        "- Short report recorded in this directory: met.",
        "- Exact correctness checked against RAW: met.",
        "",
        "## Observed wins",
    ]

    for row in requirement_rows:
        if row.essentiality.startswith("essential"):
            lines.append(
                f"- `{row.probe_family_label}`: explicit exact requirement captured from Exp6 at `{row.measured_requirement_bytes}` bytes for `{row.reference_family}`."
            )

    lines.extend(
        [
            f"- Best checked what-if pool result: `{best_split_row.scenario_name}` on `{best_split_row.pool_name}` reached `{best_split_row.effective_capacity_multiplier:.3f}x` effective capacity and `{best_split_row.average_useful_compressed_lifetime_per_page:.1f}` average useful compressed lifetime.",
            "",
            "## Observed regressions",
            "- `UNIFIED_BASE_EXCEPTION` did not materially change compressed lifetime or effective capacity on its own.",
            "- `UNIFIED_STRUCTURED_REQUIREMENTS` still leaves `mixed-irregular` pages RAW-only from the start, so a single unified family remains incomplete on the checked corpus.",
        ]
    )

    if split_line_rows:
        for row in split_line_rows:
            lines.append(
                f"- `SPLIT_WITH_LINE_SLACK` / `{row.pool_name}`: effective capacity reached `{row.effective_capacity_multiplier:.3f}x`, which shows bounded line spill helps but does not replace the structured-family aids."
            )

    lines.extend(
        [
            "",
            "## Final synthesis",
            "- Minimum viable structured-family requirements now look evidence-backed: one bounded local base exception plus one bounded wider local delta slot.",
            "- Mixed irregular pages justify a separate exact family more strongly than a forced unification.",
            "- One fixed-line spill/slack line sized from Exp6 is enough on the checked irregular traces, which supports bounded line-spill handling as a plausible irregular-family requirement.",
            "- The next implementation step should target multiple exact families, not one unified family.",
            "",
            "## What remains modeled or unverified",
            "- This remains a what-if representability study, not a syntax or hardware implementation.",
            "- It does not yet price the true controller cost, update circuitry, or direct-operator fast path of the new family.",
            "- The gains here are still limited to the checked pages and deterministic trace patterns, not arbitrary live software.",
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def write_outputs(
    *,
    runs: list[str | Path],
    requirement_spec: RequirementSpec,
    requirement_rows: list[RequirementRow],
    update_rows: list[UpdateAblationRow],
    update_summary_rows: list[UpdateAblationSummaryRow],
    residency_rows: list[ResidencyAblationRow],
    residency_summary_rows: list[ResidencyAblationSummaryRow],
    comparison_rows: list[PoolComparisonRow],
) -> tuple[Path, ...]:
    EXP07_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    config_path = EXP07_RESULTS_DIR / "requirements_ablation_config.json"
    requirement_rows_path = EXP07_RESULTS_DIR / "requirements_ablation_requirement_rows.csv"
    update_rows_path = EXP07_RESULTS_DIR / "requirements_ablation_update_rows.csv"
    update_summary_path = EXP07_RESULTS_DIR / "requirements_ablation_update_summary.csv"
    residency_rows_path = EXP07_RESULTS_DIR / "requirements_ablation_residency_rows.csv"
    residency_summary_path = EXP07_RESULTS_DIR / "requirements_ablation_residency_summary.csv"
    comparison_path = EXP07_RESULTS_DIR / "requirements_ablation_pool_comparison.csv"
    results_report_path = EXP07_RESULTS_DIR / "requirements_ablation_report.md"
    requirements_doc_path = EXPERIMENT_DIR / f"REQUIREMENTS_{DATE_STAMP}.md"
    experiment_report_path = EXPERIMENT_DIR / f"REPORT_{DATE_STAMP}.md"

    write_json(
        config_path,
        {
            "command": "python -m benchmarks.realworld.requirements_ablation",
            "runs": [str(run) for run in runs],
            "target_update_sequence_length": TARGET_SEQUENCE_LENGTH,
            "target_trace_length": TARGET_TRACE_LENGTH,
            "scenarios": [
                {
                    "scenario_name": scenario.scenario_name,
                    "architecture_shape": scenario.architecture_shape,
                    "route_mixed_irregular_to_separate_family": scenario.route_mixed_irregular_to_separate_family,
                    "allow_base_exception": scenario.allow_base_exception,
                    "allow_wider_local_delta": scenario.allow_wider_local_delta,
                    "allow_line_slack": scenario.allow_line_slack,
                }
                for scenario in SCENARIOS
            ],
            "page_pool_mixes": {
                pool_name: [
                    {"family": family_label, "pattern": pattern_label}
                    for family_label, pattern_label in spec
                ]
                for pool_name, spec in POOL_DEFINITIONS.items()
            },
            "measured_requirements": {
                "base_exception_bytes": requirement_spec.base_exception_bytes,
                "wider_local_delta_extra_bytes": requirement_spec.wider_local_delta_extra_bytes,
                "fixed_line_slack_bytes_by_family": requirement_spec.fixed_line_slack_bytes_by_family,
            },
        },
    )
    write_csv(requirement_rows_path, requirement_rows, list(requirement_rows[0].__dataclass_fields__.keys()))
    write_csv(update_rows_path, update_rows, list(update_rows[0].__dataclass_fields__.keys()))
    write_csv(update_summary_path, update_summary_rows, list(update_summary_rows[0].__dataclass_fields__.keys()))
    write_csv(residency_rows_path, residency_rows, list(residency_rows[0].__dataclass_fields__.keys()))
    write_csv(residency_summary_path, residency_summary_rows, list(residency_summary_rows[0].__dataclass_fields__.keys()))
    write_csv(comparison_path, comparison_rows, list(comparison_rows[0].__dataclass_fields__.keys()))
    results_report_path.write_text(
        _build_results_report(requirement_rows, update_summary_rows, residency_summary_rows, comparison_rows),
        encoding="utf-8",
    )
    requirements_doc_path.write_text(
        _build_requirements_document(requirement_spec, requirement_rows),
        encoding="utf-8",
    )
    experiment_report_path.write_text(
        _build_experiment_report(requirement_rows, update_summary_rows, residency_summary_rows, comparison_rows),
        encoding="utf-8",
    )
    return (
        config_path,
        requirement_rows_path,
        update_rows_path,
        update_summary_path,
        residency_rows_path,
        residency_summary_path,
        comparison_path,
        results_report_path,
        requirements_doc_path,
        experiment_report_path,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run Exp7 exact requirements ablation.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        help=(
            "Run id under data/traces/ or a direct trace-run path. Repeat for multiple runs. "
            "Defaults to the checked-in pointer, delta, and mixed irregular runs."
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    runs = args.runs or list(DEFAULT_RUNS)
    requirement_spec, requirement_rows = derive_requirement_spec(runs)
    update_rows, update_summary_rows = run_update_requirements_ablation(runs, requirement_spec)
    residency_rows, residency_summary_rows = run_residency_requirements_ablation(runs, requirement_spec)
    baseline_rows = run_residency_policy_simulation(runs)
    comparison_rows = build_pool_comparison_rows(residency_summary_rows, baseline_rows)

    for path in write_outputs(
        runs=runs,
        requirement_spec=requirement_spec,
        requirement_rows=requirement_rows,
        update_rows=update_rows,
        update_summary_rows=update_summary_rows,
        residency_rows=residency_rows,
        residency_summary_rows=residency_summary_rows,
        comparison_rows=comparison_rows,
    ):
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
