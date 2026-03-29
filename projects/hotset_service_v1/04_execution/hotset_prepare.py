from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from hotset_common import (
    DEFAULT_BENCHMARK_RECORD_LIMIT,
    DEFAULT_BENCHMARK_SOURCE_URL,
    HEADROOM_BYTES_BY_TIER,
    MINI_FIXTURE_PATH,
    CanonicalRecord,
    TraceRequest,
    benchmarks_root,
    canonical_record_hash,
    canonical_record_payload,
    manifest_path,
    pack_aligned_objects,
    parse_arxiv_feed,
    prepared_root,
    response_hash,
    serialize_ramlab_block,
    stable_json_bytes,
    tier_root,
    tokenize_search_text,
    traces_root,
    write_json,
    write_jsonl,
    write_trace_file,
)
from benchmarks.realworld.common import sha256_hex, write_text_file
from hotset_engine import load_prepared_dataset, run_trace_direct

ACCEPTED_BENCHMARK_RUN_IDS = {
    "mini": "20260328T212250Z",
}


def _fetch_url_bytes(source_url: str) -> bytes:
    request = Request(source_url, headers={"User-Agent": "RAMLab-Hotset-Service/1.0"})
    with urlopen(request, timeout=60) as response:
        return response.read()


def _source_payload_for_tier(
    *,
    tier: str,
    source_file: str | None,
    source_url: str | None,
    record_limit: int | None,
) -> tuple[bytes, dict[str, Any]]:
    if source_file:
        source_path = Path(source_file)
        payload = source_path.read_bytes()
        return payload, {
            "source_type": "file",
            "source_path": str(source_path),
            "source_checksum_sha256": sha256_hex(payload),
            "record_limit": record_limit,
        }
    if tier == "mini":
        payload = MINI_FIXTURE_PATH.read_bytes()
        return payload, {
            "source_type": "fixture",
            "source_path": str(MINI_FIXTURE_PATH.relative_to(Path.cwd())),
            "source_checksum_sha256": sha256_hex(payload),
            "record_limit": record_limit,
        }
    resolved_source_url = source_url or DEFAULT_BENCHMARK_SOURCE_URL
    payload = _fetch_url_bytes(resolved_source_url)
    return payload, {
        "source_type": "url",
        "source_url": resolved_source_url,
        "source_checksum_sha256": sha256_hex(payload),
        "record_limit": record_limit,
    }


def _token_postings(records: list[CanonicalRecord]) -> dict[str, list[str]]:
    postings: dict[str, set[str]] = defaultdict(set)
    for record in records:
        for token in tokenize_search_text(f"{record.title} {record.abstract}"):
            postings[token].add(record.id)
    return {token: sorted(values) for token, values in postings.items()}


def _facet_postings(records: list[CanonicalRecord]) -> dict[str, list[str]]:
    postings: dict[str, set[str]] = defaultdict(set)
    for record in records:
        postings[f"category::{record.primary_category}"].add(record.id)
        postings[f"year::{record.published_date[:4]}"].add(record.id)
    return {token: sorted(values) for token, values in postings.items()}


def _write_ramlab_pack(
    *,
    output_path: Path,
    raw_pack_specs: dict[str, dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    catalog: dict[str, list[dict[str, Any]]] = {}
    cursor = 0
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("wb") as handle:
        for pack_name, spec in raw_pack_specs.items():
            catalog_rows: list[dict[str, Any]] = []
            pack_path = spec["pack_path"]
            block_count = int(spec["block_count"])
            with pack_path.open("rb") as raw_handle:
                for block_index in range(block_count):
                    raw_handle.seek(block_index * 4096)
                    raw_block = raw_handle.read(4096)
                    serialized, details = serialize_ramlab_block(raw_block)
                    handle.write(serialized)
                    catalog_rows.append(
                        {
                            "block_index": block_index,
                            "offset": cursor,
                            "serialization_length_bytes": len(serialized),
                            **details,
                        }
                    )
                    cursor += len(serialized)
            catalog[pack_name] = catalog_rows
    return catalog


def _build_trace_requests(records: list[CanonicalRecord], token_postings: dict[str, list[str]], name: str) -> list[TraceRequest]:
    record_ids = [record.id for record in records]
    category_counts = Counter(record.primary_category for record in records)
    common_categories = [category for category, _count in category_counts.most_common()]
    common_tokens = [
        token
        for token, ids in sorted(token_postings.items(), key=lambda item: (-len(item[1]), item[0]))
        if len(ids) >= 2 and len(token) >= 4
    ]
    rarer_tokens = [
        token
        for token, ids in sorted(token_postings.items(), key=lambda item: (len(item[1]), item[0]))
        if len(ids) >= 1 and len(token) >= 4
    ]
    years = sorted({int(record.published_date[:4]) for record in records})

    def record_request(request_id: str, record_id: str) -> TraceRequest:
        return TraceRequest(request_id=request_id, method="GET", path=f"/record/{record_id}", body=None)

    def search_request(request_id: str, token: str, limit: int) -> TraceRequest:
        return TraceRequest(
            request_id=request_id,
            method="POST",
            path="/search",
            body={"query": token, "limit": limit},
        )

    def filter_request(request_id: str, category: str, lower: int | None, upper: int | None, limit: int) -> TraceRequest:
        return TraceRequest(
            request_id=request_id,
            method="POST",
            path="/filter",
            body={
                "primary_category": category,
                "year_from": lower,
                "year_to": upper,
                "limit": limit,
            },
        )

    if name == "crossover_trace":
        hot_ids = record_ids[: min(12, len(record_ids))]
        token = common_tokens[0] if common_tokens else tokenize_search_text(records[0].title)[0]
        category = common_categories[0]
        trace: list[TraceRequest] = []
        for index in range(24):
            record_id = hot_ids[index % len(hot_ids)]
            trace.append(record_request(f"crossover-{index + 1:04d}", record_id))
            if index in {5, 11, 17, 23}:
                trace.append(search_request(f"crossover-search-{index + 1:04d}", token, 10))
        trace.append(filter_request("crossover-filter-0001", category, years[0], years[-1], 10))
        trace.append(filter_request("crossover-filter-0002", category, years[0], years[min(len(years) - 1, 1)], 8))
        return trace

    cold_ids = record_ids[-min(24, len(record_ids)) :]
    category = common_categories[0]
    broad_token = common_tokens[0] if common_tokens else tokenize_search_text(records[0].abstract)[0]
    secondary_token = common_tokens[1] if len(common_tokens) > 1 else (rarer_tokens[-1] if rarer_tokens else broad_token)
    trace = []
    for index in range(min(24, len(cold_ids))):
        record_id = cold_ids[index]
        trace.append(record_request(f"churn-{index + 1:04d}", record_id))
        if index % 3 == 0:
            trace.append(search_request(f"churn-search-a-{index + 1:04d}", broad_token, 20))
        if index % 4 == 0:
            trace.append(search_request(f"churn-search-b-{index + 1:04d}", secondary_token, 20))
        if index % 5 == 0:
            lower = years[max(0, len(years) - 2)]
            upper = years[-1]
            trace.append(filter_request(f"churn-filter-{index + 1:04d}", category, lower, upper, 20))
    return trace


def _derive_caps(tier: str) -> dict[str, int]:
    prepared = load_prepared_dataset(tier)
    trace_root = traces_root(tier)
    crossover_requests = json.loads((trace_root / "crossover_trace.json").read_text(encoding="utf-8"))["requests"]
    churn_requests = json.loads((trace_root / "churn_trace.json").read_text(encoding="utf-8"))["requests"]
    crossover_trace = [TraceRequest(**item) for item in crossover_requests]
    churn_trace = [TraceRequest(**item) for item in churn_requests]

    raw_directory = int(prepared.manifest["budget_accounting"]["directory_bytes_by_engine"]["raw"])
    scan_floor = max(4096, ((raw_directory // 4096) + 1) * 4096)
    scan_ceiling = max(
        int(prepared.manifest["budget_accounting"]["raw_total_possible_resident_bytes"]),
        int(prepared.manifest["budget_accounting"]["ramlab_total_possible_resident_bytes"]),
    ) + 65536

    crossover_cap = None
    churn_cap = None
    for budget in range(scan_floor, scan_ceiling + 4096, 4096):
        raw_crossover = run_trace_direct(prepared=prepared, mode="raw", budget_bytes=budget, trace_requests=crossover_trace)
        ramlab_crossover = run_trace_direct(prepared=prepared, mode="ramlab", budget_bytes=budget, trace_requests=crossover_trace)
        if (
            crossover_cap is None
            and raw_crossover["failure_reason"] == "BUDGET_EXCEEDED"
            and ramlab_crossover["failure_reason"] is None
        ):
            crossover_cap = budget

        raw_churn = run_trace_direct(prepared=prepared, mode="raw", budget_bytes=budget, trace_requests=churn_trace)
        ramlab_churn = run_trace_direct(prepared=prepared, mode="ramlab", budget_bytes=budget, trace_requests=churn_trace)
        if (
            churn_cap is None
            and raw_churn["requests_served"] >= 10
            and ramlab_churn["requests_served"] >= 10
            and raw_churn["requests_served"] < ramlab_churn["requests_served"]
        ):
            churn_cap = budget

        if crossover_cap is not None and churn_cap is not None:
            break

    if crossover_cap is None or churn_cap is None:
        raise ValueError("Could not derive honest benchmark caps for the prepared dataset")

    return {
        "crossover_cap_bytes": crossover_cap,
        "churn_cap_bytes": churn_cap,
    }


def prepare_dataset(
    *,
    tier: str,
    source_file: str | None = None,
    source_url: str | None = None,
    record_limit: int | None = None,
) -> dict[str, Any]:
    source_payload, source_meta = _source_payload_for_tier(
        tier=tier,
        source_file=source_file,
        source_url=source_url,
        record_limit=record_limit if record_limit is not None else (DEFAULT_BENCHMARK_RECORD_LIMIT if tier == "benchmark" else None),
    )
    records = parse_arxiv_feed(source_payload)
    if tier == "benchmark":
        limit = record_limit if record_limit is not None else DEFAULT_BENCHMARK_RECORD_LIMIT
        records = records[:limit]

    output_root = tier_root(tier)
    prepared_dir = prepared_root(tier)
    trace_dir = traces_root(tier)
    prepared_dir.mkdir(parents=True, exist_ok=True)
    trace_dir.mkdir(parents=True, exist_ok=True)

    normalized_rows = [canonical_record_payload(record) for record in records]
    normalized_records_path = output_root / "normalized_records.jsonl"
    write_jsonl(normalized_records_path, normalized_rows)
    write_json(
        output_root / "record_hashes.json",
        {record.id: canonical_record_hash(record) for record in records},
    )

    record_objects = {record.id: stable_json_bytes(canonical_record_payload(record)) for record in records}
    token_postings = _token_postings(records)
    facet_postings = _facet_postings(records)
    records_pack_path = prepared_dir / "records.pack"
    record_directory_path = prepared_dir / "records_directory.json"
    token_pack_path = prepared_dir / "token_postings.pack"
    token_directory_path = prepared_dir / "token_directory.json"
    facet_pack_path = prepared_dir / "facet_postings.pack"
    facet_directory_path = prepared_dir / "facet_directory.json"
    record_directory, record_block_count = pack_aligned_objects(
        record_objects,
        pack_path=records_pack_path,
        directory_path=record_directory_path,
    )
    token_directory, token_block_count = pack_aligned_objects(
        {token: stable_json_bytes(ids) for token, ids in token_postings.items()},
        pack_path=token_pack_path,
        directory_path=token_directory_path,
    )
    facet_directory, facet_block_count = pack_aligned_objects(
        {facet: stable_json_bytes(ids) for facet, ids in facet_postings.items()},
        pack_path=facet_pack_path,
        directory_path=facet_directory_path,
    )

    ramlab_pack_path = prepared_dir / "ramlab_blocks.pack"
    raw_pack_specs = {
        "records": {"pack_path": records_pack_path, "block_count": record_block_count},
        "tokens": {"pack_path": token_pack_path, "block_count": token_block_count},
        "facets": {"pack_path": facet_pack_path, "block_count": facet_block_count},
    }
    ramlab_catalog = _write_ramlab_pack(output_path=ramlab_pack_path, raw_pack_specs=raw_pack_specs)
    ramlab_catalog_path = prepared_dir / "ramlab_block_catalog.json"
    write_json(ramlab_catalog_path, ramlab_catalog)

    crossover_trace = _build_trace_requests(records, token_postings, "crossover_trace")
    churn_trace = _build_trace_requests(records, token_postings, "churn_trace")
    write_trace_file(trace_dir / "crossover_trace.json", crossover_trace)
    write_trace_file(trace_dir / "churn_trace.json", churn_trace)

    raw_directory_bytes = (
        record_directory_path.stat().st_size
        + token_directory_path.stat().st_size
        + facet_directory_path.stat().st_size
    )
    ramlab_directory_bytes = raw_directory_bytes + ramlab_catalog_path.stat().st_size
    raw_total_resident = raw_directory_bytes + ((record_block_count + token_block_count + facet_block_count) * 4096)
    ramlab_total_resident = ramlab_directory_bytes + sum(
        int(block["resident_cost_bytes"])
        for pack_rows in ramlab_catalog.values()
        for block in pack_rows
    )

    manifest = {
        "tier": tier,
        "source": source_meta,
        "record_count": len(records),
        "years": sorted({int(record.published_date[:4]) for record in records}),
        "headroom_bytes": HEADROOM_BYTES_BY_TIER[tier],
        "normalized_dataset_path": str(normalized_records_path.relative_to(Path.cwd())),
        "normalized_dataset_sha256": sha256_hex(normalized_records_path.read_bytes()),
        "prepared_files": {
            "record_pack_path": str(records_pack_path.relative_to(Path.cwd())),
            "record_directory_path": str(record_directory_path.relative_to(Path.cwd())),
            "token_pack_path": str(token_pack_path.relative_to(Path.cwd())),
            "token_directory_path": str(token_directory_path.relative_to(Path.cwd())),
            "facet_pack_path": str(facet_pack_path.relative_to(Path.cwd())),
            "facet_directory_path": str(facet_directory_path.relative_to(Path.cwd())),
            "ramlab_pack_path": str(ramlab_pack_path.relative_to(Path.cwd())),
            "ramlab_catalog_path": str(ramlab_catalog_path.relative_to(Path.cwd())),
        },
        "traces": {
            "crossover_trace_path": str((trace_dir / "crossover_trace.json").relative_to(Path.cwd())),
            "churn_trace_path": str((trace_dir / "churn_trace.json").relative_to(Path.cwd())),
        },
        "budget_accounting": {
            "directory_bytes_by_engine": {
                "truth": raw_directory_bytes,
                "raw": raw_directory_bytes,
                "ramlab": ramlab_directory_bytes,
            },
            "raw_total_possible_resident_bytes": raw_total_resident,
            "ramlab_total_possible_resident_bytes": ramlab_total_resident,
            "shared_headroom_bytes": HEADROOM_BYTES_BY_TIER[tier],
        },
    }
    write_json(manifest_path(tier), manifest)

    caps = _derive_caps(tier)
    manifest["benchmark_caps"] = caps
    write_json(manifest_path(tier), manifest)
    accepted_benchmark_run_id = ACCEPTED_BENCHMARK_RUN_IDS.get(tier)
    benchmark_manifest = {"tier": tier, **caps}
    if accepted_benchmark_run_id:
        benchmark_manifest["accepted_benchmark_run_id"] = accepted_benchmark_run_id
    write_json(output_root / "benchmark_manifest.json", benchmark_manifest)

    write_text_file(
        output_root / "prepare_commands.txt",
        "\n".join(
            [
                f"tier={tier}",
                f"source_type={source_meta['source_type']}",
                f"record_count={len(records)}",
                f"normalized_dataset_sha256={manifest['normalized_dataset_sha256']}",
                f"crossover_cap_bytes={caps['crossover_cap_bytes']}",
                f"churn_cap_bytes={caps['churn_cap_bytes']}",
            ]
        )
        + "\n",
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare the RAMLab hotset service dataset and traces.")
    parser.add_argument("--tier", choices=("mini", "benchmark"), required=True)
    parser.add_argument("--source-file", default="")
    parser.add_argument("--source-url", default="")
    parser.add_argument("--record-limit", type=int, default=0)
    args = parser.parse_args()
    manifest = prepare_dataset(
        tier=args.tier,
        source_file=args.source_file or None,
        source_url=args.source_url or None,
        record_limit=args.record_limit or None,
    )
    print(json.dumps({"tier": manifest["tier"], "record_count": manifest["record_count"], "benchmark_caps": manifest["benchmark_caps"]}, indent=2))


if __name__ == "__main__":
    main()
