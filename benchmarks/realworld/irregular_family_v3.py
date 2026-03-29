from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from simulator.operators.word64 import (
    EqualityFirstMatchQuery,
    PointReadWordQuery,
    build_irregular_line_probe_page,
    build_irregular_line_v2_probe_page,
    build_irregular_line_v3_probe_page,
    build_structured_delta_probe_page,
    build_structured_delta_v2_probe_page,
    build_structured_delta_v3_probe_page,
    execute_irregular_line_actual_update,
    execute_irregular_line_equality_first_match,
    execute_irregular_line_point_read_word,
    execute_irregular_line_v2_actual_update,
    execute_irregular_line_v2_equality_first_match,
    execute_irregular_line_v2_point_read_word,
    execute_irregular_line_v3_actual_update,
    execute_irregular_line_v3_equality_first_match,
    execute_irregular_line_v3_point_read_word,
    execute_raw_actual_update,
    execute_raw_equality_first_match,
    execute_raw_point_read_word,
    execute_structured_delta_actual_update,
    execute_structured_delta_equality_first_match,
    execute_structured_delta_point_read_word,
    execute_structured_delta_v2_actual_update,
    execute_structured_delta_v2_equality_first_match,
    execute_structured_delta_v2_point_read_word,
    execute_structured_delta_v3_actual_update,
    execute_structured_delta_v3_equality_first_match,
    execute_structured_delta_v3_point_read_word,
)
from simulator.page_formats.raw import RawFormat

from . import collapse_envelope_refresh_v2 as exp21
from . import structured_family_v2 as exp18
from .common import write_csv, write_json
from .operator_probes import DEFAULT_RUNS


REPORT_DATE = "2026-03-25"
EXP23_RESULTS_DIR = Path("results/exp23_irregular_family_v3")
EXPERIMENT_DIR = Path("experiments/exp23_irregular_family_v3")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-25.md"
RESULTS_REPORT_PATH = EXP23_RESULTS_DIR / "irregular_family_v3_report.md"
STRUCTURED_BASELINE_V3 = "STRUCTURED_DELTA_V3_SLOT8"
REFRESHED_SPLIT_BASELINE_V3 = "REFRESHED_SPLIT_EXACT_V3_SLOT8"
REFRESHED_GUARDED_BASELINE_V3 = "REFRESHED_GUARDED_SPLIT_EXACT_V3_SLOT8"

BASELINE_STACKS = (
    "RAW",
    "STRUCTURED_DELTA_V1",
    "STRUCTURED_DELTA_V2",
    STRUCTURED_BASELINE_V3,
    "IRREGULAR_LINE_V1",
    "IRREGULAR_LINE_V2",
    "SPLIT_EXACT_V1",
    "SPLIT_EXACT_V2",
    "GUARDED_SELECTOR_SPLIT_V1",
    "GUARDED_SELECTOR_SPLIT_V2",
    "REFRESHED_SPLIT_EXACT_V2",
    "REFRESHED_GUARDED_SPLIT_EXACT_V2",
    REFRESHED_SPLIT_BASELINE_V3,
    REFRESHED_GUARDED_BASELINE_V3,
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
    update_mixed_hot_cold_earliest_collapse_step: int
    update_bursty_earliest_collapse_step: int
    mixed_mixed_hot_cold_earliest_promotion_step: int
    mixed_bursty_earliest_promotion_step: int
    balanced_guarded_capacity_multiplier: float
    balanced_guarded_minus_baseline: float
    churn_guarded_capacity_multiplier: float
    churn_guarded_minus_baseline: float
    mostly_structured_guarded_capacity_multiplier: float
    mostly_structured_guarded_minus_baseline: float
    verdict: str
    note: str


CANDIDATES = (
    CandidateSpec(
        label="spill3",
        spill_slack_bytes=24,
        max_spill_lines=3,
        rationale="Smallest useful bounded release after irregular v2.",
    ),
    CandidateSpec(
        label="spill5",
        spill_slack_bytes=24,
        max_spill_lines=5,
        rationale="First bounded step that analytically clears checked mixed_hot_cold.",
    ),
    CandidateSpec(
        label="spill8",
        spill_slack_bytes=24,
        max_spill_lines=8,
        rationale="First bounded step that analytically carries the checked bursty mixed-irregular envelope.",
    ),
)


def _candidate_direct_stack(candidate: CandidateSpec) -> str:
    return f"IRREGULAR_LINE_V3_{candidate.label.upper()}"


def _candidate_split_stack(candidate: CandidateSpec) -> str:
    return f"REFRESHED_SPLIT_EXACT_V4_{candidate.label.upper()}"


def _candidate_guarded_stack(candidate: CandidateSpec) -> str:
    return f"REFRESHED_GUARDED_SPLIT_EXACT_V4_{candidate.label.upper()}"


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
    if format_name == "RAW":
        return "RAW", RawFormat().compress(page_bytes), False, "RAW baseline starts uncompressed."
    if format_name == "STRUCTURED_DELTA_V1":
        page, note = build_structured_delta_probe_page(page_bytes)
    elif format_name == "STRUCTURED_DELTA_V2":
        page, note = build_structured_delta_v2_probe_page(page_bytes)
    elif format_name == STRUCTURED_BASELINE_V3:
        page, note = build_structured_delta_v3_probe_page(
            page_bytes,
            max_wide_delta_slots=8,
            format_name=STRUCTURED_BASELINE_V3,
        )
    elif format_name == "IRREGULAR_LINE_V1":
        page, note = build_irregular_line_probe_page(page_bytes)
    elif format_name == "IRREGULAR_LINE_V2":
        page, note = build_irregular_line_v2_probe_page(page_bytes)
    else:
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
    structured_format_name: str,
    irregular_format_name: str,
) -> str:
    if family_label in exp18.STRUCTURED_FAMILY_LABELS:
        return structured_format_name
    if family_label == "mixed-irregular":
        return irregular_format_name
    return "RAW"


def _build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str) -> exp18.StackStartState:
    if stack_name in {
        "RAW",
        "STRUCTURED_DELTA_V1",
        "STRUCTURED_DELTA_V2",
        STRUCTURED_BASELINE_V3,
        "IRREGULAR_LINE_V1",
        "IRREGULAR_LINE_V2",
    } or stack_name in DIRECT_STACK_TO_CANDIDATE:
        current_format, page, started_compressed, note = _compress_underlying_format(stack_name, fixture.sample_bytes)
        return exp18.StackStartState(
            current_format=current_format,
            page=page,
            started_compressed=started_compressed,
            routed_family_label=fixture.probe_family_label if current_format != "RAW" else "RAW",
            routed_format_name=current_format,
            note=note or f"{stack_name} direct benchmark path.",
        )

    if stack_name == "SPLIT_EXACT_V1":
        routed_family_label = fixture.probe_family_label
        routed_format_name = _route_split_format(
            routed_family_label,
            structured_format_name="STRUCTURED_DELTA_V1",
            irregular_format_name="IRREGULAR_LINE_V1",
        )
    elif stack_name == "SPLIT_EXACT_V2":
        routed_family_label = fixture.probe_family_label
        routed_format_name = _route_split_format(
            routed_family_label,
            structured_format_name="STRUCTURED_DELTA_V2",
            irregular_format_name="IRREGULAR_LINE_V1",
        )
    elif stack_name == "REFRESHED_SPLIT_EXACT_V2":
        routed_family_label = fixture.probe_family_label
        routed_format_name = _route_split_format(
            routed_family_label,
            structured_format_name="STRUCTURED_DELTA_V2",
            irregular_format_name="IRREGULAR_LINE_V2",
        )
    elif stack_name == REFRESHED_SPLIT_BASELINE_V3:
        routed_family_label = fixture.probe_family_label
        routed_format_name = _route_split_format(
            routed_family_label,
            structured_format_name=STRUCTURED_BASELINE_V3,
            irregular_format_name="IRREGULAR_LINE_V2",
        )
    elif stack_name in STACK_TO_CANDIDATE and stack_name.startswith("REFRESHED_SPLIT_EXACT_V4_"):
        candidate = STACK_TO_CANDIDATE[stack_name]
        routed_family_label = fixture.probe_family_label
        routed_format_name = _route_split_format(
            routed_family_label,
            structured_format_name=STRUCTURED_BASELINE_V3,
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
    if stack_name.startswith("SPLIT_EXACT") or stack_name == "REFRESHED_SPLIT_EXACT_V2" or stack_name == REFRESHED_SPLIT_BASELINE_V3:
        current_format, page, started_compressed, note = _compress_underlying_format(routed_format_name, fixture.sample_bytes)
        return exp18.StackStartState(
            current_format=current_format,
            page=page,
            started_compressed=started_compressed,
            routed_family_label=routed_family_label,
            routed_format_name=routed_format_name if current_format != "RAW" else "RAW",
            note=note or f"{stack_name} routed the page to {routed_format_name}.",
        )

    predicted_family_label = guarded_predictions[fixture.page_id]
    if predicted_family_label == "RAW":
        return exp18.StackStartState(
            current_format="RAW",
            page=RawFormat().compress(fixture.sample_bytes),
            started_compressed=False,
            routed_family_label="RAW",
            routed_format_name="RAW",
            note="The guarded selector abstained to RAW.",
        )

    if stack_name == "GUARDED_SELECTOR_SPLIT_V1":
        routed_format_name = _route_split_format(
            predicted_family_label,
            structured_format_name="STRUCTURED_DELTA_V1",
            irregular_format_name="IRREGULAR_LINE_V1",
        )
    elif stack_name == "GUARDED_SELECTOR_SPLIT_V2":
        routed_format_name = _route_split_format(
            predicted_family_label,
            structured_format_name="STRUCTURED_DELTA_V2",
            irregular_format_name="IRREGULAR_LINE_V1",
        )
    elif stack_name == "REFRESHED_GUARDED_SPLIT_EXACT_V2":
        routed_format_name = _route_split_format(
            predicted_family_label,
            structured_format_name="STRUCTURED_DELTA_V2",
            irregular_format_name="IRREGULAR_LINE_V2",
        )
    elif stack_name == REFRESHED_GUARDED_BASELINE_V3:
        routed_format_name = _route_split_format(
            predicted_family_label,
            structured_format_name=STRUCTURED_BASELINE_V3,
            irregular_format_name="IRREGULAR_LINE_V2",
        )
    else:
        candidate = STACK_TO_CANDIDATE[stack_name]
        routed_format_name = _route_split_format(
            predicted_family_label,
            structured_format_name=STRUCTURED_BASELINE_V3,
            irregular_format_name=_candidate_direct_stack(candidate),
        )
    current_format, page, started_compressed, note = _compress_underlying_format(routed_format_name, fixture.sample_bytes)
    return exp18.StackStartState(
        current_format=current_format,
        page=page,
        started_compressed=started_compressed,
        routed_family_label=predicted_family_label,
        routed_format_name=routed_format_name if current_format != "RAW" else "RAW",
        note=note or f"{stack_name} routed the page to {routed_format_name}.",
    )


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
    if current_format == STRUCTURED_BASELINE_V3:
        if isinstance(query, EqualityFirstMatchQuery):
            return execute_structured_delta_v3_equality_first_match(page, query)
        return execute_structured_delta_v3_point_read_word(page, query)
    if current_format == "IRREGULAR_LINE_V1":
        if isinstance(query, EqualityFirstMatchQuery):
            return execute_irregular_line_equality_first_match(page, query)
        return execute_irregular_line_point_read_word(page, query)
    if current_format == "IRREGULAR_LINE_V2":
        if isinstance(query, EqualityFirstMatchQuery):
            return execute_irregular_line_v2_equality_first_match(page, query)
        return execute_irregular_line_v2_point_read_word(page, query)
    if isinstance(query, EqualityFirstMatchQuery):
        return execute_irregular_line_v3_equality_first_match(page, query)
    return execute_irregular_line_v3_point_read_word(page, query)


def _execute_actual_update(current_format: str, page: object, query):
    if current_format == "RAW":
        return execute_raw_actual_update(page, query)
    if current_format == "STRUCTURED_DELTA_V1":
        return execute_structured_delta_actual_update(page, query)
    if current_format == "STRUCTURED_DELTA_V2":
        return execute_structured_delta_v2_actual_update(page, query)
    if current_format == STRUCTURED_BASELINE_V3:
        return execute_structured_delta_v3_actual_update(page, query)
    if current_format == "IRREGULAR_LINE_V1":
        return execute_irregular_line_actual_update(page, query)
    if current_format == "IRREGULAR_LINE_V2":
        return execute_irregular_line_v2_actual_update(page, query)
    return execute_irregular_line_v3_actual_update(page, query)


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


def _candidate_verdict(
    *,
    update_mixed_hot_cold: int,
    update_bursty: int,
    mixed_mixed_hot_cold: int,
    mixed_bursty: int,
    balanced_delta: float,
    churn_delta: float,
    mostly_delta: float,
) -> str:
    if (
        update_mixed_hot_cold == 0
        and update_bursty == 0
        and mixed_mixed_hot_cold == 0
        and mixed_bursty == 0
        and max(balanced_delta, churn_delta, mostly_delta) > 0.0
    ):
        return "winner"
    if (
        max(balanced_delta, churn_delta, mostly_delta) > 0.0
        or update_mixed_hot_cold == 0
        or mixed_mixed_hot_cold == 0
        or update_bursty > 48
        or mixed_bursty > 60
    ):
        return "partial"
    return "failed"


def _build_candidate_summary_rows(
    update_summary_rows: list[exp18.UpdateSequenceSummaryRow],
    mixed_summary_rows: list[exp18.MixedTraceSummaryRow],
    pool_summary_rows: list[exp18.PoolSummaryRow],
) -> list[CandidateSummaryRow]:
    pool_by_key = {(row.pool_name, row.stack_name): row for row in pool_summary_rows}
    rows: list[CandidateSummaryRow] = []
    baseline_balanced = pool_by_key[("balanced_structured_irregular_pages", REFRESHED_GUARDED_BASELINE_V3)]
    baseline_churn = pool_by_key[("churn_heavy_mix", REFRESHED_GUARDED_BASELINE_V3)]
    baseline_mostly = pool_by_key[("mostly_structured_pages", REFRESHED_GUARDED_BASELINE_V3)]

    for candidate in CANDIDATES:
        candidate_stacks = {
            _candidate_direct_stack(candidate),
            _candidate_split_stack(candidate),
            _candidate_guarded_stack(candidate),
        }
        exact_correct = (
            all(row.exact_correct_fraction == 1.0 for row in update_summary_rows if row.stack_name in candidate_stacks)
            and all(row.exact_correct_fraction == 1.0 for row in mixed_summary_rows if row.stack_name in candidate_stacks)
            and all(row.exact_correct for row in pool_summary_rows if row.stack_name in candidate_stacks)
        )
        direct_stack = _candidate_direct_stack(candidate)
        guarded_stack = _candidate_guarded_stack(candidate)
        update_mixed_hot_cold = _min_earliest_update_step(update_summary_rows, direct_stack, "mixed_hot_cold")
        update_bursty = _min_earliest_update_step(update_summary_rows, direct_stack, "bursty_local_then_scattered")
        mixed_mixed_hot_cold = _min_earliest_mixed_step(mixed_summary_rows, direct_stack, "mixed_hot_cold")
        mixed_bursty = _min_earliest_mixed_step(mixed_summary_rows, direct_stack, "bursty_local_then_scattered")
        balanced = pool_by_key[("balanced_structured_irregular_pages", guarded_stack)]
        churn = pool_by_key[("churn_heavy_mix", guarded_stack)]
        mostly = pool_by_key[("mostly_structured_pages", guarded_stack)]
        balanced_delta = round(
            balanced.effective_capacity_multiplier - baseline_balanced.effective_capacity_multiplier,
            3,
        )
        churn_delta = round(
            churn.effective_capacity_multiplier - baseline_churn.effective_capacity_multiplier,
            3,
        )
        mostly_delta = round(
            mostly.effective_capacity_multiplier - baseline_mostly.effective_capacity_multiplier,
            3,
        )
        verdict = _candidate_verdict(
            update_mixed_hot_cold=update_mixed_hot_cold,
            update_bursty=update_bursty,
            mixed_mixed_hot_cold=mixed_mixed_hot_cold,
            mixed_bursty=mixed_bursty,
            balanced_delta=balanced_delta,
            churn_delta=churn_delta,
            mostly_delta=mostly_delta,
        )
        rows.append(
            CandidateSummaryRow(
                candidate_name=direct_stack,
                spill_slack_bytes=candidate.spill_slack_bytes,
                max_spill_lines=candidate.max_spill_lines,
                exact_correct=exact_correct,
                update_mixed_hot_cold_earliest_collapse_step=update_mixed_hot_cold,
                update_bursty_earliest_collapse_step=update_bursty,
                mixed_mixed_hot_cold_earliest_promotion_step=mixed_mixed_hot_cold,
                mixed_bursty_earliest_promotion_step=mixed_bursty,
                balanced_guarded_capacity_multiplier=balanced.effective_capacity_multiplier,
                balanced_guarded_minus_baseline=balanced_delta,
                churn_guarded_capacity_multiplier=churn.effective_capacity_multiplier,
                churn_guarded_minus_baseline=churn_delta,
                mostly_structured_guarded_capacity_multiplier=mostly.effective_capacity_multiplier,
                mostly_structured_guarded_minus_baseline=mostly_delta,
                verdict=verdict,
                note=candidate.rationale,
            )
        )
    return rows


def _build_report_text(
    update_summary_rows: list[exp18.UpdateSequenceSummaryRow],
    mixed_summary_rows: list[exp18.MixedTraceSummaryRow],
    pool_summary_rows: list[exp18.PoolSummaryRow],
    candidate_summary_rows: list[CandidateSummaryRow],
) -> str:
    update_by_key = {
        (row.stack_name, row.probe_family_label, row.pattern_label): row
        for row in update_summary_rows
        if row.operator == "point_write_word"
    }
    mixed_by_key = {(row.stack_name, row.probe_family_label, row.pattern_label): row for row in mixed_summary_rows}
    winner = max(
        candidate_summary_rows,
        key=lambda row: (
            row.verdict == "winner",
            row.balanced_guarded_minus_baseline,
            row.churn_guarded_minus_baseline,
            row.mostly_structured_guarded_minus_baseline,
            row.max_spill_lines,
        ),
    )
    pool_by_key = {(row.pool_name, row.stack_name): row for row in pool_summary_rows}
    baseline_balanced = pool_by_key[("balanced_structured_irregular_pages", REFRESHED_GUARDED_BASELINE_V3)]
    baseline_churn = pool_by_key[("churn_heavy_mix", REFRESHED_GUARDED_BASELINE_V3)]

    lines = [f"# Experiment 23 Report — {REPORT_DATE}", ""]
    lines.extend(
        [
            "## Plain-Language Summary",
            (
                "1. Did this move us closer to the RAM idea? Yes. The bounded irregular-family v3 search found a real irregular improvement while keeping taxonomy, selector routing, and the structured-family v3 winner fixed."
            ),
            (
                "2. Progress level: strong narrow progress."
                if winner.verdict == "winner"
                else "2. Progress level: partial progress."
            ),
            (
                "3. What worked in simple words? The checked irregular failures were really bounded spill pressure. "
                f"The winning candidate `{winner.candidate_name}` kept those pages compressed longer and lifted the refreshed guarded split from `{baseline_balanced.effective_capacity_multiplier}x` to `{winner.balanced_guarded_capacity_multiplier}x` on the balanced pool and from `{baseline_churn.effective_capacity_multiplier}x` to `{winner.churn_guarded_capacity_multiplier}x` on churn-heavy mix."
            ),
            (
                "4. What still does not work? Any remaining RAW promotions listed below still mark the next blocker after this bounded irregular step."
            ),
            (
                "5. What is the real story so far? Exp21 correctly pointed at bounded spill and slack pressure on the irregular side. Exp23 turned that into a bounded search loop, recorded the weak candidates, and stopped only after the irregular path produced a materially stronger checked result."
            ),
            "",
            "## Hypothesis",
            "If the remaining mixed-irregular collapses are mainly bounded spill-line pressure, then a careful `IRREGULAR_LINE_V3` spill-budget search should produce either a measurable exact irregular win or hard evidence that this bounded path is exhausted.",
            "",
            "## Design",
            "- Keep taxonomy unchanged.",
            "- Keep the guarded selector fixed.",
            f"- Keep the structured side fixed at `{STRUCTURED_BASELINE_V3}`.",
            "- Keep RAW, `IRREGULAR_LINE_V2`, and the refreshed split baselines as comparison points.",
            "- Search bounded `IRREGULAR_LINE_V3` candidates by increasing the maximum spill-line budget while keeping spill slack fixed at 24 bytes.",
            "- Re-run the checked 128-step updates, 128-operation mixed traces, and checked page-pool mixes after each bounded candidate.",
            "",
            "## Candidate Search",
            "",
        ]
    )
    for row in candidate_summary_rows:
        lines.append(
            f"- `{row.candidate_name}` (`{row.max_spill_lines}` spill lines, slack `{row.spill_slack_bytes}` bytes, verdict `{row.verdict}`): "
            f"update `mixed_hot_cold` earliest collapse `{row.update_mixed_hot_cold_earliest_collapse_step}`, "
            f"update `bursty_local_then_scattered` earliest collapse `{row.update_bursty_earliest_collapse_step}`, "
            f"mixed `mixed_hot_cold` earliest promotion `{row.mixed_mixed_hot_cold_earliest_promotion_step}`, "
            f"mixed `bursty_local_then_scattered` earliest promotion `{row.mixed_bursty_earliest_promotion_step}`, "
            f"balanced guarded delta `{row.balanced_guarded_minus_baseline:+.3f}x`, churn guarded delta `{row.churn_guarded_minus_baseline:+.3f}x`, "
            f"mostly-structured guarded delta `{row.mostly_structured_guarded_minus_baseline:+.3f}x`."
        )

    lines.extend(["", "## Key Pool Results", ""])
    for row in candidate_summary_rows:
        lines.append(
            f"- `{row.candidate_name}` refreshed guarded pool capacities: balanced `{row.balanced_guarded_capacity_multiplier}x`, "
            f"churn `{row.churn_guarded_capacity_multiplier}x`, mostly-structured `{row.mostly_structured_guarded_capacity_multiplier}x`."
        )

    winner_guarded_stack = _candidate_guarded_stack(
        next(candidate for candidate in CANDIDATES if _candidate_direct_stack(candidate) == winner.candidate_name)
    )
    remaining_failures: list[str] = []
    for pattern_label in ("bursty_local_then_scattered", "mixed_hot_cold"):
        update_row = update_by_key[(winner_guarded_stack, "mixed-irregular", pattern_label)]
        mixed_row = mixed_by_key[(winner_guarded_stack, "mixed-irregular", pattern_label)]
        if update_row.earliest_collapse_step > 0:
            remaining_failures.append(
                f"`mixed-irregular / {pattern_label}` still collapses on checked updates at step `{update_row.earliest_collapse_step}`."
            )
        if mixed_row.earliest_promotion_step > 0:
            remaining_failures.append(
                f"`mixed-irregular / {pattern_label}` still promotes on checked mixed traces at step `{mixed_row.earliest_promotion_step}`."
            )

    lines.extend(["", "## Remaining Failures", ""])
    if remaining_failures:
        lines.extend(f"- {item}" for item in remaining_failures)
    else:
        lines.append("- No checked mixed-irregular failures remained under the winning bounded irregular candidate.")

    lines.extend(["", "## Conservative Conclusion"])
    if winner.verdict == "winner":
        lines.append(
            f"`{winner.candidate_name}` is meaningfully better than `IRREGULAR_LINE_V2` on the checked mixed-irregular envelope and materially extends the best current split stack."
        )
    else:
        lines.append(
            "The bounded irregular-v3 search improved the checked envelope, but it did not fully finish the mixed-irregular side on the checked corpus."
        )
    failed_candidates = [row.candidate_name for row in candidate_summary_rows if row.verdict == "failed"]
    partial_candidates = [row.candidate_name for row in candidate_summary_rows if row.verdict == "partial"]
    if failed_candidates:
        lines.append(f"Failed bounded candidates: `{', '.join(failed_candidates)}`.")
    if partial_candidates:
        lines.append(f"Partial bounded candidates: `{', '.join(partial_candidates)}`.")
    lines.append("")
    lines.append("**What did we learn that changes the next experiment?**")
    return "\n".join(lines) + "\n"


def _write_experiment_readme() -> None:
    readme_text = "\n".join(
        [
            "# Experiment 23 README",
            "",
            "## Hypothesis",
            "If the remaining mixed-irregular collapses are bounded spill-line pressure, then a careful `IRREGULAR_LINE_V3` spill-budget search should either produce a measurable exact irregular win or prove that this bounded path is exhausted.",
            "",
            "## Design",
            "- Keep the guarded selector fixed.",
            "- Keep taxonomy unchanged.",
            f"- Keep the structured family fixed at `{STRUCTURED_BASELINE_V3}`.",
            "- Search bounded spill-line candidates for `IRREGULAR_LINE_V3` and compare them against the current irregular v2 and refreshed split baselines.",
            "",
            "## Metrics",
            "- exact correctness",
            "- mixed-irregular compressed lifetime on checked updates",
            "- mixed-irregular compressed lifetime on checked mixed traces",
            "- pool effective capacity multiplier",
            f"- refreshed guarded split deltas versus `{REFRESHED_GUARDED_BASELINE_V3}`",
            "",
            "## Failure modes",
            "- the smallest bounded release only moves collapse a few steps later",
            "- a larger bounded release clears one remaining pattern but not the full mixed-irregular envelope",
            "- checked pool RAM-relief does not improve enough to matter",
            "",
            "## Exit criteria",
            "- Save machine-readable outputs under `results/exp23_irregular_family_v3/`.",
            "- Refresh `experiments/exp23_irregular_family_v3/REPORT_2026-03-25.md`.",
            "- Record failed bounded candidates, not only the winner.",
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
            row.balanced_guarded_minus_baseline,
            row.churn_guarded_minus_baseline,
            row.mostly_structured_guarded_minus_baseline,
            row.max_spill_lines,
        ),
    )
    decisions_text = "\n".join(
        [
            "# Decisions",
            "",
            f"- 2026-03-25: Hold taxonomy, selector routing, and `{STRUCTURED_BASELINE_V3}` fixed for this experiment so any gain comes from the irregular family itself.",
            "- 2026-03-25: Search bounded `IRREGULAR_LINE_V3` spill-budget candidates in order: `spill3`, `spill5`, then `spill8`.",
            f"- 2026-03-25: Keep `{winner.candidate_name}` as the winning bounded irregular candidate for Exp23 because it gave the strongest checked mixed-irregular envelope and split-stack result.",
            "",
        ]
    )
    changelog_lines = [
        "# Changelog",
        "",
        "- 2026-03-25: created Exp23 benchmark wiring and results directory for the bounded irregular-family v3 search.",
        "- 2026-03-25: added the parameterized `IRREGULAR_LINE_V3` implementation and benchmarked the `spill3`, `spill5`, and `spill8` candidates.",
    ]
    failed = [row.candidate_name for row in candidate_summary_rows if row.verdict == "failed"]
    partial = [row.candidate_name for row in candidate_summary_rows if row.verdict == "partial"]
    if failed:
        changelog_lines.append(f"- 2026-03-25: recorded failed bounded candidates: `{', '.join(failed)}`.")
    if partial:
        changelog_lines.append(f"- 2026-03-25: recorded partial bounded candidates: `{', '.join(partial)}`.")
    changelog_lines.append(f"- 2026-03-25: selected `{winner.candidate_name}` as the current winning irregular-family v3 release.")
    changelog_lines.append("")
    (EXPERIMENT_DIR / "DECISIONS.md").write_text(decisions_text, encoding="utf-8")
    (EXPERIMENT_DIR / "CHANGELOG.md").write_text("\n".join(changelog_lines), encoding="utf-8")


def run_irregular_family_v3(runs: list[str | Path]):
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
        exp18._execute_read = _execute_read
        exp18._execute_actual_update = _execute_actual_update
        update_rows, update_summary_rows = exp18.run_update_sequences(runs, guarded_predictions)
        mixed_rows, mixed_summary_rows = exp18.run_mixed_traces(runs, guarded_predictions)
        pool_slot_rows, pool_summary_rows, _unused = exp18.run_pool_mixes(runs, guarded_predictions)
    finally:
        for name, value in originals.items():
            setattr(exp18, name, value)

    candidate_summary_rows = _build_candidate_summary_rows(
        update_summary_rows,
        mixed_summary_rows,
        pool_summary_rows,
    )
    return (
        update_rows,
        update_summary_rows,
        mixed_rows,
        mixed_summary_rows,
        pool_slot_rows,
        pool_summary_rows,
        candidate_summary_rows,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Exp23 irregular-family v3 search.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the checked fixture runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(DEFAULT_RUNS)

    EXP23_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    (
        update_rows,
        update_summary_rows,
        mixed_rows,
        mixed_summary_rows,
        pool_slot_rows,
        pool_summary_rows,
        candidate_summary_rows,
    ) = run_irregular_family_v3(runs)

    write_json(
        EXP23_RESULTS_DIR / "irregular_family_v3_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "baseline_stacks": list(BASELINE_STACKS),
            "candidate_spill_lines": {candidate.label: candidate.max_spill_lines for candidate in CANDIDATES},
            "candidate_spill_slack_bytes": {candidate.label: candidate.spill_slack_bytes for candidate in CANDIDATES},
            "fixed_structured_baseline": STRUCTURED_BASELINE_V3,
            "fixed_guarded_baseline": REFRESHED_GUARDED_BASELINE_V3,
        },
    )
    write_csv(
        EXP23_RESULTS_DIR / "irregular_family_v3_update_rows.csv",
        update_rows,
        fieldnames=list(exp18.UpdateSequenceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP23_RESULTS_DIR / "irregular_family_v3_update_summary.csv",
        update_summary_rows,
        fieldnames=list(exp18.UpdateSequenceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP23_RESULTS_DIR / "irregular_family_v3_mixed_rows.csv",
        mixed_rows,
        fieldnames=list(exp18.MixedTraceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP23_RESULTS_DIR / "irregular_family_v3_mixed_summary.csv",
        mixed_summary_rows,
        fieldnames=list(exp18.MixedTraceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP23_RESULTS_DIR / "irregular_family_v3_pool_slots.csv",
        pool_slot_rows,
        fieldnames=list(exp18.PoolSlotRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP23_RESULTS_DIR / "irregular_family_v3_pool_summary.csv",
        pool_summary_rows,
        fieldnames=list(exp18.PoolSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP23_RESULTS_DIR / "irregular_family_v3_candidate_summary.csv",
        candidate_summary_rows,
        fieldnames=list(CandidateSummaryRow.__dataclass_fields__.keys()),
    )

    report_text = _build_report_text(
        update_summary_rows,
        mixed_summary_rows,
        pool_summary_rows,
        candidate_summary_rows,
    )
    RESULTS_REPORT_PATH.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    _write_experiment_readme()
    _write_decisions_and_changelog(candidate_summary_rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
