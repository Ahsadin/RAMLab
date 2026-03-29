from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from replay_engine import REPO_ROOT, allowed_proof_paths, read_frozen_artifact, read_frozen_manifest


class DemoDataReader:
    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir

    def get_demo_config(self) -> dict[str, Any]:
        return read_frozen_manifest()

    def get_frozen_artifact(self, workload_id: str) -> dict[str, Any]:
        return read_frozen_artifact(workload_id)

    def is_allowed_file(self, rel_path: str) -> bool:
        normalized = rel_path.replace("\\", "/").lstrip("/")
        if normalized in allowed_proof_paths():
            return True
        runtime_root = self.root_dir / "results/demo_validation_v1/runtime"
        resolved = (self.root_dir / normalized).resolve()
        if runtime_root.exists():
            runtime_root_resolved = runtime_root.resolve()
            return runtime_root_resolved == resolved or runtime_root_resolved in resolved.parents
        return False

    def read_allowed_file(self, rel_path: str) -> tuple[Path, bytes]:
        normalized = rel_path.replace("\\", "/").lstrip("/")
        if not self.is_allowed_file(normalized):
            raise PermissionError(f"path is not allowlisted: {normalized}")
        resolved = (self.root_dir / normalized).resolve()
        return resolved, resolved.read_bytes()

    def read_json(self, path: Path) -> dict[str, Any] | list[Any]:
        return json.loads(path.read_text(encoding="utf-8"))


READER = DemoDataReader(REPO_ROOT)
