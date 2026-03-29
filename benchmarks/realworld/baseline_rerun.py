from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from pathlib import Path

from benchmarks.workload_runner.main import READ_OFFSETS, READ_PROBE_SIZE, WRITE_PROBES, build_write_payload
from simulator.page_formats.registry import default_formats

from .common import EXP03_RESULTS_DIR, list_run_paths, load_manifest, read_csv, write_csv
from .features import ascii_fraction, classify_page


@dataclass
class RealworldBenchmarkRow:
    run_id: str
    workload: str
    family_label: str
    format: str
    original_size: int
    stored_size: int
    compression_ratio: float
    metadata_bytes: int
    metadata_overhead: float
    random_read_latency_proxy: int
    write_amplification_proxy: int
    promoted_to_raw: bool
    verified: bool


def apply_probes(page_obj, original_page: bytes) -> bytes:
    expected = bytearray(original_page)
    for offset in READ_OFFSETS:
        length = min(READ_PROBE_SIZE, len(expected) - offset)
        if length > 0:
            _ = page_obj.read(offset, length)
    for probe_index, (offset, size) in enumerate(WRITE_PROBES):
        payload = build_write_payload(original_page[offset: offset + size], probe_index)
        page_obj.write(offset, payload)
        expected[offset: offset + size] = payload
        _ = page_obj.read(offset, size)
    return bytes(expected)


def classify_from_row(row: dict[str, str], sample_bytes: bytes) -> str:
    return classify_page(
        entropy=float(row["entropy"]),
        zero_fraction_value=float(row["zero_fraction"]),
        byte_repeat_fraction=float(row["byte_repeat_fraction"]),
        word_delta_score_value=float(row["word_delta_score"]),
        pointer_density=float(row["pointer_density_estimate"]),
        ascii_fraction_value=ascii_fraction(sample_bytes),
    )


def benchmark_trace_runs(runs: list[str | Path]) -> list[RealworldBenchmarkRow]:
    rows: list[RealworldBenchmarkRow] = []
    formats = default_formats()
    for run_path in list_run_paths(runs):
        manifest = load_manifest(run_path)
        summary_rows = read_csv(run_path / "page_summaries.csv")
        for summary_row in summary_rows:
            sample_bytes = (run_path / summary_row["sample_path"]).read_bytes()
            family_label = classify_from_row(summary_row, sample_bytes)
            for fmt in formats:
                page_obj = fmt.compress(sample_bytes)
                initial_stats = page_obj.stats()
                expected = apply_probes(page_obj, sample_bytes)
                final_stats = page_obj.stats()
                verified = page_obj.decompress() == expected
                rows.append(
                    RealworldBenchmarkRow(
                        run_id=str(manifest["run_id"]),
                        workload=str(manifest["workload"]),
                        family_label=family_label,
                        format=fmt.name,
                        original_size=initial_stats.original_size,
                        stored_size=initial_stats.stored_size,
                        compression_ratio=round(initial_stats.compression_ratio, 3),
                        metadata_bytes=initial_stats.metadata_bytes,
                        metadata_overhead=round(initial_stats.metadata_overhead, 3),
                        random_read_latency_proxy=initial_stats.random_access_cost,
                        write_amplification_proxy=final_stats.write_amplification,
                        promoted_to_raw=final_stats.promoted_to_raw,
                        verified=verified,
                    )
                )
    return rows


def aggregate(rows: list[RealworldBenchmarkRow], key_fields: tuple[str, ...]) -> list[dict[str, object]]:
    grouped: dict[tuple[object, ...], list[RealworldBenchmarkRow]] = {}
    for row in rows:
        key = tuple(getattr(row, field) for field in key_fields)
        grouped.setdefault(key, []).append(row)

    summary: list[dict[str, object]] = []
    for key in sorted(grouped):
        group = grouped[key]
        count = len(group)
        entry = {field: value for field, value in zip(key_fields, key)}
        entry.update(
            {
                "avg_ratio": round(sum(item.compression_ratio for item in group) / count, 3),
                "avg_stored": round(sum(item.stored_size for item in group) / count, 1),
                "avg_metadata_overhead": round(sum(item.metadata_overhead for item in group) / count, 3),
                "avg_random_read_latency": round(
                    sum(item.random_read_latency_proxy for item in group) / count,
                    1,
                ),
                "avg_write_amp": round(sum(item.write_amplification_proxy for item in group) / count, 1),
                "promotion_frequency": round(
                    sum(1 for item in group if item.promoted_to_raw) / count,
                    3,
                ),
                "verified_fraction": round(
                    sum(1 for item in group if item.verified) / count,
                    3,
                ),
            }
        )
        summary.append(entry)
    return summary


def write_outputs(rows: list[RealworldBenchmarkRow]) -> tuple[Path, Path]:
    EXP03_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = EXP03_RESULTS_DIR / "realworld_baseline_results.csv"
    summary_path = EXP03_RESULTS_DIR / "realworld_baseline_summary.csv"
    write_csv(csv_path, rows, list(asdict(rows[0]).keys()))
    write_csv(
        summary_path,
        aggregate(rows, ("family_label", "format")),
        [
            "family_label",
            "format",
            "avg_ratio",
            "avg_stored",
            "avg_metadata_overhead",
            "avg_random_read_latency",
            "avg_write_amp",
            "promotion_frequency",
            "verified_fraction",
        ],
    )
    return csv_path, summary_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Rerun exact baseline formats on trace-run page samples.")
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
    rows = benchmark_trace_runs(args.runs)
    csv_path, summary_path = write_outputs(rows)
    print(f"Wrote {csv_path}")
    print(f"Wrote {summary_path}")


if __name__ == "__main__":
    main()
