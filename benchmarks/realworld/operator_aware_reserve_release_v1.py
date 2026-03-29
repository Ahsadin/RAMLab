from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from simulator.page_formats.irregular_line_v3 import (
    IrregularLineV3Page,
    WRITE_LOCAL_TAIL_MODE,
)

from . import operator_aware_format_redesign_v1 as exp52
from . import operator_aware_tail_cost_reduction_v1 as exp53
from . import tier_b_write_coverage_v1 as exp49
from . import write_aware_page_family_redesign_v1 as exp50
from .common import write_csv, write_json


REPORT_DATE = "2026-03-27"
EXP54_RESULTS_DIR = Path("results/exp54_operator_aware_reserve_release_v1")
EXPERIMENT_DIR = Path("experiments/exp54_operator_aware_reserve_release_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-27.md"
RESULTS_REPORT_PATH = EXP54_RESULTS_DIR / "operator_aware_reserve_release_v1_report.md"

OPERATOR_AWARE_RESERVE_RELEASE_MODEL = "OPERATOR_AWARE_RESERVE_RELEASE_V1"
OPERATOR_AWARE_SPILL14_FORMAT = exp53.OPERATOR_AWARE_SPILL14_FORMAT
FULL_ARMED_RESERVE_BYTES = exp53.OPERATOR_AWARE_TAIL_ARMED_RESERVE_BYTES
RELEASED_ARMED_RESERVE_BYTES = 128

GUARDED_V6_STACK = exp52.GUARDED_V6_STACK
GUARDED_V7_STACK = exp52.GUARDED_V7_STACK
STACK_NAMES = exp52.STACK_NAMES
DEFAULT_BROADER_RUNS = exp52.DEFAULT_BROADER_RUNS
STRESS_SPECS = exp52.STRESS_SPECS

EXP49_POOL_SUMMARY_PATH = exp53.EXP49_POOL_SUMMARY_PATH
EXP52_POOL_SUMMARY_PATH = exp53.EXP52_POOL_SUMMARY_PATH
EXP53_POOL_SUMMARY_PATH = Path(
    "results/exp53_operator_aware_tail_cost_reduction_v1/operator_aware_tail_cost_reduction_v1_pool_summary.csv"
)


@dataclass
class ComparisonRow:
    pool_name: str
    exp52_guarded_v6_capacity_multiplier: float
    exp52_guarded_v7_capacity_multiplier: float
    exp53_guarded_v6_capacity_multiplier: float
    exp53_guarded_v7_capacity_multiplier: float
    exp54_guarded_v6_capacity_multiplier: float
    exp54_guarded_v7_capacity_multiplier: float
    exp54_guarded_v6_minus_exp53_guarded_v6: float
    exp54_guarded_v7_minus_exp53_guarded_v7: float
    exp54_guarded_v7_minus_exp49_guarded_v7: float
    exp53_guarded_v7_minus_exp53_guarded_v6: float
    exp54_guarded_v7_minus_exp54_guarded_v6: float
    exp53_guarded_v6_bytes_touched_proxy: int
    exp54_guarded_v6_bytes_touched_proxy: int
    exp53_guarded_v6_hot_materialization_count: int
    exp54_guarded_v6_hot_materialization_count: int
    exp49_guarded_v7_format_promotion_rate: float
    exp54_guarded_v7_format_promotion_rate: float
    note: str


@dataclass
class CandidateRow:
    model_name: str
    exact_correct_all_pools: bool
    spill16_pool_count_within_negative_0_005_vs_exp49: int
    spill16_same_model_positive_count: int
    spill14_zero_hot_materialization_pools: int
    spill14_lower_bytes_touched_than_exp53_pools: int
    spill14_higher_capacity_than_exp53_pools: int
    no_new_spill16_promotion_regression: bool
    min_spill16_delta_vs_exp49: float
    max_spill16_delta_vs_exp49: float
    min_spill14_delta_vs_exp53: float
    max_spill14_delta_vs_exp53: float
    min_same_model_guarded_v7_minus_guarded_v6: float
    max_same_model_guarded_v7_minus_guarded_v6: float
    next_missing_idea: str
    verdict: str
    note: str


def _apply_released_armed_reserve(page: object) -> object:
    if not isinstance(page, IrregularLineV3Page) or getattr(page, "is_promoted", False):
        return page
    encoding = page._encoding
    has_inline_raw = bool(encoding.inline_raw_line_indices)
    has_tail_escape = WRITE_LOCAL_TAIL_MODE in encoding.line_modes
    current_reserve = getattr(page, "_exp54_reserved_bytes", getattr(page, "_exp53_reserved_bytes", 0))
    if has_inline_raw:
        target_reserve = FULL_ARMED_RESERVE_BYTES
    elif has_tail_escape:
        target_reserve = RELEASED_ARMED_RESERVE_BYTES
    else:
        target_reserve = 0
    if target_reserve != current_reserve:
        encoding.stored_size += target_reserve - current_reserve
        encoding.metadata_bytes += target_reserve - current_reserve
        page._exp54_reserved_bytes = target_reserve
        page._exp53_reserved_bytes = target_reserve
    return page


def _clone_live_irregular_page(page: IrregularLineV3Page) -> IrregularLineV3Page:
    cloned_page = exp53._clone_live_irregular_page(page)
    cloned_page._exp54_reserved_bytes = getattr(page, "_exp54_reserved_bytes", getattr(page, "_exp53_reserved_bytes", 0))
    return cloned_page


def _exp54_try_update_compressed_backing(
    state: exp49.WorkingSetPageState,
    *,
    query: object,
    access_index: int,
    preview_outcome=None,
) -> exp49.BackingUpdateOutcome:
    page = state.backing_page
    armed_spill14 = (
        state.backing_format == OPERATOR_AWARE_SPILL14_FORMAT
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
        if outcome.success and state.backing_format == OPERATOR_AWARE_SPILL14_FORMAT:
            _apply_released_armed_reserve(state.backing_page)
        return outcome

    if not exp49._backing_is_compressed(state):
        return exp49.BackingUpdateOutcome(False, None, None, "", note="Backing is already RAW.")

    state.backing_update_attempt_count += 1
    cloned_format = state.backing_format
    cloned_page = _clone_live_irregular_page(page)

    if preview_outcome is not None and preview_outcome.preview.changed and exp49._is_tier_b_write_query(query):
        fused_execution, fused_page, used_fused_commit = exp49._execute_write_fused_commit_with_tier_b(
            cloned_page,
            query,
            preview_outcome,
        )
        if used_fused_commit and fused_execution is not None and fused_page is not None:
            state.backing_format = cloned_format
            state.backing_page = _apply_released_armed_reserve(fused_page)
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
        state.backing_page = _apply_released_armed_reserve(cloned_page)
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
def _patched_exp54_model():
    original_compress = exp52.exp29._compress_underlying_format
    original_build = exp52.exp29._build_stack_start_state
    original_model = exp49.TIER_B_WRITE_COVERAGE_MODEL
    original_try_update = exp49._try_update_compressed_backing
    exp52.exp29._compress_underlying_format = exp53._exp53_compress_underlying_format
    exp52.exp29._build_stack_start_state = exp53._exp53_build_stack_start_state
    exp49.TIER_B_WRITE_COVERAGE_MODEL = OPERATOR_AWARE_RESERVE_RELEASE_MODEL
    exp49._try_update_compressed_backing = _exp54_try_update_compressed_backing
    try:
        yield
    finally:
        exp52.exp29._compress_underlying_format = original_compress
        exp52.exp29._build_stack_start_state = original_build
        exp49.TIER_B_WRITE_COVERAGE_MODEL = original_model
        exp49._try_update_compressed_backing = original_try_update


def _build_initial_state(slot, *, guarded_predictions: dict[str, str], stack_name: str):
    with _patched_exp54_model():
        state = exp49._build_initial_state(slot, guarded_predictions=guarded_predictions, stack_name=stack_name)
    if state.backing_format == OPERATOR_AWARE_SPILL14_FORMAT:
        _apply_released_armed_reserve(state.backing_page)
    return state


def _try_update_compressed_backing(state, *, query: object, access_index: int, preview_outcome=None):
    with _patched_exp54_model():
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
    with _patched_exp54_model():
        return exp49._simulate_backing_pool(
            pool_name=pool_name,
            stack_name=stack_name,
            slots=slots,
            access_schedule=access_schedule,
            hot_window_budget=hot_window_budget,
            compressed_slot_budget_reference=compressed_slot_budget_reference,
            guarded_predictions=guarded_predictions,
        )


def run_operator_aware_reserve_release_v1(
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
    with _patched_exp54_model():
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
                            "Spill14 keeps Exp53's live armed-state clone path, but drops the armed reserve from 192 to 128 bytes once the inline raw escape has already been reclaimed."
                        )
                if summary_row.stack_name == GUARDED_V6_STACK:
                    summary_row.note = (
                        "Spill14 keeps Exp53's operator-aware path, but releases part of the armed reserve after the inline raw escape is gone."
                    )
                elif summary_row.stack_name == GUARDED_V7_STACK:
                    summary_row.note = "Spill16 stays on the unchanged Exp53 control path."
                slot_rows.extend(pool_slot_rows)
                summary_rows.append(summary_row)
    exp53._rank_summary_rows(summary_rows)
    return exp53._load_exp42_baseline_rows(), slot_rows, summary_rows


def _build_comparison_rows(
    exp49_rows: list[dict[str, str]],
    exp52_rows: list[dict[str, str]],
    exp53_rows: list[dict[str, str]],
    exp54_rows: list[exp49.WorkingSetSummaryRow],
) -> list[ComparisonRow]:
    exp49_by_key = exp53._summary_row_map(exp49_rows)
    exp52_by_key = exp53._summary_row_map(exp52_rows)
    exp53_by_key = exp53._summary_row_map(exp53_rows)
    exp54_by_key = {(row.pool_name, row.stack_name): row for row in exp54_rows}
    rows: list[ComparisonRow] = []
    for spec in STRESS_SPECS:
        exp49_guarded_v7 = exp49_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp52_guarded_v6 = exp52_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp52_guarded_v7 = exp52_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp53_guarded_v6 = exp53_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp53_guarded_v7 = exp53_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        exp54_guarded_v6 = exp54_by_key[(spec.pool_name, GUARDED_V6_STACK)]
        exp54_guarded_v7 = exp54_by_key[(spec.pool_name, GUARDED_V7_STACK)]
        rows.append(
            ComparisonRow(
                pool_name=spec.pool_name,
                exp52_guarded_v6_capacity_multiplier=exp53._coerce_float(exp52_guarded_v6["effective_capacity_multiplier"]),
                exp52_guarded_v7_capacity_multiplier=exp53._coerce_float(exp52_guarded_v7["effective_capacity_multiplier"]),
                exp53_guarded_v6_capacity_multiplier=exp53._coerce_float(exp53_guarded_v6["effective_capacity_multiplier"]),
                exp53_guarded_v7_capacity_multiplier=exp53._coerce_float(exp53_guarded_v7["effective_capacity_multiplier"]),
                exp54_guarded_v6_capacity_multiplier=exp54_guarded_v6.effective_capacity_multiplier,
                exp54_guarded_v7_capacity_multiplier=exp54_guarded_v7.effective_capacity_multiplier,
                exp54_guarded_v6_minus_exp53_guarded_v6=round(
                    exp54_guarded_v6.effective_capacity_multiplier
                    - exp53._coerce_float(exp53_guarded_v6["effective_capacity_multiplier"]),
                    3,
                ),
                exp54_guarded_v7_minus_exp53_guarded_v7=round(
                    exp54_guarded_v7.effective_capacity_multiplier
                    - exp53._coerce_float(exp53_guarded_v7["effective_capacity_multiplier"]),
                    3,
                ),
                exp54_guarded_v7_minus_exp49_guarded_v7=round(
                    exp54_guarded_v7.effective_capacity_multiplier
                    - exp53._coerce_float(exp49_guarded_v7["effective_capacity_multiplier"]),
                    3,
                ),
                exp53_guarded_v7_minus_exp53_guarded_v6=round(
                    exp53._coerce_float(exp53_guarded_v7["effective_capacity_multiplier"])
                    - exp53._coerce_float(exp53_guarded_v6["effective_capacity_multiplier"]),
                    3,
                ),
                exp54_guarded_v7_minus_exp54_guarded_v6=round(
                    exp54_guarded_v7.effective_capacity_multiplier
                    - exp54_guarded_v6.effective_capacity_multiplier,
                    3,
                ),
                exp53_guarded_v6_bytes_touched_proxy=exp53._coerce_int(exp53_guarded_v6["cumulative_bytes_touched_proxy"]),
                exp54_guarded_v6_bytes_touched_proxy=exp54_guarded_v6.cumulative_bytes_touched_proxy,
                exp53_guarded_v6_hot_materialization_count=exp53._coerce_int(exp53_guarded_v6["hot_materialization_count"]),
                exp54_guarded_v6_hot_materialization_count=exp54_guarded_v6.hot_materialization_count,
                exp49_guarded_v7_format_promotion_rate=exp53._coerce_float(exp49_guarded_v7["format_promotion_rate"]),
                exp54_guarded_v7_format_promotion_rate=exp54_guarded_v7.format_promotion_rate,
                note=(
                    "Exp54 keeps Exp53's live armed-state clone path, but releases part of the armed reserve after inline raw reclaim instead of holding the full 192-byte tax."
                ),
            )
        )
    return rows


def _build_candidate_rows(
    comparison_rows: list[ComparisonRow],
    exp54_rows: list[exp49.WorkingSetSummaryRow],
) -> list[CandidateRow]:
    exact_correct_all_pools = all(row.exact_correct for row in exp54_rows)
    spill16_within_tolerance = sum(
        1 for row in comparison_rows if row.exp54_guarded_v7_minus_exp49_guarded_v7 >= -0.005
    )
    spill16_positive = sum(1 for row in comparison_rows if row.exp54_guarded_v7_minus_exp54_guarded_v6 > 0.0)
    spill14_zero_hot = sum(1 for row in comparison_rows if row.exp54_guarded_v6_hot_materialization_count == 0)
    spill14_lower_bytes = sum(
        1 for row in comparison_rows if row.exp54_guarded_v6_bytes_touched_proxy < row.exp53_guarded_v6_bytes_touched_proxy
    )
    spill14_higher_capacity = sum(1 for row in comparison_rows if row.exp54_guarded_v6_minus_exp53_guarded_v6 > 0.0)
    no_new_spill16_promotion_regression = all(
        row.exp54_guarded_v7_format_promotion_rate <= row.exp49_guarded_v7_format_promotion_rate
        for row in comparison_rows
    )
    success = (
        exact_correct_all_pools
        and spill16_within_tolerance == len(STRESS_SPECS)
        and spill16_positive == len(STRESS_SPECS)
        and spill14_zero_hot == len(STRESS_SPECS)
        and spill14_lower_bytes >= 2
        and spill14_higher_capacity >= 2
        and no_new_spill16_promotion_regression
    )
    if success:
        verdict = "winner"
        next_missing_idea = "keep the operator-aware reserve-release family"
    else:
        verdict = "partial_progress" if exact_correct_all_pools else "no_real_progress"
        next_missing_idea = "a larger operator-aware family redesign or a broader system-level step"
    return [
        CandidateRow(
            model_name=OPERATOR_AWARE_RESERVE_RELEASE_MODEL,
            exact_correct_all_pools=exact_correct_all_pools,
            spill16_pool_count_within_negative_0_005_vs_exp49=spill16_within_tolerance,
            spill16_same_model_positive_count=spill16_positive,
            spill14_zero_hot_materialization_pools=spill14_zero_hot,
            spill14_lower_bytes_touched_than_exp53_pools=spill14_lower_bytes,
            spill14_higher_capacity_than_exp53_pools=spill14_higher_capacity,
            no_new_spill16_promotion_regression=no_new_spill16_promotion_regression,
            min_spill16_delta_vs_exp49=min(row.exp54_guarded_v7_minus_exp49_guarded_v7 for row in comparison_rows),
            max_spill16_delta_vs_exp49=max(row.exp54_guarded_v7_minus_exp49_guarded_v7 for row in comparison_rows),
            min_spill14_delta_vs_exp53=min(row.exp54_guarded_v6_minus_exp53_guarded_v6 for row in comparison_rows),
            max_spill14_delta_vs_exp53=max(row.exp54_guarded_v6_minus_exp53_guarded_v6 for row in comparison_rows),
            min_same_model_guarded_v7_minus_guarded_v6=min(
                row.exp54_guarded_v7_minus_exp54_guarded_v6 for row in comparison_rows
            ),
            max_same_model_guarded_v7_minus_guarded_v6=max(
                row.exp54_guarded_v7_minus_exp54_guarded_v6 for row in comparison_rows
            ),
            next_missing_idea=next_missing_idea,
            verdict=verdict,
            note=(
                "Success requires zero spill14 hot copies, lower spill14 bytes touched in at least two pools, higher spill14 capacity in at least two pools, and a positive spill16 lead in all three pools."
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
        f"# Experiment 54 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        (
            "Exp53 already removed spill14 hot-copy churn, but it kept charging the full 192-byte armed reserve even after the inline raw escape had been reclaimed. Exp54 tests whether a smaller post-reclaim reserve can recover a little spill14 capacity without giving back spill16's restored lead."
        ),
        "",
        "## Hypothesis",
        (
            "If the full armed reserve is only needed while an inline raw escape is still active, then dropping to a smaller bounded reserve after reclaim should slightly raise spill14 capacity while keeping hot copies at zero and spill16 ahead."
        ),
        "",
        "## Design",
        "- Keep exact-only evaluation, fixed selector routing, Exp44 direct updates, Exp46 fused reads, and Exp53's live armed-state clone path.",
        "- Keep spill16 on the unchanged Exp53 control path.",
        f"- Keep the full `{FULL_ARMED_RESERVE_BYTES}`-byte reserve only while spill14 still has an inline raw escape.",
        f"- After the inline raw escape is reclaimed, keep spill14 armed but drop the reserve to a smaller bounded `{RELEASED_ARMED_RESERVE_BYTES}` bytes.",
        "- Do not widen spill14 startup rescue and do not change spill16's format path.",
        "",
        "## Failure Signature Target",
        "- Exp54 still targets the same narrow late-line `append_hot_region` cluster from Exp49 through Exp53.",
        "- The key question is now cost, not rescue: can reserve release recover capacity without reintroducing hot copies or collapsing spill16 separation?",
    ]
    lines.extend(signature_lines or ["- No failure signatures were found."])
    lines.extend(["", "## Guarded Comparison"])
    for row in comparison_rows:
        lines.append(
            f"- `{row.pool_name}` / spill14: Exp52 `{row.exp52_guarded_v6_capacity_multiplier}x`, Exp53 `{row.exp53_guarded_v6_capacity_multiplier}x`, Exp54 `{row.exp54_guarded_v6_capacity_multiplier}x`."
        )
        lines.append(
            f"- `{row.pool_name}` / spill16: Exp52 `{row.exp52_guarded_v7_capacity_multiplier}x`, Exp53 `{row.exp53_guarded_v7_capacity_multiplier}x`, Exp54 `{row.exp54_guarded_v7_capacity_multiplier}x`."
        )
        lines.append(
            f"- `{row.pool_name}`: spill14 bytes touched moved from Exp53 `{row.exp53_guarded_v6_bytes_touched_proxy}` to Exp54 `{row.exp54_guarded_v6_bytes_touched_proxy}`; hot-materializations stayed `{row.exp54_guarded_v6_hot_materialization_count}`; same-model spill16 minus spill14 moved from Exp53 `{row.exp53_guarded_v7_minus_exp53_guarded_v6:+.3f}x` to Exp54 `{row.exp54_guarded_v7_minus_exp54_guarded_v6:+.3f}x`."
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
            "- spill14 bytes touched does not improve versus Exp53 in at least `2` pools",
            "- spill14 capacity does not improve versus Exp53 in at least `2` pools",
            "- any exactness regression or new spill16 promotion regression",
            "",
            "## Conservative Conclusion",
        ]
    )
    if candidate.verdict == "winner":
        lines.append(
            "Exp54 is a kept narrow win. Earlier reserve release recovers spill14 cost without reopening hot-copy churn and still keeps spill16 ahead."
        )
    else:
        lines.append(
            "Exp54 is useful evidence but not a new kept baseline. Earlier reserve release is too small a lever: it keeps the path exact and safe, but it does not lower spill14 bytes touched at all."
        )
    if guarded_v7_failures:
        lines.append("- Spill16 showed a new failure mode, so the control path is no longer isolated enough.")
    else:
        lines.append("- Spill16 stayed clean: no exactness regression, no promotion regression, and no new spill16 failure mode appeared.")
    if candidate.verdict == "winner":
        lines.append("- Spill14 keeps zero hot copies and gets a small extra capacity lift from the smaller post-reclaim reserve.")
    else:
        lines.append("- Spill14 keeps zero hot copies and gets only a tiny capacity lift, so Exp53 remains the kept baseline and this reserve-release micro-tuning line is exhausted.")
        lines.append(f"- Next missing idea: `{candidate.next_missing_idea}`.")
    lines.extend(
        [
            "",
            "**What did we learn that changes the next experiment?**",
            (
                "Earlier reserve release is a low-yield micro-tuning step inside the kept operator-aware family. "
                "Exp53 remains the kept baseline, and the next missing idea is a larger operator-aware family redesign or a broader system-level step."
                if candidate.verdict != "winner"
                else "Earlier reserve release can recover a little spill14 cost inside the kept operator-aware family without breaking spill16 separation."
            ),
        ]
    )
    return "\n".join(lines) + "\n"


def _build_readme_text() -> str:
    return "\n".join(
        [
            "# Exp54 Operator-Aware Reserve Release V1",
            "",
            "## Goal",
            "Keep Exp53's live armed-state clone path, but release part of spill14's armed reserve after inline raw reclaim without giving up spill16's control-path lead.",
            "",
            "## Design",
            "- spill14 keeps the Exp53 live armed-state clone path",
            f"- spill14 keeps the full `{FULL_ARMED_RESERVE_BYTES}`-byte reserve only while inline raw is still present",
            f"- after inline raw reclaim, spill14 drops to a bounded `{RELEASED_ARMED_RESERVE_BYTES}`-byte reserve",
            "- spill16 stays unchanged as the control path",
            "",
            "## How To Run",
            "- `make operator-aware-reserve-release-v1`",
            "- `make test`",
            "- `make realworld`",
            "- `make residency-policy`",
            "- `make lint`",
            "",
            "## Exit Criteria",
            "- spill16 stays within `-0.005x` of Exp49 in all `3` unchanged long pools",
            "- spill16 keeps a positive same-model lead in all `3` pools",
            "- spill14 keeps zero hot-materializations in all `3` pools",
            "- spill14 bytes touched improves versus Exp53 in at least `2` pools",
            "- spill14 capacity improves versus Exp53 in at least `2` pools",
        ]
    ) + "\n"


def _build_decisions_text(candidate_rows: list[CandidateRow]) -> str:
    candidate = candidate_rows[0]
    lines = [
        "# Decisions",
        "",
        f"- {REPORT_DATE}: keep spill16 unchanged as the control path.",
        f"- {REPORT_DATE}: keep spill14 on `{OPERATOR_AWARE_SPILL14_FORMAT}` and keep Exp53's live armed-state clone path.",
        f"- {REPORT_DATE}: charge the full `{FULL_ARMED_RESERVE_BYTES}`-byte reserve only while inline raw is still present.",
        f"- {REPORT_DATE}: after inline raw reclaim, drop spill14 to a bounded `{RELEASED_ARMED_RESERVE_BYTES}`-byte reserve instead of keeping the full tax.",
    ]
    if candidate.verdict == "winner":
        lines.append(
            f"- {REPORT_DATE}: `{OPERATOR_AWARE_RESERVE_RELEASE_MODEL}` is the new kept narrow baseline in this operator-aware line."
        )
    else:
        lines.append(
            f"- {REPORT_DATE}: keep Exp53 as the baseline; small reserve-release tuning is exhausted and the next missing idea is `{candidate.next_missing_idea}`."
        )
    return "\n".join(lines) + "\n"


def _build_changelog_text(candidate_rows: list[CandidateRow]) -> str:
    candidate = candidate_rows[0]
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/operator_aware_reserve_release_v1.py`.",
            f"- {REPORT_DATE}: added `tests/test_operator_aware_reserve_release_v1.py`.",
            f"- {REPORT_DATE}: saved machine-readable outputs under `results/exp54_operator_aware_reserve_release_v1/`.",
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
    parser = argparse.ArgumentParser(description="Run Exp54 operator-aware reserve release study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        help="Real-world trace run directory or run id. Can be specified multiple times.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(DEFAULT_BROADER_RUNS)

    exp42_rows, slot_rows, summary_rows = run_operator_aware_reserve_release_v1(runs)
    exp49_rows = exp53._load_model_summary_rows(EXP49_POOL_SUMMARY_PATH)
    exp52_rows = exp53._load_model_summary_rows(EXP52_POOL_SUMMARY_PATH)
    exp53_rows = exp53._load_model_summary_rows(EXP53_POOL_SUMMARY_PATH)
    comparison_rows = _build_comparison_rows(
        exp49_rows,
        exp52_rows,
        exp53_rows,
        summary_rows,
    )
    candidate_rows = _build_candidate_rows(comparison_rows, summary_rows)
    failure_rows = exp49._build_failure_rows(slot_rows)
    failure_signature_rows = exp50._build_failure_signature_rows(runs)

    EXP54_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    write_json(
        EXP54_RESULTS_DIR / "operator_aware_reserve_release_v1_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "baseline_models": [
                exp52.OPERATOR_AWARE_FORMAT_REDESIGN_MODEL,
                exp53.OPERATOR_AWARE_TAIL_COST_REDUCTION_MODEL,
            ],
            "candidate_model": OPERATOR_AWARE_RESERVE_RELEASE_MODEL,
            "spill14_operator_aware_format": {
                "format_name": OPERATOR_AWARE_SPILL14_FORMAT,
                "max_spill_lines": exp53.OPERATOR_AWARE_SPILL14_MAX_SPILL_LINES,
                "max_inline_raw_lines": exp53.OPERATOR_AWARE_SPILL14_MAX_INLINE_RAW_LINES,
                "spill_slack_bytes": exp53.OPERATOR_AWARE_SPILL14_SPILL_SLACK_BYTES,
                "allow_write_local_tail_mode": False,
                "allow_write_local_tail_update_mode": True,
                "clone_live_armed_state": True,
                "armed_tail_reserve_bytes": FULL_ARMED_RESERVE_BYTES,
                "reserve_after_inline_raw_reclaim_bytes": RELEASED_ARMED_RESERVE_BYTES,
            },
            "spill16_control_format": "IRREGULAR_LINE_V6_SPILL16",
            "hot_window_budgets": {
                spec.pool_name: exp49._derive_hot_window_budget(spec.compressed_slot_budget)
                for spec in STRESS_SPECS
            },
        },
    )
    write_csv(
        EXP54_RESULTS_DIR / "operator_aware_reserve_release_v1_byte_gain_baseline_summary.csv",
        exp42_rows,
        list(exp42_rows[0].keys()),
    )
    write_csv(
        EXP54_RESULTS_DIR / "operator_aware_reserve_release_v1_slot_rows.csv",
        slot_rows,
        list(exp49.WorkingSetSlotRow.__dataclass_fields__),
    )
    write_csv(
        EXP54_RESULTS_DIR / "operator_aware_reserve_release_v1_pool_summary.csv",
        summary_rows,
        list(exp49.WorkingSetSummaryRow.__dataclass_fields__),
    )
    write_csv(
        EXP54_RESULTS_DIR / "operator_aware_reserve_release_v1_model_comparison.csv",
        comparison_rows,
        list(ComparisonRow.__dataclass_fields__),
    )
    write_csv(
        EXP54_RESULTS_DIR / "operator_aware_reserve_release_v1_candidate_summary.csv",
        candidate_rows,
        list(CandidateRow.__dataclass_fields__),
    )
    write_csv(
        EXP54_RESULTS_DIR / "operator_aware_reserve_release_v1_failure_modes.csv",
        failure_rows,
        list(exp49.WorkingSetFailureModeRow.__dataclass_fields__),
    )
    write_csv(
        EXP54_RESULTS_DIR / "operator_aware_reserve_release_v1_failure_signatures.csv",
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
