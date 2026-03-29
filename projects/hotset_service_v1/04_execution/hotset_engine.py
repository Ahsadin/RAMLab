from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hotset_common import (
    DEFAULT_SEARCH_LIMIT,
    MAX_SEARCH_LIMIT,
    REPO_ROOT,
    TraceRequest,
    deserialize_ramlab_block,
    manifest_path,
    response_hash,
    stable_json_bytes,
    tokenize_search_text,
)


class BudgetExceededError(RuntimeError):
    def __init__(self, request_index: int):
        super().__init__(f"budget exceeded at request {request_index}")
        self.request_index = request_index


@dataclass
class PreparedDataset:
    tier: str
    manifest: dict[str, Any]
    record_directory: dict[str, dict[str, int]]
    token_directory: dict[str, dict[str, int]]
    facet_directory: dict[str, dict[str, int]]
    ramlab_catalog: dict[str, list[dict[str, Any]]]
    record_pack_path: Path
    token_pack_path: Path
    facet_pack_path: Path
    ramlab_pack_path: Path

    @property
    def all_record_ids(self) -> list[str]:
        return sorted(self.record_directory)


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_prepared_dataset(tier: str) -> PreparedDataset:
    manifest = _read_json(manifest_path(tier))
    prepared = manifest["prepared_files"]
    return PreparedDataset(
        tier=tier,
        manifest=manifest,
        record_directory=_read_json(REPO_ROOT / prepared["record_directory_path"]),
        token_directory=_read_json(REPO_ROOT / prepared["token_directory_path"]),
        facet_directory=_read_json(REPO_ROOT / prepared["facet_directory_path"]),
        ramlab_catalog=_read_json(REPO_ROOT / prepared["ramlab_catalog_path"]),
        record_pack_path=REPO_ROOT / prepared["record_pack_path"],
        token_pack_path=REPO_ROOT / prepared["token_pack_path"],
        facet_pack_path=REPO_ROOT / prepared["facet_pack_path"],
        ramlab_pack_path=REPO_ROOT / prepared["ramlab_pack_path"],
    )


class BaseEngine:
    mode = "base"

    def __init__(self, prepared: PreparedDataset, budget_bytes: int | None):
        self.prepared = prepared
        self.budget_bytes = budget_bytes
        self.requests_attempted = 0
        self.requests_served = 0
        self.bytes_touched = 0
        self.unique_blocks_loaded = 0
        self.budget_exceeded = False
        self.resident_blocks: dict[tuple[str, int], bytes] = {}
        self.directory_bytes = int(prepared.manifest["budget_accounting"]["directory_bytes_by_engine"][self.mode])
        self.current_resident_bytes = self.directory_bytes
        self.peak_resident_bytes = self.current_resident_bytes

    def stats(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "budget_bytes": self.budget_bytes,
            "requests_attempted": self.requests_attempted,
            "requests_served": self.requests_served,
            "bytes_touched": self.bytes_touched,
            "unique_blocks_loaded": self.unique_blocks_loaded,
            "directory_bytes": self.directory_bytes,
            "current_resident_bytes": self.current_resident_bytes,
            "peak_resident_bytes": self.peak_resident_bytes,
            "budget_exceeded": self.budget_exceeded,
        }

    def _budget_check(self, extra_bytes: int, request_index: int) -> None:
        if self.budget_bytes is None:
            return
        if self.current_resident_bytes + extra_bytes > self.budget_bytes:
            self.budget_exceeded = True
            raise BudgetExceededError(request_index)

    def _pack_path(self, pack_name: str) -> Path:
        if pack_name == "records":
            return self.prepared.record_pack_path
        if pack_name == "tokens":
            return self.prepared.token_pack_path
        if pack_name == "facets":
            return self.prepared.facet_pack_path
        raise KeyError(pack_name)

    def _span_for_key(self, pack_name: str, key: str) -> dict[str, int] | None:
        if pack_name == "records":
            return self.prepared.record_directory.get(key)
        if pack_name == "tokens":
            return self.prepared.token_directory.get(key)
        if pack_name == "facets":
            return self.prepared.facet_directory.get(key)
        raise KeyError(pack_name)

    def _block_cost_bytes(self, pack_name: str, block_index: int) -> int:
        raise NotImplementedError

    def _load_block(self, pack_name: str, block_index: int) -> bytes:
        raise NotImplementedError

    def _ensure_block(self, pack_name: str, block_index: int, request_index: int) -> bytes:
        key = (pack_name, block_index)
        if key in self.resident_blocks:
            return self.resident_blocks[key]
        block_cost = self._block_cost_bytes(pack_name, block_index)
        self._budget_check(block_cost, request_index)
        payload = self._load_block(pack_name, block_index)
        self.resident_blocks[key] = payload
        self.current_resident_bytes += block_cost
        self.peak_resident_bytes = max(self.peak_resident_bytes, self.current_resident_bytes)
        self.unique_blocks_loaded += 1
        return payload

    def _read_object_bytes(self, pack_name: str, key: str, request_index: int) -> bytes | None:
        span = self._span_for_key(pack_name, key)
        if span is None:
            return None
        chunks = [
            self._ensure_block(pack_name, span["start_block"] + offset, request_index)
            for offset in range(span["block_count"])
        ]
        return b"".join(chunks)[: span["byte_length"]]

    def _load_record(self, record_id: str, request_index: int) -> dict[str, Any] | None:
        payload = self._read_object_bytes("records", record_id, request_index)
        if payload is None:
            return None
        return json.loads(payload.decode("utf-8"))

    def _load_posting(self, pack_name: str, key: str, request_index: int) -> list[str]:
        payload = self._read_object_bytes(pack_name, key, request_index)
        if payload is None:
            return []
        return json.loads(payload.decode("utf-8"))

    def get_record(self, record_id: str, request_index: int) -> tuple[int, dict[str, Any]]:
        record = self._load_record(record_id, request_index)
        if record is None:
            return 404, {"error": "NOT_FOUND", "record_id": record_id}
        return 200, {"record": record}

    def search(self, query: str, limit: int, request_index: int) -> tuple[int, dict[str, Any]]:
        tokens = tokenize_search_text(query)
        if not tokens:
            return 200, {"query": query, "results": [], "count": 0}
        postings: list[set[str]] = []
        for token in tokens:
            postings.append(set(self._load_posting("tokens", token, request_index)))
        if not postings or any(not posting for posting in postings):
            return 200, {"query": query, "results": [], "count": 0}
        ids = sorted(set.intersection(*postings))
        records = [self._load_record(record_id, request_index) for record_id in ids[:limit]]
        return 200, {"query": query, "results": records, "count": len(records)}

    def filter(
        self,
        primary_category: str | None,
        year_from: int | None,
        year_to: int | None,
        limit: int,
        request_index: int,
    ) -> tuple[int, dict[str, Any]]:
        selected: set[str] | None = None
        if primary_category:
            selected = set(self._load_posting("facets", f"category::{primary_category}", request_index))
        if year_from is not None or year_to is not None:
            lower = year_from if year_from is not None else min(self.prepared.manifest["years"])
            upper = year_to if year_to is not None else max(self.prepared.manifest["years"])
            year_ids: set[str] = set()
            for year in range(lower, upper + 1):
                year_ids.update(self._load_posting("facets", f"year::{year}", request_index))
            selected = year_ids if selected is None else selected.intersection(year_ids)
        if selected is None:
            ids = self.prepared.all_record_ids[:limit]
        else:
            ids = sorted(selected)[:limit]
        records = [self._load_record(record_id, request_index) for record_id in ids]
        return 200, {
            "primary_category": primary_category,
            "year_from": year_from,
            "year_to": year_to,
            "results": records,
            "count": len(records),
        }

    def finalize_payload(self, payload: dict[str, Any], request_index: int) -> str:
        response_bytes = stable_json_bytes(payload)
        self._budget_check(len(response_bytes), request_index)
        return response_hash(payload)


class TruthEngine(BaseEngine):
    mode = "truth"

    def _block_cost_bytes(self, pack_name: str, block_index: int) -> int:
        return 0

    def _load_block(self, pack_name: str, block_index: int) -> bytes:
        pack_path = self._pack_path(pack_name)
        with pack_path.open("rb") as handle:
            handle.seek(block_index * 4096)
            payload = handle.read(4096)
        self.bytes_touched += len(payload)
        return payload


class RawEngine(BaseEngine):
    mode = "raw"

    def _block_cost_bytes(self, pack_name: str, block_index: int) -> int:
        return 4096

    def _load_block(self, pack_name: str, block_index: int) -> bytes:
        pack_path = self._pack_path(pack_name)
        with pack_path.open("rb") as handle:
            handle.seek(block_index * 4096)
            payload = handle.read(4096)
        self.bytes_touched += len(payload)
        return payload


class RAMLabEngine(BaseEngine):
    mode = "ramlab"

    def _catalog_row(self, pack_name: str, block_index: int) -> dict[str, Any]:
        return self.prepared.ramlab_catalog[pack_name][block_index]

    def _block_cost_bytes(self, pack_name: str, block_index: int) -> int:
        return int(self._catalog_row(pack_name, block_index)["resident_cost_bytes"])

    def _load_block(self, pack_name: str, block_index: int) -> bytes:
        row = self._catalog_row(pack_name, block_index)
        with self.prepared.ramlab_pack_path.open("rb") as handle:
            handle.seek(int(row["offset"]))
            payload = handle.read(int(row["serialization_length_bytes"]))
        self.bytes_touched += int(row["stored_size_bytes"]) + int(row["metadata_bytes"])
        return deserialize_ramlab_block(payload)


def build_engine(mode: str, prepared: PreparedDataset, budget_bytes: int | None) -> BaseEngine:
    if mode == "truth":
        return TruthEngine(prepared, None)
    if mode == "raw":
        return RawEngine(prepared, budget_bytes)
    if mode == "ramlab":
        return RAMLabEngine(prepared, budget_bytes)
    raise ValueError(f"Unknown mode: {mode}")


def _bounded_limit(value: Any) -> int:
    if value is None:
        return DEFAULT_SEARCH_LIMIT
    return max(1, min(int(value), MAX_SEARCH_LIMIT))


def execute_application_request(
    engine: BaseEngine,
    *,
    method: str,
    path: str,
    body: dict[str, Any] | None,
) -> tuple[int, dict[str, Any], str]:
    request_index = engine.requests_attempted + 1
    engine.requests_attempted = request_index

    if method == "GET" and path.startswith("/record/"):
        status, payload = engine.get_record(path.split("/record/", 1)[1], request_index)
    elif method == "POST" and path == "/search":
        body = body or {}
        status, payload = engine.search(str(body.get("query", "")), _bounded_limit(body.get("limit")), request_index)
    elif method == "POST" and path == "/filter":
        body = body or {}
        year_from = body.get("year_from")
        year_to = body.get("year_to")
        status, payload = engine.filter(
            str(body.get("primary_category")) if body.get("primary_category") else None,
            int(year_from) if year_from is not None else None,
            int(year_to) if year_to is not None else None,
            _bounded_limit(body.get("limit")),
            request_index,
        )
    elif method == "GET" and path == "/stats":
        payload = engine.stats()
        status = 200
    elif method == "GET" and path == "/health":
        payload = {"status": "ok", "mode": engine.mode}
        status = 200
    else:
        payload = {"error": "NOT_FOUND", "path": path}
        status = 404

    payload_hash = engine.finalize_payload(payload, request_index)
    engine.requests_served += 1
    return status, payload, payload_hash


def execute_trace_request(engine: BaseEngine, request: TraceRequest) -> tuple[int, dict[str, Any], str]:
    return execute_application_request(engine, method=request.method, path=request.path, body=request.body)


def run_trace_direct(
    *,
    prepared: PreparedDataset,
    mode: str,
    budget_bytes: int | None,
    trace_requests: list[TraceRequest],
) -> dict[str, Any]:
    engine = build_engine(mode, prepared, budget_bytes)
    response_hashes: dict[str, str] = {}
    first_failure_request_id: str | None = None
    failure_reason: str | None = None
    failure_request_index: int | None = None
    for request in trace_requests:
        try:
            status, payload, payload_hash = execute_trace_request(engine, request)
            response_hashes[request.request_id] = payload_hash
        except BudgetExceededError as error:
            first_failure_request_id = request.request_id
            failure_reason = "BUDGET_EXCEEDED"
            failure_request_index = error.request_index
            break
    return {
        "mode": mode,
        "budget_bytes": budget_bytes,
        "requests_attempted": engine.requests_attempted,
        "requests_served": engine.requests_served,
        "first_failure_request_id": first_failure_request_id,
        "failure_reason": failure_reason,
        "failure_request_index": failure_request_index,
        "response_hashes": response_hashes,
        "stats": engine.stats(),
    }
