from __future__ import annotations

import json
import math
import re
import sys
import zlib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from xml.etree import ElementTree

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmarks.realworld import exp64_dmu_architecture_redesign_v1 as exp64
from benchmarks.realworld.common import DEFAULT_PAGE_SIZE, sha256_hex, write_json, write_text_file

PROJECT_ROOT = REPO_ROOT / "projects" / "hotset_service_v1"
RESULTS_ROOT = REPO_ROOT / "results" / "hotset_service_v1"

DEFAULT_BLOCK_SIZE = DEFAULT_PAGE_SIZE
DEFAULT_SEARCH_LIMIT = 20
MAX_SEARCH_LIMIT = 50
DEFAULT_BENCHMARK_SOURCE_URL = (
    "https://export.arxiv.org/api/query?"
    "search_query=cat:cs.*&start=0&max_results=512&sortBy=submittedDate&sortOrder=ascending"
)
DEFAULT_BENCHMARK_RECORD_LIMIT = 512
HEADROOM_BYTES_BY_TIER = {
    "mini": 64 * 1024 * 1024,
    "benchmark": 256 * 1024 * 1024,
}
MINI_FIXTURE_PATH = PROJECT_ROOT / "05_testing" / "fixtures" / "mini_arxiv_feed.xml"

ATOM_NAMESPACE = {
    "atom": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
}


@dataclass(frozen=True)
class CanonicalRecord:
    id: str
    title: str
    authors: tuple[str, ...]
    categories: tuple[str, ...]
    published_date: str
    primary_category: str
    abstract: str


@dataclass(frozen=True)
class ObjectSpan:
    key: str
    start_block: int
    block_count: int
    byte_length: int


@dataclass(frozen=True)
class TraceRequest:
    request_id: str
    method: str
    path: str
    body: dict[str, Any] | None


def tier_root(tier: str) -> Path:
    return RESULTS_ROOT / tier


def prepared_root(tier: str) -> Path:
    return tier_root(tier) / "prepared"


def traces_root(tier: str) -> Path:
    return tier_root(tier) / "traces"


def benchmarks_root(tier: str) -> Path:
    return tier_root(tier) / "benchmarks"


def manifest_path(tier: str) -> Path:
    return tier_root(tier) / "dataset_manifest.json"


def stable_json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def stable_json_text(payload: Any) -> str:
    return stable_json_bytes(payload).decode("utf-8")


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def tokenize_search_text(text: str) -> list[str]:
    tokens = [token for token in re.split(r"[^a-z0-9]+", (text or "").lower()) if token]
    return sorted(set(tokens))


def arxiv_id_from_url(value: str) -> str:
    parsed = urlparse(value.strip())
    path = parsed.path.strip("/")
    if path.startswith("abs/"):
        path = path[4:]
    return path


def published_year(published_date: str) -> int:
    return int(published_date[:4])


def canonical_record_payload(record: CanonicalRecord) -> dict[str, Any]:
    return {
        "abstract": record.abstract,
        "authors": list(record.authors),
        "categories": list(record.categories),
        "id": record.id,
        "primary_category": record.primary_category,
        "published_date": record.published_date,
        "title": record.title,
    }


def canonical_record_bytes(record: CanonicalRecord) -> bytes:
    return stable_json_bytes(canonical_record_payload(record))


def canonical_record_hash(record: CanonicalRecord) -> str:
    return sha256_hex(canonical_record_bytes(record))


def parse_arxiv_feed(feed_bytes: bytes) -> list[CanonicalRecord]:
    tree = ElementTree.fromstring(feed_bytes)
    records: list[CanonicalRecord] = []
    for entry in tree.findall("atom:entry", ATOM_NAMESPACE):
        entry_id = arxiv_id_from_url(entry.findtext("atom:id", default="", namespaces=ATOM_NAMESPACE))
        title = normalize_whitespace(entry.findtext("atom:title", default="", namespaces=ATOM_NAMESPACE))
        summary = normalize_whitespace(entry.findtext("atom:summary", default="", namespaces=ATOM_NAMESPACE))
        published = normalize_whitespace(entry.findtext("atom:published", default="", namespaces=ATOM_NAMESPACE))
        authors = tuple(
            normalize_whitespace(author.findtext("atom:name", default="", namespaces=ATOM_NAMESPACE))
            for author in entry.findall("atom:author", ATOM_NAMESPACE)
        )
        categories = tuple(
            sorted(
                {
                    category.attrib["term"].strip()
                    for category in entry.findall("atom:category", ATOM_NAMESPACE)
                    if category.attrib.get("term")
                }
            )
        )
        primary_node = entry.find("arxiv:primary_category", ATOM_NAMESPACE)
        primary_category = (
            primary_node.attrib.get("term", "").strip()
            if primary_node is not None
            else (categories[0] if categories else "")
        )
        if not entry_id:
            raise ValueError("Every arXiv feed entry must include an id")
        records.append(
            CanonicalRecord(
                id=entry_id,
                title=title,
                authors=authors,
                categories=categories,
                published_date=published,
                primary_category=primary_category,
                abstract=summary,
            )
        )
    return sorted(records, key=lambda record: record.id)


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(stable_json_text(row) + "\n" for row in rows)
    write_text_file(path, text)


def write_trace_file(path: Path, requests: list[TraceRequest]) -> None:
    write_json(path, {"requests": [asdict(item) for item in requests]})


def load_trace_requests(path: Path) -> list[TraceRequest]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return [TraceRequest(**item) for item in payload["requests"]]


def block_count_for_length(byte_length: int, block_size: int = DEFAULT_BLOCK_SIZE) -> int:
    return max(1, math.ceil(byte_length / block_size))


def pack_aligned_objects(
    objects: dict[str, bytes],
    *,
    pack_path: Path,
    directory_path: Path,
    block_size: int = DEFAULT_BLOCK_SIZE,
) -> tuple[dict[str, dict[str, int]], int]:
    pack_path.parent.mkdir(parents=True, exist_ok=True)
    directory: dict[str, dict[str, int]] = {}
    block_cursor = 0
    with pack_path.open("wb") as handle:
        for key in sorted(objects):
            payload = objects[key]
            blocks = block_count_for_length(len(payload), block_size)
            padded = payload.ljust(blocks * block_size, b"\x00")
            handle.write(padded)
            directory[key] = {
                "start_block": block_cursor,
                "block_count": blocks,
                "byte_length": len(payload),
            }
            block_cursor += blocks
    write_json(directory_path, directory)
    return directory, block_cursor


def read_raw_block(pack_path: Path, block_index: int, block_size: int = DEFAULT_BLOCK_SIZE) -> bytes:
    with pack_path.open("rb") as handle:
        handle.seek(block_index * block_size)
        payload = handle.read(block_size)
    if len(payload) != block_size:
        raise ValueError(f"Expected a full {block_size}B block from {pack_path} index {block_index}")
    return payload


def serialize_ramlab_block(raw_block: bytes) -> tuple[bytes, dict[str, Any]]:
    candidates = []
    for chunk_size_bytes in (1024, 4096):
        encoding = exp64.encode_chunk_lz(raw_block, chunk_size_bytes)
        if encoding is not None:
            candidates.append(encoding)

    if not candidates:
        payload = b"RAW0" + raw_block
        return payload, {
            "raw_fallback": True,
            "chunk_size_bytes": len(raw_block),
            "metadata_bytes": 0,
            "stored_size_bytes": len(raw_block),
            "resident_cost_bytes": len(raw_block),
            "compression_factor": 1.0,
        }

    best = min(candidates, key=lambda encoding: (encoding.stored_size, encoding.chunk_size_bytes))
    out = bytearray()
    out.extend(b"RLC1")
    out.extend(best.chunk_size_bytes.to_bytes(2, byteorder="little", signed=False))
    out.extend(len(best.compressed_chunks).to_bytes(2, byteorder="little", signed=False))
    for chunk in best.compressed_chunks:
        out.extend(len(chunk).to_bytes(4, byteorder="little", signed=False))
    for chunk in best.compressed_chunks:
        out.extend(chunk)
    return bytes(out), {
        "raw_fallback": False,
        "chunk_size_bytes": best.chunk_size_bytes,
        "metadata_bytes": best.metadata_bytes,
        "stored_size_bytes": sum(len(chunk) for chunk in best.compressed_chunks),
        "resident_cost_bytes": best.stored_size,
        "compression_factor": round(len(raw_block) / max(best.stored_size, 1), 3),
    }


def deserialize_ramlab_block(payload: bytes) -> bytes:
    if payload.startswith(b"RAW0"):
        return payload[4:]
    if not payload.startswith(b"RLC1"):
        raise ValueError("Unknown RAMLab block payload header")
    chunk_size_bytes = int.from_bytes(payload[4:6], byteorder="little", signed=False)
    chunk_count = int.from_bytes(payload[6:8], byteorder="little", signed=False)
    cursor = 8
    lengths = []
    for _ in range(chunk_count):
        lengths.append(int.from_bytes(payload[cursor: cursor + 4], byteorder="little", signed=False))
        cursor += 4
    chunks = []
    for length in lengths:
        chunks.append(payload[cursor: cursor + length])
        cursor += length
    raw = b"".join(zlib.decompress(chunk, wbits=-15) for chunk in chunks)
    if len(raw) % chunk_size_bytes != 0:
        raise ValueError("Decoded RAMLab block did not align to the stored chunk size")
    return raw


def response_hash(payload: Any) -> str:
    return sha256_hex(stable_json_bytes(payload))
