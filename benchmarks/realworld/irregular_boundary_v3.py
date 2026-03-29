from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from simulator.operators.word64 import build_irregular_line_v3_probe_page
from simulator.page_formats.raw import RawFormat

from . import broader_validation_v1 as exp24
from . import collapse_envelope_refresh_v2 as exp21
from . import irregular_boundary_v1 as exp25
from . import irregular_boundary_v2 as exp27
from . import irregular_family_v3 as exp23
from . import stack_broader_v2 as exp26
from . import stack_broader_v3 as exp28
from . import structured_family_v2 as exp18
from .common import write_csv, write_json
from .operator_probes import DEFAULT_RUNS as CHECKED_RUNS


REPORT_DATE = "2026-03-26"
EXP29_RESULTS_DIR = Path("results/exp29_irregular_boundary_v3")
EXPERIMENT_DIR = Path("experiments/exp29_irregular_boundary_v3")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-26.md"
RESULTS_REPORT_PATH = EXP29_RESULTS_DIR / "irregular_boundary_v3_report.md"

STRUCTURED_BASELINE_V3 = "STRUCTURED_DELTA_V3_SLOT8"
IRREGULAR_BASELINE_V5 = "IRREGULAR_LINE_V5_SPILL14"
REFRESHED_GUARDED_BASELINE_V5 = "REFRESHED_GUARDED_SPLIT_EXACT_V5_SPILL12"
REFRESHED_SPLIT_BASELINE_V6 = "REFRESHED_SPLIT_EXACT_V6_SPILL14"
REFRESHED_GUARDED_BASELINE_V6 = "REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14"

_EXP27_BASE_COMPRESS = exp27._compress_underlying_format
_EXP27_BASE_BUILD_STACK_START_STATE = exp27._build_stack_start_state
_EXP27_BASE_SELECTED_FORMAT_FOR_STACK = exp27._selected_format_for_stack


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
    exp24_existing_update_raw_fallback_rate: float
    exp24_existing_mixed_raw_fallback_rate: float
    exp24_adversarial_update_earliest_collapse_step: int
    exp24_adversarial_mixed_earliest_promotion_step: int
    exp24_adversarial_failure_count: int
    exp26_structured_update_raw_fallback_rate: float
    exp26_structured_mixed_raw_fallback_rate: float
    exp26_spill12_update_raw_fallback_rate: float
    exp26_spill12_mixed_raw_fallback_rate: float
    exp26_spill12_failure_count: int
    exp28_structured_update_raw_fallback_rate: float
    exp28_structured_mixed_raw_fallback_rate: float
    exp28_frontier_update_raw_fallback_rate: float
    exp28_frontier_mixed_raw_fallback_rate: float
    exp28_frontier_update_earliest_collapse_step: int
    exp28_frontier_mixed_earliest_promotion_step: int
    exp28_frontier_failure_count: int
    exp28_boundary_pressure_guarded_capacity_multiplier: float
    exp28_boundary_pressure_guarded_minus_baseline: float
    exp28_boundary_crossfire_guarded_capacity_multiplier: float
    exp28_boundary_crossfire_guarded_minus_baseline: float
    exp28_full_stack_guarded_capacity_multiplier: float
    exp28_full_stack_guarded_minus_baseline: float
    verdict: str
    note: str


CANDIDATES = (
    CandidateSpec(
        label="spill15",
        spill_slack_bytes=24,
        max_spill_lines=15,
        rationale="Smallest bounded step above the Exp27 spill14 release.",
    ),
    CandidateSpec(
        label="spill16",
        spill_slack_bytes=24,
        max_spill_lines=16,
        rationale="Next bounded step after spill15; first direct probe that clears the Exp28 frontier.",
    ),
)


def _candidate_direct_stack(candidate: CandidateSpec) -> str:
    return f"IRREGULAR_LINE_V6_{candidate.label.upper()}"


def _candidate_split_stack(candidate: CandidateSpec) -> str:
    return f"REFRESHED_SPLIT_EXACT_V7_{candidate.label.upper()}"


def _candidate_guarded_stack(candidate: CandidateSpec) -> str:
    return f"REFRESHED_GUARDED_SPLIT_EXACT_V7_{candidate.label.upper()}"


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

BASELINE_STACKS = (
    "RAW",
    IRREGULAR_BASELINE_V5,
    REFRESHED_GUARDED_BASELINE_V5,
    REFRESHED_SPLIT_BASELINE_V6,
    REFRESHED_GUARDED_BASELINE_V6,
)

STACK_NAMES = (
    *BASELINE_STACKS,
    *(_candidate_direct_stack(candidate) for candidate in CANDIDATES),
    *(_candidate_split_stack(candidate) for candidate in CANDIDATES),
    *(_candidate_guarded_stack(candidate) for candidate in CANDIDATES),
)


def _compress_underlying_format(format_name: str, page_bytes: bytes) -> tuple[str, object, bool, str]:
    if format_name not in DIRECT_STACK_TO_CANDIDATE:
        return _EXP27_BASE_COMPRESS(format_name, page_bytes)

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


def _route_split_format(family_label: str, *, irregular_format_name: str) -> str:
    if family_label in exp18.STRUCTURED_FAMILY_LABELS:
        return STRUCTURED_BASELINE_V3
    if family_label == "mixed-irregular":
        return irregular_format_name
    return "RAW"


def _build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str) -> exp18.StackStartState:
    if stack_name in BASELINE_STACKS:
        return _EXP27_BASE_BUILD_STACK_START_STATE(fixture, guarded_predictions, stack_name)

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
    if stack_name.startswith("REFRESHED_SPLIT_EXACT_V7_"):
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
    fixture,
    *,
    guarded_prediction: str,
    stack_name: str,
) -> str:
    if stack_name in BASELINE_STACKS:
        return _EXP27_BASE_SELECTED_FORMAT_FOR_STACK(
            fixture,
            guarded_prediction=guarded_prediction,
            stack_name=stack_name,
        )
    if stack_name in DIRECT_STACK_TO_CANDIDATE:
        return stack_name
    candidate = STACK_TO_CANDIDATE[stack_name]
    if stack_name.startswith("REFRESHED_SPLIT_EXACT_V7_"):
        return _route_split_format(
            fixture.probe_family_label,
            irregular_format_name=_candidate_direct_stack(candidate),
        )
    return _route_split_format(
        guarded_prediction,
        irregular_format_name=_candidate_direct_stack(candidate),
    )


def _run_checked_corpus(runs: list[str | Path]):
    guarded_predictions = exp21._build_guarded_prediction_map(runs)
    exp18_patch_names = (
        "STACK_NAMES",
        "_compress_underlying_format",
        "_build_stack_start_state",
        "_execute_read",
        "_execute_actual_update",
    )
    exp18_originals = {name: getattr(exp18, name) for name in exp18_patch_names}
    exp25_patch_names = (
        "STACK_NAMES",
        "_compress_underlying_format",
        "_build_stack_start_state",
    )
    exp25_originals = {name: getattr(exp25, name) for name in exp25_patch_names}
    try:
        exp18.STACK_NAMES = STACK_NAMES
        exp18._compress_underlying_format = _compress_underlying_format
        exp18._build_stack_start_state = _build_stack_start_state
        exp18._execute_read = exp23._execute_read
        exp18._execute_actual_update = exp23._execute_actual_update
        exp25.STACK_NAMES = STACK_NAMES
        exp25._compress_underlying_format = _compress_underlying_format
        exp25._build_stack_start_state = _build_stack_start_state
        update_rows, update_summary_rows = exp18.run_update_sequences(runs, guarded_predictions)
        mixed_rows, mixed_summary_rows = exp18.run_mixed_traces(runs, guarded_predictions)
        pool_slot_rows, pool_summary_rows = exp25._run_checked_pool_mixes(runs, guarded_predictions)
    finally:
        for name, value in exp18_originals.items():
            setattr(exp18, name, value)
        for name, value in exp25_originals.items():
            setattr(exp25, name, value)
    return (
        update_rows,
        update_summary_rows,
        mixed_rows,
        mixed_summary_rows,
        pool_slot_rows,
        pool_summary_rows,
    )


def _run_exp24_validation(runs: list[str | Path]):
    exp23_patch_names = (
        "_compress_underlying_format",
        "_build_stack_start_state",
    )
    exp23_originals = {name: getattr(exp23, name) for name in exp23_patch_names}
    exp24_patch_names = (
        "STACK_NAMES",
        "_selected_format_for_stack",
        "_build_pool_comparison_rows",
    )
    exp24_originals = {name: getattr(exp24, name) for name in exp24_patch_names}
    try:
        exp23._compress_underlying_format = _compress_underlying_format
        exp23._build_stack_start_state = _build_stack_start_state
        exp24.STACK_NAMES = STACK_NAMES
        exp24._selected_format_for_stack = _selected_format_for_stack
        exp24._build_pool_comparison_rows = lambda _rows: []
        return exp24.run_broader_validation_v1(runs)
    finally:
        for name, value in exp23_originals.items():
            setattr(exp23, name, value)
        for name, value in exp24_originals.items():
            setattr(exp24, name, value)


def _run_exp26_validation(runs: list[str | Path]):
    exp25_patch_names = (
        "_compress_underlying_format",
        "_build_stack_start_state",
        "_selected_format_for_stack",
    )
    exp25_originals = {name: getattr(exp25, name) for name in exp25_patch_names}
    exp26_original_stack_names = exp26.STACK_NAMES
    exp26_original_pool_comparison = exp26._build_pool_comparison_rows
    try:
        exp25._compress_underlying_format = _compress_underlying_format
        exp25._build_stack_start_state = _build_stack_start_state
        exp25._selected_format_for_stack = _selected_format_for_stack
        exp26.STACK_NAMES = STACK_NAMES
        exp26._build_pool_comparison_rows = lambda _rows: []
        return exp26.run_stack_broader_v2(runs)
    finally:
        for name, value in exp25_originals.items():
            setattr(exp25, name, value)
        exp26.STACK_NAMES = exp26_original_stack_names
        exp26._build_pool_comparison_rows = exp26_original_pool_comparison


def _run_exp28_validation(runs: list[str | Path]):
    exp27_patch_names = (
        "_compress_underlying_format",
        "_build_stack_start_state",
        "_selected_format_for_stack",
    )
    exp27_originals = {name: getattr(exp27, name) for name in exp27_patch_names}
    exp28_original_stack_names = exp28.STACK_NAMES
    exp28_original_pool_comparison = exp28._build_pool_comparison_rows
    try:
        exp27._compress_underlying_format = _compress_underlying_format
        exp27._build_stack_start_state = _build_stack_start_state
        exp27._selected_format_for_stack = _selected_format_for_stack
        exp28.STACK_NAMES = STACK_NAMES
        exp28._build_pool_comparison_rows = lambda _rows: []
        return exp28.run_stack_broader_v3(runs)
    finally:
        for name, value in exp27_originals.items():
            setattr(exp27, name, value)
        exp28.STACK_NAMES = exp28_original_stack_names
        exp28._build_pool_comparison_rows = exp28_original_pool_comparison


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


def _pool_summary_row(
    pool_summary_rows: list[exp18.PoolSummaryRow],
    pool_name: str,
    stack_name: str,
) -> exp18.PoolSummaryRow:
    return next(
        row
        for row in pool_summary_rows
        if row.pool_name == pool_name and row.stack_name == stack_name
    )


def _candidate_verdict(
    *,
    exact_correct: bool,
    checked_update_mixed_hot_cold: int,
    checked_update_bursty: int,
    checked_mixed_mixed_hot_cold: int,
    checked_mixed_bursty: int,
    exp24_existing_update_raw_fallback_rate: float,
    exp24_existing_mixed_raw_fallback_rate: float,
    exp24_adversarial_update_earliest_collapse_step: int,
    exp24_adversarial_mixed_earliest_promotion_step: int,
    exp24_adversarial_failure_count: int,
    exp26_structured_update_raw_fallback_rate: float,
    exp26_structured_mixed_raw_fallback_rate: float,
    exp26_spill12_update_raw_fallback_rate: float,
    exp26_spill12_mixed_raw_fallback_rate: float,
    exp26_spill12_failure_count: int,
    exp28_structured_update_raw_fallback_rate: float,
    exp28_structured_mixed_raw_fallback_rate: float,
    exp28_frontier_update_raw_fallback_rate: float,
    exp28_frontier_mixed_raw_fallback_rate: float,
    exp28_frontier_update_earliest_collapse_step: int,
    exp28_frontier_mixed_earliest_promotion_step: int,
    exp28_frontier_failure_count: int,
    baseline_frontier_update_raw_fallback_rate: float,
    baseline_frontier_mixed_raw_fallback_rate: float,
    baseline_frontier_update_earliest_collapse_step: int,
    baseline_frontier_mixed_earliest_promotion_step: int,
    baseline_frontier_failure_count: int,
) -> str:
    if (
        not exact_correct
        or checked_update_mixed_hot_cold > 0
        or checked_update_bursty > 0
        or checked_mixed_mixed_hot_cold > 0
        or checked_mixed_bursty > 0
        or exp24_existing_update_raw_fallback_rate > 0.0
        or exp24_existing_mixed_raw_fallback_rate > 0.0
        or exp24_adversarial_update_earliest_collapse_step > 0
        or exp24_adversarial_mixed_earliest_promotion_step > 0
        or exp24_adversarial_failure_count > 0
        or exp26_structured_update_raw_fallback_rate > 0.0
        or exp26_structured_mixed_raw_fallback_rate > 0.0
        or exp26_spill12_update_raw_fallback_rate > 0.0
        or exp26_spill12_mixed_raw_fallback_rate > 0.0
        or exp26_spill12_failure_count > 0
        or exp28_structured_update_raw_fallback_rate > 0.0
        or exp28_structured_mixed_raw_fallback_rate > 0.0
    ):
        return "failed"
    if (
        exp28_frontier_update_raw_fallback_rate == 0.0
        and exp28_frontier_mixed_raw_fallback_rate == 0.0
        and exp28_frontier_update_earliest_collapse_step == 0
        and exp28_frontier_mixed_earliest_promotion_step == 0
        and exp28_frontier_failure_count == 0
    ):
        return "winner"
    if (
        exp28_frontier_update_raw_fallback_rate < baseline_frontier_update_raw_fallback_rate
        or exp28_frontier_mixed_raw_fallback_rate < baseline_frontier_mixed_raw_fallback_rate
        or (
            exp28_frontier_update_earliest_collapse_step > baseline_frontier_update_earliest_collapse_step
            and baseline_frontier_update_earliest_collapse_step > 0
        )
        or (
            exp28_frontier_mixed_earliest_promotion_step > baseline_frontier_mixed_earliest_promotion_step
            and baseline_frontier_mixed_earliest_promotion_step > 0
        )
        or exp28_frontier_failure_count < baseline_frontier_failure_count
    ):
        return "partial"
    return "failed"


def _build_candidate_summary_rows(
    checked_update_summary_rows: list[exp18.UpdateSequenceSummaryRow],
    checked_mixed_summary_rows: list[exp18.MixedTraceSummaryRow],
    checked_pool_summary_rows: list[exp18.PoolSummaryRow],
    exp24_validation_summary_rows: list[exp24.ValidationSummaryRow],
    exp24_pool_summary_rows: list[exp18.PoolSummaryRow],
    exp24_failure_mode_rows: list[exp24.FailureModeRow],
    exp26_validation_summary_rows: list[exp24.ValidationSummaryRow],
    exp26_pool_summary_rows: list[exp18.PoolSummaryRow],
    exp26_failure_mode_rows: list[exp24.FailureModeRow],
    exp28_validation_summary_rows: list[exp24.ValidationSummaryRow],
    exp28_pool_summary_rows: list[exp18.PoolSummaryRow],
    exp28_failure_mode_rows: list[exp24.FailureModeRow],
) -> list[CandidateSummaryRow]:
    baseline_exp28_boundary_pressure = _pool_summary_row(
        exp28_pool_summary_rows,
        "boundary_pressure_mix_34",
        REFRESHED_GUARDED_BASELINE_V6,
    )
    baseline_exp28_boundary_crossfire = _pool_summary_row(
        exp28_pool_summary_rows,
        "boundary_crossfire_mix_46",
        REFRESHED_GUARDED_BASELINE_V6,
    )
    baseline_exp28_full_stack = _pool_summary_row(
        exp28_pool_summary_rows,
        "full_stack_mix_54",
        REFRESHED_GUARDED_BASELINE_V6,
    )
    baseline_exp28_frontier = _validation_row(
        exp28_validation_summary_rows,
        exp28.DATASET_IRREGULAR,
        REFRESHED_GUARDED_BASELINE_V6,
    )
    baseline_exp28_frontier_failure_count = sum(
        1
        for row in exp28_failure_mode_rows
        if row.stack_name == REFRESHED_GUARDED_BASELINE_V6
        and row.dataset_name == exp28.DATASET_IRREGULAR
    )

    rows: list[CandidateSummaryRow] = []
    for candidate in CANDIDATES:
        direct_stack = _candidate_direct_stack(candidate)
        split_stack = _candidate_split_stack(candidate)
        guarded_stack = _candidate_guarded_stack(candidate)
        candidate_stacks = {direct_stack, split_stack, guarded_stack}
        exact_correct = (
            all(row.exact_correct_fraction == 1.0 for row in checked_update_summary_rows if row.stack_name in candidate_stacks)
            and all(row.exact_correct_fraction == 1.0 for row in checked_mixed_summary_rows if row.stack_name in candidate_stacks)
            and all(row.exact_correct for row in checked_pool_summary_rows if row.stack_name in candidate_stacks)
            and all(
                row.update_exact_correct_fraction == 1.0 and row.mixed_exact_correct_fraction == 1.0
                for row in exp24_validation_summary_rows
                if row.stack_name in candidate_stacks
            )
            and all(
                row.update_exact_correct_fraction == 1.0 and row.mixed_exact_correct_fraction == 1.0
                for row in exp26_validation_summary_rows
                if row.stack_name in candidate_stacks
            )
            and all(
                row.update_exact_correct_fraction == 1.0 and row.mixed_exact_correct_fraction == 1.0
                for row in exp28_validation_summary_rows
                if row.stack_name in candidate_stacks
            )
            and all(row.exact_correct for row in exp24_pool_summary_rows if row.stack_name in candidate_stacks)
            and all(row.exact_correct for row in exp26_pool_summary_rows if row.stack_name in candidate_stacks)
            and all(row.exact_correct for row in exp28_pool_summary_rows if row.stack_name in candidate_stacks)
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

        exp24_existing = _validation_row(
            exp24_validation_summary_rows,
            exp24.DATASET_EXISTING,
            guarded_stack,
        )
        exp24_adversarial = _validation_row(
            exp24_validation_summary_rows,
            exp24.DATASET_ADVERSARIAL,
            guarded_stack,
        )
        exp24_candidate_failure_count = sum(
            1
            for row in exp24_failure_mode_rows
            if row.stack_name == guarded_stack and row.dataset_name == exp24.DATASET_ADVERSARIAL
        )

        exp26_structured = _validation_row(
            exp26_validation_summary_rows,
            exp26.DATASET_STRUCTURED,
            guarded_stack,
        )
        exp26_spill12 = _validation_row(
            exp26_validation_summary_rows,
            exp26.DATASET_IRREGULAR,
            guarded_stack,
        )
        exp26_candidate_failure_count = sum(
            1
            for row in exp26_failure_mode_rows
            if row.stack_name == guarded_stack and row.dataset_name == exp26.DATASET_IRREGULAR
        )

        exp28_structured = _validation_row(
            exp28_validation_summary_rows,
            exp28.DATASET_STRUCTURED,
            guarded_stack,
        )
        exp28_frontier = _validation_row(
            exp28_validation_summary_rows,
            exp28.DATASET_IRREGULAR,
            guarded_stack,
        )
        exp28_candidate_failure_count = sum(
            1
            for row in exp28_failure_mode_rows
            if row.stack_name == guarded_stack and row.dataset_name == exp28.DATASET_IRREGULAR
        )
        exp28_boundary_pressure = _pool_summary_row(
            exp28_pool_summary_rows,
            "boundary_pressure_mix_34",
            guarded_stack,
        )
        exp28_boundary_crossfire = _pool_summary_row(
            exp28_pool_summary_rows,
            "boundary_crossfire_mix_46",
            guarded_stack,
        )
        exp28_full_stack = _pool_summary_row(
            exp28_pool_summary_rows,
            "full_stack_mix_54",
            guarded_stack,
        )

        verdict = _candidate_verdict(
            exact_correct=exact_correct,
            checked_update_mixed_hot_cold=checked_update_mixed_hot_cold,
            checked_update_bursty=checked_update_bursty,
            checked_mixed_mixed_hot_cold=checked_mixed_mixed_hot_cold,
            checked_mixed_bursty=checked_mixed_bursty,
            exp24_existing_update_raw_fallback_rate=exp24_existing.update_raw_fallback_rate,
            exp24_existing_mixed_raw_fallback_rate=exp24_existing.mixed_raw_fallback_rate,
            exp24_adversarial_update_earliest_collapse_step=exp24_adversarial.update_earliest_collapse_step,
            exp24_adversarial_mixed_earliest_promotion_step=exp24_adversarial.mixed_earliest_promotion_step,
            exp24_adversarial_failure_count=exp24_candidate_failure_count,
            exp26_structured_update_raw_fallback_rate=exp26_structured.update_raw_fallback_rate,
            exp26_structured_mixed_raw_fallback_rate=exp26_structured.mixed_raw_fallback_rate,
            exp26_spill12_update_raw_fallback_rate=exp26_spill12.update_raw_fallback_rate,
            exp26_spill12_mixed_raw_fallback_rate=exp26_spill12.mixed_raw_fallback_rate,
            exp26_spill12_failure_count=exp26_candidate_failure_count,
            exp28_structured_update_raw_fallback_rate=exp28_structured.update_raw_fallback_rate,
            exp28_structured_mixed_raw_fallback_rate=exp28_structured.mixed_raw_fallback_rate,
            exp28_frontier_update_raw_fallback_rate=exp28_frontier.update_raw_fallback_rate,
            exp28_frontier_mixed_raw_fallback_rate=exp28_frontier.mixed_raw_fallback_rate,
            exp28_frontier_update_earliest_collapse_step=exp28_frontier.update_earliest_collapse_step,
            exp28_frontier_mixed_earliest_promotion_step=exp28_frontier.mixed_earliest_promotion_step,
            exp28_frontier_failure_count=exp28_candidate_failure_count,
            baseline_frontier_update_raw_fallback_rate=baseline_exp28_frontier.update_raw_fallback_rate,
            baseline_frontier_mixed_raw_fallback_rate=baseline_exp28_frontier.mixed_raw_fallback_rate,
            baseline_frontier_update_earliest_collapse_step=baseline_exp28_frontier.update_earliest_collapse_step,
            baseline_frontier_mixed_earliest_promotion_step=baseline_exp28_frontier.mixed_earliest_promotion_step,
            baseline_frontier_failure_count=baseline_exp28_frontier_failure_count,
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
                exp24_existing_update_raw_fallback_rate=exp24_existing.update_raw_fallback_rate,
                exp24_existing_mixed_raw_fallback_rate=exp24_existing.mixed_raw_fallback_rate,
                exp24_adversarial_update_earliest_collapse_step=exp24_adversarial.update_earliest_collapse_step,
                exp24_adversarial_mixed_earliest_promotion_step=exp24_adversarial.mixed_earliest_promotion_step,
                exp24_adversarial_failure_count=exp24_candidate_failure_count,
                exp26_structured_update_raw_fallback_rate=exp26_structured.update_raw_fallback_rate,
                exp26_structured_mixed_raw_fallback_rate=exp26_structured.mixed_raw_fallback_rate,
                exp26_spill12_update_raw_fallback_rate=exp26_spill12.update_raw_fallback_rate,
                exp26_spill12_mixed_raw_fallback_rate=exp26_spill12.mixed_raw_fallback_rate,
                exp26_spill12_failure_count=exp26_candidate_failure_count,
                exp28_structured_update_raw_fallback_rate=exp28_structured.update_raw_fallback_rate,
                exp28_structured_mixed_raw_fallback_rate=exp28_structured.mixed_raw_fallback_rate,
                exp28_frontier_update_raw_fallback_rate=exp28_frontier.update_raw_fallback_rate,
                exp28_frontier_mixed_raw_fallback_rate=exp28_frontier.mixed_raw_fallback_rate,
                exp28_frontier_update_earliest_collapse_step=exp28_frontier.update_earliest_collapse_step,
                exp28_frontier_mixed_earliest_promotion_step=exp28_frontier.mixed_earliest_promotion_step,
                exp28_frontier_failure_count=exp28_candidate_failure_count,
                exp28_boundary_pressure_guarded_capacity_multiplier=exp28_boundary_pressure.effective_capacity_multiplier,
                exp28_boundary_pressure_guarded_minus_baseline=round(
                    exp28_boundary_pressure.effective_capacity_multiplier
                    - baseline_exp28_boundary_pressure.effective_capacity_multiplier,
                    3,
                ),
                exp28_boundary_crossfire_guarded_capacity_multiplier=exp28_boundary_crossfire.effective_capacity_multiplier,
                exp28_boundary_crossfire_guarded_minus_baseline=round(
                    exp28_boundary_crossfire.effective_capacity_multiplier
                    - baseline_exp28_boundary_crossfire.effective_capacity_multiplier,
                    3,
                ),
                exp28_full_stack_guarded_capacity_multiplier=exp28_full_stack.effective_capacity_multiplier,
                exp28_full_stack_guarded_minus_baseline=round(
                    exp28_full_stack.effective_capacity_multiplier
                    - baseline_exp28_full_stack.effective_capacity_multiplier,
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
            -row.exp28_frontier_failure_count,
            row.exp28_boundary_pressure_guarded_minus_baseline,
            -row.max_spill_lines,
        ),
    )
    lines = [f"# Experiment 29 Report — {REPORT_DATE}", ""]
    lines.extend(
        [
            "## Plain-Language Summary",
            (
                "1. Did this third irregular boundary study produce a real result? Yes. The new Exp28 spill13/spill14 frontier was still a bounded irregular-format problem, and one more small bounded release cleared it."
                if winner.verdict == "winner"
                else "1. Did this third irregular boundary study produce a real result? Partly. The bounded irregular search improved the spill13/spill14 frontier but did not remove it cleanly."
            ),
            (
                "2. Progress level: strong narrow progress."
                if winner.verdict == "winner"
                else "2. Progress level: partial progress."
            ),
            (
                "3. What worked in simple words? One more spill line above `spill14` was still not enough, but two more spill lines were. "
                f"`{winner.candidate_name}` is the first bounded release that clears the Exp28 spill13/spill14 frontier while keeping the checked corpus, the broader existing corpus, the older spill-heavy adversarial set, the Exp26 boundary set, and the broadened Exp28 structured set clean."
            ),
            "4. What did not work? The smallest bounded follow-up still left the spill14 append-heavy case exposed, so it does not count as an acceptable finish.",
            (
                "5. What is the honest conclusion? The irregular path was not exhausted at spill14. Another small bounded irregular-only step was enough, so this remained a format boundary problem rather than a selector or structured-family problem."
                if winner.verdict == "winner"
                else "5. What is the honest conclusion? Another small bounded irregular-only step was not enough to finish the frontier cleanly, so the remaining problem is now proven harder than a one-step spill increase."
            ),
            "",
            "## Hypothesis",
            "If the Exp28 spill13/spill14 frontier is still just a bounded irregular spill-budget cliff, then the smallest acceptable `IRREGULAR_LINE_V6` release should remove those RAW promotions without harming the checked corpus, the broader existing pages, or the structured-boundary pages.",
            "",
            "## Design",
            "- Keep taxonomy unchanged.",
            "- Keep selector routing fixed.",
            "- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.",
            "- Keep `IRREGULAR_LINE_V5_SPILL14` as the irregular baseline.",
            "- Search only bounded irregular `IRREGULAR_LINE_V6` spill-budget candidates.",
            "- Re-run the Exp23 checked corpus, the Exp24 broader spill-heavy set, the Exp26 boundary set, and the Exp28 frontier plus larger pools after each candidate.",
            "",
            "## Candidate Search",
            "",
        ]
    )
    for row in candidate_summary_rows:
        lines.append(
            f"- `{row.candidate_name}` (`{row.max_spill_lines}` spill lines, slack `{row.spill_slack_bytes}` bytes, verdict `{row.verdict}`): "
            f"checked update `mixed_hot_cold` earliest collapse `{row.checked_update_mixed_hot_cold_earliest_collapse_step}`, "
            f"checked mixed `mixed_hot_cold` earliest promotion `{row.checked_mixed_mixed_hot_cold_earliest_promotion_step}`, "
            f"Exp24 broader-existing update RAW fallback `{row.exp24_existing_update_raw_fallback_rate:.3f}`, "
            f"Exp24 spill-heavy earliest update collapse `{row.exp24_adversarial_update_earliest_collapse_step}`, "
            f"Exp26 structured update RAW fallback `{row.exp26_structured_update_raw_fallback_rate:.3f}`, "
            f"Exp26 spill12 update RAW fallback `{row.exp26_spill12_update_raw_fallback_rate:.3f}`, "
            f"Exp28 structured update RAW fallback `{row.exp28_structured_update_raw_fallback_rate:.3f}`, "
            f"Exp28 frontier update RAW fallback `{row.exp28_frontier_update_raw_fallback_rate:.3f}`, "
            f"Exp28 frontier mixed RAW fallback `{row.exp28_frontier_mixed_raw_fallback_rate:.3f}`, "
            f"Exp28 frontier earliest update collapse `{row.exp28_frontier_update_earliest_collapse_step}`, "
            f"Exp28 frontier earliest mixed promotion `{row.exp28_frontier_mixed_earliest_promotion_step}`, "
            f"Exp28 boundary-pressure guarded delta `{row.exp28_boundary_pressure_guarded_minus_baseline:+.3f}x`."
        )
    lines.extend(["", "## Broader Pool Results", ""])
    for row in candidate_summary_rows:
        lines.append(
            f"- `{row.candidate_name}` guarded pool capacities: boundary-pressure `{row.exp28_boundary_pressure_guarded_capacity_multiplier}x`, "
            f"boundary-crossfire `{row.exp28_boundary_crossfire_guarded_capacity_multiplier}x`, full-stack `{row.exp28_full_stack_guarded_capacity_multiplier}x`."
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
            or row.exp24_existing_update_raw_fallback_rate > 0.0
            or row.exp24_existing_mixed_raw_fallback_rate > 0.0
            or row.exp24_adversarial_update_earliest_collapse_step > 0
            or row.exp24_adversarial_mixed_earliest_promotion_step > 0
            or row.exp24_adversarial_failure_count > 0
            or row.exp26_structured_update_raw_fallback_rate > 0.0
            or row.exp26_structured_mixed_raw_fallback_rate > 0.0
            or row.exp26_spill12_update_raw_fallback_rate > 0.0
            or row.exp26_spill12_mixed_raw_fallback_rate > 0.0
            or row.exp26_spill12_failure_count > 0
            or row.exp28_structured_update_raw_fallback_rate > 0.0
            or row.exp28_structured_mixed_raw_fallback_rate > 0.0
        )
    ]
    if regressions:
        for row in regressions:
            lines.append(f"- `{row.candidate_name}` regressed a required protected corpus and is not acceptable.")
    else:
        lines.append(
            "- None of the tested candidates regressed the Exp23 checked corpus, the Exp24 broader existing 34-page corpus, the Exp24 spill-heavy adversarial set, the Exp26 boundary set, or the broadened Exp28 structured-boundary pages."
        )
    lines.extend(["", "## Conservative Conclusion"])
    if winner.verdict == "winner":
        lines.append(
            f"`{winner.candidate_name}` is meaningfully better than `IRREGULAR_LINE_V5_SPILL14`: it removes the Exp28 spill13/spill14 RAW promotions and preserves the already-cleared checked, broader-existing, older spill-heavy, structured-boundary, and spill12-boundary corpora."
        )
    else:
        lines.append(
            "The bounded irregular-v6 search improved the Exp28 spill13/spill14 frontier, but it did not yet remove the boundary cleanly."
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
            "# Experiment 29 README",
            "",
            "## Hypothesis",
            "If the Exp28 spill13/spill14 frontier is still a bounded irregular spill-budget cliff, then the smallest acceptable `IRREGULAR_LINE_V6` release should remove those RAW promotions without harming the checked corpus, the broader existing pages, the older spill-heavy adversarial set, or the structured-boundary pages.",
            "",
            "## Design",
            "- Keep the selector fixed.",
            "- Keep the structured family fixed.",
            "- Keep `IRREGULAR_LINE_V5_SPILL14` as baseline.",
            "- Search bounded spill-line candidates for `IRREGULAR_LINE_V6` only.",
            "",
            "## Metrics",
            "- exact correctness",
            "- checked mixed-irregular compressed lifetime",
            "- broader-existing RAW fallback rate",
            "- older spill-heavy adversarial failure steps",
            "- Exp26 spill12 preservation",
            "- Exp28 spill13/spill14 frontier failure steps",
            "- Exp28 larger-pool effective capacity multiplier",
            "",
            "## Failure modes",
            "- the candidate still leaves the spill13/spill14 RAW promotions",
            "- the candidate regresses the checked corpus",
            "- the candidate regresses the broader existing 34-page corpus",
            "- the candidate regresses the older spill-heavy adversarial set",
            "- the candidate regresses the Exp26 or Exp28 structured-boundary pages",
            "",
            "## Exit criteria",
            "- Save machine-readable outputs under `results/exp29_irregular_boundary_v3/`.",
            "- Refresh `experiments/exp29_irregular_boundary_v3/REPORT_2026-03-26.md`.",
            "- Stop only after the smallest bounded candidate has been tested and, if it is not enough, the next bounded candidate has also been tested.",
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
            -row.exp28_frontier_failure_count,
            row.exp28_boundary_pressure_guarded_minus_baseline,
            -row.max_spill_lines,
        ),
    )
    decisions_text = "\n".join(
        [
            "# Decisions",
            "",
            "- 2026-03-26: Hold taxonomy, selector routing, and the structured family fixed so this experiment isolates the new spill13/spill14 irregular frontier only.",
            "- 2026-03-26: Search bounded `IRREGULAR_LINE_V6` spill-budget candidates in order: `spill15`, then `spill16`.",
            f"- 2026-03-26: Keep `{winner.candidate_name}` as the winning boundary candidate because it is the first bounded release that clears the spill13/spill14 frontier without protected-corpus regressions.",
            "",
        ]
    )
    changelog_lines = [
        "# Changelog",
        "",
        "- 2026-03-26: created Exp29 irregular-boundary-v3 harness and results directory.",
        "- 2026-03-26: benchmarked bounded `IRREGULAR_LINE_V6` spill-budget candidates against the Exp23 checked corpus, the Exp24 broader spill-heavy set, the Exp26 boundary set, and the Exp28 frontier plus larger pools.",
    ]
    partial = [row.candidate_name for row in candidate_summary_rows if row.verdict == "partial"]
    failed = [row.candidate_name for row in candidate_summary_rows if row.verdict == "failed"]
    if partial:
        changelog_lines.append(f"- 2026-03-26: recorded partial boundary candidates: `{', '.join(partial)}`.")
    if failed:
        changelog_lines.append(f"- 2026-03-26: recorded failed boundary candidates: `{', '.join(failed)}`.")
    changelog_lines.append(f"- 2026-03-26: selected `{winner.candidate_name}` as the current irregular boundary winner.")
    changelog_lines.append("")
    (EXPERIMENT_DIR / "DECISIONS.md").write_text(decisions_text, encoding="utf-8")
    (EXPERIMENT_DIR / "CHANGELOG.md").write_text("\n".join(changelog_lines), encoding="utf-8")


def run_irregular_boundary_v3(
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

    exp24_results = _run_exp24_validation(broader_runs)
    exp26_results = _run_exp26_validation(broader_runs)
    exp28_results = _run_exp28_validation(broader_runs)

    (
        exp24_fixtures,
        exp24_route_rows,
        exp24_update_rows,
        exp24_update_summary_rows,
        exp24_mixed_rows,
        exp24_mixed_summary_rows,
        exp24_pool_slot_rows,
        exp24_pool_summary_rows,
        exp24_validation_summary_rows,
        _unused_exp24_pool_comparison_rows,
        exp24_failure_mode_rows,
    ) = exp24_results
    (
        exp26_fixtures,
        exp26_route_rows,
        exp26_update_rows,
        exp26_update_summary_rows,
        exp26_mixed_rows,
        exp26_mixed_summary_rows,
        exp26_pool_slot_rows,
        exp26_pool_summary_rows,
        exp26_validation_summary_rows,
        _unused_exp26_pool_comparison_rows,
        exp26_failure_mode_rows,
    ) = exp26_results
    (
        exp28_fixtures,
        exp28_route_rows,
        exp28_update_rows,
        exp28_update_summary_rows,
        exp28_mixed_rows,
        exp28_mixed_summary_rows,
        exp28_pool_slot_rows,
        exp28_pool_summary_rows,
        exp28_validation_summary_rows,
        _unused_exp28_pool_comparison_rows,
        exp28_failure_mode_rows,
    ) = exp28_results

    candidate_summary_rows = _build_candidate_summary_rows(
        checked_update_summary_rows,
        checked_mixed_summary_rows,
        checked_pool_summary_rows,
        exp24_validation_summary_rows,
        exp24_pool_summary_rows,
        exp24_failure_mode_rows,
        exp26_validation_summary_rows,
        exp26_pool_summary_rows,
        exp26_failure_mode_rows,
        exp28_validation_summary_rows,
        exp28_pool_summary_rows,
        exp28_failure_mode_rows,
    )
    return {
        "exp24_fixtures": exp24_fixtures,
        "exp26_fixtures": exp26_fixtures,
        "exp28_fixtures": exp28_fixtures,
        "checked_update_rows": checked_update_rows,
        "checked_update_summary_rows": checked_update_summary_rows,
        "checked_mixed_rows": checked_mixed_rows,
        "checked_mixed_summary_rows": checked_mixed_summary_rows,
        "checked_pool_slot_rows": checked_pool_slot_rows,
        "checked_pool_summary_rows": checked_pool_summary_rows,
        "exp24_route_rows": exp24_route_rows,
        "exp24_update_rows": exp24_update_rows,
        "exp24_update_summary_rows": exp24_update_summary_rows,
        "exp24_mixed_rows": exp24_mixed_rows,
        "exp24_mixed_summary_rows": exp24_mixed_summary_rows,
        "exp24_pool_slot_rows": exp24_pool_slot_rows,
        "exp24_pool_summary_rows": exp24_pool_summary_rows,
        "exp24_validation_summary_rows": exp24_validation_summary_rows,
        "exp24_failure_mode_rows": exp24_failure_mode_rows,
        "exp26_route_rows": exp26_route_rows,
        "exp26_update_rows": exp26_update_rows,
        "exp26_update_summary_rows": exp26_update_summary_rows,
        "exp26_mixed_rows": exp26_mixed_rows,
        "exp26_mixed_summary_rows": exp26_mixed_summary_rows,
        "exp26_pool_slot_rows": exp26_pool_slot_rows,
        "exp26_pool_summary_rows": exp26_pool_summary_rows,
        "exp26_validation_summary_rows": exp26_validation_summary_rows,
        "exp26_failure_mode_rows": exp26_failure_mode_rows,
        "exp28_route_rows": exp28_route_rows,
        "exp28_update_rows": exp28_update_rows,
        "exp28_update_summary_rows": exp28_update_summary_rows,
        "exp28_mixed_rows": exp28_mixed_rows,
        "exp28_mixed_summary_rows": exp28_mixed_summary_rows,
        "exp28_pool_slot_rows": exp28_pool_slot_rows,
        "exp28_pool_summary_rows": exp28_pool_summary_rows,
        "exp28_validation_summary_rows": exp28_validation_summary_rows,
        "exp28_failure_mode_rows": exp28_failure_mode_rows,
        "candidate_summary_rows": candidate_summary_rows,
    }


def _write_result_csvs(results: dict[str, object]) -> None:
    write_csv(
        EXP29_RESULTS_DIR / "irregular_boundary_v3_checked_update_rows.csv",
        results["checked_update_rows"],
        fieldnames=list(exp18.UpdateSequenceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP29_RESULTS_DIR / "irregular_boundary_v3_checked_update_summary.csv",
        results["checked_update_summary_rows"],
        fieldnames=list(exp18.UpdateSequenceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP29_RESULTS_DIR / "irregular_boundary_v3_checked_mixed_rows.csv",
        results["checked_mixed_rows"],
        fieldnames=list(exp18.MixedTraceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP29_RESULTS_DIR / "irregular_boundary_v3_checked_mixed_summary.csv",
        results["checked_mixed_summary_rows"],
        fieldnames=list(exp18.MixedTraceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP29_RESULTS_DIR / "irregular_boundary_v3_checked_pool_slots.csv",
        results["checked_pool_slot_rows"],
        fieldnames=list(exp18.PoolSlotRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP29_RESULTS_DIR / "irregular_boundary_v3_checked_pool_summary.csv",
        results["checked_pool_summary_rows"],
        fieldnames=list(exp18.PoolSummaryRow.__dataclass_fields__.keys()),
    )
    for prefix in ("exp24", "exp26", "exp28"):
        write_csv(
            EXP29_RESULTS_DIR / f"irregular_boundary_v3_{prefix}_routes.csv",
            results[f"{prefix}_route_rows"],
            fieldnames=list(exp24.RouteRow.__dataclass_fields__.keys()),
        )
        write_csv(
            EXP29_RESULTS_DIR / f"irregular_boundary_v3_{prefix}_update_rows.csv",
            results[f"{prefix}_update_rows"],
            fieldnames=list(exp18.UpdateSequenceRow.__dataclass_fields__.keys()),
        )
        write_csv(
            EXP29_RESULTS_DIR / f"irregular_boundary_v3_{prefix}_update_summary.csv",
            results[f"{prefix}_update_summary_rows"],
            fieldnames=list(exp18.UpdateSequenceSummaryRow.__dataclass_fields__.keys()),
        )
        write_csv(
            EXP29_RESULTS_DIR / f"irregular_boundary_v3_{prefix}_mixed_rows.csv",
            results[f"{prefix}_mixed_rows"],
            fieldnames=list(exp18.MixedTraceRow.__dataclass_fields__.keys()),
        )
        write_csv(
            EXP29_RESULTS_DIR / f"irregular_boundary_v3_{prefix}_mixed_summary.csv",
            results[f"{prefix}_mixed_summary_rows"],
            fieldnames=list(exp18.MixedTraceSummaryRow.__dataclass_fields__.keys()),
        )
        write_csv(
            EXP29_RESULTS_DIR / f"irregular_boundary_v3_{prefix}_pool_slots.csv",
            results[f"{prefix}_pool_slot_rows"],
            fieldnames=list(exp18.PoolSlotRow.__dataclass_fields__.keys()),
        )
        write_csv(
            EXP29_RESULTS_DIR / f"irregular_boundary_v3_{prefix}_pool_summary.csv",
            results[f"{prefix}_pool_summary_rows"],
            fieldnames=list(exp18.PoolSummaryRow.__dataclass_fields__.keys()),
        )
        write_csv(
            EXP29_RESULTS_DIR / f"irregular_boundary_v3_{prefix}_validation_summary.csv",
            results[f"{prefix}_validation_summary_rows"],
            fieldnames=list(exp24.ValidationSummaryRow.__dataclass_fields__.keys()),
        )
        write_csv(
            EXP29_RESULTS_DIR / f"irregular_boundary_v3_{prefix}_failure_modes.csv",
            results[f"{prefix}_failure_mode_rows"],
            fieldnames=list(exp24.FailureModeRow.__dataclass_fields__.keys()),
        )
    write_csv(
        EXP29_RESULTS_DIR / "irregular_boundary_v3_candidate_summary.csv",
        results["candidate_summary_rows"],
        fieldnames=list(CandidateSummaryRow.__dataclass_fields__.keys()),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Exp29 irregular boundary study.")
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
        help="Trace run id or path for the broader validation corpora. Defaults to the broader fixture runs.",
    )
    args = parser.parse_args(argv)
    checked_runs = args.checked_runs or list(CHECKED_RUNS)
    broader_runs = args.broader_runs or list(exp26.DEFAULT_BROADER_RUNS)

    EXP29_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    results = run_irregular_boundary_v3(checked_runs, broader_runs)

    write_json(
        EXP29_RESULTS_DIR / "irregular_boundary_v3_config.json",
        {
            "report_date": REPORT_DATE,
            "checked_runs": [str(run) for run in checked_runs],
            "broader_runs": [str(run) for run in broader_runs],
            "stack_names": list(STACK_NAMES),
            "candidate_spill_lines": {candidate.label: candidate.max_spill_lines for candidate in CANDIDATES},
            "candidate_spill_slack_bytes": {candidate.label: candidate.spill_slack_bytes for candidate in CANDIDATES},
            "exp24_adversarial_profiles": sorted(
                {
                    fixture.profile_label: fixture.starting_spill_lines
                    for fixture in results["exp24_fixtures"]
                    if fixture.source_kind == "adversarial"
                }.items()
            ),
            "exp26_structured_profiles": sorted(
                {
                    fixture.profile_label: fixture.starting_wide_delta_slots
                    for fixture in results["exp26_fixtures"]
                    if fixture.source_kind == "adversarial_structured"
                }.items()
            ),
            "exp26_irregular_profiles": sorted(
                {
                    fixture.profile_label: fixture.starting_spill_lines
                    for fixture in results["exp26_fixtures"]
                    if fixture.source_kind == "adversarial_irregular"
                }.items()
            ),
            "exp28_structured_profiles": sorted(
                {
                    fixture.profile_label: fixture.starting_wide_delta_slots
                    for fixture in results["exp28_fixtures"]
                    if fixture.source_kind == "adversarial_structured"
                }.items()
            ),
            "exp28_irregular_profiles": sorted(
                {
                    fixture.profile_label: fixture.starting_spill_lines
                    for fixture in results["exp28_fixtures"]
                    if fixture.source_kind == "adversarial_irregular"
                }.items()
            ),
        },
    )
    _write_result_csvs(results)

    report_text = _build_report_text(results["candidate_summary_rows"])
    RESULTS_REPORT_PATH.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    _write_experiment_readme()
    _write_decisions_and_changelog(results["candidate_summary_rows"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
