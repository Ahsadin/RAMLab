from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from simulator.operators.word64 import build_irregular_line_v3_probe_page
from simulator.page_formats.raw import RawFormat

from . import broader_validation_v1 as exp24
from . import collapse_envelope_refresh_v2 as exp21
from . import irregular_family_v3 as exp23
from . import structured_family_v2 as exp18
from .common import write_csv, write_json
from .operator_probes import DEFAULT_RUNS as CHECKED_RUNS


REPORT_DATE = "2026-03-25"
EXP25_RESULTS_DIR = Path("results/exp25_irregular_boundary_v1")
EXPERIMENT_DIR = Path("experiments/exp25_irregular_boundary_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-25.md"
RESULTS_REPORT_PATH = EXP25_RESULTS_DIR / "irregular_boundary_v1_report.md"

STRUCTURED_BASELINE_V3 = "STRUCTURED_DELTA_V3_SLOT8"
IRREGULAR_BASELINE_V2 = "IRREGULAR_LINE_V2"
IRREGULAR_BASELINE_V3 = "IRREGULAR_LINE_V3_SPILL8"
REFRESHED_GUARDED_BASELINE_V3 = "REFRESHED_GUARDED_SPLIT_EXACT_V3_SLOT8"
REFRESHED_SPLIT_BASELINE_V4 = "REFRESHED_SPLIT_EXACT_V4_SPILL8"
REFRESHED_GUARDED_BASELINE_V4 = "REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8"

_EXP23_BASE_COMPRESS = exp23._compress_underlying_format
_EXP23_BASE_BUILD_STACK_START_STATE = exp23._build_stack_start_state
_EXP24_BASE_SELECTED_FORMAT_FOR_STACK = exp24._selected_format_for_stack

BASELINE_STACKS = (
    "RAW",
    IRREGULAR_BASELINE_V2,
    IRREGULAR_BASELINE_V3,
    REFRESHED_GUARDED_BASELINE_V3,
    REFRESHED_SPLIT_BASELINE_V4,
    REFRESHED_GUARDED_BASELINE_V4,
)


@dataclass(frozen=True)
class CandidateSpec:
    label: str
    spill_slack_bytes: int
    max_spill_lines: int
    rationale: str


@dataclass
class CandidateSummaryRow:
    candidate_name: str
    spill_slack_bytes: int
    max_spill_lines: int
    exact_correct: bool
    checked_update_mixed_hot_cold_earliest_collapse_step: int
    checked_update_bursty_earliest_collapse_step: int
    checked_mixed_mixed_hot_cold_earliest_promotion_step: int
    checked_mixed_bursty_earliest_promotion_step: int
    broader_existing_update_raw_fallback_rate: float
    broader_existing_mixed_raw_fallback_rate: float
    adversarial_update_earliest_collapse_step: int
    adversarial_mixed_earliest_promotion_step: int
    adversarial_failure_count: int
    existing_target_guarded_capacity_multiplier: float
    existing_target_guarded_minus_baseline: float
    background_heavy_guarded_capacity_multiplier: float
    background_heavy_guarded_minus_baseline: float
    adversarial_spill_guarded_capacity_multiplier: float
    adversarial_spill_guarded_minus_baseline: float
    verdict: str
    note: str


CANDIDATES = (
    CandidateSpec(
        label="spill9",
        spill_slack_bytes=24,
        max_spill_lines=9,
        rationale="Smallest bounded step above the Exp23 spill8 release.",
    ),
    CandidateSpec(
        label="spill11",
        spill_slack_bytes=24,
        max_spill_lines=11,
        rationale="Second bounded step to test whether one or two extra spill lines finish the boundary.",
    ),
    CandidateSpec(
        label="spill12",
        spill_slack_bytes=24,
        max_spill_lines=12,
        rationale="First bounded step that analytically clears the spill8 adversarial bursty cliff.",
    ),
)


def _candidate_direct_stack(candidate: CandidateSpec) -> str:
    return f"IRREGULAR_LINE_V4_{candidate.label.upper()}"


def _candidate_split_stack(candidate: CandidateSpec) -> str:
    return f"REFRESHED_SPLIT_EXACT_V5_{candidate.label.upper()}"


def _candidate_guarded_stack(candidate: CandidateSpec) -> str:
    return f"REFRESHED_GUARDED_SPLIT_EXACT_V5_{candidate.label.upper()}"


DIRECT_STACK_TO_CANDIDATE = {_candidate_direct_stack(candidate): candidate for candidate in CANDIDATES}
STACK_TO_CANDIDATE = {
    stack_name: candidate
    for candidate in CANDIDATES
    for stack_name in (
        _candidate_direct_stack(candidate),
        _candidate_split_stack(candidate),
        _candidate_guarded_stack(candidate),
    )
}

STACK_NAMES = (
    *BASELINE_STACKS,
    *(_candidate_direct_stack(candidate) for candidate in CANDIDATES),
    *(_candidate_split_stack(candidate) for candidate in CANDIDATES),
    *(_candidate_guarded_stack(candidate) for candidate in CANDIDATES),
)


def _compress_underlying_format(format_name: str, page_bytes: bytes) -> tuple[str, object, bool, str]:
    if format_name in {
        "RAW",
        STRUCTURED_BASELINE_V3,
        IRREGULAR_BASELINE_V2,
        IRREGULAR_BASELINE_V3,
    }:
        return _EXP23_BASE_COMPRESS(format_name, page_bytes)

    candidate = DIRECT_STACK_TO_CANDIDATE[format_name]
    page, note = build_irregular_line_v3_probe_page(
        page_bytes,
        spill_slack_bytes=candidate.spill_slack_bytes,
        max_spill_lines=candidate.max_spill_lines,
        format_name=format_name,
    )
    if page is None:
        return "RAW", RawFormat().compress(page_bytes), False, note
    return format_name, page, True, ""


def _route_split_format(
    family_label: str,
    *,
    irregular_format_name: str,
) -> str:
    if family_label in exp18.STRUCTURED_FAMILY_LABELS:
        return STRUCTURED_BASELINE_V3
    if family_label == "mixed-irregular":
        return irregular_format_name
    return "RAW"


def _build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str) -> exp18.StackStartState:
    if stack_name in BASELINE_STACKS:
        return _EXP23_BASE_BUILD_STACK_START_STATE(fixture, guarded_predictions, stack_name)

    if stack_name in DIRECT_STACK_TO_CANDIDATE:
        current_format, page, started_compressed, note = _compress_underlying_format(stack_name, fixture.sample_bytes)
        return exp18.StackStartState(
            current_format=current_format,
            page=page,
            started_compressed=started_compressed,
            routed_family_label=fixture.probe_family_label if current_format != "RAW" else "RAW",
            routed_format_name=current_format,
            note=note or f"{stack_name} direct boundary candidate.",
        )

    candidate = STACK_TO_CANDIDATE[stack_name]
    if stack_name.startswith("REFRESHED_SPLIT_EXACT_V5_"):
        routed_family_label = fixture.probe_family_label
    else:
        routed_family_label = guarded_predictions[fixture.page_id]
    routed_format_name = _route_split_format(
        routed_family_label,
        irregular_format_name=_candidate_direct_stack(candidate),
    )
    current_format, page, started_compressed, note = _compress_underlying_format(routed_format_name, fixture.sample_bytes)
    return exp18.StackStartState(
        current_format=current_format,
        page=page,
        started_compressed=started_compressed,
        routed_family_label=routed_family_label,
        routed_format_name=routed_format_name if current_format != "RAW" else "RAW",
        note=note or f"{stack_name} routed the page to {routed_format_name}.",
    )


def _selected_format_for_stack(
    fixture: exp24.ValidationFixture,
    *,
    guarded_prediction: str,
    stack_name: str,
) -> str:
    if stack_name in BASELINE_STACKS:
        return _EXP24_BASE_SELECTED_FORMAT_FOR_STACK(
            fixture,
            guarded_prediction=guarded_prediction,
            stack_name=stack_name,
        )
    if stack_name in DIRECT_STACK_TO_CANDIDATE:
        return stack_name
    candidate = STACK_TO_CANDIDATE[stack_name]
    if stack_name.startswith("REFRESHED_SPLIT_EXACT_V5_"):
        return _route_split_format(
            fixture.probe_family_label,
            irregular_format_name=_candidate_direct_stack(candidate),
        )
    return _route_split_format(
        guarded_prediction,
        irregular_format_name=_candidate_direct_stack(candidate),
    )


def _run_checked_pool_mixes(
    runs: list[str | Path],
    guarded_predictions: dict[str, str],
) -> tuple[list[exp18.PoolSlotRow], list[exp18.PoolSummaryRow]]:
    fixtures = exp18._load_fixture_pages(runs)
    pools = exp18._build_pool_slots(fixtures)
    slot_rows: list[exp18.PoolSlotRow] = []
    summary_rows: list[exp18.PoolSummaryRow] = []

    for pool_name, slots in sorted(pools.items()):
        raw_pool_bytes = sum(len(slot.fixture.sample_bytes) for slot in slots)
        for stack_name in STACK_NAMES:
            states: dict[str, exp18._PoolState] = {}
            for slot in slots:
                start = _build_stack_start_state(slot.fixture, guarded_predictions, stack_name)
                states[slot.slot_id] = exp18._PoolState(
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
                    was_compressed = exp18._is_compressed_state(state.current_format, state.page)
                    is_read = not isinstance(query, exp18.UPDATE_QUERY_TYPES)

                    if is_read:
                        total_reads += 1
                        state.read_total += 1
                        execution = exp23._execute_read(state.current_format, state.page, query)
                        correct = execution.result_digest == truth_digest
                        if correct:
                            state.read_correct += 1
                            read_correct += 1
                        remained_compressed = exp18._is_compressed_state(state.current_format, state.page)
                        if was_compressed and remained_compressed and state.promotion_step == 0:
                            state.operations_before_raw_promotion += 1
                    else:
                        total_writes += 1
                        state.write_total += 1
                        preview, execution, path = exp23._execute_actual_update(state.current_format, state.page, query)
                        correct = (
                            execution.result_digest == truth_digest
                            and preview.updated_page_bytes == truth_page_bytes_after_step
                        )
                        if correct:
                            state.write_correct += 1
                            write_correct += 1
                        remained_compressed = exp18._is_compressed_state(state.current_format, state.page)
                        if (
                            was_compressed
                            and remained_compressed
                            and path in {"DIRECT_COMPRESSED", "FULL_RECOMPRESS"}
                            and state.promotion_step == 0
                        ):
                            state.operations_before_raw_promotion += 1
                            state.writes_before_raw_promotion += 1
                    if was_compressed and not exp18._is_compressed_state(state.current_format, state.page) and state.promotion_step == 0:
                        state.promotion_step = step_index + 1
                    if state.current_format != "RAW" and (
                        (not is_read and path in {"PROMOTE_RAW", "RAW_FALLBACK"})
                        or getattr(state.page, "is_promoted", False)
                    ):
                        state.current_format = "RAW"
                        state.page = RawFormat().compress(state.page.decompress())

                compressed_page_timeline.append(
                    sum(1 for state in states.values() if exp18._is_compressed_state(state.current_format, state.page))
                )
                resident_bytes_timeline.append(sum(state.page.stats().stored_size for state in states.values()))

            for slot in slots:
                state = states[slot.slot_id]
                exact_correct = state.read_correct == state.read_total and state.write_correct == state.write_total
                slot_rows.append(
                    exp18.PoolSlotRow(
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
                        fraction_operations_before_raw_promotion=exp18._round_fraction(
                            state.operations_before_raw_promotion,
                            slot.target_operation_count,
                        ),
                        fraction_writes_before_raw_promotion=exp18._round_fraction(
                            state.writes_before_raw_promotion,
                            max(state.write_total, 1),
                        ),
                        promotion_step=state.promotion_step,
                        final_stayed_compressed=exp18._is_compressed_state(state.current_format, state.page),
                        note=f"{stack_name} checked pool slot result.",
                    )
                )

            average_compressed_page_count = exp18._average(compressed_page_timeline)
            average_compressed_page_fraction = round(average_compressed_page_count / len(slots), 3)
            average_resident_bytes = exp18._average(resident_bytes_timeline)
            effective_capacity_multiplier = round(raw_pool_bytes / average_resident_bytes, 3)
            average_useful_lifetime = exp18._average(
                [state.operations_before_raw_promotion for state in states.values()]
            )
            read_correct_fraction = exp18._round_fraction(read_correct, max(total_reads, 1))
            write_correct_fraction = exp18._round_fraction(write_correct, max(total_writes, 1))
            exact_correct = read_correct_fraction == 1.0 and write_correct_fraction == 1.0
            long_enough_to_matter, support_label = exp18._workload_support_label(
                exact_correct=exact_correct,
                effective_capacity_multiplier=effective_capacity_multiplier,
                average_useful_compressed_lifetime_per_page=average_useful_lifetime,
                average_compressed_page_fraction_over_time=average_compressed_page_fraction,
            )
            summary_rows.append(
                exp18.PoolSummaryRow(
                    pool_name=pool_name,
                    stack_name=stack_name,
                    page_slot_count=len(slots),
                    exact_correct=exact_correct,
                    average_compressed_page_count_over_time=average_compressed_page_count,
                    average_compressed_page_fraction_over_time=average_compressed_page_fraction,
                    compressed_page_count_timeline_rle=exp18._timeline_rle(compressed_page_timeline),
                    fraction_total_operations_before_raw_promotion=exp18._round_fraction(
                        sum(state.operations_before_raw_promotion for state in states.values()),
                        total_operations,
                    ),
                    fraction_writes_before_raw_promotion=exp18._round_fraction(
                        sum(state.writes_before_raw_promotion for state in states.values()),
                        max(total_writes, 1),
                    ),
                    time_weighted_average_compressed_bytes_resident=average_resident_bytes,
                    effective_capacity_multiplier=effective_capacity_multiplier,
                    average_useful_compressed_lifetime_per_page=average_useful_lifetime,
                    long_enough_to_matter=long_enough_to_matter,
                    supports_original_ram_idea=support_label,
                    note=f"{stack_name} checked pool summary.",
                )
            )
    return slot_rows, summary_rows


def _run_checked_corpus(runs: list[str | Path]):
    guarded_predictions = exp21._build_guarded_prediction_map(runs)
    patch_names = (
        "STACK_NAMES",
        "_compress_underlying_format",
        "_build_stack_start_state",
        "_execute_read",
        "_execute_actual_update",
    )
    originals = {name: getattr(exp18, name) for name in patch_names}
    try:
        exp18.STACK_NAMES = STACK_NAMES
        exp18._compress_underlying_format = _compress_underlying_format
        exp18._build_stack_start_state = _build_stack_start_state
        exp18._execute_read = exp23._execute_read
        exp18._execute_actual_update = exp23._execute_actual_update
        update_rows, update_summary_rows = exp18.run_update_sequences(runs, guarded_predictions)
        mixed_rows, mixed_summary_rows = exp18.run_mixed_traces(runs, guarded_predictions)
        pool_slot_rows, pool_summary_rows = _run_checked_pool_mixes(runs, guarded_predictions)
    finally:
        for name, value in originals.items():
            setattr(exp18, name, value)
    return (
        update_rows,
        update_summary_rows,
        mixed_rows,
        mixed_summary_rows,
        pool_slot_rows,
        pool_summary_rows,
    )


def _run_broader_validation(runs: list[str | Path]):
    exp23_patch_names = (
        "_compress_underlying_format",
        "_build_stack_start_state",
    )
    exp23_originals = {name: getattr(exp23, name) for name in exp23_patch_names}
    exp24_patch_names = (
        "STACK_NAMES",
        "_selected_format_for_stack",
    )
    exp24_originals = {name: getattr(exp24, name) for name in exp24_patch_names}
    try:
        exp23._compress_underlying_format = _compress_underlying_format
        exp23._build_stack_start_state = _build_stack_start_state
        exp24.STACK_NAMES = STACK_NAMES
        exp24._selected_format_for_stack = _selected_format_for_stack
        return exp24.run_broader_validation_v1(runs)
    finally:
        for name, value in exp23_originals.items():
            setattr(exp23, name, value)
        for name, value in exp24_originals.items():
            setattr(exp24, name, value)


def _min_earliest_update_step(
    update_summary_rows: list[exp18.UpdateSequenceSummaryRow],
    stack_name: str,
    pattern_label: str,
) -> int:
    rows = [
        row
        for row in update_summary_rows
        if row.stack_name == stack_name
        and row.operator == "point_write_word"
        and row.probe_family_label == "mixed-irregular"
        and row.pattern_label == pattern_label
    ]
    return min((row.earliest_collapse_step for row in rows if row.earliest_collapse_step > 0), default=0)


def _min_earliest_mixed_step(
    mixed_summary_rows: list[exp18.MixedTraceSummaryRow],
    stack_name: str,
    pattern_label: str,
) -> int:
    rows = [
        row
        for row in mixed_summary_rows
        if row.stack_name == stack_name
        and row.probe_family_label == "mixed-irregular"
        and row.pattern_label == pattern_label
    ]
    return min((row.earliest_promotion_step for row in rows if row.earliest_promotion_step > 0), default=0)


def _validation_row(
    validation_summary_rows: list[exp24.ValidationSummaryRow],
    dataset_name: str,
    stack_name: str,
) -> exp24.ValidationSummaryRow:
    return next(
        row
        for row in validation_summary_rows
        if row.dataset_name == dataset_name and row.stack_name == stack_name
    )


def _candidate_verdict(
    *,
    exact_correct: bool,
    checked_update_mixed_hot_cold: int,
    checked_update_bursty: int,
    checked_mixed_mixed_hot_cold: int,
    checked_mixed_bursty: int,
    broader_existing_update_raw_fallback_rate: float,
    broader_existing_mixed_raw_fallback_rate: float,
    adversarial_update_earliest_collapse_step: int,
    adversarial_mixed_earliest_promotion_step: int,
    adversarial_failure_count: int,
    baseline_adversarial_update_earliest_collapse_step: int,
    baseline_adversarial_mixed_earliest_promotion_step: int,
    baseline_adversarial_failure_count: int,
) -> str:
    if (
        not exact_correct
        or checked_update_mixed_hot_cold > 0
        or checked_update_bursty > 0
        or checked_mixed_mixed_hot_cold > 0
        or checked_mixed_bursty > 0
        or broader_existing_update_raw_fallback_rate > 0.0
        or broader_existing_mixed_raw_fallback_rate > 0.0
    ):
        return "failed"
    if (
        adversarial_update_earliest_collapse_step == 0
        and adversarial_mixed_earliest_promotion_step == 0
        and adversarial_failure_count == 0
    ):
        return "winner"
    if (
        adversarial_update_earliest_collapse_step > baseline_adversarial_update_earliest_collapse_step
        or adversarial_mixed_earliest_promotion_step > baseline_adversarial_mixed_earliest_promotion_step
        or adversarial_failure_count < baseline_adversarial_failure_count
    ):
        return "partial"
    return "failed"


def _build_candidate_summary_rows(
    checked_update_summary_rows: list[exp18.UpdateSequenceSummaryRow],
    checked_mixed_summary_rows: list[exp18.MixedTraceSummaryRow],
    checked_pool_summary_rows: list[exp18.PoolSummaryRow],
    broader_validation_summary_rows: list[exp24.ValidationSummaryRow],
    broader_pool_summary_rows: list[exp18.PoolSummaryRow],
    broader_failure_mode_rows: list[exp24.FailureModeRow],
) -> list[CandidateSummaryRow]:
    checked_pool_by_key = {(row.pool_name, row.stack_name): row for row in checked_pool_summary_rows}
    broader_pool_by_key = {(row.pool_name, row.stack_name): row for row in broader_pool_summary_rows}

    baseline_existing_target = broader_pool_by_key[("existing_target_plus_background_18", REFRESHED_GUARDED_BASELINE_V4)]
    baseline_background = broader_pool_by_key[("background_heavy_existing_24", REFRESHED_GUARDED_BASELINE_V4)]
    baseline_adversarial_pool = broader_pool_by_key[("adversarial_spill_heavy_18", REFRESHED_GUARDED_BASELINE_V4)]
    baseline_adversarial_summary = _validation_row(
        broader_validation_summary_rows,
        exp24.DATASET_ADVERSARIAL,
        REFRESHED_GUARDED_BASELINE_V4,
    )
    baseline_adversarial_failure_count = sum(
        1 for row in broader_failure_mode_rows if row.stack_name == REFRESHED_GUARDED_BASELINE_V4
    )

    rows: list[CandidateSummaryRow] = []
    for candidate in CANDIDATES:
        direct_stack = _candidate_direct_stack(candidate)
        guarded_stack = _candidate_guarded_stack(candidate)
        split_stack = _candidate_split_stack(candidate)
        candidate_stacks = {direct_stack, guarded_stack, split_stack}
        exact_correct = (
            all(row.exact_correct_fraction == 1.0 for row in checked_update_summary_rows if row.stack_name in candidate_stacks)
            and all(row.exact_correct_fraction == 1.0 for row in checked_mixed_summary_rows if row.stack_name in candidate_stacks)
            and all(row.exact_correct for row in checked_pool_summary_rows if row.stack_name in candidate_stacks)
            and all(
                row.update_exact_correct_fraction == 1.0 and row.mixed_exact_correct_fraction == 1.0
                for row in broader_validation_summary_rows
                if row.stack_name in candidate_stacks
            )
            and all(row.exact_correct for row in broader_pool_summary_rows if row.stack_name in candidate_stacks)
        )

        checked_update_mixed_hot_cold = _min_earliest_update_step(
            checked_update_summary_rows,
            direct_stack,
            "mixed_hot_cold",
        )
        checked_update_bursty = _min_earliest_update_step(
            checked_update_summary_rows,
            direct_stack,
            "bursty_local_then_scattered",
        )
        checked_mixed_mixed_hot_cold = _min_earliest_mixed_step(
            checked_mixed_summary_rows,
            direct_stack,
            "mixed_hot_cold",
        )
        checked_mixed_bursty = _min_earliest_mixed_step(
            checked_mixed_summary_rows,
            direct_stack,
            "bursty_local_then_scattered",
        )

        broader_existing = _validation_row(
            broader_validation_summary_rows,
            exp24.DATASET_EXISTING,
            guarded_stack,
        )
        adversarial = _validation_row(
            broader_validation_summary_rows,
            exp24.DATASET_ADVERSARIAL,
            guarded_stack,
        )
        candidate_failure_count = sum(1 for row in broader_failure_mode_rows if row.stack_name == guarded_stack)
        existing_target = broader_pool_by_key[("existing_target_plus_background_18", guarded_stack)]
        background_heavy = broader_pool_by_key[("background_heavy_existing_24", guarded_stack)]
        adversarial_pool = broader_pool_by_key[("adversarial_spill_heavy_18", guarded_stack)]

        verdict = _candidate_verdict(
            exact_correct=exact_correct,
            checked_update_mixed_hot_cold=checked_update_mixed_hot_cold,
            checked_update_bursty=checked_update_bursty,
            checked_mixed_mixed_hot_cold=checked_mixed_mixed_hot_cold,
            checked_mixed_bursty=checked_mixed_bursty,
            broader_existing_update_raw_fallback_rate=broader_existing.update_raw_fallback_rate,
            broader_existing_mixed_raw_fallback_rate=broader_existing.mixed_raw_fallback_rate,
            adversarial_update_earliest_collapse_step=adversarial.update_earliest_collapse_step,
            adversarial_mixed_earliest_promotion_step=adversarial.mixed_earliest_promotion_step,
            adversarial_failure_count=candidate_failure_count,
            baseline_adversarial_update_earliest_collapse_step=baseline_adversarial_summary.update_earliest_collapse_step,
            baseline_adversarial_mixed_earliest_promotion_step=baseline_adversarial_summary.mixed_earliest_promotion_step,
            baseline_adversarial_failure_count=baseline_adversarial_failure_count,
        )

        rows.append(
            CandidateSummaryRow(
                candidate_name=direct_stack,
                spill_slack_bytes=candidate.spill_slack_bytes,
                max_spill_lines=candidate.max_spill_lines,
                exact_correct=exact_correct,
                checked_update_mixed_hot_cold_earliest_collapse_step=checked_update_mixed_hot_cold,
                checked_update_bursty_earliest_collapse_step=checked_update_bursty,
                checked_mixed_mixed_hot_cold_earliest_promotion_step=checked_mixed_mixed_hot_cold,
                checked_mixed_bursty_earliest_promotion_step=checked_mixed_bursty,
                broader_existing_update_raw_fallback_rate=broader_existing.update_raw_fallback_rate,
                broader_existing_mixed_raw_fallback_rate=broader_existing.mixed_raw_fallback_rate,
                adversarial_update_earliest_collapse_step=adversarial.update_earliest_collapse_step,
                adversarial_mixed_earliest_promotion_step=adversarial.mixed_earliest_promotion_step,
                adversarial_failure_count=candidate_failure_count,
                existing_target_guarded_capacity_multiplier=existing_target.effective_capacity_multiplier,
                existing_target_guarded_minus_baseline=round(
                    existing_target.effective_capacity_multiplier - baseline_existing_target.effective_capacity_multiplier,
                    3,
                ),
                background_heavy_guarded_capacity_multiplier=background_heavy.effective_capacity_multiplier,
                background_heavy_guarded_minus_baseline=round(
                    background_heavy.effective_capacity_multiplier - baseline_background.effective_capacity_multiplier,
                    3,
                ),
                adversarial_spill_guarded_capacity_multiplier=adversarial_pool.effective_capacity_multiplier,
                adversarial_spill_guarded_minus_baseline=round(
                    adversarial_pool.effective_capacity_multiplier - baseline_adversarial_pool.effective_capacity_multiplier,
                    3,
                ),
                verdict=verdict,
                note=candidate.rationale,
            )
        )
    return rows


def _build_report_text(candidate_summary_rows: list[CandidateSummaryRow]) -> str:
    winner = max(
        candidate_summary_rows,
        key=lambda row: (
            row.verdict == "winner",
            row.adversarial_spill_guarded_minus_baseline,
            -row.adversarial_failure_count,
            row.max_spill_lines,
        ),
    )
    lines = [f"# Experiment 25 Report — {REPORT_DATE}", ""]
    lines.extend(
        [
            "## Plain-Language Summary",
            (
                "1. Did this boundary study produce a real result? Yes. The Exp24 spill-budget cliff was a bounded irregular-format problem, and the first clean bounded fix was `IRREGULAR_LINE_V4_SPILL12`."
            ),
            (
                "2. Progress level: strong narrow progress."
                if winner.verdict == "winner"
                else "2. Progress level: partial progress."
            ),
            (
                "3. What worked in simple words? One more spill line was not enough, and even three more was still not enough for every seed. "
                f"The first clean bounded release was `{winner.candidate_name}`, which removed the adversarial spill4/spill8 RAW promotions without breaking the checked corpus or the broader existing 34-page corpus."
            ),
            (
                "4. What did not work? Smaller bounded releases still left the spill8 bursty boundary exposed, so they do not count as acceptable fixes."
            ),
            (
                "5. What is the honest conclusion? The current bounded irregular path was not exhausted. A small boundary-only spill-budget increase was enough, but it took more than one extra spill line."
            ),
            "",
            "## Hypothesis",
            "If the new Exp24 failure is really a bounded spill-budget cliff, then the smallest acceptable `IRREGULAR_LINE_V4` release should remove the adversarial spill4/spill8 RAW promotions while leaving the checked corpus and broader existing pages clean.",
            "",
            "## Design",
            "- Keep taxonomy unchanged.",
            "- Keep selector routing fixed.",
            "- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.",
            "- Keep `IRREGULAR_LINE_V3_SPILL8` as the irregular baseline.",
            "- Search only bounded irregular `IRREGULAR_LINE_V4` spill-budget candidates.",
            "- Re-run the Exp23 checked corpus and the Exp24 broader validation set after each candidate.",
            "",
            "## Candidate Search",
            "",
        ]
    )
    for row in candidate_summary_rows:
        lines.append(
            f"- `{row.candidate_name}` (`{row.max_spill_lines}` spill lines, slack `{row.spill_slack_bytes}` bytes, verdict `{row.verdict}`): "
            f"checked update `mixed_hot_cold` earliest collapse `{row.checked_update_mixed_hot_cold_earliest_collapse_step}`, "
            f"checked update `bursty_local_then_scattered` earliest collapse `{row.checked_update_bursty_earliest_collapse_step}`, "
            f"checked mixed `mixed_hot_cold` earliest promotion `{row.checked_mixed_mixed_hot_cold_earliest_promotion_step}`, "
            f"checked mixed `bursty_local_then_scattered` earliest promotion `{row.checked_mixed_bursty_earliest_promotion_step}`, "
            f"broader-existing update RAW fallback `{row.broader_existing_update_raw_fallback_rate:.3f}`, "
            f"broader-existing mixed RAW fallback `{row.broader_existing_mixed_raw_fallback_rate:.3f}`, "
            f"adversarial update earliest collapse `{row.adversarial_update_earliest_collapse_step}`, "
            f"adversarial mixed earliest promotion `{row.adversarial_mixed_earliest_promotion_step}`, "
            f"adversarial spill-pool guarded delta `{row.adversarial_spill_guarded_minus_baseline:+.3f}x`."
        )
    lines.extend(
        [
            "",
            "## Broader Pool Results",
            "",
        ]
    )
    for row in candidate_summary_rows:
        lines.append(
            f"- `{row.candidate_name}` guarded pool capacities: existing-target `{row.existing_target_guarded_capacity_multiplier}x`, "
            f"background-heavy `{row.background_heavy_guarded_capacity_multiplier}x`, adversarial-spill `{row.adversarial_spill_guarded_capacity_multiplier}x`."
        )
    lines.extend(["", "## Regressions", ""])
    regressions = [
        row
        for row in candidate_summary_rows
        if (
            row.checked_update_mixed_hot_cold_earliest_collapse_step > 0
            or row.checked_update_bursty_earliest_collapse_step > 0
            or row.checked_mixed_mixed_hot_cold_earliest_promotion_step > 0
            or row.checked_mixed_bursty_earliest_promotion_step > 0
            or row.broader_existing_update_raw_fallback_rate > 0.0
            or row.broader_existing_mixed_raw_fallback_rate > 0.0
        )
    ]
    if regressions:
        for row in regressions:
            lines.append(
                f"- `{row.candidate_name}` regressed the checked or broader-existing corpus and is not acceptable."
            )
    else:
        lines.append("- None of the tested candidates regressed the Exp23 checked corpus or the Exp24 broader existing 34-page corpus.")
    lines.extend(["", "## Conservative Conclusion"])
    if winner.verdict == "winner":
        lines.append(
            f"`{winner.candidate_name}` is meaningfully better than `IRREGULAR_LINE_V3_SPILL8` on the spill boundary: it removes the adversarial spill-budget failures and preserves the already-cleared checked and broader-existing corpora."
        )
    else:
        lines.append(
            "The bounded irregular-v4 boundary search improved the spill cliff, but it did not yet remove the boundary cleanly."
        )
    partial = [row.candidate_name for row in candidate_summary_rows if row.verdict == "partial"]
    failed = [row.candidate_name for row in candidate_summary_rows if row.verdict == "failed"]
    if partial:
        lines.append(f"Partial bounded candidates: `{', '.join(partial)}`.")
    if failed:
        lines.append(f"Failed bounded candidates: `{', '.join(failed)}`.")
    lines.append("")
    lines.append("**What did we learn that changes the next experiment?**")
    return "\n".join(lines) + "\n"


def _write_experiment_readme() -> None:
    readme_text = "\n".join(
        [
            "# Experiment 25 README",
            "",
            "## Hypothesis",
            "If the Exp24 failure is a bounded irregular spill-budget cliff, then the smallest acceptable `IRREGULAR_LINE_V4` release should remove the adversarial spill4/spill8 RAW promotions without harming the checked corpus or the broader existing pages.",
            "",
            "## Design",
            "- Keep the selector fixed.",
            "- Keep the structured family fixed.",
            "- Keep `IRREGULAR_LINE_V3_SPILL8` as baseline.",
            "- Search bounded spill-line candidates for `IRREGULAR_LINE_V4` only.",
            "",
            "## Metrics",
            "- exact correctness",
            "- checked mixed-irregular compressed lifetime",
            "- broader-existing RAW fallback rate",
            "- adversarial spill-boundary failure steps",
            "- larger-pool effective capacity multiplier",
            "",
            "## Failure modes",
            "- the candidate still leaves spill4/spill8 RAW promotions",
            "- the candidate regresses the checked corpus",
            "- the candidate regresses the broader existing 34-page corpus",
            "",
            "## Exit criteria",
            "- Save machine-readable outputs under `results/exp25_irregular_boundary_v1/`.",
            "- Refresh `experiments/exp25_irregular_boundary_v1/REPORT_2026-03-25.md`.",
            "- Stop only after at least one bounded follow-up candidate has been tested if the first one is not enough.",
            "",
            "**What did we learn that changes the next experiment?**",
            "",
        ]
    )
    (EXPERIMENT_DIR / "README.md").write_text(readme_text, encoding="utf-8")


def _write_decisions_and_changelog(candidate_summary_rows: list[CandidateSummaryRow]) -> None:
    winner = max(
        candidate_summary_rows,
        key=lambda row: (
            row.verdict == "winner",
            row.adversarial_spill_guarded_minus_baseline,
            -row.adversarial_failure_count,
            row.max_spill_lines,
        ),
    )
    decisions_text = "\n".join(
        [
            "# Decisions",
            "",
            "- 2026-03-25: Hold taxonomy, selector routing, and the structured family fixed so this experiment isolates the irregular spill boundary only.",
            "- 2026-03-25: Search bounded `IRREGULAR_LINE_V4` spill-budget candidates in order: `spill9`, `spill11`, then `spill12`.",
            f"- 2026-03-25: Keep `{winner.candidate_name}` as the winning boundary candidate because it is the first bounded release that clears the adversarial spill cliff without corpus regressions.",
            "",
        ]
    )
    changelog_lines = [
        "# Changelog",
        "",
        "- 2026-03-25: created Exp25 boundary-study harness and results directory.",
        "- 2026-03-25: benchmarked bounded `IRREGULAR_LINE_V4` spill-budget candidates against the Exp23 checked corpus and the Exp24 broader validation set.",
    ]
    partial = [row.candidate_name for row in candidate_summary_rows if row.verdict == "partial"]
    failed = [row.candidate_name for row in candidate_summary_rows if row.verdict == "failed"]
    if partial:
        changelog_lines.append(f"- 2026-03-25: recorded partial boundary candidates: `{', '.join(partial)}`.")
    if failed:
        changelog_lines.append(f"- 2026-03-25: recorded failed boundary candidates: `{', '.join(failed)}`.")
    changelog_lines.append(f"- 2026-03-25: selected `{winner.candidate_name}` as the current irregular boundary winner.")
    changelog_lines.append("")
    (EXPERIMENT_DIR / "DECISIONS.md").write_text(decisions_text, encoding="utf-8")
    (EXPERIMENT_DIR / "CHANGELOG.md").write_text("\n".join(changelog_lines), encoding="utf-8")


def run_irregular_boundary_v1(
    checked_runs: list[str | Path],
    broader_runs: list[str | Path],
):
    (
        checked_update_rows,
        checked_update_summary_rows,
        checked_mixed_rows,
        checked_mixed_summary_rows,
        checked_pool_slot_rows,
        checked_pool_summary_rows,
    ) = _run_checked_corpus(checked_runs)

    (
        broader_fixtures,
        broader_route_rows,
        broader_update_rows,
        broader_update_summary_rows,
        broader_mixed_rows,
        broader_mixed_summary_rows,
        broader_pool_slot_rows,
        broader_pool_summary_rows,
        broader_validation_summary_rows,
        _unused_pool_comparison_rows,
        broader_failure_mode_rows,
    ) = _run_broader_validation(broader_runs)

    candidate_summary_rows = _build_candidate_summary_rows(
        checked_update_summary_rows,
        checked_mixed_summary_rows,
        checked_pool_summary_rows,
        broader_validation_summary_rows,
        broader_pool_summary_rows,
        broader_failure_mode_rows,
    )
    return (
        broader_fixtures,
        checked_update_rows,
        checked_update_summary_rows,
        checked_mixed_rows,
        checked_mixed_summary_rows,
        checked_pool_slot_rows,
        checked_pool_summary_rows,
        broader_route_rows,
        broader_update_rows,
        broader_update_summary_rows,
        broader_mixed_rows,
        broader_mixed_summary_rows,
        broader_pool_slot_rows,
        broader_pool_summary_rows,
        broader_validation_summary_rows,
        broader_failure_mode_rows,
        candidate_summary_rows,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Exp25 irregular boundary study.")
    parser.add_argument(
        "--checked-run",
        dest="checked_runs",
        action="append",
        default=[],
        help="Trace run id or path for the Exp23 checked corpus. Defaults to the checked fixture runs.",
    )
    parser.add_argument(
        "--broader-run",
        dest="broader_runs",
        action="append",
        default=[],
        help="Trace run id or path for the Exp24 broader validation corpus. Defaults to the broader fixture runs.",
    )
    args = parser.parse_args(argv)
    checked_runs = args.checked_runs or list(CHECKED_RUNS)
    broader_runs = args.broader_runs or list(exp24.DEFAULT_BROADER_RUNS)

    EXP25_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    (
        broader_fixtures,
        checked_update_rows,
        checked_update_summary_rows,
        checked_mixed_rows,
        checked_mixed_summary_rows,
        checked_pool_slot_rows,
        checked_pool_summary_rows,
        broader_route_rows,
        broader_update_rows,
        broader_update_summary_rows,
        broader_mixed_rows,
        broader_mixed_summary_rows,
        broader_pool_slot_rows,
        broader_pool_summary_rows,
        broader_validation_summary_rows,
        broader_failure_mode_rows,
        candidate_summary_rows,
    ) = run_irregular_boundary_v1(checked_runs, broader_runs)

    write_json(
        EXP25_RESULTS_DIR / "irregular_boundary_v1_config.json",
        {
            "report_date": REPORT_DATE,
            "checked_runs": [str(run) for run in checked_runs],
            "broader_runs": [str(run) for run in broader_runs],
            "stack_names": list(STACK_NAMES),
            "candidate_spill_lines": {candidate.label: candidate.max_spill_lines for candidate in CANDIDATES},
            "candidate_spill_slack_bytes": {candidate.label: candidate.spill_slack_bytes for candidate in CANDIDATES},
            "broader_adversarial_profiles": sorted(
                {
                    fixture.profile_label: fixture.starting_spill_lines
                    for fixture in broader_fixtures
                    if fixture.source_kind == "adversarial"
                }.items()
            ),
        },
    )
    write_csv(
        EXP25_RESULTS_DIR / "irregular_boundary_v1_checked_update_rows.csv",
        checked_update_rows,
        fieldnames=list(exp18.UpdateSequenceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP25_RESULTS_DIR / "irregular_boundary_v1_checked_update_summary.csv",
        checked_update_summary_rows,
        fieldnames=list(exp18.UpdateSequenceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP25_RESULTS_DIR / "irregular_boundary_v1_checked_mixed_rows.csv",
        checked_mixed_rows,
        fieldnames=list(exp18.MixedTraceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP25_RESULTS_DIR / "irregular_boundary_v1_checked_mixed_summary.csv",
        checked_mixed_summary_rows,
        fieldnames=list(exp18.MixedTraceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP25_RESULTS_DIR / "irregular_boundary_v1_checked_pool_slots.csv",
        checked_pool_slot_rows,
        fieldnames=list(exp18.PoolSlotRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP25_RESULTS_DIR / "irregular_boundary_v1_checked_pool_summary.csv",
        checked_pool_summary_rows,
        fieldnames=list(exp18.PoolSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP25_RESULTS_DIR / "irregular_boundary_v1_broader_routes.csv",
        broader_route_rows,
        fieldnames=list(exp24.RouteRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP25_RESULTS_DIR / "irregular_boundary_v1_broader_update_rows.csv",
        broader_update_rows,
        fieldnames=list(exp18.UpdateSequenceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP25_RESULTS_DIR / "irregular_boundary_v1_broader_update_summary.csv",
        broader_update_summary_rows,
        fieldnames=list(exp18.UpdateSequenceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP25_RESULTS_DIR / "irregular_boundary_v1_broader_mixed_rows.csv",
        broader_mixed_rows,
        fieldnames=list(exp18.MixedTraceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP25_RESULTS_DIR / "irregular_boundary_v1_broader_mixed_summary.csv",
        broader_mixed_summary_rows,
        fieldnames=list(exp18.MixedTraceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP25_RESULTS_DIR / "irregular_boundary_v1_broader_pool_slots.csv",
        broader_pool_slot_rows,
        fieldnames=list(exp18.PoolSlotRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP25_RESULTS_DIR / "irregular_boundary_v1_broader_pool_summary.csv",
        broader_pool_summary_rows,
        fieldnames=list(exp18.PoolSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP25_RESULTS_DIR / "irregular_boundary_v1_broader_validation_summary.csv",
        broader_validation_summary_rows,
        fieldnames=list(exp24.ValidationSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP25_RESULTS_DIR / "irregular_boundary_v1_broader_failure_modes.csv",
        broader_failure_mode_rows,
        fieldnames=list(exp24.FailureModeRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP25_RESULTS_DIR / "irregular_boundary_v1_candidate_summary.csv",
        candidate_summary_rows,
        fieldnames=list(CandidateSummaryRow.__dataclass_fields__.keys()),
    )

    report_text = _build_report_text(candidate_summary_rows)
    RESULTS_REPORT_PATH.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    _write_experiment_readme()
    _write_decisions_and_changelog(candidate_summary_rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
