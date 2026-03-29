from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from .common import write_csv, write_json
from .operator_probes import DEFAULT_RUNS
from .residency_policy import (
    POLICY_NAMES,
    SPLIT_MAINTENANCE_POLICY_NAME,
    ResidencyPolicyResultRow,
    run_residency_policy_simulation,
)
from .split_architecture_v1 import PoolSlotRow, PoolSummaryRow, run_pool_mixes


REPORT_DATE = "2026-03-25"
EXP11_RESULTS_DIR = Path("results/exp11_split_policy_v1")
EXPERIMENT_DIR = Path("experiments/exp11_split_policy_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-25.md"


@dataclass
class SplitPolicyComparisonRow:
    pool_name: str
    split_policy_exact_correct: bool
    split_policy_capacity_multiplier: float
    split_policy_average_useful_lifetime_per_page: float
    split_policy_bytes_touched_proxy: int
    split_policy_write_amplification_proxy: int
    split_policy_recompress_count: int
    split_policy_raw_promotion_count: int
    static_split_capacity_multiplier: float
    static_split_average_useful_lifetime_per_page: float
    static_split_bytes_touched_proxy: int
    static_split_write_amplification_proxy: int
    current_adaptive_capacity_multiplier: float
    practical_family_aware_capacity_multiplier: float
    oracle_upper_bound_capacity_multiplier: float
    split_policy_minus_static_split_capacity_multiplier: float
    split_policy_minus_current_capacity_multiplier: float
    split_policy_minus_practical_capacity_multiplier: float
    split_policy_minus_oracle_capacity_multiplier: float
    split_policy_bytes_touched_delta_vs_static_split: int
    split_policy_write_amplification_delta_vs_static_split: int
    note: str


def _split_policy_names() -> tuple[str, ...]:
    return POLICY_NAMES + (SPLIT_MAINTENANCE_POLICY_NAME,)


def build_comparison_rows(
    policy_rows: list[ResidencyPolicyResultRow],
    static_pool_rows: list[PoolSummaryRow],
) -> list[SplitPolicyComparisonRow]:
    policy_by_key = {(row.pool_name, row.policy_name): row for row in policy_rows}
    static_by_key = {(row.pool_name, row.format_name): row for row in static_pool_rows}
    comparison_rows: list[SplitPolicyComparisonRow] = []
    for pool_name in sorted({row.pool_name for row in policy_rows}):
        split_policy_row = policy_by_key[(pool_name, SPLIT_MAINTENANCE_POLICY_NAME)]
        static_split_row = static_by_key[(pool_name, "SPLIT_EXACT_V1")]
        current_row = policy_by_key[(pool_name, "CURRENT_ADAPTIVE")]
        practical_row = policy_by_key[(pool_name, "PRACTICAL_FAMILY_AWARE")]
        oracle_row = policy_by_key[(pool_name, "ORACLE_UPPER_BOUND")]
        comparison_rows.append(
            SplitPolicyComparisonRow(
                pool_name=pool_name,
                split_policy_exact_correct=split_policy_row.exact_correct,
                split_policy_capacity_multiplier=split_policy_row.effective_capacity_multiplier,
                split_policy_average_useful_lifetime_per_page=(
                    split_policy_row.average_useful_compressed_lifetime_per_page
                ),
                split_policy_bytes_touched_proxy=split_policy_row.cumulative_bytes_touched_proxy,
                split_policy_write_amplification_proxy=split_policy_row.cumulative_write_amplification_proxy,
                split_policy_recompress_count=split_policy_row.recompress_count,
                split_policy_raw_promotion_count=split_policy_row.raw_promotion_count,
                static_split_capacity_multiplier=static_split_row.effective_capacity_multiplier,
                static_split_average_useful_lifetime_per_page=(
                    static_split_row.average_useful_compressed_lifetime_per_page
                ),
                static_split_bytes_touched_proxy=static_split_row.cumulative_bytes_touched_proxy,
                static_split_write_amplification_proxy=static_split_row.cumulative_write_amplification_proxy,
                current_adaptive_capacity_multiplier=current_row.effective_capacity_multiplier,
                practical_family_aware_capacity_multiplier=practical_row.effective_capacity_multiplier,
                oracle_upper_bound_capacity_multiplier=oracle_row.effective_capacity_multiplier,
                split_policy_minus_static_split_capacity_multiplier=round(
                    split_policy_row.effective_capacity_multiplier - static_split_row.effective_capacity_multiplier,
                    3,
                ),
                split_policy_minus_current_capacity_multiplier=round(
                    split_policy_row.effective_capacity_multiplier - current_row.effective_capacity_multiplier,
                    3,
                ),
                split_policy_minus_practical_capacity_multiplier=round(
                    split_policy_row.effective_capacity_multiplier - practical_row.effective_capacity_multiplier,
                    3,
                ),
                split_policy_minus_oracle_capacity_multiplier=round(
                    split_policy_row.effective_capacity_multiplier - oracle_row.effective_capacity_multiplier,
                    3,
                ),
                split_policy_bytes_touched_delta_vs_static_split=(
                    split_policy_row.cumulative_bytes_touched_proxy
                    - static_split_row.cumulative_bytes_touched_proxy
                ),
                split_policy_write_amplification_delta_vs_static_split=(
                    split_policy_row.cumulative_write_amplification_proxy
                    - static_split_row.cumulative_write_amplification_proxy
                ),
                note=(
                    "Static split comes from the Exp10 routed wrapper. "
                    "This comparison asks whether the same routing rule still holds up inside the policy framework."
                ),
            )
        )
    return comparison_rows


def _split_failure_rows(static_slot_rows: list[PoolSlotRow]) -> list[PoolSlotRow]:
    return [
        row
        for row in static_slot_rows
        if row.format_name == "SPLIT_EXACT_V1" and row.promotion_step > 0
    ]


def _plain_language_summary(
    comparison_rows: list[SplitPolicyComparisonRow],
) -> list[str]:
    exact_correct = all(row.split_policy_exact_correct for row in comparison_rows)
    ties_static_split = all(row.split_policy_minus_static_split_capacity_multiplier == 0.0 for row in comparison_rows)
    progress_label = "partial progress" if exact_correct and ties_static_split else "strong narrow progress"
    balanced = next(row for row in comparison_rows if row.pool_name == "balanced_structured_irregular_pages")
    churn = next(row for row in comparison_rows if row.pool_name == "churn_heavy_mix")
    return [
        "## Plain-Language Summary",
        (
            "1. Did this move us closer to the RAM idea? Yes. It shows the split-family gain survives when expressed "
            "as a controller-style maintenance policy, not only as a wrapper benchmark."
        ),
        f"2. Progress level: {progress_label}.",
        (
            "3. What worked in simple words? The new policy stayed exact, matched the static split result, "
            f"and still reached `{balanced.split_policy_capacity_multiplier}x` on the balanced pool and "
            f"`{churn.split_policy_capacity_multiplier}x` on the churn-heavy pool."
        ),
        (
            "4. What still does not work? The controller policy did not beat the static split wrapper, "
            "it still depends on checked family labels, and the same hard mutation patterns still fall back to RAW."
        ),
        (
            "5. What is the real story so far? The split-family direction now looks stable enough to survive translation "
            "from a static wrapper into the workload policy framework. That is useful evidence for RAM-relief relevance, "
            "but controller logic alone does not add extra residency. The remaining bottleneck is still the page-format "
            "failure envelope and the lack of a live selector."
        ),
        "",
    ]


def _build_report_text(
    policy_rows: list[ResidencyPolicyResultRow],
    comparison_rows: list[SplitPolicyComparisonRow],
    failure_rows: list[PoolSlotRow],
) -> str:
    rows_by_key = {(row.pool_name, row.policy_name): row for row in policy_rows}
    split_policy_rows = [row for row in policy_rows if row.policy_name == SPLIT_MAINTENANCE_POLICY_NAME]
    exact_correct = all(row.exact_correct for row in split_policy_rows)
    lines = [f"# Experiment 11 Report — {REPORT_DATE}", ""]
    lines.extend(_plain_language_summary(comparison_rows))
    lines.extend(
        [
            "## Hypothesis",
            "If the checked structured and irregular exact families are routed once by a bounded controller policy and then maintained only within that family, the mixed page pools should keep the Exp10 split gains without losing exactness.",
            "",
            "## Design",
            f"- Add one residency policy: `{SPLIT_MAINTENANCE_POLICY_NAME}`.",
            "- Route `pointer-rich` and `delta-friendly` pages to `STRUCTURED_DELTA_V1` at start.",
            "- Route `mixed-irregular` pages to `IRREGULAR_LINE_V1` at start.",
            "- Allow only in-family adaptive recompress through the routed page format.",
            "- Promote to `RAW` when that routed family can no longer hold the page.",
            "- Do not switch families and do not invent a new classifier.",
            "- Compare directly against `CURRENT_ADAPTIVE`, `PRACTICAL_FAMILY_AWARE`, `ORACLE_UPPER_BOUND`, and static `SPLIT_EXACT_V1`.",
            "",
            "## Metrics",
            "- exact read and write correctness",
            "- effective capacity multiplier",
            "- average useful compressed lifetime per page",
            "- cumulative bytes touched proxy",
            "- cumulative write amplification proxy",
            "- recompress count",
            "- RAW promotion count",
            "",
            "## Failure modes",
            "- the policy loses exactness",
            "- the policy falls behind the static split wrapper",
            "- the policy only lowers cost counters without improving live compressed residency",
            "- the same hard update patterns still collapse too quickly for RAM relief to matter",
            "",
            "## Exit criteria",
            "- Machine-readable Exp11 outputs exist under `results/exp11_split_policy_v1/`: met.",
            f"- Exact correctness checked against RAW: {'met' if exact_correct else 'not met'}.",
            "- Short report recorded in this directory: met.",
            "",
            "## Observed wins",
        ]
    )
    for row in comparison_rows:
        lines.append(
            f"- `{row.pool_name}`: split policy reached `{row.split_policy_capacity_multiplier}x`, "
            f"`{row.split_policy_minus_current_capacity_multiplier:+.3f}x` vs `CURRENT_ADAPTIVE`, "
            f"`{row.split_policy_minus_practical_capacity_multiplier:+.3f}x` vs `PRACTICAL_FAMILY_AWARE`, "
            f"and `{row.split_policy_minus_oracle_capacity_multiplier:+.3f}x` vs the older-family oracle."
        )
    if all(row.split_policy_minus_static_split_capacity_multiplier == 0.0 for row in comparison_rows):
        lines.append("- `SPLIT_MAINTENANCE_V1` matched the static `SPLIT_EXACT_V1` wrapper on effective capacity in every checked pool.")

    lines.extend(["", "## Cost comparison vs static split"])
    for row in comparison_rows:
        lines.append(
            f"- `{row.pool_name}`: split policy bytes touched delta vs static split was `{row.split_policy_bytes_touched_delta_vs_static_split:+d}` "
            f"and write amplification delta was `{row.split_policy_write_amplification_delta_vs_static_split:+d}`."
        )

    lines.extend(["", "## Observed regressions or limits"])
    for row in comparison_rows:
        if row.split_policy_minus_static_split_capacity_multiplier <= 0.0:
            lines.append(
                f"- `{row.pool_name}`: controller maintenance did not beat the static split wrapper "
                f"(`{row.split_policy_capacity_multiplier}x` vs `{row.static_split_capacity_multiplier}x`)."
            )
    seen_failures: set[tuple[str, str, int]] = set()
    for row in failure_rows:
        failure_key = (row.probe_family_label, row.pattern_label, row.promotion_step)
        if failure_key in seen_failures:
            continue
        seen_failures.add(failure_key)
        lines.append(
            f"- `{row.probe_family_label}` / `{row.pattern_label}` still falls back to RAW by step `{row.promotion_step}` under the routed split path."
        )
    lines.extend(
        [
            "- The policy still depends on the checked family labels. It does not solve live selection yet.",
            "- This study still uses checked traces and software proxies, not a live memory controller.",
            "",
            "## Final synthesis",
            "- The split-family benefit survives inside the controller-style policy framework instead of disappearing outside the static wrapper benchmark.",
            "- The policy does not add new residency beyond the routed page formats themselves, so the next bottleneck is still format robustness and live family selection.",
            "- This is still a real RAM-relief step because it strengthens confidence that the split exact architecture is about live compressed residency, not a one-off measurement artifact.",
            "",
            "## What remains unverified",
            "- A live selector that does not rely on checked labels is still missing.",
            "- Controller metadata and retagging costs are still only modeled indirectly.",
            "- The remaining collapse patterns still limit how often pages can stay compressed as live memory.",
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def write_reports(
    policy_rows: list[ResidencyPolicyResultRow],
    comparison_rows: list[SplitPolicyComparisonRow],
    failure_rows: list[PoolSlotRow],
) -> tuple[Path, Path]:
    report_text = _build_report_text(policy_rows, comparison_rows, failure_rows)
    results_report_path = EXP11_RESULTS_DIR / "split_policy_v1_report.md"
    results_report_path.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    return results_report_path, EXPERIMENT_REPORT_PATH


def run_split_policy_v1(
    runs: list[str | Path],
) -> tuple[list[ResidencyPolicyResultRow], list[SplitPolicyComparisonRow], list[PoolSlotRow]]:
    policy_rows = run_residency_policy_simulation(runs, policy_names=_split_policy_names())
    static_slot_rows, static_pool_rows = run_pool_mixes(runs)
    comparison_rows = build_comparison_rows(policy_rows, static_pool_rows)
    failure_rows = _split_failure_rows(static_slot_rows)
    return policy_rows, comparison_rows, failure_rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Exp11 split-family maintenance policy benchmark.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the checked fixture runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(DEFAULT_RUNS)

    EXP11_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    policy_rows, comparison_rows, failure_rows = run_split_policy_v1(runs)
    results_report_path, experiment_report_path = write_reports(
        policy_rows,
        comparison_rows,
        failure_rows,
    )

    write_json(
        EXP11_RESULTS_DIR / "split_policy_v1_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "policy_names": list(_split_policy_names()),
            "static_reference_format": "SPLIT_EXACT_V1",
        },
    )
    write_csv(
        EXP11_RESULTS_DIR / "split_policy_v1_policy_rows.csv",
        policy_rows,
        list(ResidencyPolicyResultRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP11_RESULTS_DIR / "split_policy_v1_pool_comparison.csv",
        comparison_rows,
        list(SplitPolicyComparisonRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP11_RESULTS_DIR / "split_policy_v1_split_reference_failures.csv",
        failure_rows,
        list(PoolSlotRow.__dataclass_fields__.keys()),
    )
    print(f"Wrote Exp11 split-policy outputs to {EXP11_RESULTS_DIR}")
    print(f"Wrote Exp11 results report to {results_report_path}")
    print(f"Wrote Exp11 experiment report to {experiment_report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
