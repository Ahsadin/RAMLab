from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, List

from benchmarks.synthetic.generate_pages import PAGE_SIZE, mixed_pages
from simulator.page_formats.registry import default_formats


RESULTS_DIR = Path("results/exp01_baselines")
CSV_PATH = RESULTS_DIR / "benchmark_results.csv"
MD_PATH = RESULTS_DIR / "benchmark_report.md"

READ_PROBE_SIZE = 64
READ_OFFSETS = (0, 32, 128, 512, 1024, 2048, 3072)
WRITE_PROBES = (
    (64, 8),
    (1024, 16),
    (2048, 8),
)


@dataclass
class BenchmarkRow:
    family: str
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


def build_write_payload(source: bytes, probe_index: int) -> bytes:
    if len(source) % 8 == 0 and source:
        updated = bytearray()
        for offset in range(0, len(source), 8):
            chunk = source[offset: offset + 8]
            value = int.from_bytes(chunk, byteorder="little", signed=False)
            mask = (1 << (len(chunk) * 8)) - 1
            next_value = value + probe_index + 1 if value != 0 else probe_index + offset + 1
            next_value &= mask
            updated.extend(int(next_value).to_bytes(8, byteorder="little", signed=False))
        return bytes(updated)
    if all(byte == 0 for byte in source):
        return bytes(((probe_index + offset) % 251) + 1 for offset in range(len(source)))
    return bytes((byte + probe_index + 1) % 256 for byte in source)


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


def run() -> List[BenchmarkRow]:
    rows: List[BenchmarkRow] = []
    formats = default_formats()
    pages = mixed_pages()
    for family, page in pages:
        for fmt in formats:
            page_obj = fmt.compress(page)
            initial_stats = page_obj.stats()
            expected = apply_probes(page_obj, page)
            final_stats = page_obj.stats()
            verified = page_obj.decompress() == expected
            rows.append(
                BenchmarkRow(
                    family=family,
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


def write_csv(rows: List[BenchmarkRow]) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(asdict(rows[0]).keys()))
        writer.writeheader()
        for row in rows:
            writer.writerow(asdict(row))


def aggregate(rows: List[BenchmarkRow], key_fields: Iterable[str]) -> list[dict[str, object]]:
    grouped: dict[tuple[object, ...], list[BenchmarkRow]] = {}
    for row in rows:
        key = tuple(getattr(row, field) for field in key_fields)
        grouped.setdefault(key, []).append(row)

    summary: list[dict[str, object]] = []
    for key in sorted(grouped):
        group = grouped[key]
        count = len(group)
        entry: dict[str, object] = {
            field: value for field, value in zip(key_fields, key)
        }
        entry.update(
            {
                "avg_ratio": round(sum(row.compression_ratio for row in group) / count, 3),
                "avg_stored": round(sum(row.stored_size for row in group) / count, 1),
                "avg_metadata": round(sum(row.metadata_bytes for row in group) / count, 1),
                "avg_metadata_overhead": round(sum(row.metadata_overhead for row in group) / count, 3),
                "avg_random_read_latency": round(
                    sum(row.random_read_latency_proxy for row in group) / count,
                    1,
                ),
                "avg_write_amp": round(
                    sum(row.write_amplification_proxy for row in group) / count,
                    1,
                ),
                "promotion_frequency": round(
                    sum(1 for row in group if row.promoted_to_raw) / count,
                    3,
                ),
                "verified_fraction": round(
                    sum(1 for row in group if row.verified) / count,
                    3,
                ),
            }
        )
        summary.append(entry)
    return summary


def write_md(rows: List[BenchmarkRow]) -> None:
    overall = aggregate(rows, ("format",))
    by_family = aggregate(rows, ("family", "format"))
    family_names = sorted({row.family for row in rows})
    lines = [
        "# Experiment 1 Baseline Benchmark Report",
        "",
        "This report is baseline evidence for the discovery program. It is not a novelty claim or a RAM-replacement claim.",
        "",
        f"- Page size: {PAGE_SIZE} bytes",
        f"- Families: {', '.join(family_names)}",
        f"- Samples: {len(rows)} format-page evaluations",
        f"- Read probe size: {READ_PROBE_SIZE} bytes",
        f"- Write probes per page: {len(WRITE_PROBES)}",
        "",
        "Compression, metadata, and random-read metrics are taken from the initial compressed state.",
        "Write amplification and promotion metrics are taken after the same deterministic small-write probe sequence for every format.",
        "",
        "## Overall format summary",
        "",
        "| Format | Avg Ratio | Avg Stored Bytes | Avg Metadata Bytes | Avg Metadata Overhead | Avg Random Read | Avg Write Amp | Promotion Frequency | Verified |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for stats in overall:
        lines.append(
            "| {format} | {avg_ratio:.3f} | {avg_stored:.1f} | {avg_metadata:.1f} | "
            "{avg_metadata_overhead:.3f} | {avg_random_read_latency:.1f} | "
            "{avg_write_amp:.1f} | {promotion_frequency:.3f} | {verified_fraction:.3f} |".format(**stats)
        )
    lines.extend(
        [
            "",
            "## Family x Format summary",
            "",
            "| Family | Format | Avg Ratio | Avg Metadata Overhead | Avg Random Read | Avg Write Amp | Promotion Frequency | Verified |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for stats in by_family:
        lines.append(
            "| {family} | {format} | {avg_ratio:.3f} | {avg_metadata_overhead:.3f} | "
            "{avg_random_read_latency:.1f} | {avg_write_amp:.1f} | {promotion_frequency:.3f} | "
            "{verified_fraction:.3f} |".format(**stats)
        )
    lines.extend(
        [
            "",
            "## Notes",
            "",
            "- Every format is exact. If a page stops fitting the layout safely, it promotes to RAW.",
            "- `RLE` remains a conservative baseline with write-time RAW promotion.",
            "- `FIXED_SIZE_LINE` is a simple fixed-slot, line-local baseline, not a claim of a production LCP clone.",
        ]
    )
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    MD_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    rows = run()
    write_csv(rows)
    write_md(rows)
    print(f"Wrote {CSV_PATH}")
    print(f"Wrote {MD_PATH}")


if __name__ == "__main__":
    main()
