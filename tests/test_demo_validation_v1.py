from __future__ import annotations

import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch


REPO_ROOT = Path(__file__).resolve().parents[1]
DEMO_APP_DIR = REPO_ROOT / "projects/demo_validation_v1/04_execution/demo_app"
if str(DEMO_APP_DIR) not in sys.path:
    sys.path.insert(0, str(DEMO_APP_DIR))

from data_reader import DemoDataReader
from replay_engine import read_frozen_artifact, read_frozen_manifest, write_runtime_artifact
from run_manager import DemoRunManager
from server import ROOT_DIR


def _failure_step(timeline: list[dict[str, object]], budget_bytes: int) -> int | None:
    for row in timeline:
        if int(row["resident_bytes"]) > budget_bytes:
            return int(row["step"])
    return None


class DemoValidationV1Test(unittest.TestCase):
    def test_frozen_artifacts_expose_replay_capacity_metric(self) -> None:
        manifest = read_frozen_manifest()

        for workload in manifest["workloads"]:
            artifact = read_frozen_artifact(workload["id"])
            for system in artifact["systems"].values():
                full_run = system["full_run"]
                metric = full_run.get("effective_capacity_proxy", full_run.get("compression_factor"))
                self.assertIsNotNone(metric)
                self.assertGreater(float(metric), 0.0)

    def test_server_repo_root_points_at_ramlab(self) -> None:
        self.assertEqual(ROOT_DIR, REPO_ROOT)

    def test_manifest_lists_three_workloads_and_default_crossover_case(self) -> None:
        reader = DemoDataReader(REPO_ROOT)
        config = reader.get_demo_config()

        self.assertEqual(config["default_workload_id"], "controller_crossfire_mix_96")
        self.assertEqual(config["default_preset_id"], "crossover")
        self.assertEqual(
            [workload["id"] for workload in config["workloads"]],
            [
                "controller_crossfire_mix_96",
                "controller_full_stack_mix_120",
                "controller_rotation_mix_72",
            ],
        )
        self.assertTrue(all(int(workload["operation_count"]) > 0 for workload in config["workloads"]))
        self.assertEqual([mode["id"] for mode in config["available_modes"]], ["frozen", "local_rerun"])

    def test_each_frozen_artifact_has_honest_easy_crossover_and_hard_cases(self) -> None:
        manifest = read_frozen_manifest()

        for workload in manifest["workloads"]:
            artifact = read_frozen_artifact(workload["id"])
            raw_timeline = artifact["systems"]["raw"]["timeline"]
            ramlab_timeline = artifact["systems"]["ramlab"]["timeline"]
            presets = {preset["id"]: preset for preset in artifact["budget_presets"]}

            easy_budget = int(presets["easy"]["budget_bytes"])
            crossover_budget = int(presets["crossover"]["budget_bytes"])
            hard_budget = int(presets["hard"]["budget_bytes"])

            self.assertIsNone(_failure_step(raw_timeline, easy_budget))
            self.assertIsNone(_failure_step(ramlab_timeline, easy_budget))

            raw_crossover_fail = _failure_step(raw_timeline, crossover_budget)
            ramlab_crossover_fail = _failure_step(ramlab_timeline, crossover_budget)
            self.assertIsNotNone(raw_crossover_fail)
            self.assertGreaterEqual(raw_crossover_fail, 5)
            self.assertIsNone(ramlab_crossover_fail)

            raw_hard_fail = _failure_step(raw_timeline, hard_budget)
            ramlab_hard_fail = _failure_step(ramlab_timeline, hard_budget)
            self.assertGreaterEqual(raw_hard_fail, 5)
            self.assertIsNotNone(ramlab_hard_fail)
            self.assertGreater(ramlab_hard_fail, raw_hard_fail)

    def test_proof_file_allowlist_stays_scoped(self) -> None:
        reader = DemoDataReader(REPO_ROOT)

        self.assertTrue(reader.is_allowed_file("results/demo_validation_v1/frozen/manifest.json"))
        self.assertTrue(
            reader.is_allowed_file(
                r"results\exp70_baryon_system_program_v1\exp70_baryon_system_program_v1_report.md"
            )
        )
        with self.assertRaises(PermissionError):
            reader.read_allowed_file("README.md")

    def test_runtime_artifact_writer_creates_replay_proof_files(self) -> None:
        runtime_root = REPO_ROOT / "results/demo_validation_v1/runtime"
        runtime_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=runtime_root) as tmp_dir:
            run_dir = Path(tmp_dir)
            artifact = write_runtime_artifact("controller_rotation_mix_72", run_dir)

            self.assertEqual(artifact["mode"], "local_rerun")
            self.assertTrue((run_dir / "controller_rotation_mix_72.json").exists())
            self.assertTrue((run_dir / "config.json").exists())
            self.assertTrue((run_dir / "commands.txt").exists())
            self.assertTrue((run_dir / "build.log").exists())
            self.assertIn("effective_capacity_proxy", artifact["systems"]["raw"]["full_run"])
            self.assertIn("effective_capacity_proxy", artifact["systems"]["ramlab"]["full_run"])
            self.assertIn("compression_factor", artifact["systems"]["ramlab"]["full_run"])

            reader = DemoDataReader(REPO_ROOT)
            rel_path = (run_dir / "controller_rotation_mix_72.json").relative_to(REPO_ROOT).as_posix()
            self.assertTrue(reader.is_allowed_file(rel_path))

    def test_run_manager_rejects_second_rerun_while_first_is_running(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root_dir = Path(tmp_dir)
            runtime_root = root_dir / "runtime"
            manager = DemoRunManager(root_dir=root_dir, runtime_root=runtime_root)

            def fake_writer(workload_id: str, run_dir: Path) -> dict[str, object]:
                run_dir.mkdir(parents=True, exist_ok=True)
                time.sleep(0.2)
                artifact_path = run_dir / f"{workload_id}.json"
                artifact = {"workload_id": workload_id, "mode": "local_rerun", "proof_files": []}
                artifact_path.write_text(json.dumps(artifact), encoding="utf-8")
                return artifact

            with patch("run_manager.write_runtime_artifact", side_effect=fake_writer):
                first = manager.start_rerun("demo_workload")
                second = manager.start_rerun("demo_workload")

                self.assertTrue(first["accepted"])
                self.assertFalse(second["accepted"])

                deadline = time.time() + 5
                while time.time() < deadline:
                    status = manager.get_status("demo_workload")
                    if status["state"] == "completed":
                        break
                    time.sleep(0.05)

                status = manager.get_status("demo_workload")
                self.assertEqual(status["state"], "completed")
                self.assertEqual(status["artifact"]["workload_id"], "demo_workload")


if __name__ == "__main__":
    unittest.main()
