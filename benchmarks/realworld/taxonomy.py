from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path

from .common import (
    EXP03_RESULTS_DIR,
    PAGE_SUMMARY_FIELDS,
    PageSummary,
    list_run_paths,
    load_manifest,
    read_csv,
    resolve_run_path,
    write_csv,
)
from .features import ascii_fraction, candidate_formats_for_label, classify_page


def classify_trace_runs(runs: list[str | Path]) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    labeled_rows: list[dict[str, object]] = []
    distribution: Counter[tuple[str, str]] = Counter()
    for run_path in list_run_paths(runs):
        manifest = load_manifest(run_path)
        summary_rows = read_csv(run_path / "page_summaries.csv")
        for row in summary_rows:
            sample_bytes = (run_path / row["sample_path"]).read_bytes()
            label = classify_page(
                entropy=float(row["entropy"]),
                zero_fraction_value=float(row["zero_fraction"]),
                byte_repeat_fraction=float(row["byte_repeat_fraction"]),
                word_delta_score_value=float(row["word_delta_score"]),
                pointer_density=float(row["pointer_density_estimate"]),
                ascii_fraction_value=ascii_fraction(sample_bytes),
            )
            labeled_row = dict(row)
            labeled_row["family_label"] = label
            labeled_row["run_id"] = manifest["run_id"]
            labeled_row["candidate_formats"] = ",".join(candidate_formats_for_label(label))
            labeled_rows.append(labeled_row)
            distribution[(manifest["workload"], label)] += 1

    distribution_rows: list[dict[str, object]] = []
    totals_by_workload: defaultdict[str, int] = defaultdict(int)
    for (workload, _), count in distribution.items():
        totals_by_workload[workload] += count

    for (workload, label), count in sorted(distribution.items()):
        total = totals_by_workload[workload]
        distribution_rows.append(
            {
                "workload": workload,
                "family_label": label,
                "page_count": count,
                "fraction": round(count / total, 4) if total else 0.0,
                "candidate_formats": ",".join(candidate_formats_for_label(label)),
            }
        )
    return labeled_rows, distribution_rows


def write_taxonomy_outputs(
    labeled_rows: list[dict[str, object]],
    distribution_rows: list[dict[str, object]],
) -> tuple[Path, Path]:
    EXP03_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    labeled_path = EXP03_RESULTS_DIR / "taxonomy_page_summaries.csv"
    distribution_path = EXP03_RESULTS_DIR / "taxonomy_distribution.csv"
    write_csv(
        labeled_path,
        labeled_rows,
        list(PAGE_SUMMARY_FIELDS) + ["run_id", "candidate_formats"],
    )
    write_csv(
        distribution_path,
        distribution_rows,
        ["workload", "family_label", "page_count", "fraction", "candidate_formats"],
    )
    return labeled_path, distribution_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Classify one or more trace runs into page families.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        required=True,
        help="Run id under data/traces/ or a direct trace-run path. Repeat for multiple runs.",
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    labeled_rows, distribution_rows = classify_trace_runs(args.runs)
    labeled_path, distribution_path = write_taxonomy_outputs(labeled_rows, distribution_rows)
    print(f"Wrote {labeled_path}")
    print(f"Wrote {distribution_path}")


if __name__ == "__main__":
    main()
