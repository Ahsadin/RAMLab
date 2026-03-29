from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from simulator.operators.word64 import build_irregular_line_v3_probe_page
from simulator.page_formats.irregular_line_v3 import IrregularLineV3Page, WRITE_LOCAL_TAIL_MODE
from simulator.page_formats.raw import RawFormat

from . import operator_aware_format_redesign_v1 as exp52
from . import operator_aware_family_redesign_v2 as exp55
from . import operator_aware_tail_cost_reduction_v1 as exp53
from . import tier_b_write_coverage_v1 as exp49
from . import write_aware_page_family_redesign_v1 as exp50
from .common import write_csv, write_json


REPORT_DATE = "2026-03-27"
EXP56_RESULTS_DIR = Path("results/exp56_operator_aware_partial_commit_coverage_v1")
EXPERIMENT_DIR = Path("experiments/exp56_operator_aware_partial_commit_coverage_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-27.md"
RESULTS_REPORT_PATH = EXP56_RESULTS_DIR / "operator_aware_partial_commit_coverage_v1_report.md"

OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_MODEL = "OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_V1"
OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_FORMAT = "IRREGULAR_LINE_V11_OPERATOR_PARTIAL_COMMIT_COVERAGE_SPILL14"
OPERATOR_AWARE_SPILL14_MAX_SPILL_LINES = exp53.OPERATOR_AWARE_SPILL14_MAX_SPILL_LINES
OPERATOR_AWARE_SPILL14_SPILL_SLACK_BYTES = exp53.OPERATOR_AWARE_SPILL14_SPILL_SLACK_BYTES
OPERATOR_AWARE_SPILL14_MAX_INLINE_RAW_LINES = exp53.OPERATOR_AWARE_SPILL14_MAX_INLINE_RAW_LINES
OPERATOR_AWARE_TAIL_ARMED_RESERVE_BYTES = exp53.OPERATOR_AWARE_TAIL_ARMED_RESERVE_BYTES

GUARDED_V6_STACK = exp52.GUARDED_V6_STACK
GUARDED_V7_STACK = exp52.GUARDED_V7_STACK
STACK_NAMES = exp52.STACK_NAMES
DEFAULT_BROADER_RUNS = exp52.DEFAULT_BROADER_RUNS
STRESS_SPECS = exp52.STRESS_SPECS

EXP49_POOL_SUMMARY_PATH = exp53.EXP49_POOL_SUMMARY_PATH
EXP53_POOL_SUMMARY_PATH = Path(
    "results/exp53_operator_aware_tail_cost_reduction_v1/operator_aware_tail_cost_reduction_v1_pool_summary.csv"
)
EXP55_POOL_SUMMARY_PATH = Path(
    "results/exp55_operator_aware_family_redesign_v2/operator_aware_family_redesign_v2_pool_summary.csv"
)


@dataclass
class ComparisonRow:
    pool_name: str
    exp53_guarded_v6_capacity_multiplier: float
    exp55_guarded_v6_capacity_multiplier: float
    exp55_guarded_v7_capacity_multiplier: float
    exp56_guarded_v6_capacity_multiplier: float
    exp56_guarded_v7_capacity_multiplier: float
    exp56_guarded_v6_minus_exp55_guarded_v6: float
    exp56_guarded_v7_minus_exp55_guarded_v7: float
    exp56_guarded_v7_minus_exp49_guarded_v7: float
    exp55_guarded_v7_minus_exp55_guarded_v6: float
    exp56_guarded_v7_minus_exp56_guarded_v6: float
    exp55_guarded_v6_bytes_touched_proxy: int
    exp56_guarded_v6_bytes_touched_proxy: int
    exp55_guarded_v6_hot_materialization_count: int
    exp56_guarded_v6_hot_materialization_count: int
    exp49_guarded_v7_format_promotion_rate: float
    exp56_guarded_v7_format_promotion_rate: float
    note: str


@dataclass
class CandidateRow:
    model_name: str
    exact_correct_all_pools: bool
    spill16_pool_count_within_negative_0_005_vs_exp49: int
    spill16_same_model_positive_count: int
    spill14_zero_hot_materialization_pools: int
    spill14_lower_bytes_touched_than_exp55_pools: int
    spill14_non_worse_capacity_than_exp55_pools: int
    no_new_spill16_promotion_regression: bool
    min_spill16_delta_vs_exp49: float
    max_spill16_delta_vs_exp49: float
    min_spill14_delta_vs_exp55: float
    max_spill14_delta_vs_exp55: float
    min_same_model_guarded_v7_minus_guarded_v6: float
    max_same_model_guarded_v7_minus_guarded_v6: float
    next_missing_idea: str
    verdict: str
    note: str


def _exp56_compress_underlying_format(format_name: str, page_bytes: bytes) -> tuple[str, object, bool, str]:
    if format_name != OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_FORMAT:
        return exp53._BASE_COMPRESS_UNDERLYING_FORMAT(format_name, page_bytes)
    page, note = build_irregular_line_v3_probe_page(
        page_bytes,
        spill_slack_bytes=OPERATOR_AWARE_SPILL14_SPILL_SLACK_BYTES,
        max_spill_lines=OPERATOR_AWARE_SPILL14_MAX_SPILL_LINES,
        max_inline_raw_lines=OPERATOR_AWARE_SPILL14_MAX_INLINE_RAW_LINES,
        allow_write_local_tail_mode=False,
        allow_write_local_tail_update_mode=True,
        format_name=format_name,
    )
    if page is None:
        return "RAW", RawFormat().compress(page_bytes), False, note
    return format_name, page, True, ""


def _exp56_build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str):
    if stack_name != GUARDED_V6_STACK:
        return exp53._BASE_BUILD_STACK_START_STATE(fixture, guarded_predictions, stack_name)

    routed_family_label = guarded_predictions[fixture.page_id]
    routed_format_name = exp52.exp29._route_split_format(
        routed_family_label,
        irregular_format_name=OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_FORMAT,
    )
    current_format, page, started_compressed, note = _exp56_compress_underlying_format(
        routed_format_name,
        fixture.sample_bytes,
    )
    return exp52.exp29.exp18.StackStartState(
        current_format=current_format,
        page=page,
        started_compressed=started_compressed,
        routed_family_label=routed_family_label if current_format != "RAW" else "RAW",
        routed_format_name=routed_format_name if current_format != "RAW" else "RAW",
        note=note or f"{stack_name} routed the page to {routed_format_name}.",
    )


def _exp56_try_update_compressed_backing(
    state: exp49.WorkingSetPageState,
    *,
    query: object,
    access_index: int,
    preview_outcome=None,
) -> exp49.BackingUpdateOutcome:
    page = state.backing_page
    armed_spill14 = (
        state.backing_format == OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_FORMAT
        and isinstance(page, IrregularLineV3Page)
        and (
            bool(page._encoding.inline_raw_line_indices)
            or WRITE_LOCAL_TAIL_MODE in page._encoding.line_modes
        )
    )
    if not armed_spill14:
        outcome = exp53._BASE_TRY_UPDATE_COMPRESSED_BACKING(
            state,
            query=query,
            access_index=access_index,
            preview_outcome=preview_outcome,
        )
        if outcome.success and state.backing_format == OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_FORMAT:
            exp55._apply_armed_tail_reserve(state.backing_page)
        return outcome

    if not exp49._backing_is_compressed(state):
        return exp49.BackingUpdateOutcome(False, None, None, "", note="Backing is already RAW.")

    state.backing_update_attempt_count += 1
    cloned_format = state.backing_format
    cloned_page = exp55._clone_live_irregular_page(page)

    if preview_outcome is not None and preview_outcome.preview.changed and exp49._is_tier_b_write_query(query):
        fused_execution, fused_page, used_fused_commit = exp49._execute_write_fused_commit_with_tier_b(
            cloned_page,
            query,
            preview_outcome,
        )
        if used_fused_commit and fused_execution is not None and fused_page is not None:
            state.backing_format = cloned_format
            state.backing_page = exp55._apply_armed_tail_reserve(fused_page)
            state.ever_backed_compressed = True
            state.backing_update_success_count += 1
            state.backing_direct_success_count += 1
            return exp49.BackingUpdateOutcome(
                True,
                preview_outcome.preview,
                fused_execution,
                "DIRECT_COMPRESSED",
                used_tier_b_write_fused=True,
            )

    preview, execution, path = exp52.exp29.exp23._execute_actual_update(cloned_format, cloned_page, query)
    remained_compressed = not getattr(cloned_page, "is_promoted", False)
    if remained_compressed and path in {"DIRECT_COMPRESSED", "FULL_RECOMPRESS"}:
        state.backing_format = cloned_format
        state.backing_page = exp55._apply_armed_tail_reserve(cloned_page)
        state.ever_backed_compressed = True
        state.backing_update_success_count += 1
        if path == "DIRECT_COMPRESSED":
            state.backing_direct_success_count += 1
        else:
            state.backing_recompress_success_count += 1
        return exp49.BackingUpdateOutcome(True, preview, execution, path)

    state.backing_update_fallback_count += 1
    if state.first_backing_update_fallback_access == 0:
        state.first_backing_update_fallback_access = access_index
    return exp49.BackingUpdateOutcome(
        False,
        preview,
        execution,
        path,
        note="Compressed backing update would stop being a safe bounded compressed path.",
    )


@contextmanager
def _patched_exp56_model():
    original_compress = exp52.exp29._compress_underlying_format
    original_build = exp52.exp29._build_stack_start_state
    original_model = exp49.TIER_B_WRITE_COVERAGE_MODEL
    original_try_update = exp49._try_update_compressed_backing
    exp52.exp29._compress_underlying_format = _exp56_compress_underlying_format
    exp52.exp29._build_stack_start_state = _exp56_build_stack_start_state
    exp49.TIER_B_WRITE_COVERAGE_MODEL = OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_MODEL
    exp49._try_update_compressed_backing = _exp56_try_update_compressed_backing
    try:
        yield
    finally:
        exp52.exp29._compress_underlying_format = original_compress
        exp52.exp29._build_stack_start_state = original_build
        exp49.TIER_B_WRITE_COVERAGE_MODEL = original_model
        exp49._try_update_compressed_backing = original_try_update


def _build_initial_state(slot, *, guarded_predictions: dict[str, str], stack_name: str):
    with _patched_exp56_model():
        state = exp49._build_initial_state(slot, guarded_predictions=guarded_predictions, stack_name=stack_name)
    if state.backing_format == OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_FORMAT:
        exp55._apply_armed_tail_reserve(state.backing_page)
    return state


def _try_update_compressed_backing(state, *, query: object, access_index: int, preview_outcome=None):
    with _patched_exp56_model():
        return exp49._try_update_compressed_backing(
            state,
            query=query,
            access_index=access_index,
            preview_outcome=preview_outcome,
        )


def _simulate_backing_pool(
    *,
    pool_name: str,
    stack_name: str,
    slots,
    access_schedule,
    hot_window_budget: int,
    compressed_slot_budget_reference: int,
    guarded_predictions: dict[str, str],
):
    with _patched_exp56_model():
        return exp49._simulate_backing_pool(
            pool_name=pool_name,
            stack_name=stack_name,
            slots=slots,
            access_schedule=access_schedule,
            hot_window_budget=hot_window_budget,
            compressed_slot_budget_reference=compressed_slot_budget_reference,
            guarded_predictions=guarded_predictions,
        )


def run_operator_aware_partial_commit_coverage_v1(
    runs: list[str | Path],
) -> tuple[
    list[dict[str, str]],
    list[exp49.WorkingSetSlotRow],
    list[exp49.WorkingSetSummaryRow],
]:
    fixtures, guarded_predictions = exp52.exp28._load_validation_inputs(runs)
    pools, schedules, spec_by_name = exp52.exp30._build_pool_slots(fixtures)
    slot_rows: list[exp49.WorkingSetSlotRow] = []
    summary_rows: list[exp49.WorkingSetSummaryRow] = []
    with _patched_exp56_model():
        for pool_name, slots in sorted(pools.items()):
            spec = spec_by_name[pool_name]
            access_schedule = schedules[pool_name]
            hot_window_budget = exp49._derive_hot_window_budget(spec.compressed_slot_budget)
            for stack_name in STACK_NAMES:
                pool_slot_rows, summary_row = exp49._simulate_backing_pool(
                    pool_name=pool_name,
                    stack_name=stack_name,
                    slots=slots,
                    access_schedule=access_schedule,
                    hot_window_budget=hot_window_budget,
                    compressed_slot_budget_reference=spec.compressed_slot_budget,
                    guarded_predictions=guarded_predictions,
                )
                for row in pool_slot_rows:
                    if row.stack_name == GUARDED_V6_STACK:
                        row.note = (
                            "Spill14 keeps Exp55's operator-aware family and zero-hot-copy path, but widens bounded partial commits to stable non-tail spill lines and stable 4-byte delta lines when the compressed layout stays fixed."
                        )
                if summary_row.stack_name == GUARDED_V6_STACK:
                    summary_row.note = (
                        "Spill14 widens partial-commit coverage to stable non-tail spill lines and stable 4-byte delta lines without changing the kept armed-tail reserve behavior."
                    )
                elif summary_row.stack_name == GUARDED_V7_STACK:
                    summary_row.note = "Spill16 stays on the unchanged Exp55 control path."
                slot_rows.extend(pool_slot_rows)
                summary_rows.append(summary_row)
    exp53._rank_summary_rows(summary_rows)
    return exp53._load_exp42_baseline_rows(), slot_rows, summary_rows


def _build_comparison_rows(
    exp49_rows: list[dict[str, str]],
    exp53_rows: list[dict[str, str]],
    exp55_rows: list[dict[str, str]],
    exp56_rows: list[exp49.WorkingSetSummaryRow],
) -> list[ComparisonRow]:
    exp49_by_key = exp53._summary_row_map(exp49_rows)
    exp53_by_key = exp53._summary_row_map(exp53_rows)
    exp55_by_key = exp53._summary_row_map(exp55_rows)
    exp56_by_key = {(row.pool_name, row.stack_name): row for row in exp56_rows}
    rows: list[ComparisonRow] = []
    for spec in STRESS_SPECS:
        exp49_guarded_v7 = exp49_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp53_guarded_v6 = exp53_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp55_guarded_v6 = exp55_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp55_guarded_v7 = exp55_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp56_guarded_v6 = exp56_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp56_guarded_v7 = exp56_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        rows.append(
            ComparisonRow(
                pool_name=spec.pool_name,
                exp53_guarded_v6_capacity_multiplier=exp53._coerce_float(exp53_guarded_v6["effective_capacity_multiplier"]),
                exp55_guarded_v6_capacity_multiplier=exp53._coerce_float(exp55_guarded_v6["effective_capacity_multiplier"]),
                exp55_guarded_v7_capacity_multiplier=exp53._coerce_float(exp55_guarded_v7["effective_capacity_multiplier"]),
                exp56_guarded_v6_capacity_multiplier=exp56_guarded_v6.effective_capacity_multiplier,
                exp56_guarded_v7_capacity_multiplier=exp56_guarded_v7.effective_capacity_multiplier,
                exp56_guarded_v6_minus_exp55_guarded_v6=round(
                    exp56_guarded_v6.effective_capacity_multiplier
                    - exp53._coerce_float(exp55_guarded_v6["effective_capacity_multiplier"]),
                    3,
                ),
                exp56_guarded_v7_minus_exp55_guarded_v7=round(
                    exp56_guarded_v7.effective_capacity_multiplier
                    - exp53._coerce_float(exp55_guarded_v7["effective_capacity_multiplier"]),
                    3,
                ),
                exp56_guarded_v7_minus_exp49_guarded_v7=round(
                    exp56_guarded_v7.effective_capacity_multiplier
                    - exp53._coerce_float(exp49_guarded_v7["effective_capacity_multiplier"]),
                    3,
                ),
                exp55_guarded_v7_minus_exp55_guarded_v6=round(
                    exp53._coerce_float(exp55_guarded_v7["effective_capacity_multiplier"])
                    - exp53._coerce_float(exp55_guarded_v6["effective_capacity_multiplier"]),
                    3,
                ),
                exp56_guarded_v7_minus_exp56_guarded_v6=round(
                    exp56_guarded_v7.effective_capacity_multiplier
                    - exp56_guarded_v6.effective_capacity_multiplier,
                    3,
                ),
                exp55_guarded_v6_bytes_touched_proxy=exp53._coerce_int(exp55_guarded_v6["cumulative_bytes_touched_proxy"]),
                exp56_guarded_v6_bytes_touched_proxy=exp56_guarded_v6.cumulative_bytes_touched_proxy,
                exp55_guarded_v6_hot_materialization_count=exp53._coerce_int(exp55_guarded_v6["hot_materialization_count"]),
                exp56_guarded_v6_hot_materialization_count=exp56_guarded_v6.hot_materialization_count,
                exp49_guarded_v7_format_promotion_rate=exp53._coerce_float(exp49_guarded_v7["format_promotion_rate"]),
                exp56_guarded_v7_format_promotion_rate=exp56_guarded_v7.format_promotion_rate,
                note=(
                    "Exp56 widens spill14 partial-commit coverage to stable non-tail spill lines and stable 4-byte delta lines, but keeps spill16 on the unchanged Exp55 control path."
                ),
            )
        )
    return rows


def _build_candidate_rows(
    comparison_rows: list[ComparisonRow],
    exp56_rows: list[exp49.WorkingSetSummaryRow],
) -> list[CandidateRow]:
    exact_correct_all_pools = all(row.exact_correct for row in exp56_rows)
    spill16_within_tolerance = sum(
        1 for row in comparison_rows if row.exp56_guarded_v7_minus_exp49_guarded_v7 >= -0.005
    )
    spill16_positive = sum(1 for row in comparison_rows if row.exp56_guarded_v7_minus_exp56_guarded_v6 > 0.0)
    spill14_zero_hot = sum(1 for row in comparison_rows if row.exp56_guarded_v6_hot_materialization_count == 0)
    spill14_lower_bytes = sum(
        1 for row in comparison_rows if row.exp56_guarded_v6_bytes_touched_proxy < row.exp55_guarded_v6_bytes_touched_proxy
    )
    spill14_non_worse_capacity = sum(
        1 for row in comparison_rows if row.exp56_guarded_v6_minus_exp55_guarded_v6 >= 0.0
    )
    no_new_spill16_promotion_regression = all(
        row.exp56_guarded_v7_format_promotion_rate <= row.exp49_guarded_v7_format_promotion_rate
        for row in comparison_rows
    )
    success = (
        exact_correct_all_pools
        and spill16_within_tolerance == len(STRESS_SPECS)
        and spill16_positive == len(STRESS_SPECS)
        and spill14_zero_hot == len(STRESS_SPECS)
        and spill14_lower_bytes >= 2
        and spill14_non_worse_capacity == len(STRESS_SPECS)
        and no_new_spill16_promotion_regression
    )
    if success:
        verdict = "winner"
        next_missing_idea = "keep the wider partial-commit coverage family"
    elif (
        exact_correct_all_pools
        and spill16_within_tolerance == len(STRESS_SPECS)
        and spill16_positive == len(STRESS_SPECS)
        and spill14_zero_hot == len(STRESS_SPECS)
        and spill14_non_worse_capacity == len(STRESS_SPECS)
        and no_new_spill16_promotion_regression
    ):
        verdict = "partial_progress"
        next_missing_idea = "a broader operator-aware family architecture or a larger system-level step"
    else:
        verdict = "no_real_progress"
        next_missing_idea = "a broader operator-aware family architecture or a larger system-level step"
    return [
        CandidateRow(
            model_name=OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_MODEL,
            exact_correct_all_pools=exact_correct_all_pools,
            spill16_pool_count_within_negative_0_005_vs_exp49=spill16_within_tolerance,
            spill16_same_model_positive_count=spill16_positive,
            spill14_zero_hot_materialization_pools=spill14_zero_hot,
            spill14_lower_bytes_touched_than_exp55_pools=spill14_lower_bytes,
            spill14_non_worse_capacity_than_exp55_pools=spill14_non_worse_capacity,
            no_new_spill16_promotion_regression=no_new_spill16_promotion_regression,
            min_spill16_delta_vs_exp49=min(row.exp56_guarded_v7_minus_exp49_guarded_v7 for row in comparison_rows),
            max_spill16_delta_vs_exp49=max(row.exp56_guarded_v7_minus_exp49_guarded_v7 for row in comparison_rows),
            min_spill14_delta_vs_exp55=min(row.exp56_guarded_v6_minus_exp55_guarded_v6 for row in comparison_rows),
            max_spill14_delta_vs_exp55=max(row.exp56_guarded_v6_minus_exp55_guarded_v6 for row in comparison_rows),
            min_same_model_guarded_v7_minus_guarded_v6=min(
                row.exp56_guarded_v7_minus_exp56_guarded_v6 for row in comparison_rows
            ),
            max_same_model_guarded_v7_minus_guarded_v6=max(
                row.exp56_guarded_v7_minus_exp56_guarded_v6 for row in comparison_rows
            ),
            next_missing_idea=next_missing_idea,
            verdict=verdict,
            note=(
                "Success requires spill16 to stay within -0.005x of Exp49, keep a positive same-model lead in all pools, keep spill14 hot copies at zero, lower spill14 bytes touched versus Exp55 in at least two pools, and stay non-worse on spill14 capacity."
            ),
        )
    ]


def _build_report_text(
    comparison_rows: list[ComparisonRow],
    candidate_rows: list[CandidateRow],
    failure_rows: list[exp49.WorkingSetFailureModeRow],
    failure_signature_rows: list[exp50.FailureSignatureRow],
) -> str:
    candidate = candidate_rows[0]
    signature_counter = Counter((row.operator, row.value_case, row.line_index) for row in failure_signature_rows)
    signature_lines = [
        f"- `{operator}` / `{value_case}` / line `{line_index}`: `{count}` slots."
        for (operator, value_case, line_index), count in sorted(signature_counter.items())
    ]
    guarded_v7_failures = [row for row in failure_rows if row.stack_name == GUARDED_V7_STACK]
    lines = [
        f"# Experiment 56 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        (
            "Exp55 already fixed spill14 hot-copy churn and lowered spill14 cost by partial-committing armed tail updates. Exp56 tests the last small extension inside that kept family: also partial-commit stable non-tail spill lines and stable 4-byte delta lines when the compressed layout does not move."
        ),
        "",
        "## Hypothesis",
        (
            "If Exp55 still pays extra spill14 bytes on stable direct updates outside the armed tail case, then widening partial-commit coverage to stable non-tail spill lines and stable 4-byte delta lines should cut bytes touched again without changing spill16."
        ),
        "",
        "## Design",
        "- Keep exact-only evaluation, fixed selector routing, Exp44 direct updates, Exp46 fused reads, and Exp55's kept spill14 armed-tail family.",
        "- Keep spill16 on the unchanged Exp55 control path.",
        f"- Route spill14 to `{OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_FORMAT}` with the same `{OPERATOR_AWARE_TAIL_ARMED_RESERVE_BYTES}`-byte reserve and the same zero-hot-copy live armed-state clone path as Exp55.",
        "- When the compressed layout is stable, widen bounded partial-commit coverage from armed tail lines to stable non-tail spill lines and stable 4-byte delta lines.",
        "- Fail closed to the unchanged Exp44 direct backing-update path whenever the compressed layout would move or stop being a safe bounded compressed path.",
        "",
        "## Failure Signature Target",
        "- Exp56 still targets the same narrow late-line adversarial write cluster from Exp49 through Exp55.",
        "- The change is coverage-side only: do not make spill14 more aggressive, and do not weaken spill16.",
    ]
    lines.extend(signature_lines or ["- No failure signatures were found."])
    lines.extend(["", "## Guarded Comparison"])
    for row in comparison_rows:
        lines.append(
            f"- `{row.pool_name}` / spill14 capacity: Exp53 `{row.exp53_guarded_v6_capacity_multiplier}x`, Exp55 `{row.exp55_guarded_v6_capacity_multiplier}x`, Exp56 `{row.exp56_guarded_v6_capacity_multiplier}x`."
        )
        lines.append(
            f"- `{row.pool_name}` / spill16 capacity: Exp55 `{row.exp55_guarded_v7_capacity_multiplier}x`, Exp56 `{row.exp56_guarded_v7_capacity_multiplier}x`."
        )
        lines.append(
            f"- `{row.pool_name}`: spill14 bytes touched moved from Exp55 `{row.exp55_guarded_v6_bytes_touched_proxy}` to Exp56 `{row.exp56_guarded_v6_bytes_touched_proxy}`; hot-materializations stayed Exp55 `{row.exp55_guarded_v6_hot_materialization_count}` vs Exp56 `{row.exp56_guarded_v6_hot_materialization_count}`; same-model spill16 minus spill14 moved from Exp55 `{row.exp55_guarded_v7_minus_exp55_guarded_v6:+.3f}x` to Exp56 `{row.exp56_guarded_v7_minus_exp56_guarded_v6:+.3f}x`."
        )
    lines.extend(
        [
            "",
            "## Metrics",
            "- exact correctness",
            "- effective capacity multiplier",
            "- fraction accesses served while compressed",
            "- bytes touched proxy",
            "- hot-materialization count",
            "- hot-window demotion rate",
            "- direct backing-update success rate",
            "- format promotion rate",
            "- same-model `guarded_v7_minus_guarded_v6`",
            "",
            "## Failure Modes and Exit Criteria",
            "- spill16 worse than `-0.005x` versus Exp49 in any unchanged long pool",
            "- spill16 does not keep a positive same-model lead in all `3` pools",
            "- spill14 hot-materializations are not zero in all `3` pools",
            "- spill14 bytes touched does not improve versus Exp55 in at least `2` pools",
            "- spill14 capacity falls below Exp55 in any pool",
            "- any exactness regression or new spill16 promotion regression",
            "",
            "## Conservative Conclusion",
        ]
    )
    if candidate.verdict == "winner":
        lines.append(
            "Exp56 is a kept narrow win. Stable spill14 direct updates outside the armed tail case still had enough avoidable whole-slot cost to matter at pool level."
        )
    else:
        lines.append(
            "Exp56 is useful evidence, not a new kept baseline. The wider stable spill and stable delta4 partial-commit cases work mechanically, but they do not move the long-pool totals enough to matter."
        )
    if guarded_v7_failures:
        lines.append("- Spill16 showed a new failure mode, so the control path is no longer isolated enough.")
    else:
        lines.append("- Spill16 stayed clean: no exactness regression, no promotion regression, and no new spill16 failure mode appeared.")
    if candidate.verdict == "winner":
        lines.append("- Spill14 stays at zero hot copies, keeps spill16 ahead, and lowers spill14 bytes touched in at least two unchanged long pools.")
    else:
        lines.append("- Exp55 remains the kept baseline, and small partial-commit coverage extensions are exhausted.")
        lines.append(f"- Next missing idea: `{candidate.next_missing_idea}`.")
    lines.extend(
        [
            "",
            "**What did we learn that changes the next experiment?**",
            (
                "Exp55's kept family already captures the pool-level spill14 cost win. Widening bounded partial-commit coverage to the remaining stable direct-update cases does not materially lower bytes touched, so the next missing idea is a broader operator-aware family architecture or a larger system-level step."
                if candidate.verdict != "winner"
                else "The kept operator-aware family still had one more useful stable partial-commit extension, so future work should build on this wider family instead of reopening small reserve tuning."
            ),
        ]
    )
    return "\n".join(lines) + "\n"


def _build_readme_text() -> str:
    return "\n".join(
        [
            "# Exp56 Operator-Aware Partial Commit Coverage V1",
            "",
            "## Goal",
            "Keep Exp55's zero-hot-copy spill14 family, but widen bounded partial-commit coverage to stable non-tail spill lines and stable 4-byte delta lines.",
            "",
            "## Design",
            "- spill14 keeps Exp55's live armed-state clone path and bounded reserve",
            f"- spill14 moves to `{OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_FORMAT}`",
            "- stable non-tail spill lines and stable 4-byte delta lines join stable tail lines in bounded partial-commit coverage",
            "- spill16 stays unchanged as the control path",
            "",
            "## How To Run",
            "- `make operator-aware-partial-commit-coverage-v1`",
            "- `make test`",
            "- `make realworld`",
            "- `make residency-policy`",
            "- `make lint`",
            "",
            "## Exit Criteria",
            "- spill16 stays within `-0.005x` of Exp49 in all `3` unchanged long pools",
            "- spill16 keeps a positive same-model lead in all `3` pools",
            "- spill14 hot-materializations stay at zero in all `3` pools",
            "- spill14 bytes touched improves versus Exp55 in at least `2` pools",
            "- spill14 capacity is non-worse than Exp55 in all `3` pools",
        ]
    ) + "\n"


def _build_decisions_text(candidate_rows: list[CandidateRow]) -> str:
    candidate = candidate_rows[0]
    lines = [
        "# Decisions",
        "",
        f"- {REPORT_DATE}: keep spill16 unchanged as the control path.",
        f"- {REPORT_DATE}: keep spill14 on Exp55's kept operator-aware family and bounded `{OPERATOR_AWARE_TAIL_ARMED_RESERVE_BYTES}`-byte reserve.",
        f"- {REPORT_DATE}: test `{OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_FORMAT}` as the last small partial-commit coverage extension inside the kept family.",
        f"- {REPORT_DATE}: widen bounded partial-commit coverage to stable non-tail spill lines and stable 4-byte delta lines only when the compressed layout stays fixed.",
    ]
    if candidate.verdict == "winner":
        lines.append(
            f"- {REPORT_DATE}: `{OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_MODEL}` is the new kept narrow baseline in this operator-aware line."
        )
    else:
        lines.append(f"- {REPORT_DATE}: keep Exp55 as the baseline; the next missing idea is `{candidate.next_missing_idea}`.")
    return "\n".join(lines) + "\n"


def _build_changelog_text(candidate_rows: list[CandidateRow]) -> str:
    candidate = candidate_rows[0]
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/operator_aware_partial_commit_coverage_v1.py`.",
            f"- {REPORT_DATE}: added `tests/test_operator_aware_partial_commit_coverage_v1.py`.",
            f"- {REPORT_DATE}: saved machine-readable outputs under `results/exp56_operator_aware_partial_commit_coverage_v1/`.",
            f"- {REPORT_DATE}: experiment verdict recorded as `{candidate.verdict}`.",
        ]
    ) + "\n"


def write_reports(
    comparison_rows: list[ComparisonRow],
    candidate_rows: list[CandidateRow],
    failure_rows: list[exp49.WorkingSetFailureModeRow],
    failure_signature_rows: list[exp50.FailureSignatureRow],
) -> None:
    report_text = _build_report_text(
        comparison_rows,
        candidate_rows,
        failure_rows,
        failure_signature_rows,
    )
    RESULTS_REPORT_PATH.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    (EXPERIMENT_DIR / "README.md").write_text(_build_readme_text(), encoding="utf-8")
    (EXPERIMENT_DIR / "DECISIONS.md").write_text(_build_decisions_text(candidate_rows), encoding="utf-8")
    (EXPERIMENT_DIR / "CHANGELOG.md").write_text(_build_changelog_text(candidate_rows), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Exp56 operator-aware partial-commit coverage study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        help="Real-world trace run directory or run id. Can be specified multiple times.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(DEFAULT_BROADER_RUNS)

    exp42_rows, slot_rows, summary_rows = run_operator_aware_partial_commit_coverage_v1(runs)
    exp49_rows = exp53._load_model_summary_rows(EXP49_POOL_SUMMARY_PATH)
    exp53_rows = exp53._load_model_summary_rows(EXP53_POOL_SUMMARY_PATH)
    exp55_rows = exp53._load_model_summary_rows(EXP55_POOL_SUMMARY_PATH)
    comparison_rows = _build_comparison_rows(
        exp49_rows,
        exp53_rows,
        exp55_rows,
        summary_rows,
    )
    candidate_rows = _build_candidate_rows(comparison_rows, summary_rows)
    failure_rows = exp49._build_failure_rows(slot_rows)
    failure_signature_rows = exp50._build_failure_signature_rows(runs)

    EXP56_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    write_json(
        EXP56_RESULTS_DIR / "operator_aware_partial_commit_coverage_v1_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "baseline_models": [
                exp53.OPERATOR_AWARE_TAIL_COST_REDUCTION_MODEL,
                exp55.OPERATOR_AWARE_FAMILY_REDESIGN_V2_MODEL,
            ],
            "candidate_model": OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_MODEL,
            "spill14_operator_aware_format": {
                "format_name": OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_FORMAT,
                "max_spill_lines": OPERATOR_AWARE_SPILL14_MAX_SPILL_LINES,
                "max_inline_raw_lines": OPERATOR_AWARE_SPILL14_MAX_INLINE_RAW_LINES,
                "spill_slack_bytes": OPERATOR_AWARE_SPILL14_SPILL_SLACK_BYTES,
                "allow_write_local_tail_mode": False,
                "allow_write_local_tail_update_mode": True,
                "armed_tail_reserve_bytes": OPERATOR_AWARE_TAIL_ARMED_RESERVE_BYTES,
                "clone_live_armed_state": True,
                "partial_commit_coverage": [
                    "stable_tail_lines",
                    "stable_non_tail_spill_lines",
                    "stable_4_byte_delta_lines",
                ],
            },
            "spill16_control_format": "IRREGULAR_LINE_V6_SPILL16",
            "hot_window_budgets": {
                spec.pool_name: exp49._derive_hot_window_budget(spec.compressed_slot_budget)
                for spec in STRESS_SPECS
            },
        },
    )
    write_csv(
        EXP56_RESULTS_DIR / "operator_aware_partial_commit_coverage_v1_byte_gain_baseline_summary.csv",
        exp42_rows,
        list(exp42_rows[0].keys()),
    )
    write_csv(
        EXP56_RESULTS_DIR / "operator_aware_partial_commit_coverage_v1_slot_rows.csv",
        slot_rows,
        list(exp49.WorkingSetSlotRow.__dataclass_fields__),
    )
    write_csv(
        EXP56_RESULTS_DIR / "operator_aware_partial_commit_coverage_v1_pool_summary.csv",
        summary_rows,
        list(exp49.WorkingSetSummaryRow.__dataclass_fields__),
    )
    write_csv(
        EXP56_RESULTS_DIR / "operator_aware_partial_commit_coverage_v1_model_comparison.csv",
        comparison_rows,
        list(ComparisonRow.__dataclass_fields__),
    )
    write_csv(
        EXP56_RESULTS_DIR / "operator_aware_partial_commit_coverage_v1_candidate_summary.csv",
        candidate_rows,
        list(CandidateRow.__dataclass_fields__),
    )
    write_csv(
        EXP56_RESULTS_DIR / "operator_aware_partial_commit_coverage_v1_failure_modes.csv",
        failure_rows,
        list(exp49.WorkingSetFailureModeRow.__dataclass_fields__),
    )
    write_csv(
        EXP56_RESULTS_DIR / "operator_aware_partial_commit_coverage_v1_failure_signatures.csv",
        failure_signature_rows,
        list(exp50.FailureSignatureRow.__dataclass_fields__),
    )
    write_reports(
        comparison_rows,
        candidate_rows,
        failure_rows,
        failure_signature_rows,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
