from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from .common import (
    DEFAULT_PAGE_SIZE,
    EVENT_FIELDS,
    PAGE_SUMMARY_FIELDS,
    TRACE_ROOT,
    PageSummary,
    RunManifest,
    TraceEvent,
    deterministic_page_id,
    iter_source_files,
    sha256_hex,
    split_pages,
    write_csv,
    write_json,
)
from .features import (
    ascii_fraction,
    chunk_repeat_fraction,
    pointer_density_estimate,
    shannon_entropy,
    word_delta_score,
    zero_fraction,
)


TEXT_EXTENSIONS = {
    ".c",
    ".cc",
    ".cpp",
    ".css",
    ".go",
    ".h",
    ".hpp",
    ".html",
    ".ini",
    ".java",
    ".js",
    ".json",
    ".log",
    ".md",
    ".py",
    ".rs",
    ".toml",
    ".ts",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}
MUTABLE_EXTENSIONS = {
    ".cache",
    ".cfg",
    ".db",
    ".ini",
    ".json",
    ".log",
    ".sqlite",
    ".state",
    ".tmp",
    ".toml",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}
HOT_KEYWORDS = (
    "cache",
    "history",
    "session",
    "workspace",
    "state",
    "user",
    "settings",
    "storage",
    "logs",
)
MUTABLE_KEYWORDS = (
    "cache",
    "history",
    "session",
    "storage",
    "state",
    "workspace",
    "user",
    "logs",
)


@dataclass
class SourcePage:
    page_id: str
    workload: str
    relative_path: str
    page_index: int
    page_count: int
    page_bytes: bytes
    region_tag: str
    mutable: bool


def source_type_for_workload(workload: str) -> str:
    if workload == "browser":
        return "browser-profile-export"
    if workload == "ide":
        return "workspace-export"
    if workload == "pointer-heavy":
        return "pointer-heavy-export"
    if workload == "delta-heavy":
        return "delta-heavy-export"
    if workload == "mixed-irregular":
        return "mixed-irregular-export"
    return "generic-byte-corpus"


def region_tag_for_path(relative_path: str, workload: str) -> str:
    lower = relative_path.lower()
    if "cache" in lower:
        return "cache"
    if "history" in lower:
        return "history"
    if "session" in lower:
        return "session"
    if "workspace" in lower or "vscode" in lower:
        return "workspace"
    if "settings" in lower or "preferences" in lower:
        return "config"
    if "src/" in lower or lower.startswith("src/"):
        return "source"
    if "log" in lower:
        return "logs"
    return workload


def is_mutable_path(relative_path: str) -> bool:
    path = Path(relative_path)
    lower = relative_path.lower()
    return path.suffix.lower() in MUTABLE_EXTENSIONS or any(token in lower for token in MUTABLE_KEYWORDS)


def hot_bucket(page: SourcePage) -> str:
    score = 0
    lower = page.relative_path.lower()
    if page.mutable:
        score += 2
    if page.page_index == 0:
        score += 1
    if any(token in lower for token in HOT_KEYWORDS):
        score += 1
    if Path(page.relative_path).suffix.lower() in TEXT_EXTENSIONS:
        score += 1
    if page.page_index >= max(2, page.page_count // 2):
        score -= 1
    if score >= 4:
        return "hot"
    if score >= 2:
        return "warm"
    return "cold"


def locality_score(page: SourcePage, bucket: str) -> float:
    score = 0.2
    if page.page_count > 1:
        score += 0.2
    if page.page_index == 0:
        score += 0.2
    if page.page_index + 1 < page.page_count:
        score += 0.1
    if bucket == "warm":
        score += 0.2
    if bucket == "hot":
        score += 0.4
    return round(min(1.0, score), 4)


def read_offsets(bucket: str) -> list[int]:
    if bucket == "hot":
        return [0, 64, 128]
    if bucket == "warm":
        return [0, 128]
    return [0]


def write_offsets(page: SourcePage, bucket: str) -> list[int]:
    if not page.mutable:
        return []
    path_score = len(page.relative_path) + page.page_index
    if path_score % 3 != 0:
        return []
    offsets = [0]
    if bucket == "hot" and page.page_index == 0:
        offsets.append(128)
    return offsets


def collect_pages(workload: str, source_path: Path, page_size: int) -> list[SourcePage]:
    pages: list[SourcePage] = []
    seen_page_ids: set[str] = set()
    for file_path in iter_source_files(source_path):
        relative_path = file_path.relative_to(source_path).as_posix()
        file_bytes = file_path.read_bytes()
        file_pages = split_pages(file_bytes, page_size=page_size)
        page_count = len(file_pages)
        for page_index, page_bytes in enumerate(file_pages):
            page_id = deterministic_page_id(workload, relative_path, page_index)
            if page_id in seen_page_ids:
                raise ValueError(f"duplicate page id derived for {relative_path}:{page_index}")
            seen_page_ids.add(page_id)
            pages.append(
                SourcePage(
                    page_id=page_id,
                    workload=workload,
                    relative_path=relative_path,
                    page_index=page_index,
                    page_count=page_count,
                    page_bytes=page_bytes,
                    region_tag=region_tag_for_path(relative_path, workload),
                    mutable=is_mutable_path(relative_path),
                )
            )
    if not pages:
        raise ValueError(f"no page samples found under {source_path}")
    return pages


def page_summary_for(page: SourcePage, read_count: int, write_count: int, sample_path: str) -> PageSummary:
    entropy = shannon_entropy(page.page_bytes)
    zero_fraction_value = zero_fraction(page.page_bytes)
    repeat_fraction = chunk_repeat_fraction(page.page_bytes)
    delta_score = word_delta_score(page.page_bytes)
    pointer_density = pointer_density_estimate(page.page_bytes)
    bucket = hot_bucket(page)
    return PageSummary(
        page_id=page.page_id,
        workload=page.workload,
        entropy=entropy,
        zero_fraction=zero_fraction_value,
        byte_repeat_fraction=repeat_fraction,
        word_delta_score=delta_score,
        pointer_density_estimate=pointer_density,
        write_rate=float(write_count),
        read_rate=float(read_count),
        locality_score=locality_score(page, bucket),
        family_label="unclassified",
        sample_path=sample_path,
        sample_sha256=sha256_hex(page.page_bytes),
    )


def collect_trace_run(
    *,
    workload: str,
    source_path: str | Path,
    run_id: str,
    page_size: int = DEFAULT_PAGE_SIZE,
    trace_root: Path = TRACE_ROOT,
) -> Path:
    source_root = Path(source_path)
    run_path = Path(trace_root) / run_id
    pages_path = run_path / "pages"
    pages = collect_pages(workload, source_root, page_size)

    if pages_path.exists():
        for existing_file in pages_path.glob("*"):
            if existing_file.is_file():
                existing_file.unlink()

    events: list[TraceEvent] = []
    summaries: list[PageSummary] = []
    timestamp = 1

    pages_path.mkdir(parents=True, exist_ok=True)
    for page in pages:
        sample_relative_path = f"pages/{page.page_id}.bin"
        sample_path = run_path / sample_relative_path
        sample_path.write_bytes(page.page_bytes)

        bucket = hot_bucket(page)
        is_hot = bucket == "hot"
        reads = read_offsets(bucket)
        writes = write_offsets(page, bucket)

        events.append(
            TraceEvent(
                timestamp=timestamp,
                workload=page.workload,
                page_id=page.page_id,
                op="alloc",
                offset=0,
                length=page_size,
                page_size=page_size,
                bytes_changed=0,
                is_hot=is_hot,
                region_tag=page.region_tag,
            )
        )
        timestamp += 1

        for offset in reads:
            events.append(
                TraceEvent(
                    timestamp=timestamp,
                    workload=page.workload,
                    page_id=page.page_id,
                    op="read",
                    offset=offset,
                    length=min(64, page_size - offset),
                    page_size=page_size,
                    bytes_changed=0,
                    is_hot=is_hot,
                    region_tag=page.region_tag,
                )
            )
            timestamp += 1

        for offset in writes:
            events.append(
                TraceEvent(
                    timestamp=timestamp,
                    workload=page.workload,
                    page_id=page.page_id,
                    op="write",
                    offset=offset,
                    length=min(16, page_size - offset),
                    page_size=page_size,
                    bytes_changed=min(16, page_size - offset),
                    is_hot=is_hot,
                    region_tag=page.region_tag,
                )
            )
            timestamp += 1

        summaries.append(
            page_summary_for(
                page,
                read_count=len(reads),
                write_count=len(writes),
                sample_path=sample_relative_path,
            )
        )

    manifest = RunManifest(
        run_id=run_id,
        workload=workload,
        source_type=source_type_for_workload(workload),
        source_path=str(source_root),
        page_size=page_size,
        collection_mode="lightweight-real-bytes+modeled-events",
        command=f"python -m benchmarks.realworld.collect --workload {workload} --source {source_root} --run-id {run_id}",
        config={
            "mutable_extensions": sorted(MUTABLE_EXTENSIONS),
            "page_size": page_size,
            "text_extensions": sorted(TEXT_EXTENSIONS),
        },
    )

    write_json(run_path / "manifest.json", json.loads(json.dumps(manifest.__dict__)))
    write_csv(run_path / "events.csv", events, EVENT_FIELDS)
    write_csv(run_path / "page_summaries.csv", summaries, PAGE_SUMMARY_FIELDS)
    return run_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Collect a lightweight real-byte trace run.")
    parser.add_argument(
        "--workload",
        required=True,
        choices=["browser", "ide", "pointer-heavy", "delta-heavy", "mixed-irregular"],
    )
    parser.add_argument("--source", required=True, help="Path to the exported workload directory.")
    parser.add_argument("--run-id", required=True, help="Directory name to create under data/traces/.")
    parser.add_argument("--page-size", type=int, default=DEFAULT_PAGE_SIZE)
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    run_path = collect_trace_run(
        workload=args.workload,
        source_path=args.source,
        run_id=args.run_id,
        page_size=args.page_size,
    )
    print(f"Wrote {run_path / 'manifest.json'}")
    print(f"Wrote {run_path / 'events.csv'}")
    print(f"Wrote {run_path / 'page_summaries.csv'}")


if __name__ == "__main__":
    main()
