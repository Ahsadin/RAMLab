from __future__ import annotations

import argparse
import json
import socket
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from hotset_common import (
    HEADROOM_BYTES_BY_TIER,
    TraceRequest,
    benchmarks_root,
    load_trace_requests,
    manifest_path,
    response_hash,
    stable_json_bytes,
    traces_root,
    write_json,
    write_text_file,
)
from hotset_engine import load_prepared_dataset


def _utc_stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as handle:
        handle.bind(("127.0.0.1", 0))
        return int(handle.getsockname()[1])


def _wait_for_health(base_url: str, timeout_seconds: int = 20) -> None:
    deadline = time.time() + timeout_seconds
    last_error = None
    while time.time() < deadline:
        try:
            with urlopen(f"{base_url}/health", timeout=2) as response:
                if response.status == 200:
                    return
        except (URLError, HTTPError, OSError) as error:
            last_error = error
            time.sleep(0.25)
            if isinstance(error, HTTPError):
                error.close()
    raise RuntimeError(f"Service never became healthy at {base_url}: {last_error}")


def _start_local_service(mode: str, tier: str, budget_bytes: int | None, port: int) -> tuple[subprocess.Popen[str], list[str]]:
    command = [
        sys.executable,
        "projects/hotset_service_v1/04_execution/hotset_service.py",
        "--mode",
        mode,
        "--tier",
        tier,
        "--port",
        str(port),
    ]
    if budget_bytes is not None:
        command.extend(["--internal-budget-bytes", str(budget_bytes)])
    else:
        command.extend(["--internal-budget-bytes", "0"])
    process = subprocess.Popen(command, cwd=Path.cwd(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return process, command


def _docker_service_command(
    *,
    mode: str,
    tier: str,
    budget_bytes: int | None,
    port: int,
    image_tag: str,
    container_cap_bytes: int,
    container_name: str,
) -> list[str]:
    return [
        "docker",
        "run",
        "--rm",
        "--detach",
        "--name",
        container_name,
        "--memory",
        str(container_cap_bytes),
        "-p",
        f"{port}:8775",
        "-v",
        f"{Path.cwd()}:/workspace",
        "-w",
        "/workspace",
        image_tag,
        "python3",
        "projects/hotset_service_v1/04_execution/hotset_service.py",
        "--mode",
        mode,
        "--tier",
        tier,
        "--host",
        "0.0.0.0",
        "--port",
        "8775",
        "--internal-budget-bytes",
        str(budget_bytes or 0),
    ]


def _start_docker_service(
    *,
    mode: str,
    tier: str,
    budget_bytes: int | None,
    port: int,
    image_tag: str,
    container_cap_bytes: int,
) -> tuple[str, list[str]]:
    container_name = f"ramlab-hotset-{mode}-{port}"
    command = _docker_service_command(
        mode=mode,
        tier=tier,
        budget_bytes=budget_bytes,
        port=port,
        image_tag=image_tag,
        container_cap_bytes=container_cap_bytes,
        container_name=container_name,
    )
    subprocess.run(command, check=True, capture_output=True, text=True)
    return container_name, command


def _stop_process(process: subprocess.Popen[str]) -> dict[str, str]:
    process.terminate()
    try:
        stdout, stderr = process.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        stdout, stderr = process.communicate()
    return {"stdout": stdout, "stderr": stderr}


def _stop_docker(container_name: str) -> dict[str, str]:
    logs = subprocess.run(["docker", "logs", container_name], check=False, capture_output=True, text=True)
    subprocess.run(["docker", "stop", container_name], check=False, capture_output=True, text=True)
    return {"stdout": logs.stdout, "stderr": logs.stderr}


def _invoke_request(base_url: str, request: TraceRequest) -> tuple[int, dict[str, object], str]:
    payload_bytes = stable_json_bytes(request.body) if request.body is not None else None
    outgoing = Request(
        f"{base_url}{request.path}",
        data=payload_bytes,
        headers={"Content-Type": "application/json"} if payload_bytes is not None else {},
        method=request.method,
    )
    try:
        with urlopen(outgoing, timeout=10) as response:
            body = json.loads(response.read().decode("utf-8"))
            return response.status, body, response_hash(body)
    except HTTPError as error:
        try:
            body = json.loads(error.read().decode("utf-8"))
        finally:
            error.close()
        return error.code, body, response_hash(body)


def _run_http_trace(base_url: str, trace_requests: list[TraceRequest]) -> dict[str, object]:
    response_hashes: dict[str, str] = {}
    first_failure_request_id: str | None = None
    failure_reason: str | None = None
    failure_request_index: int | None = None
    requests_served = 0
    for index, request in enumerate(trace_requests, start=1):
        status, payload, payload_hash = _invoke_request(base_url, request)
        if status == 503 and payload.get("error") == "BUDGET_EXCEEDED":
            first_failure_request_id = request.request_id
            failure_reason = "BUDGET_EXCEEDED"
            failure_request_index = int(payload["request_index"])
            break
        response_hashes[request.request_id] = payload_hash
        requests_served += 1
    return {
        "requests_served": requests_served,
        "first_failure_request_id": first_failure_request_id,
        "failure_reason": failure_reason,
        "failure_request_index": failure_request_index,
        "response_hashes": response_hashes,
    }


def _compare_hashes(mode_hashes: dict[str, str], truth_hashes: dict[str, str]) -> tuple[bool, list[str]]:
    mismatches = [
        request_id
        for request_id, digest in mode_hashes.items()
        if truth_hashes.get(request_id) != digest
    ]
    return (not mismatches, mismatches)


def _trace_requests(tier: str, trace_name: str) -> list[TraceRequest]:
    return load_trace_requests(traces_root(tier) / f"{trace_name}.json")


def _shell_command(command: list[str]) -> str:
    return " ".join(command)


def _write_trace_artifacts(
    *,
    trace_root: Path,
    trace_name: str,
    mode_result: dict[str, object],
) -> None:
    mode = str(mode_result["mode"])
    trace_result = mode_result["trace_result"]
    log_payload = mode_result["log_payload"]
    write_json(trace_root / f"{mode}_summary.json", mode_result)
    write_json(trace_root / f"{mode}_response_hashes.json", trace_result["response_hashes"])
    write_text_file(trace_root / f"{mode}_stdout.log", str(log_payload["stdout"]))
    write_text_file(trace_root / f"{mode}_stderr.log", str(log_payload["stderr"]))
    command = mode_result.get("command")
    if command:
        write_text_file(trace_root / f"{mode}_command.txt", _shell_command(command))


def _write_commands_summary(*, run_root: Path, commands_by_trace: dict[str, list[str]]) -> None:
    lines = []
    for trace_name, commands in commands_by_trace.items():
        lines.append(f"[{trace_name}]")
        lines.extend(commands)
        lines.append("")
    write_text_file(run_root / "commands.txt", "\n".join(lines).strip() + "\n")


def _run_single_mode(
    *,
    runner: str,
    tier: str,
    mode: str,
    budget_bytes: int | None,
    trace_requests: list[TraceRequest],
    image_tag: str,
    container_cap_bytes: int,
) -> dict[str, object]:
    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    if runner == "local":
        process, command = _start_local_service(mode, tier, budget_bytes, port)
        _wait_for_health(base_url)
        trace_result = _run_http_trace(base_url, trace_requests)
        log_payload = _stop_process(process)
        return {
            "mode": mode,
            "budget_bytes": budget_bytes,
            "runner": runner,
            "command": command,
            "trace_result": trace_result,
            "log_payload": log_payload,
        }
    container_name, command = _start_docker_service(
        mode=mode,
        tier=tier,
        budget_bytes=budget_bytes,
        port=port,
        image_tag=image_tag,
        container_cap_bytes=container_cap_bytes,
    )
    _wait_for_health(base_url)
    trace_result = _run_http_trace(base_url, trace_requests)
    log_payload = _stop_docker(container_name)
    return {
        "mode": mode,
        "budget_bytes": budget_bytes,
        "runner": runner,
        "command": command,
        "trace_result": trace_result,
        "log_payload": log_payload,
    }


def run_benchmark(
    *,
    tier: str,
    runner: str,
    image_tag: str,
    trace_names: list[str],
) -> dict[str, object]:
    manifest = json.loads(manifest_path(tier).read_text(encoding="utf-8"))
    prepared = load_prepared_dataset(tier)
    run_root = benchmarks_root(tier) / _utc_stamp()
    run_root.mkdir(parents=True, exist_ok=True)

    trace_results: dict[str, object] = {}
    commands_by_trace: dict[str, list[str]] = {}
    for trace_name in trace_names:
        trace_root = run_root / trace_name
        trace_root.mkdir(parents=True, exist_ok=True)
        trace_requests = _trace_requests(tier, trace_name)
        if trace_name == "crossover_trace":
            budget_bytes = int(manifest["benchmark_caps"]["crossover_cap_bytes"])
        else:
            budget_bytes = int(manifest["benchmark_caps"]["churn_cap_bytes"])
        truth_result = _run_single_mode(
            runner=runner,
            tier=tier,
            mode="truth",
            budget_bytes=None,
            trace_requests=trace_requests,
            image_tag=image_tag,
            container_cap_bytes=HEADROOM_BYTES_BY_TIER[tier] + 128 * 1024 * 1024,
        )
        raw_result = _run_single_mode(
            runner=runner,
            tier=tier,
            mode="raw",
            budget_bytes=budget_bytes,
            trace_requests=trace_requests,
            image_tag=image_tag,
            container_cap_bytes=budget_bytes + HEADROOM_BYTES_BY_TIER[tier],
        )
        ramlab_result = _run_single_mode(
            runner=runner,
            tier=tier,
            mode="ramlab",
            budget_bytes=budget_bytes,
            trace_requests=trace_requests,
            image_tag=image_tag,
            container_cap_bytes=budget_bytes + HEADROOM_BYTES_BY_TIER[tier],
        )

        truth_hashes = truth_result["trace_result"]["response_hashes"]
        raw_exact, raw_mismatches = _compare_hashes(raw_result["trace_result"]["response_hashes"], truth_hashes)
        ramlab_exact, ramlab_mismatches = _compare_hashes(ramlab_result["trace_result"]["response_hashes"], truth_hashes)

        for mode_result in (truth_result, raw_result, ramlab_result):
            _write_trace_artifacts(trace_root=trace_root, trace_name=trace_name, mode_result=mode_result)
        commands_by_trace[trace_name] = [
            _shell_command(result["command"])
            for result in (truth_result, raw_result, ramlab_result)
            if result.get("command")
        ]

        trace_results[trace_name] = {
            "budget_bytes": budget_bytes,
            "truth": truth_result,
            "raw": raw_result,
            "ramlab": ramlab_result,
            "raw_exact_match": raw_exact,
            "raw_mismatches": raw_mismatches,
            "ramlab_exact_match": ramlab_exact,
            "ramlab_mismatches": ramlab_mismatches,
            "prepared_record_count": prepared.manifest["record_count"],
        }

    write_json(run_root / "benchmark_results.json", trace_results)
    _write_commands_summary(run_root=run_root, commands_by_trace=commands_by_trace)
    lines = [
        f"# Hotset Service v1 benchmark ({tier})",
        "",
        f"- runner: `{runner}`",
        f"- image: `{image_tag}`",
        f"- record count: `{prepared.manifest['record_count']}`",
        f"- commands: `commands.txt`",
        "",
    ]
    for trace_name, result in trace_results.items():
        lines.extend(
            [
                f"## {trace_name}",
                f"- budget bytes: `{result['budget_bytes']}`",
                f"- raw served: `{result['raw']['trace_result']['requests_served']}`",
                f"- raw failure: `{result['raw']['trace_result']['failure_reason']}` at `{result['raw']['trace_result']['first_failure_request_id']}`",
                f"- ramlab served: `{result['ramlab']['trace_result']['requests_served']}`",
                f"- ramlab failure: `{result['ramlab']['trace_result']['failure_reason']}` at `{result['ramlab']['trace_result']['first_failure_request_id']}`",
                f"- raw exact match: `{result['raw_exact_match']}`",
                f"- ramlab exact match: `{result['ramlab_exact_match']}`",
                f"- proof folder: `{trace_name}/`",
                "",
            ]
        )
    write_text_file(run_root / "benchmark_report.md", "\n".join(lines))
    return {"run_root": str(run_root), "trace_results": trace_results}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the RAMLab hotset service benchmark.")
    parser.add_argument("--tier", choices=("mini", "benchmark"), required=True)
    parser.add_argument("--runner", choices=("docker", "local"), default="docker")
    parser.add_argument("--image-tag", default="ramlab-hotset-service-v1:latest")
    parser.add_argument("--trace", choices=("all", "crossover_trace", "churn_trace"), default="all")
    args = parser.parse_args()

    trace_names = ["crossover_trace", "churn_trace"] if args.trace == "all" else [args.trace]
    result = run_benchmark(tier=args.tier, runner=args.runner, image_tag=args.image_tag, trace_names=trace_names)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
