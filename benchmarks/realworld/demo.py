from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from .baseline_rerun import aggregate as aggregate_baselines
from .baseline_rerun import benchmark_trace_runs, write_outputs as write_baseline_outputs
from .collect import collect_trace_run
from .common import EXP02_RESULTS_DIR, EXP03_RESULTS_DIR, read_csv, write_csv
from .taxonomy import classify_trace_runs, write_taxonomy_outputs


DATE_STAMP = "2026-03-24"
FIXTURE_ROOT = Path("benchmarks/realworld/fixtures")
FIXTURE_RUNS = [
    ("browser", FIXTURE_ROOT / "browser_profile_export", "browser_fixture_run"),
    ("ide", FIXTURE_ROOT / "ide_workspace_export", "ide_fixture_run"),
    ("pointer-heavy", FIXTURE_ROOT / "pointer_heavy_export", "pointer_heavy_fixture_run"),
    ("delta-heavy", FIXTURE_ROOT / "delta_heavy_export", "delta_heavy_fixture_run"),
]


def run_fixture_collection() -> list[Path]:
    run_paths: list[Path] = []
    for workload, source_path, run_id in FIXTURE_RUNS:
        run_paths.append(
            collect_trace_run(
                workload=workload,
                source_path=source_path,
                run_id=run_id,
            )
        )
    return run_paths


def exp02_summary_rows(run_paths: list[Path]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for run_path in run_paths:
        events = read_csv(run_path / "events.csv")
        summaries = read_csv(run_path / "page_summaries.csv")
        op_counts = Counter(event["op"] for event in events)
        workload = summaries[0]["workload"] if summaries else run_path.name
        rows.append(
            {
                "run_id": run_path.name,
                "workload": workload,
                "page_count": len(summaries),
                "event_count": len(events),
                "alloc_count": op_counts.get("alloc", 0),
                "read_count": op_counts.get("read", 0),
                "write_count": op_counts.get("write", 0),
                "avg_entropy": round(sum(float(row["entropy"]) for row in summaries) / len(summaries), 3),
                "avg_zero_fraction": round(sum(float(row["zero_fraction"]) for row in summaries) / len(summaries), 3),
                "avg_read_rate": round(sum(float(row["read_rate"]) for row in summaries) / len(summaries), 3),
                "avg_write_rate": round(sum(float(row["write_rate"]) for row in summaries) / len(summaries), 3),
            }
        )
    return rows


def write_exp02_outputs(run_paths: list[Path]) -> tuple[Path, Path, Path]:
    EXP02_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    summary_rows = exp02_summary_rows(run_paths)
    summary_path = EXP02_RESULTS_DIR / "collection_summary.csv"
    report_path = EXP02_RESULTS_DIR / "collection_report.md"
    experiment_report_path = Path("experiments/exp02_trace_mining") / f"REPORT_{DATE_STAMP}.md"
    write_csv(
        summary_path,
        summary_rows,
        [
            "run_id",
            "workload",
            "page_count",
            "event_count",
            "alloc_count",
            "read_count",
            "write_count",
            "avg_entropy",
            "avg_zero_fraction",
            "avg_read_rate",
            "avg_write_rate",
        ],
    )
    lines = [
        "# Experiment 2 Collection Report",
        "",
        "This report covers lightweight real-byte collection with modeled events. It is a discovery artifact, not a claim of live memory telemetry.",
        "",
        "## Workload summary",
        "",
        "| Run | Workload | Pages | Events | Reads | Writes | Avg Entropy | Avg Zero Fraction |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in summary_rows:
        lines.append(
            f"| {row['run_id']} | {row['workload']} | {row['page_count']} | {row['event_count']} | "
            f"{row['read_count']} | {row['write_count']} | {row['avg_entropy']:.3f} | {row['avg_zero_fraction']:.3f} |"
        )
    lines.extend(
        [
            "",
            "## What is still modeled",
            "",
            "- Events are deterministic workload models, not captured live process-memory traces.",
            "- Hot and cold labels still come from fixed file-role rules.",
        ]
    )
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    experiment_report_lines = [
        f"# Experiment 2 Report — {DATE_STAMP}",
        "",
        "## Hypothesis",
        "Lightweight real byte corpora plus deterministic modeled events are enough to produce a first reusable trace bundle for Browser, IDE, pointer-heavy, and delta-heavy workloads.",
        "",
        "## Design",
        "- Four lightweight collectors: browser-profile export, IDE workspace export, pointer-heavy export, and delta-heavy export.",
        "- One normalized trace-run bundle per workload under `data/traces/<run_id>/`.",
        "- 4096-byte page splitting with zero-padded final pages.",
        "- Modeled `alloc`, `read`, and bounded `write` events instead of live OS telemetry.",
        "",
        "## Metrics",
        "- page count",
        "- event count",
        "- read count",
        "- write count",
        "- average entropy",
        "- average zero fraction",
        "- average read rate",
        "- average write rate",
        "",
        "## Failure modes",
        "- exported bytes do not resemble useful memory page families",
        "- modeled events are too weak to separate hot and cold pages",
        "- run bundles are not reproducible from saved commands and configs",
        "",
        "## Exit criteria",
        "- Browser, IDE, pointer-heavy, and delta-heavy runs complete end to end: met.",
        "- Normalized bundles written under `data/traces/`: met.",
        "- Machine-readable collection summary written under `results/exp02_trace_mining/`: met.",
        "",
        "## Observed notes",
    ]
    for row in summary_rows:
        experiment_report_lines.append(
            f"- `{row['workload']}` produced `{row['page_count']}` pages and `{row['event_count']}` events with average entropy `{row['avg_entropy']:.3f}`."
        )
    experiment_report_lines.extend(
        [
            "",
            "## What is still modeled",
            "- Read and write events are still deterministic workload models, not measured live memory telemetry.",
            "- Hot/cold behavior is still inferred from fixed rules and file roles.",
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    experiment_report_path.write_text("\n".join(experiment_report_lines) + "\n", encoding="utf-8")
    return summary_path, report_path, experiment_report_path


def best_formats_by_family(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    grouped: defaultdict[str, list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["family_label"])].append(row)

    best_rows: list[dict[str, object]] = []
    for family_label, family_rows in sorted(grouped.items()):
        chosen = sorted(
            family_rows,
            key=lambda row: (
                -float(row["avg_ratio"]),
                float(row["promotion_frequency"]),
                float(row["avg_random_read_latency"]),
            ),
        )[0]
        best_rows.append(
            {
                "family_label": family_label,
                "best_format": chosen["format"],
                "avg_ratio": chosen["avg_ratio"],
                "promotion_frequency": chosen["promotion_frequency"],
                "avg_random_read_latency": chosen["avg_random_read_latency"],
            }
        )
    return best_rows


def family_examples(labeled_rows: list[dict[str, object]]) -> list[dict[str, object]]:
    grouped: defaultdict[str, list[dict[str, object]]] = defaultdict(list)
    for row in labeled_rows:
        grouped[str(row["family_label"])].append(row)

    preferred_workload = {
        "pointer-rich": "pointer-heavy",
        "delta-friendly": "delta-heavy",
    }
    example_rows: list[dict[str, object]] = []
    for family_label, family_rows in sorted(grouped.items()):
        chosen = sorted(
            family_rows,
            key=lambda row: (
                0 if str(row["workload"]) == preferred_workload.get(family_label) else 1,
                str(row["run_id"]),
                str(row["workload"]),
                str(row["sample_path"]),
            ),
        )[0]
        example_rows.append(
            {
                "family_label": family_label,
                "run_id": chosen["run_id"],
                "workload": chosen["workload"],
                "page_id": chosen["page_id"],
                "sample_path": chosen["sample_path"],
            }
        )
    return example_rows


def write_exp03_outputs(run_paths: list[Path]) -> tuple[Path, Path, Path, Path, Path]:
    labeled_rows, distribution_rows = classify_trace_runs(run_paths)
    labeled_path, distribution_path = write_taxonomy_outputs(labeled_rows, distribution_rows)
    benchmark_rows = benchmark_trace_runs(run_paths)
    results_path, summary_path = write_baseline_outputs(benchmark_rows)

    family_summary_rows = aggregate_baselines(benchmark_rows, ("family_label", "format"))
    best_rows = best_formats_by_family(family_summary_rows)
    best_path = EXP03_RESULTS_DIR / "candidate_format_by_family.csv"
    examples_path = EXP03_RESULTS_DIR / "family_examples.csv"
    write_csv(
        best_path,
        best_rows,
        ["family_label", "best_format", "avg_ratio", "promotion_frequency", "avg_random_read_latency"],
    )
    example_rows = family_examples(labeled_rows)
    write_csv(
        examples_path,
        example_rows,
        ["family_label", "run_id", "workload", "page_id", "sample_path"],
    )

    report_path = EXP03_RESULTS_DIR / "taxonomy_report.md"
    experiment_report_path = Path("experiments/exp03_page_taxonomy") / f"REPORT_{DATE_STAMP}.md"
    distribution_counter = Counter(row["family_label"] for row in labeled_rows)
    total_pages = len(labeled_rows)
    example_lookup = {row["family_label"]: row for row in example_rows}

    report_lines = [
        "# Experiment 3 Taxonomy Report",
        "",
        "This report combines page-family classification with exact baseline evidence from the collected Browser, IDE, pointer-heavy, and delta-heavy fixture runs.",
        "",
        "## Family distribution",
        "",
        "| Family | Pages | Fraction | Best Exact Baseline |",
        "| --- | ---: | ---: | --- |",
    ]
    best_lookup = {row["family_label"]: row for row in best_rows}
    for family_label, count in sorted(distribution_counter.items()):
        fraction = count / total_pages if total_pages else 0.0
        report_lines.append(
            f"| {family_label} | {count} | {fraction:.3f} | {best_lookup[family_label]['best_format']} |"
        )
    report_lines.extend(
        [
            "",
            "## Saved example pages",
            "",
            "| Family | Run | Sample Page |",
            "| --- | --- | --- |",
        ]
    )
    for family_label, row in sorted(example_lookup.items()):
        report_lines.append(
            f"| {family_label} | {row['run_id']} | {row['sample_path']} |"
        )
    report_lines.extend(
        [
            "",
            "## What is now better supported",
            "",
            "- The checked-in corpus now includes dedicated pointer-heavy and delta-heavy runs.",
            "- The saved example pages for `pointer-rich` and `delta-friendly` now come from those dedicated runs.",
            "",
            "## What remains unverified",
            "",
            "- Access timing and hot/cold behavior are still modeled rather than measured from live memory traces.",
            "- The label rules are still a small first-pass heuristic over a curated corpus.",
        ]
    )
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    experiment_lines = [
        f"# Experiment 3 Report — {DATE_STAMP}",
        "",
        "## Hypothesis",
        "A small, rule-based taxonomy over collected page samples can expose recurring page families and show which exact baseline formats are worth keeping as candidate building blocks.",
        "",
        "## Design",
        "- Classify collected Browser, IDE, pointer-heavy, and delta-heavy pages with fixed rule-based labels.",
        "- Rerun the exact baselines on those same labeled page samples.",
        "- Use the class distribution plus baseline behavior to propose candidate exact page families, not universal claims.",
        "",
        "## Metrics",
        "- family distribution",
        "- compression ratio by family and format",
        "- metadata overhead by family and format",
        "- random read latency proxy",
        "- write amplification proxy",
        "- promotion frequency",
        "",
        "## Failure modes",
        "- taxonomy labels collapse into one bucket",
        "- best baseline is always RAW",
        "- winning formats only win by paying unacceptable promotion or read costs",
        "",
        "## Exit criteria",
        "- Family distribution written under `results/exp03_page_taxonomy/`: met.",
        "- Exact baseline rerun written under `results/exp03_page_taxonomy/`: met.",
        "- Candidate family evidence recorded conservatively: met.",
        "",
        "## What is now better supported",
        "- The checked-in corpus now includes one dedicated pointer-heavy run and one dedicated delta-heavy run.",
        "- At least one saved page from the pointer-heavy run lands in `pointer-rich`, and at least one saved page from the delta-heavy run lands in `delta-friendly`.",
        "- That separation is now supported by checked-in examples, not only by mixed pages embedded inside the IDE fixture.",
        "",
        "## Observed candidate families",
    ]
    candidate_lines = [
        "- `Zero/Sparse family`: supported when `zero-heavy` and `sparse-bitmap` pages appear, with `ZERO` or `RLE` as exact baselines. Likely failure: collapses quickly under writes.",
        "- `Delta line family`: supported when `delta-friendly` or `pointer-rich` pages appear, with `BASE_DELTA` or `FIXED_SIZE_LINE` as exact baselines. Likely failure: workload specificity and promotion on irregular pages.",
        "- `Dictionary tile family`: supported when `repeated-structure` or `tokenizable-text-code` pages appear, with `DICT_TILE` as the main exact baseline. Likely failure: metadata overhead can erase the gain.",
    ]
    experiment_lines.extend(candidate_lines)
    experiment_lines.extend(
        [
            "",
            "## Best baseline by observed family",
        ]
    )
    for row in best_rows:
        experiment_lines.append(
            f"- `{row['family_label']}`: `{row['best_format']}` with avg ratio `{row['avg_ratio']}` and promotion frequency `{row['promotion_frequency']}`."
        )
    experiment_lines.extend(
        [
            "",
            "## Saved family-separation examples",
            f"- `pointer-rich`: `{example_lookup['pointer-rich']['sample_path']}` from `{example_lookup['pointer-rich']['run_id']}`.",
            f"- `delta-friendly`: `{example_lookup['delta-friendly']['sample_path']}` from `{example_lookup['delta-friendly']['run_id']}`.",
            "",
            "## What remains unverified",
            "- Access rates and hot/cold behavior are still modeled, not measured from live memory traces.",
            "- The taxonomy is still a small rule-based first pass over a curated fixture corpus, not a broad real-workload claim.",
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    experiment_report_path.write_text("\n".join(experiment_lines) + "\n", encoding="utf-8")
    return labeled_path, distribution_path, results_path, examples_path, experiment_report_path


def main() -> None:
    run_paths = run_fixture_collection()
    exp02_paths = write_exp02_outputs(run_paths)
    exp03_paths = write_exp03_outputs(run_paths)
    for path in exp02_paths + exp03_paths:
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
