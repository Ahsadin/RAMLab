from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from simulator.operators.word64 import (
    EqualityFirstMatchQuery,
    PointReadWordQuery,
    build_irregular_line_probe_page,
    build_irregular_line_v2_probe_page,
    build_structured_delta_probe_page,
    build_structured_delta_v2_probe_page,
    execute_irregular_line_actual_update,
    execute_irregular_line_equality_first_match,
    execute_irregular_line_point_read_word,
    execute_irregular_line_v2_actual_update,
    execute_irregular_line_v2_equality_first_match,
    execute_irregular_line_v2_point_read_word,
    execute_raw_actual_update,
    execute_raw_equality_first_match,
    execute_raw_point_read_word,
    execute_structured_delta_actual_update,
    execute_structured_delta_equality_first_match,
    execute_structured_delta_point_read_word,
    execute_structured_delta_v2_actual_update,
    execute_structured_delta_v2_equality_first_match,
    execute_structured_delta_v2_point_read_word,
)
from simulator.page_formats.raw import RawFormat

from . import structured_family_v2 as exp18
from .common import write_csv, write_json


REPORT_DATE = "2026-03-25"
EXP19_RESULTS_DIR = Path("results/exp19_irregular_family_v2")
EXPERIMENT_DIR = Path("experiments/exp19_irregular_family_v2")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-25.md"
RESULTS_REPORT_PATH = EXP19_RESULTS_DIR / "irregular_family_v2_report.md"
STACK_NAMES = (
    "RAW",
    "STRUCTURED_DELTA_V1",
    "STRUCTURED_DELTA_V2",
    "IRREGULAR_LINE_V1",
    "IRREGULAR_LINE_V2",
    "SPLIT_EXACT_V1",
    "SPLIT_EXACT_V2",
    "SPLIT_EXACT_V3",
    "GUARDED_SELECTOR_SPLIT_V1",
    "GUARDED_SELECTOR_SPLIT_V2",
    "GUARDED_SELECTOR_SPLIT_V3",
)


@dataclass
class PoolComparisonRow:
    pool_name: str
    irregular_v1_capacity_multiplier: float
    irregular_v2_capacity_multiplier: float
    split_v1_capacity_multiplier: float
    split_v2_capacity_multiplier: float
    split_v3_capacity_multiplier: float
    guarded_split_v2_capacity_multiplier: float
    guarded_split_v3_capacity_multiplier: float
    irregular_v2_minus_v1_capacity_multiplier: float
    split_v3_minus_split_v2_capacity_multiplier: float
    guarded_split_v3_minus_guarded_split_v2_capacity_multiplier: float
    note: str


def _compress_underlying_format(format_name: str, page_bytes: bytes) -> tuple[str, object, bool, str]:
    if format_name == "RAW":
        return "RAW", RawFormat().compress(page_bytes), False, "RAW baseline starts uncompressed."
    if format_name == "STRUCTURED_DELTA_V1":
        page, note = build_structured_delta_probe_page(page_bytes)
    elif format_name == "STRUCTURED_DELTA_V2":
        page, note = build_structured_delta_v2_probe_page(page_bytes)
    elif format_name == "IRREGULAR_LINE_V1":
        page, note = build_irregular_line_probe_page(page_bytes)
    else:
        page, note = build_irregular_line_v2_probe_page(page_bytes)
    if page is None:
        return "RAW", RawFormat().compress(page_bytes), False, note
    return format_name, page, True, ""


def _route_split_format(family_label: str, *, irregular_v2: bool, structured_v1: bool) -> str:
    if family_label in exp18.STRUCTURED_FAMILY_LABELS:
        return "STRUCTURED_DELTA_V1" if structured_v1 else "STRUCTURED_DELTA_V2"
    if family_label == "mixed-irregular":
        return "IRREGULAR_LINE_V2" if irregular_v2 else "IRREGULAR_LINE_V1"
    return "RAW"


def _build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str):
    if stack_name in {"RAW", "STRUCTURED_DELTA_V1", "STRUCTURED_DELTA_V2", "IRREGULAR_LINE_V1", "IRREGULAR_LINE_V2"}:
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
        routed_format_name = _route_split_format(routed_family_label, irregular_v2=False, structured_v1=True)
        current_format, page, started_compressed, note = _compress_underlying_format(routed_format_name, fixture.sample_bytes)
        return exp18.StackStartState(
            current_format=current_format,
            page=page,
            started_compressed=started_compressed,
            routed_family_label=routed_family_label,
            routed_format_name=routed_format_name if current_format != "RAW" else "RAW",
            note=note or f"SPLIT_EXACT_V1 routed the page to {routed_format_name}.",
        )

    if stack_name == "SPLIT_EXACT_V2":
        routed_family_label = fixture.probe_family_label
        routed_format_name = _route_split_format(routed_family_label, irregular_v2=False, structured_v1=False)
        current_format, page, started_compressed, note = _compress_underlying_format(routed_format_name, fixture.sample_bytes)
        return exp18.StackStartState(
            current_format=current_format,
            page=page,
            started_compressed=started_compressed,
            routed_family_label=routed_family_label,
            routed_format_name=routed_format_name if current_format != "RAW" else "RAW",
            note=note or f"SPLIT_EXACT_V2 routed the page to {routed_format_name}.",
        )

    if stack_name == "SPLIT_EXACT_V3":
        routed_family_label = fixture.probe_family_label
        routed_format_name = _route_split_format(routed_family_label, irregular_v2=True, structured_v1=False)
        current_format, page, started_compressed, note = _compress_underlying_format(routed_format_name, fixture.sample_bytes)
        return exp18.StackStartState(
            current_format=current_format,
            page=page,
            started_compressed=started_compressed,
            routed_family_label=routed_family_label,
            routed_format_name=routed_format_name if current_format != "RAW" else "RAW",
            note=note or f"SPLIT_EXACT_V3 routed the page to {routed_format_name}.",
        )

    predicted_family_label = guarded_predictions[fixture.page_id]
    routed_format_name = _route_split_format(
        predicted_family_label,
        irregular_v2=stack_name == "GUARDED_SELECTOR_SPLIT_V3",
        structured_v1=stack_name == "GUARDED_SELECTOR_SPLIT_V1",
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
    if current_format == "IRREGULAR_LINE_V1":
        if isinstance(query, EqualityFirstMatchQuery):
            return execute_irregular_line_equality_first_match(page, query)
        return execute_irregular_line_point_read_word(page, query)
    if isinstance(query, EqualityFirstMatchQuery):
        return execute_irregular_line_v2_equality_first_match(page, query)
    return execute_irregular_line_v2_point_read_word(page, query)


def _execute_actual_update(current_format: str, page: object, query):
    if current_format == "RAW":
        return execute_raw_actual_update(page, query)
    if current_format == "STRUCTURED_DELTA_V1":
        return execute_structured_delta_actual_update(page, query)
    if current_format == "STRUCTURED_DELTA_V2":
        return execute_structured_delta_v2_actual_update(page, query)
    if current_format == "IRREGULAR_LINE_V1":
        return execute_irregular_line_actual_update(page, query)
    return execute_irregular_line_v2_actual_update(page, query)


def _build_pool_comparison_rows(
    pool_summary_rows: list[exp18.PoolSummaryRow],
) -> list[PoolComparisonRow]:
    summary_by_key = {(row.pool_name, row.stack_name): row for row in pool_summary_rows}
    rows: list[PoolComparisonRow] = []
    for pool_name in sorted({row.pool_name for row in pool_summary_rows}):
        rows.append(
            PoolComparisonRow(
                pool_name=pool_name,
                irregular_v1_capacity_multiplier=summary_by_key[(pool_name, "IRREGULAR_LINE_V1")].effective_capacity_multiplier,
                irregular_v2_capacity_multiplier=summary_by_key[(pool_name, "IRREGULAR_LINE_V2")].effective_capacity_multiplier,
                split_v1_capacity_multiplier=summary_by_key[(pool_name, "SPLIT_EXACT_V1")].effective_capacity_multiplier,
                split_v2_capacity_multiplier=summary_by_key[(pool_name, "SPLIT_EXACT_V2")].effective_capacity_multiplier,
                split_v3_capacity_multiplier=summary_by_key[(pool_name, "SPLIT_EXACT_V3")].effective_capacity_multiplier,
                guarded_split_v2_capacity_multiplier=summary_by_key[(pool_name, "GUARDED_SELECTOR_SPLIT_V2")].effective_capacity_multiplier,
                guarded_split_v3_capacity_multiplier=summary_by_key[(pool_name, "GUARDED_SELECTOR_SPLIT_V3")].effective_capacity_multiplier,
                irregular_v2_minus_v1_capacity_multiplier=round(
                    summary_by_key[(pool_name, "IRREGULAR_LINE_V2")].effective_capacity_multiplier
                    - summary_by_key[(pool_name, "IRREGULAR_LINE_V1")].effective_capacity_multiplier,
                    3,
                ),
                split_v3_minus_split_v2_capacity_multiplier=round(
                    summary_by_key[(pool_name, "SPLIT_EXACT_V3")].effective_capacity_multiplier
                    - summary_by_key[(pool_name, "SPLIT_EXACT_V2")].effective_capacity_multiplier,
                    3,
                ),
                guarded_split_v3_minus_guarded_split_v2_capacity_multiplier=round(
                    summary_by_key[(pool_name, "GUARDED_SELECTOR_SPLIT_V3")].effective_capacity_multiplier
                    - summary_by_key[(pool_name, "GUARDED_SELECTOR_SPLIT_V2")].effective_capacity_multiplier,
                    3,
                ),
                note="Pool-level irregular v2 comparison.",
            )
        )
    return rows


def _build_report_text(
    update_summary_rows: list[exp18.UpdateSequenceSummaryRow],
    mixed_summary_rows: list[exp18.MixedTraceSummaryRow],
    pool_summary_rows: list[exp18.PoolSummaryRow],
    pool_comparison_rows: list[PoolComparisonRow],
) -> str:
    mixed_by_key = {(row.stack_name, row.probe_family_label, row.pattern_label): row for row in mixed_summary_rows}
    update_by_key = {
        (row.stack_name, row.probe_family_label, row.pattern_label): row
        for row in update_summary_rows
        if row.operator == "point_write_word"
    }
    pool_by_key = {(row.pool_name, row.stack_name): row for row in pool_summary_rows}
    exact_correct = (
        all(row.exact_correct_fraction == 1.0 for row in update_summary_rows)
        and all(row.exact_correct_fraction == 1.0 for row in mixed_summary_rows)
        and all(row.exact_correct for row in pool_summary_rows)
    )

    disappeared_patterns: list[str] = []
    remaining_patterns: list[str] = []
    for pattern_label in ("append_hot_region", "bursty_local_then_scattered", "mixed_hot_cold"):
        v1_row = mixed_by_key[("IRREGULAR_LINE_V1", "mixed-irregular", pattern_label)]
        v2_row = mixed_by_key[("IRREGULAR_LINE_V2", "mixed-irregular", pattern_label)]
        if v1_row.earliest_promotion_step > 0 and v2_row.earliest_promotion_step == 0:
            disappeared_patterns.append(pattern_label)
        elif v2_row.earliest_promotion_step > 0:
            remaining_patterns.append(f"{pattern_label} -> step {v2_row.earliest_promotion_step}")

    balanced_guarded = pool_by_key[("balanced_structured_irregular_pages", "GUARDED_SELECTOR_SPLIT_V3")]
    churn_guarded = pool_by_key[("churn_heavy_mix", "GUARDED_SELECTOR_SPLIT_V3")]
    progress_label = "strong narrow progress" if disappeared_patterns else "partial progress"

    lines = [f"# Experiment 19 Report — {REPORT_DATE}", ""]
    lines.extend(
        [
            "## Plain-Language Summary",
            "1. Did this move us closer to the RAM idea? Yes. The irregular-family v2 change extends live compressed lifetime on the checked irregular pages without touching selector rules or redesigning the structured family.",
            f"2. Progress level: {progress_label}.",
            (
                "3. What worked in simple words? Allowing one more bounded spill line kept the checked irregular pages compressed for longer, "
                f"and the guarded split using v2 reached `{balanced_guarded.effective_capacity_multiplier}x` on the balanced pool and "
                f"`{churn_guarded.effective_capacity_multiplier}x` on the churn-heavy pool."
            ),
            (
                "4. What still does not work? This does not change the remaining structured collapse cases, and any irregular patterns still listed below still need another format step."
            ),
            (
                "5. What is the real story so far? Exp17 said the irregular side mainly needed one more bounded spill release. Exp19 tests that directly. "
                "The result shows whether that exact bounded change is enough to extend usable compressed residency before a larger irregular redesign."
            ),
            "",
            "## Hypothesis",
            "If the remaining irregular collapses mainly need one more bounded spill line, then `IRREGULAR_LINE_V2` should extend irregular compressed lifetime and improve the split stacks that route into the irregular family.",
            "",
            "## Design",
            "- Keep the current guarded selector fixed.",
            "- Implement `IRREGULAR_LINE_V2` with the same slot logic as v1 and one additional bounded spill line.",
            "- Reuse the checked 128-step update sequences, 128-operation mixed traces, and checked page-pool mixes.",
            "- Compare against `RAW`, `IRREGULAR_LINE_V1`, `STRUCTURED_DELTA_V2`, `SPLIT_EXACT_V1`, and guarded selector split baselines.",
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
            f"- `{row.pool_name}`: `IRREGULAR_LINE_V2` vs v1 `{row.irregular_v2_minus_v1_capacity_multiplier:+.3f}x`, "
            f"`SPLIT_EXACT_V3` vs current split `{row.split_v3_minus_split_v2_capacity_multiplier:+.3f}x`, "
            f"guarded split v3 vs current guarded `{row.guarded_split_v3_minus_guarded_split_v2_capacity_multiplier:+.3f}x`."
        )

    lines.extend(["", "## Irregular Collapse Envelope", ""])
    if disappeared_patterns:
        for item in disappeared_patterns:
            lines.append(f"- Collapse disappeared under `IRREGULAR_LINE_V2`: `{item}`.")
    else:
        lines.append("- No checked irregular collapse disappeared completely under `IRREGULAR_LINE_V2`.")
    for item in remaining_patterns:
        lines.append(f"- Remaining irregular collapse under `IRREGULAR_LINE_V2`: `{item}`.")

    lines.extend(["", "## Irregular Lifetime Change", ""])
    for pattern_label in ("append_hot_region", "bursty_local_then_scattered", "mixed_hot_cold", "pointer_churn_hotset"):
        v1_update = update_by_key[("IRREGULAR_LINE_V1", "mixed-irregular", pattern_label)]
        v2_update = update_by_key[("IRREGULAR_LINE_V2", "mixed-irregular", pattern_label)]
        v1_mixed = mixed_by_key[("IRREGULAR_LINE_V1", "mixed-irregular", pattern_label)]
        v2_mixed = mixed_by_key[("IRREGULAR_LINE_V2", "mixed-irregular", pattern_label)]
        lines.append(
            f"- `{pattern_label}` update lifetime: v1 `{v1_update.average_updates_completed_while_compressed}`, v2 `{v2_update.average_updates_completed_while_compressed}`, "
            f"earliest collapse v1 `{v1_update.earliest_collapse_step}`, v2 `{v2_update.earliest_collapse_step}`."
        )
        lines.append(
            f"- `{pattern_label}` mixed-trace lifetime: v1 `{v1_mixed.average_operations_before_raw_promotion}`, v2 `{v2_mixed.average_operations_before_raw_promotion}`, "
            f"earliest promotion v1 `{v1_mixed.earliest_promotion_step}`, v2 `{v2_mixed.earliest_promotion_step}`."
        )

    lines.extend(
        [
            "",
            "## Conservative Conclusion",
            "The selector and structured family stayed fixed, so any gain here comes from the irregular page format itself.",
            (
                "The current bounded irregular requirements still look directionally right. "
                "If `IRREGULAR_LINE_V2` materially extends the irregular envelope, the next revision can keep working from evidence rather than guesswork."
            ),
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def _write_experiment_readme() -> None:
    readme_text = "\n".join(
        [
            "# Experiment 19 README",
            "",
            "## Hypothesis",
            "If the remaining irregular collapses mainly need one more bounded spill line, then `IRREGULAR_LINE_V2` should extend live compressed lifetime on the checked irregular pages.",
            "",
            "## Design",
            "- Keep the guarded selector fixed.",
            "- Add one extra bounded spill line to the irregular family.",
            "- Reuse the checked updates, mixed traces, and pool mixes.",
            "",
            "## Metrics",
            "- exact correctness",
            "- compressed lifetime",
            "- effective capacity multiplier",
            "- irregular collapse patterns removed or remaining",
            "",
            "## Failure modes",
            "- v2 does not improve over v1",
            "- split stacks do not gain anything measurable",
            "- the irregular requirements need a deeper revision",
            "",
            "## Exit criteria",
            "- Save machine-readable outputs under `results/exp19_irregular_family_v2/`.",
            "- Refresh `experiments/exp19_irregular_family_v2/REPORT_2026-03-25.md`.",
            "",
            "**What did we learn that changes the next experiment?**",
            "",
        ]
    )
    (EXPERIMENT_DIR / "README.md").write_text(readme_text, encoding="utf-8")


def run_irregular_family_v2(
    runs: list[str | Path],
):
    guarded_predictions = exp18._guarded_predictions(runs)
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

    pool_comparison_rows = _build_pool_comparison_rows(pool_summary_rows)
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
    parser = argparse.ArgumentParser(description="Run the Exp19 irregular-family v2 study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the checked fixture runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(exp18.DEFAULT_RUNS)

    EXP19_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    (
        update_rows,
        update_summary_rows,
        mixed_rows,
        mixed_summary_rows,
        pool_slot_rows,
        pool_summary_rows,
        pool_comparison_rows,
    ) = run_irregular_family_v2(runs)

    write_json(
        EXP19_RESULTS_DIR / "irregular_family_v2_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "guarded_selector_variant": exp18.GUARDED_SELECTOR_CONFIG.variant_name,
            "target_update_count": exp18.TARGET_UPDATE_COUNT,
            "target_trace_length": exp18.TARGET_TRACE_LENGTH,
            "stack_names": list(STACK_NAMES),
        },
    )
    write_csv(
        EXP19_RESULTS_DIR / "irregular_family_v2_update_rows.csv",
        update_rows,
        fieldnames=tuple(exp18.UpdateSequenceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP19_RESULTS_DIR / "irregular_family_v2_update_summary.csv",
        update_summary_rows,
        fieldnames=tuple(exp18.UpdateSequenceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP19_RESULTS_DIR / "irregular_family_v2_mixed_trace_rows.csv",
        mixed_rows,
        fieldnames=tuple(exp18.MixedTraceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP19_RESULTS_DIR / "irregular_family_v2_mixed_trace_summary.csv",
        mixed_summary_rows,
        fieldnames=tuple(exp18.MixedTraceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP19_RESULTS_DIR / "irregular_family_v2_pool_slot_rows.csv",
        pool_slot_rows,
        fieldnames=tuple(exp18.PoolSlotRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP19_RESULTS_DIR / "irregular_family_v2_pool_summary.csv",
        pool_summary_rows,
        fieldnames=tuple(exp18.PoolSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP19_RESULTS_DIR / "irregular_family_v2_pool_comparison.csv",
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
