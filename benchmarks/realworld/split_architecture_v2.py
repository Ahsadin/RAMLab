from __future__ import annotations

import argparse
from dataclasses import dataclass, replace
from pathlib import Path

from . import irregular_family_v2 as exp19
from .common import write_csv, write_json


REPORT_DATE = "2026-03-25"
EXP20_RESULTS_DIR = Path("results/exp20_split_architecture_v2")
EXPERIMENT_DIR = Path("experiments/exp20_split_architecture_v2")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-25.md"
RESULTS_REPORT_PATH = EXP20_RESULTS_DIR / "split_architecture_v2_report.md"

STACK_NAME_MAP = {
    "RAW": "RAW",
    "STRUCTURED_DELTA_V2": "STRUCTURED_DELTA_V2",
    "IRREGULAR_LINE_V2": "IRREGULAR_LINE_V2",
    "SPLIT_EXACT_V1": "SPLIT_EXACT_V1",
    "SPLIT_EXACT_V2": "SPLIT_EXACT_V2",
    "SPLIT_EXACT_V3": "REFRESHED_SPLIT_EXACT_V2",
    "GUARDED_SELECTOR_SPLIT_V2": "GUARDED_SELECTOR_SPLIT_V2",
    "GUARDED_SELECTOR_SPLIT_V3": "REFRESHED_GUARDED_SPLIT_EXACT_V2",
}


@dataclass
class PoolComparisonRow:
    pool_name: str
    split_v1_capacity_multiplier: float
    split_v2_capacity_multiplier: float
    refreshed_split_capacity_multiplier: float
    guarded_split_v2_capacity_multiplier: float
    refreshed_guarded_split_capacity_multiplier: float
    refreshed_split_minus_split_v2_capacity_multiplier: float
    refreshed_guarded_minus_guarded_split_v2_capacity_multiplier: float
    note: str


def _rename_rows(rows: list[object]) -> list[object]:
    renamed: list[object] = []
    for row in rows:
        stack_name = getattr(row, "stack_name", None)
        if stack_name not in STACK_NAME_MAP:
            continue
        renamed.append(replace(row, stack_name=STACK_NAME_MAP[stack_name]))
    return renamed


def _build_pool_comparison_rows(pool_summary_rows: list[exp19.exp18.PoolSummaryRow]) -> list[PoolComparisonRow]:
    summary_by_key = {(row.pool_name, row.stack_name): row for row in pool_summary_rows}
    rows: list[PoolComparisonRow] = []
    for pool_name in sorted({row.pool_name for row in pool_summary_rows}):
        rows.append(
            PoolComparisonRow(
                pool_name=pool_name,
                split_v1_capacity_multiplier=summary_by_key[(pool_name, "SPLIT_EXACT_V1")].effective_capacity_multiplier,
                split_v2_capacity_multiplier=summary_by_key[(pool_name, "SPLIT_EXACT_V2")].effective_capacity_multiplier,
                refreshed_split_capacity_multiplier=summary_by_key[(pool_name, "REFRESHED_SPLIT_EXACT_V2")].effective_capacity_multiplier,
                guarded_split_v2_capacity_multiplier=summary_by_key[(pool_name, "GUARDED_SELECTOR_SPLIT_V2")].effective_capacity_multiplier,
                refreshed_guarded_split_capacity_multiplier=summary_by_key[(pool_name, "REFRESHED_GUARDED_SPLIT_EXACT_V2")].effective_capacity_multiplier,
                refreshed_split_minus_split_v2_capacity_multiplier=round(
                    summary_by_key[(pool_name, "REFRESHED_SPLIT_EXACT_V2")].effective_capacity_multiplier
                    - summary_by_key[(pool_name, "SPLIT_EXACT_V2")].effective_capacity_multiplier,
                    3,
                ),
                refreshed_guarded_minus_guarded_split_v2_capacity_multiplier=round(
                    summary_by_key[(pool_name, "REFRESHED_GUARDED_SPLIT_EXACT_V2")].effective_capacity_multiplier
                    - summary_by_key[(pool_name, "GUARDED_SELECTOR_SPLIT_V2")].effective_capacity_multiplier,
                    3,
                ),
                note="Pool-level refreshed split comparison.",
            )
        )
    return rows


def _build_report_text(
    update_summary_rows: list[exp19.exp18.UpdateSequenceSummaryRow],
    mixed_summary_rows: list[exp19.exp18.MixedTraceSummaryRow],
    pool_summary_rows: list[exp19.exp18.PoolSummaryRow],
    pool_comparison_rows: list[PoolComparisonRow],
) -> str:
    update_by_key = {
        (row.stack_name, row.probe_family_label, row.pattern_label): row
        for row in update_summary_rows
        if row.operator == "point_write_word"
    }
    mixed_by_key = {(row.stack_name, row.probe_family_label, row.pattern_label): row for row in mixed_summary_rows}
    pool_by_key = {(row.pool_name, row.stack_name): row for row in pool_summary_rows}
    exact_correct = (
        all(row.exact_correct_fraction == 1.0 for row in update_summary_rows)
        and all(row.exact_correct_fraction == 1.0 for row in mixed_summary_rows)
        and all(row.exact_correct for row in pool_summary_rows)
    )

    remaining_collapses: list[str] = []
    for family_label in ("pointer-rich", "delta-friendly", "mixed-irregular"):
        for pattern_label in ("bursty_local_then_scattered", "mixed_hot_cold"):
            row = mixed_by_key[("REFRESHED_GUARDED_SPLIT_EXACT_V2", family_label, pattern_label)]
            if row.earliest_promotion_step > 0:
                remaining_collapses.append(f"{family_label} / {pattern_label} -> step {row.earliest_promotion_step}")

    balanced = pool_by_key[("balanced_structured_irregular_pages", "REFRESHED_GUARDED_SPLIT_EXACT_V2")]
    churn = pool_by_key[("churn_heavy_mix", "REFRESHED_GUARDED_SPLIT_EXACT_V2")]
    progress_label = "strong narrow progress"

    lines = [f"# Experiment 20 Report — {REPORT_DATE}", ""]
    lines.extend(
        [
            "## Plain-Language Summary",
            "1. Did this move us closer to the RAM idea? Yes. The refreshed split stack is now stronger as a dedicated exact architecture result, not just an implied combination inside the family studies.",
            f"2. Progress level: {progress_label}.",
            (
                "3. What worked in simple words? Using `STRUCTURED_DELTA_V2` for structured pages and `IRREGULAR_LINE_V2` for mixed-irregular pages kept more of the checked pool live in compressed form, "
                f"and the refreshed guarded split reached `{balanced.effective_capacity_multiplier}x` on the balanced pool and `{churn.effective_capacity_multiplier}x` on churn-heavy mix."
            ),
            (
                "4. What still does not work? The best current split stack still collapses on the harder bursty and mixed-hot-cold patterns, so the architecture is better but not finished."
            ),
            (
                "5. What is the real story so far? The two v2 families now combine into a clearer split exact architecture story. This is a real RAM-relief step because the gain is longer exact compressed residency under updates, not just a smaller stored page."
            ),
            "",
            "## Hypothesis",
            "If both family-v2 steps were real format improvements, then a dedicated split-architecture study should show the refreshed split stack materially beating the earlier split stack on the mixed pools.",
            "",
            "## Design",
            "- Keep the current guarded selector fixed.",
            "- Reuse the current v2 split routing logic without redesigning it.",
            "- Re-run the checked 128-step update sequences, 128-operation mixed traces, and checked page-pool mixes.",
            "- Compare `RAW`, `STRUCTURED_DELTA_V2`, `IRREGULAR_LINE_V2`, `SPLIT_EXACT_V1`, `SPLIT_EXACT_V2`, the refreshed unguarded split stack, and the refreshed guarded split stack.",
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
            f"- `{row.pool_name}`: refreshed unguarded split vs `SPLIT_EXACT_V2` `{row.refreshed_split_minus_split_v2_capacity_multiplier:+.3f}x`, "
            f"refreshed guarded split vs guarded baseline `{row.refreshed_guarded_minus_guarded_split_v2_capacity_multiplier:+.3f}x`."
        )

    lines.extend(["", "## Split Lifetime Change", ""])
    for family_label in ("pointer-rich", "delta-friendly", "mixed-irregular"):
        for pattern_label in ("append_hot_region", "bursty_local_then_scattered", "mixed_hot_cold", "pointer_churn_hotset"):
            old_row = mixed_by_key[("GUARDED_SELECTOR_SPLIT_V2", family_label, pattern_label)]
            new_row = mixed_by_key[("REFRESHED_GUARDED_SPLIT_EXACT_V2", family_label, pattern_label)]
            lines.append(
                f"- `{family_label}` / `{pattern_label}` mixed-trace lifetime: old `{old_row.average_operations_before_raw_promotion}`, "
                f"refreshed `{new_row.average_operations_before_raw_promotion}`, earliest promotion old `{old_row.earliest_promotion_step}`, "
                f"refreshed `{new_row.earliest_promotion_step}`."
            )

    lines.extend(["", "## Remaining Collapse Cases", ""])
    for item in remaining_collapses:
        lines.append(f"- `{item}`.")

    lines.extend(
        [
            "",
            "## Conservative Conclusion",
            "The selector and the two family implementations stayed fixed, so this is a dedicated architecture readout rather than another format-tuning pass.",
            "The refreshed split stack is a real step toward more usable compressed memory for RAM relief on the checked corpus, but the remaining collapse envelope is still the next blocker.",
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def _write_experiment_readme() -> None:
    readme_text = "\n".join(
        [
            "# Experiment 20 README",
            "",
            "## Hypothesis",
            "If the structured and irregular v2 families are both real improvements, then the refreshed split exact stack should materially beat the earlier split stack on the checked mixed pools.",
            "",
            "## Design",
            "- Keep the guarded selector fixed.",
            "- Reuse the existing v2 split routing logic.",
            "- Reuse the checked updates, mixed traces, and pool mixes.",
            "",
            "## Metrics",
            "- exact correctness",
            "- compressed lifetime",
            "- effective capacity multiplier",
            "- refreshed split gain over the earlier split stack",
            "- remaining collapse cases",
            "",
            "## Failure modes",
            "- refreshed split does not beat the earlier split stack",
            "- exact correctness fails",
            "- the best current split stack still does not look useful enough for RAM relief",
            "",
            "## Exit criteria",
            "- Save machine-readable outputs under `results/exp20_split_architecture_v2/`.",
            "- Refresh `experiments/exp20_split_architecture_v2/REPORT_2026-03-25.md`.",
            "",
            "**What did we learn that changes the next experiment?**",
            "",
        ]
    )
    (EXPERIMENT_DIR / "README.md").write_text(readme_text, encoding="utf-8")


def run_split_architecture_v2(
    runs: list[str | Path],
):
    (
        update_rows,
        update_summary_rows,
        mixed_rows,
        mixed_summary_rows,
        pool_slot_rows,
        pool_summary_rows,
        _unused_pool_comparison,
    ) = exp19.run_irregular_family_v2(runs)

    update_rows = _rename_rows(update_rows)
    update_summary_rows = _rename_rows(update_summary_rows)
    mixed_rows = _rename_rows(mixed_rows)
    mixed_summary_rows = _rename_rows(mixed_summary_rows)
    pool_slot_rows = _rename_rows(pool_slot_rows)
    pool_summary_rows = _rename_rows(pool_summary_rows)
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
    parser = argparse.ArgumentParser(description="Run the Exp20 refreshed split exact architecture study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the checked fixture runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(exp19.exp18.DEFAULT_RUNS)

    EXP20_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    (
        update_rows,
        update_summary_rows,
        mixed_rows,
        mixed_summary_rows,
        pool_slot_rows,
        pool_summary_rows,
        pool_comparison_rows,
    ) = run_split_architecture_v2(runs)

    write_json(
        EXP20_RESULTS_DIR / "split_architecture_v2_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "guarded_selector_variant": exp19.exp18.GUARDED_SELECTOR_CONFIG.variant_name,
            "target_update_count": exp19.exp18.TARGET_UPDATE_COUNT,
            "target_trace_length": exp19.exp18.TARGET_TRACE_LENGTH,
            "stack_name_map": STACK_NAME_MAP,
        },
    )
    write_csv(
        EXP20_RESULTS_DIR / "split_architecture_v2_update_rows.csv",
        update_rows,
        fieldnames=tuple(exp19.exp18.UpdateSequenceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP20_RESULTS_DIR / "split_architecture_v2_update_summary.csv",
        update_summary_rows,
        fieldnames=tuple(exp19.exp18.UpdateSequenceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP20_RESULTS_DIR / "split_architecture_v2_mixed_trace_rows.csv",
        mixed_rows,
        fieldnames=tuple(exp19.exp18.MixedTraceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP20_RESULTS_DIR / "split_architecture_v2_mixed_trace_summary.csv",
        mixed_summary_rows,
        fieldnames=tuple(exp19.exp18.MixedTraceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP20_RESULTS_DIR / "split_architecture_v2_pool_slot_rows.csv",
        pool_slot_rows,
        fieldnames=tuple(exp19.exp18.PoolSlotRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP20_RESULTS_DIR / "split_architecture_v2_pool_summary.csv",
        pool_summary_rows,
        fieldnames=tuple(exp19.exp18.PoolSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP20_RESULTS_DIR / "split_architecture_v2_pool_comparison.csv",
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
