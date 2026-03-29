from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Sequence


DEFAULT_PAGE_SIZE = 4096
TRACE_ROOT = Path("data/traces")
EXP02_RESULTS_DIR = Path("results/exp02_trace_mining")
EXP03_RESULTS_DIR = Path("results/exp03_page_taxonomy")

EVENT_FIELDS = [
    "timestamp",
    "workload",
    "page_id",
    "op",
    "offset",
    "length",
    "page_size",
    "bytes_changed",
    "is_hot",
    "region_tag",
]

PAGE_SUMMARY_FIELDS = [
    "page_id",
    "workload",
    "entropy",
    "zero_fraction",
    "byte_repeat_fraction",
    "word_delta_score",
    "pointer_density_estimate",
    "write_rate",
    "read_rate",
    "locality_score",
    "family_label",
    "sample_path",
    "sample_sha256",
]


@dataclass
class TraceEvent:
    timestamp: int
    workload: str
    page_id: str
    op: str
    offset: int
    length: int
    page_size: int
    bytes_changed: int
    is_hot: bool
    region_tag: str


@dataclass
class PageSummary:
    page_id: str
    workload: str
    entropy: float
    zero_fraction: float
    byte_repeat_fraction: float
    word_delta_score: float
    pointer_density_estimate: float
    write_rate: float
    read_rate: float
    locality_score: float
    family_label: str
    sample_path: str
    sample_sha256: str


@dataclass
class RunManifest:
    run_id: str
    workload: str
    source_type: str
    source_path: str
    page_size: int
    collection_mode: str
    command: str
    config: dict[str, object]


def iter_source_files(source_path: Path) -> list[Path]:
    if not source_path.exists():
        raise FileNotFoundError(f"source path does not exist: {source_path}")
    files = sorted(
        path
        for path in source_path.rglob("*")
        if path.is_file()
        and path.suffix != ".pyc"
        and "__pycache__" not in path.parts
        and ".pytest_cache" not in path.parts
        and ".git" not in path.parts
    )
    return files


def split_pages(data: bytes, page_size: int = DEFAULT_PAGE_SIZE) -> list[bytes]:
    if page_size <= 0:
        raise ValueError("page_size must be positive")
    pages: list[bytes] = []
    for start in range(0, len(data), page_size):
        chunk = data[start: start + page_size]
        if len(chunk) < page_size:
            chunk = chunk.ljust(page_size, b"\x00")
        pages.append(chunk)
    return pages


def deterministic_page_id(workload: str, relative_path: str, page_index: int) -> str:
    normalized_path = relative_path.replace("\\", "/")
    digest = hashlib.sha1(f"{workload}|{normalized_path}|{page_index}".encode("utf-8")).hexdigest()
    safe_name = normalized_path.replace("/", "_").replace(" ", "_").replace(".", "_")
    safe_name = safe_name[:32] if safe_name else "root"
    return f"{workload}_{safe_name}_{page_index:04d}_{digest[:12]}"


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")


def write_csv(path: Path, rows: Sequence[object], fieldnames: Sequence[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(asdict(row) if hasattr(row, "__dataclass_fields__") else row)


def write_text_file(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def resolve_run_path(run: str | Path) -> Path:
    run_path = Path(run)
    if run_path.exists():
        return run_path
    candidate = TRACE_ROOT / str(run)
    if candidate.exists():
        return candidate
    raise FileNotFoundError(f"trace run not found: {run}")


def load_manifest(run_path: Path) -> dict[str, object]:
    return json.loads((run_path / "manifest.json").read_text(encoding="utf-8"))


def list_run_paths(runs: Iterable[str | Path]) -> list[Path]:
    return [resolve_run_path(run) for run in runs]
