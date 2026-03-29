from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

HOTSET_EXECUTION_DIR = Path(__file__).resolve().parent.parent / "projects" / "hotset_service_v1" / "04_execution"
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(HOTSET_EXECUTION_DIR) not in sys.path:
    sys.path.insert(0, str(HOTSET_EXECUTION_DIR))

from hotset_benchmark import _docker_service_command, _wait_for_health, run_benchmark
from hotset_engine import execute_trace_request, load_prepared_dataset, run_trace_direct
from hotset_prepare import prepare_dataset
from hotset_common import load_trace_requests, manifest_path, traces_root


class HotsetServiceV1Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        prepare_dataset(tier="mini")
        cls.prepared = load_prepared_dataset("mini")
        cls.manifest = json.loads(manifest_path("mini").read_text(encoding="utf-8"))

    def test_manifest_contains_expected_modes_and_caps(self) -> None:
        self.assertEqual(self.manifest["tier"], "mini")
        self.assertEqual(sorted(self.manifest["budget_accounting"]["directory_bytes_by_engine"]), ["ramlab", "raw", "truth"])
        self.assertIn("crossover_cap_bytes", self.manifest["benchmark_caps"])
        self.assertIn("churn_cap_bytes", self.manifest["benchmark_caps"])
        benchmark_manifest = json.loads(
            (REPO_ROOT / "results/hotset_service_v1/mini/benchmark_manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(benchmark_manifest["accepted_benchmark_run_id"], "20260328T212250Z")

    def test_traces_are_deterministic_and_present(self) -> None:
        for trace_name in ("crossover_trace", "churn_trace"):
            path = traces_root("mini") / f"{trace_name}.json"
            self.assertTrue(path.exists())
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(payload["requests"])
            self.assertTrue(all("request_id" in item for item in payload["requests"]))

    def test_truth_raw_and_ramlab_match_under_generous_budget(self) -> None:
        trace = load_trace_requests(traces_root("mini") / "crossover_trace.json")
        truth = run_trace_direct(prepared=self.prepared, mode="truth", budget_bytes=None, trace_requests=trace)
        raw = run_trace_direct(prepared=self.prepared, mode="raw", budget_bytes=2_000_000, trace_requests=trace)
        ramlab = run_trace_direct(prepared=self.prepared, mode="ramlab", budget_bytes=2_000_000, trace_requests=trace)
        self.assertIsNone(raw["failure_reason"])
        self.assertIsNone(ramlab["failure_reason"])
        self.assertEqual(raw["response_hashes"], truth["response_hashes"])
        self.assertEqual(ramlab["response_hashes"], truth["response_hashes"])

    def test_crossover_cap_makes_raw_fail_before_ramlab(self) -> None:
        trace = load_trace_requests(traces_root("mini") / "crossover_trace.json")
        budget = int(self.manifest["benchmark_caps"]["crossover_cap_bytes"])
        raw = run_trace_direct(prepared=self.prepared, mode="raw", budget_bytes=budget, trace_requests=trace)
        ramlab = run_trace_direct(prepared=self.prepared, mode="ramlab", budget_bytes=budget, trace_requests=trace)
        self.assertEqual(raw["failure_reason"], "BUDGET_EXCEEDED")
        self.assertIsNone(ramlab["failure_reason"])
        self.assertLess(raw["requests_served"], ramlab["requests_served"])

    def test_churn_cap_keeps_ramlab_non_worse(self) -> None:
        trace = load_trace_requests(traces_root("mini") / "churn_trace.json")
        budget = int(self.manifest["benchmark_caps"]["churn_cap_bytes"])
        raw = run_trace_direct(prepared=self.prepared, mode="raw", budget_bytes=budget, trace_requests=trace)
        ramlab = run_trace_direct(prepared=self.prepared, mode="ramlab", budget_bytes=budget, trace_requests=trace)
        self.assertGreaterEqual(raw["requests_served"], 10)
        self.assertGreaterEqual(ramlab["requests_served"], raw["requests_served"])

    def test_record_lookup_trace_request_structure(self) -> None:
        trace = load_trace_requests(traces_root("mini") / "crossover_trace.json")
        first = trace[0]
        self.assertEqual(first.method, "GET")
        self.assertTrue(first.path.startswith("/record/"))

    def test_prepare_cli_runs_from_repo_root(self) -> None:
        result = subprocess.run(
            [sys.executable, "projects/hotset_service_v1/04_execution/hotset_prepare.py", "--tier", "mini"],
            cwd=REPO_ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        payload = json.loads(result.stdout)
        self.assertEqual(payload["tier"], "mini")
        self.assertIn("crossover_cap_bytes", payload["benchmark_caps"])

    def test_local_benchmark_writes_proof_files(self) -> None:
        result = run_benchmark(
            tier="mini",
            runner="local",
            image_tag="unused",
            trace_names=["crossover_trace"],
        )
        run_root = Path(result["run_root"])
        self.assertTrue((run_root / "commands.txt").exists())
        self.assertTrue((run_root / "benchmark_results.json").exists())
        self.assertTrue((run_root / "benchmark_report.md").exists())
        self.assertTrue((run_root / "crossover_trace" / "truth_response_hashes.json").exists())
        self.assertTrue((run_root / "crossover_trace" / "raw_response_hashes.json").exists())
        self.assertTrue((run_root / "crossover_trace" / "ramlab_response_hashes.json").exists())
        trace_result = result["trace_results"]["crossover_trace"]
        self.assertTrue(trace_result["raw_exact_match"])
        self.assertTrue(trace_result["ramlab_exact_match"])

    def test_docker_command_binds_service_for_port_forwarding(self) -> None:
        command = _docker_service_command(
            mode="truth",
            tier="mini",
            budget_bytes=None,
            port=8775,
            image_tag="ramlab-hotset-service-v1:latest",
            container_cap_bytes=123456,
            container_name="ramlab-hotset-test",
        )
        self.assertIn("--host", command)
        host_index = command.index("--host")
        self.assertEqual(command[host_index + 1], "0.0.0.0")

    def test_wait_for_health_retries_after_connection_reset(self) -> None:
        class _Response:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        with mock.patch("hotset_benchmark.urlopen", side_effect=[ConnectionResetError(54, "reset"), _Response()]):
            _wait_for_health("http://127.0.0.1:9999", timeout_seconds=1)


if __name__ == "__main__":
    unittest.main()
