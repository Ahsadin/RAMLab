from __future__ import annotations

import json
import threading
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from replay_engine import ARTIFACT_VERSION, REPO_ROOT, write_runtime_artifact


def _utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class DemoRunManager:
    def __init__(self, root_dir: Path, runtime_root: Path | None = None) -> None:
        self.root_dir = root_dir
        self.runtime_root = runtime_root or (root_dir / "results/demo_validation_v1/runtime")
        self._status_lock = threading.Lock()
        self._runner_lock = threading.Lock()
        self._worker: threading.Thread | None = None
        self._status: dict[str, Any] = {
            "state": "idle",
            "run_id": None,
            "workload_id": None,
            "runtime_dir": None,
            "artifact": None,
            "error": None,
            "updated_at": _utc_now(),
        }

    def start_rerun(self, workload_id: str) -> dict[str, Any]:
        acquired = self._runner_lock.acquire(blocking=False)
        if not acquired:
            return {
                "accepted": False,
                "error": "A local rerun is already in progress.",
                "status": self.get_status(workload_id),
            }

        run_id = f"{_utc_stamp()}-{workload_id}"
        run_dir = self.runtime_root / run_id
        with self._status_lock:
            self._status = {
                "state": "running",
                "run_id": run_id,
                "workload_id": workload_id,
                "runtime_dir": run_dir.relative_to(self.root_dir).as_posix(),
                "artifact": None,
                "error": None,
                "updated_at": _utc_now(),
            }

        worker = threading.Thread(
            target=self._execute_rerun,
            args=(workload_id, run_id, run_dir),
            daemon=True,
        )
        self._worker = worker
        worker.start()
        return {
            "accepted": True,
            "run_id": run_id,
            "status": self.get_status(workload_id),
        }

    def latest_runtime_artifact(self, workload_id: str) -> dict[str, Any] | None:
        latest = self._latest_runtime_paths(workload_id)
        if latest is None:
            return None
        artifact = json.loads(latest["artifact_path"].read_text(encoding="utf-8"))
        if artifact.get("artifact_version") != ARTIFACT_VERSION:
            return None
        return artifact

    def get_status(self, workload_id: str | None = None) -> dict[str, Any]:
        with self._status_lock:
            status = deepcopy(self._status)

        if status["state"] == "running":
            if workload_id is None or workload_id == status["workload_id"]:
                return status

        if workload_id:
            latest = self._latest_runtime_paths(workload_id)
            if latest is not None:
                artifact = json.loads(latest["artifact_path"].read_text(encoding="utf-8"))
                return {
                    "state": "completed",
                    "run_id": latest["run_id"],
                    "workload_id": workload_id,
                    "runtime_dir": latest["runtime_dir"],
                    "artifact": artifact,
                    "error": None,
                    "updated_at": latest["updated_at"],
                }

        return status

    def _execute_rerun(self, workload_id: str, run_id: str, run_dir: Path) -> None:
        try:
            artifact = write_runtime_artifact(workload_id, run_dir)
        except Exception as exc:  # pragma: no cover - exercised through status surface
            with self._status_lock:
                self._status = {
                    "state": "failed",
                    "run_id": run_id,
                    "workload_id": workload_id,
                    "runtime_dir": run_dir.relative_to(self.root_dir).as_posix(),
                    "artifact": None,
                    "error": str(exc),
                    "updated_at": _utc_now(),
                }
        else:
            with self._status_lock:
                self._status = {
                    "state": "completed",
                    "run_id": run_id,
                    "workload_id": workload_id,
                    "runtime_dir": run_dir.relative_to(self.root_dir).as_posix(),
                    "artifact": artifact,
                    "error": None,
                    "updated_at": _utc_now(),
                }
        finally:
            self._runner_lock.release()

    def _latest_runtime_paths(self, workload_id: str) -> dict[str, Any] | None:
        if not self.runtime_root.exists():
            return None
        matching = sorted(
            [
                path
                for path in self.runtime_root.iterdir()
                if path.is_dir() and path.name.endswith(f"-{workload_id}")
            ]
        )
        if not matching:
            return None
        latest = matching[-1]
        artifact_path = latest / f"{workload_id}.json"
        if not artifact_path.exists():
            return None
        return {
            "run_id": latest.name,
            "runtime_dir": latest.relative_to(self.root_dir).as_posix(),
            "artifact_path": artifact_path,
            "updated_at": datetime.fromtimestamp(latest.stat().st_mtime, timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            ),
        }


RUN_MANAGER = DemoRunManager(REPO_ROOT)
