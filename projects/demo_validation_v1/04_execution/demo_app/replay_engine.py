from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

def _find_repo_root(start: Path) -> Path:
    for candidate in [start, *start.parents]:
        if (candidate / "AGENTS.md").exists() and (candidate / "Makefile").exists():
            return candidate
    raise RuntimeError("Could not locate RAMLab repo root from demo replay engine")


REPO_ROOT = _find_repo_root(Path(__file__).resolve())
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from simulator.page_formats.raw import RawFormat

from benchmarks.realworld import controller_deployment_v1 as exp30
from benchmarks.realworld import exp70_baryon_system_program_v1 as exp70
from benchmarks.realworld import operator_aware_family_redesign_v2 as exp55
from benchmarks.realworld import stack_broader_v3 as exp28

FROZEN_DIR = REPO_ROOT / "results/demo_validation_v1/frozen"
MANIFEST_PATH = FROZEN_DIR / "manifest.json"
ARTIFACT_VERSION = 2
RAW_SYSTEM_ID = "RAW_BASELINE"
RAMLAB_SYSTEM_ID = exp70.VARIANT_SPECS[0].system_id
RAMLAB_SYSTEM_LABEL = "RAMLab accepted stack (Exp70 staged exact chunk archive)"
BUILD_COMMAND = (
    "python3 projects/demo_validation_v1/04_execution/demo_app/replay_engine.py --write-frozen-artifacts"
)
DEMO_WORKLOAD_LABELS = {
    "controller_crossfire_mix_96": "Crossfire mix 96",
    "controller_full_stack_mix_120": "Full stack mix 120",
    "controller_rotation_mix_72": "Rotation mix 72",
}
ALLOWED_PROOF_FILE_PATHS = (
    "results/demo_validation_v1/frozen/manifest.json",
    "results/exp70_baryon_system_program_v1/exp70_baryon_system_program_v1_config.json",
    "results/exp70_baryon_system_program_v1/exp70_baryon_system_program_v1_pool_rows.csv",
    "results/exp70_baryon_system_program_v1/exp70_baryon_system_program_v1_report.md",
    "benchmarks/realworld/controller_deployment_v1.py",
    "benchmarks/realworld/exp70_baryon_system_program_v1.py",
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _round_up(value: int, quantum: int = 4096) -> int:
    return ((value + quantum - 1) // quantum) * quantum


def _round_down(value: int, quantum: int = 4096) -> int:
    return (value // quantum) * quantum


def _operation_label(query: object) -> str:
    name = query.__class__.__name__
    labels = {
        "PointReadWordQuery": "read word",
        "PointWriteWordQuery": "write word",
        "PointIncrementWordQuery": "increment word",
        "CompareAndSwapWordQuery": "compare and swap",
        "EqualityFirstMatchQuery": "equality first match",
    }
    return labels.get(name, name)


def _display_bytes(value: int) -> str:
    return f"{value // 1024} KiB" if value % 1024 == 0 else f"{round(value / 1024, 1)} KiB"


def _capacity_estimate(raw_pool_bytes: int, average_resident_bytes: float) -> float:
    return round(raw_pool_bytes / max(average_resident_bytes, 1), 3)


def _failure_step(resident_timeline: list[int], budget_bytes: int) -> int | None:
    for step, resident_bytes in enumerate(resident_timeline, start=1):
        if resident_bytes > budget_bytes:
            return step
    return None


def _choose_budget(candidates: list[int], preferred_budget: int) -> int:
    if not candidates:
        raise ValueError("No valid demo budget candidate was found")
    return min(candidates, key=lambda candidate: (abs(candidate - preferred_budget), candidate))


def _derive_budget_presets(
    *,
    raw_resident_timeline: list[int],
    ramlab_resident_timeline: list[int],
) -> list[dict[str, Any]]:
    raw_peak_bytes = max(raw_resident_timeline)
    peak_fast_bytes = max(ramlab_resident_timeline)
    easy_budget = _round_up(max(raw_peak_bytes, peak_fast_bytes) + 8192)

    crossover_candidates: list[int] = []
    hard_candidates: list[int] = []
    for budget_bytes in range(4096, easy_budget + 4096, 4096):
        raw_fail = _failure_step(raw_resident_timeline, budget_bytes)
        ramlab_fail = _failure_step(ramlab_resident_timeline, budget_bytes)
        if raw_fail is not None and raw_fail >= 5 and ramlab_fail is None:
            crossover_candidates.append(budget_bytes)
        if (
            raw_fail is not None
            and raw_fail >= 5
            and ramlab_fail is not None
            and ramlab_fail > raw_fail + 5
        ):
            hard_candidates.append(budget_bytes)

    crossover_budget = _choose_budget(
        crossover_candidates,
        preferred_budget=_round_up(max(int(peak_fast_bytes * 1.15), int(raw_peak_bytes * 0.2))),
    )
    hard_budget = _choose_budget(
        hard_candidates,
        preferred_budget=max(4096, _round_down(int(peak_fast_bytes * 0.82))),
    )

    return [
        {
            "id": "easy",
            "label": "Easy",
            "budget_bytes": easy_budget,
            "description": "Both RAW and RAMLab complete the full replay under this budget.",
        },
        {
            "id": "crossover",
            "label": "Crossover",
            "budget_bytes": crossover_budget,
            "description": "RAW runs out earlier while RAMLab still completes the full replay.",
        },
        {
            "id": "hard",
            "label": "Hard",
            "budget_bytes": hard_budget,
            "description": "Both are under real pressure, but RAW fails first and RAMLab lasts longer.",
        },
    ]


@lru_cache(maxsize=1)
def _load_pool_bundle() -> tuple[
    dict[str, list[exp30.PagePoolSlot]],
    dict[str, list[str]],
    dict[str, exp30.ControllerStressSpec],
]:
    fixtures, _ = exp28._load_validation_inputs(list(exp55.DEFAULT_BROADER_RUNS))
    return exp30._build_pool_slots(fixtures)


def available_workloads() -> list[dict[str, str]]:
    pools, _schedules, _specs = _load_pool_bundle()
    rows = []
    for workload_id in sorted(pools):
        rows.append(
            {
                "id": workload_id,
                "label": DEMO_WORKLOAD_LABELS.get(workload_id, workload_id.replace("_", " ")),
            }
        )
    return rows


def _common_proof_files() -> list[dict[str, str]]:
    return [
        {
            "label": "Frozen replay manifest",
            "path": "results/demo_validation_v1/frozen/manifest.json",
        },
        {
            "label": "Exp70 config",
            "path": "results/exp70_baryon_system_program_v1/exp70_baryon_system_program_v1_config.json",
        },
        {
            "label": "Exp70 allocation blocks",
            "path": "results/exp70_baryon_system_program_v1/exp70_baryon_system_program_v1_pool_rows.csv",
        },
        {
            "label": "Exp70 report",
            "path": "results/exp70_baryon_system_program_v1/exp70_baryon_system_program_v1_report.md",
        },
        {
            "label": "RAW pool builder code",
            "path": "benchmarks/realworld/controller_deployment_v1.py",
        },
        {
            "label": "RAMLab replay code",
            "path": "benchmarks/realworld/exp70_baryon_system_program_v1.py",
        },
    ]


def _simulate_raw_workload(
    *,
    workload_id: str,
    slots: list[exp30.PagePoolSlot],
    access_schedule: list[str],
) -> dict[str, Any]:
    raw_pool_bytes = sum(len(slot.fixture.sample_bytes) for slot in slots)
    slot_by_id = {slot.slot_id: slot for slot in slots}
    states = {
        slot.slot_id: {
            "page": RawFormat().compress(slot.fixture.sample_bytes),
            "next_step_index": 0,
        }
        for slot in slots
    }
    reads_served = 0
    writes_served = 0
    cumulative_bytes_touched = 0
    resident_bytes = 0
    resident_sum = 0
    peak_resident_bytes = 0
    resident_slot_ids: set[str] = set()
    timeline: list[dict[str, Any]] = []

    for access_index, slot_id in enumerate(access_schedule, start=1):
        slot = slot_by_id[slot_id]
        state = states[slot_id]
        query, truth_digest, truth_page_bytes_after_step = slot.canonical_steps[state["next_step_index"]]
        state["next_step_index"] += 1

        if exp30._is_read_query(query):
            execution = exp30.exp29.exp23._execute_read("RAW", state["page"], query)
            if execution.result_digest != truth_digest:
                raise ValueError(f"RAW replay lost correctness at step {access_index} for {workload_id}")
            reads_served += 1
        else:
            preview, execution, _path = exp30.exp29.exp23._execute_actual_update("RAW", state["page"], query)
            if (
                execution.result_digest != truth_digest
                or preview.updated_page_bytes != truth_page_bytes_after_step
            ):
                raise ValueError(f"RAW replay lost write correctness at step {access_index} for {workload_id}")
            writes_served += 1

        if slot_id not in resident_slot_ids:
            resident_slot_ids.add(slot_id)
            resident_bytes += len(slot.fixture.sample_bytes)

        cumulative_bytes_touched += execution.bytes_touched_proxy
        resident_sum += resident_bytes
        peak_resident_bytes = max(peak_resident_bytes, resident_bytes)
        timeline.append(
            {
                "step": access_index,
                "slot_id": slot_id,
                "operation": _operation_label(query),
                "resident_bytes": resident_bytes,
                "metadata_bytes": 0,
                "compressed_resident_bytes": 0,
                "local_chunk_count": 0,
                "bytes_touched_cumulative": cumulative_bytes_touched,
                "reads_served_cumulative": reads_served,
                "writes_served_cumulative": writes_served,
                "materializations_cumulative": 0,
                "promotions_cumulative": 0,
                "staged_moves_cumulative": 0,
            }
        )

    average_resident_bytes = round(resident_sum / max(len(timeline), 1), 3)
    return {
        "system_id": RAW_SYSTEM_ID,
        "label": "RAW baseline",
        "raw_pool_bytes": raw_pool_bytes,
        "full_run": {
            "operations_completed": len(timeline),
            "reads_served": reads_served,
            "writes_served": writes_served,
            "bytes_touched": cumulative_bytes_touched,
            "materializations": 0,
            "promotions": 0,
            "staged_moves": 0,
            "average_resident_bytes": average_resident_bytes,
            "peak_resident_bytes": peak_resident_bytes,
            "effective_capacity_proxy": 1.0,
            "compression_factor": 1.0,
        },
        "timeline": timeline,
    }


def _simulate_ramlab_workload(
    *,
    workload_id: str,
    slots: list[exp30.PagePoolSlot],
    access_schedule: list[str],
    spec: exp30.ControllerStressSpec,
) -> dict[str, Any]:
    variant = exp70.VARIANT_SPECS[0]
    local_cache_budget_bytes = exp70._local_cache_budget_bytes(spec, variant)
    slot_by_id = {slot.slot_id: slot for slot in slots}
    states, routed_hot_page_count, routed_cold_page_count = exp70._build_page_states(slots)
    raw_pool_bytes = sum(len(slot.fixture.sample_bytes) for slot in slots)
    reads_served = 0
    writes_served = 0
    resident_sum = 0
    peak_resident_bytes = 0
    timeline: list[dict[str, Any]] = []

    for access_index, slot_id in enumerate(access_schedule, start=1):
        slot = slot_by_id[slot_id]
        state = states[slot_id]
        state.access_count += 1
        query, truth_digest, truth_page_bytes_after_step = slot.canonical_steps[state.next_step_index]
        state.next_step_index += 1

        if exp30._is_read_query(query):
            execution, movement_count, protected_chunks = exp70._execute_read(
                state,
                query=query,
                access_index=access_index,
            )
            if execution.result_digest != truth_digest:
                raise ValueError(f"RAMLab replay lost read correctness at step {access_index} for {workload_id}")
            reads_served += 1
        else:
            execution, preview, movement_count, protected_chunks, _path = exp70._apply_write(
                state,
                query=query,
                access_index=access_index,
            )
            if (
                execution.result_digest != truth_digest
                or preview.updated_page_bytes != truth_page_bytes_after_step
            ):
                raise ValueError(f"RAMLab replay lost write correctness at step {access_index} for {workload_id}")
            writes_served += 1

        state.cumulative_bytes_touched_proxy += execution.bytes_touched_proxy
        state.cumulative_metadata_access_bytes_proxy += execution.metadata_access_bytes_proxy
        state.cumulative_decode_work_proxy += execution.decode_work_proxy
        state.staged_movement_count += max(
            movement_count - state.staged_fetch_count - state.staged_writeback_count,
            0,
        )

        exp70._evict_local_chunks(
            states,
            local_cache_budget_bytes=local_cache_budget_bytes,
            protected_chunks=protected_chunks,
            access_index=access_index,
        )

        resident_bytes, metadata_bytes = exp70._total_fast_resident_bytes(states)
        resident_sum += resident_bytes
        peak_resident_bytes = max(peak_resident_bytes, resident_bytes)
        timeline.append(
            {
                "step": access_index,
                "slot_id": slot_id,
                "operation": _operation_label(query),
                "resident_bytes": resident_bytes,
                "metadata_bytes": metadata_bytes,
                "compressed_resident_bytes": max(resident_bytes - metadata_bytes, 0),
                "local_chunk_count": sum(len(item.local_chunks) for item in states.values()),
                "bytes_touched_cumulative": sum(item.cumulative_bytes_touched_proxy for item in states.values()),
                "reads_served_cumulative": reads_served,
                "writes_served_cumulative": writes_served,
                "materializations_cumulative": sum(
                    item.full_page_materialization_count for item in states.values()
                ),
                "promotions_cumulative": 0,
                "staged_moves_cumulative": sum(
                    item.staged_fetch_count + item.staged_writeback_count for item in states.values()
                ),
            }
        )

    average_resident_bytes = round(resident_sum / max(len(timeline), 1), 3)
    return {
        "system_id": RAMLAB_SYSTEM_ID,
        "label": RAMLAB_SYSTEM_LABEL,
        "raw_pool_bytes": raw_pool_bytes,
        "route_summary": {
            "hot_chunk_pages": routed_hot_page_count,
            "cold_chunk_pages": routed_cold_page_count,
        },
        "full_run": {
            "operations_completed": len(timeline),
            "reads_served": reads_served,
            "writes_served": writes_served,
            "bytes_touched": timeline[-1]["bytes_touched_cumulative"],
            "materializations": timeline[-1]["materializations_cumulative"],
            "promotions": 0,
            "staged_moves": timeline[-1]["staged_moves_cumulative"],
            "average_resident_bytes": average_resident_bytes,
            "peak_resident_bytes": peak_resident_bytes,
            "effective_capacity_proxy": _capacity_estimate(raw_pool_bytes, average_resident_bytes),
            "compression_factor": _capacity_estimate(raw_pool_bytes, average_resident_bytes),
        },
        "timeline": timeline,
    }


def build_workload_artifact(workload_id: str, *, mode: str, artifact_path: str) -> dict[str, Any]:
    pools, schedules, specs = _load_pool_bundle()
    if workload_id not in pools:
        raise KeyError(f"unknown workload: {workload_id}")

    slots = pools[workload_id]
    access_schedule = schedules[workload_id]
    spec = specs[workload_id]
    raw = _simulate_raw_workload(workload_id=workload_id, slots=slots, access_schedule=access_schedule)
    ramlab = _simulate_ramlab_workload(
        workload_id=workload_id,
        slots=slots,
        access_schedule=access_schedule,
        spec=spec,
    )
    budget_presets = _derive_budget_presets(
        raw_resident_timeline=[step["resident_bytes"] for step in raw["timeline"]],
        ramlab_resident_timeline=[step["resident_bytes"] for step in ramlab["timeline"]],
    )
    slider_max = _round_up(max(raw["full_run"]["peak_resident_bytes"], ramlab["full_run"]["peak_resident_bytes"]) + 65536)

    for preset in budget_presets:
        raw_fail = _failure_step([step["resident_bytes"] for step in raw["timeline"]], preset["budget_bytes"])
        ramlab_fail = _failure_step([step["resident_bytes"] for step in ramlab["timeline"]], preset["budget_bytes"])
        preset["raw_failure_step"] = raw_fail
        preset["ramlab_failure_step"] = ramlab_fail

    proof_files = [
        {
            "label": "Frozen replay artifact" if mode == "frozen" else "Local replay artifact",
            "path": artifact_path,
        },
        *_common_proof_files(),
    ]

    return {
        "artifact_version": ARTIFACT_VERSION,
        "generated_at": _utc_now(),
        "mode": mode,
        "workload_id": workload_id,
        "workload_label": DEMO_WORKLOAD_LABELS.get(workload_id, workload_id.replace("_", " ")),
        "operation_count": len(access_schedule),
        "build_command": BUILD_COMMAND,
        "budget_slider": {
            "min_bytes": 4096,
            "max_bytes": slider_max,
            "step_bytes": 4096,
            "default_bytes": budget_presets[1]["budget_bytes"],
        },
        "budget_presets": budget_presets,
        "systems": {
            "raw": raw,
            "ramlab": ramlab,
        },
        "proof_files": proof_files,
        "what_this_demo_proves": (
            "Under the same replayed workload and the same memory budget, it shows whether RAW or RAMLab "
            "keeps the workload alive longer on the accepted RAMLab stack."
        ),
        "what_this_demo_does_not_prove": (
            "It does not turn your machine into extra operating-system RAM, and it does not prove universal "
            "speedups outside this replayed benchmark surface."
        ),
    }


def build_manifest() -> dict[str, Any]:
    workloads = []
    for workload in available_workloads():
        artifact_path = f"results/demo_validation_v1/frozen/{workload['id']}.json"
        artifact = json.loads((REPO_ROOT / artifact_path).read_text(encoding="utf-8"))
        workloads.append(
            {
                "id": workload["id"],
                "label": workload["label"],
                "artifact_path": artifact_path,
                "operation_count": artifact["operation_count"],
                "budget_presets": artifact["budget_presets"],
            }
        )
    return {
        "artifact_version": ARTIFACT_VERSION,
        "generated_at": _utc_now(),
        "default_workload_id": "controller_crossfire_mix_96",
        "default_preset_id": "crossover",
        "available_modes": [
            {
                "id": "frozen",
                "label": "Accepted frozen replay",
                "description": "Use the accepted replay artifacts already saved in the repo.",
            },
            {
                "id": "local_rerun",
                "label": "Local rerun on this machine",
                "description": "Rebuild the replay artifact on this machine before comparing RAW and RAMLab.",
            },
        ],
        "workloads": workloads,
        "build_command": BUILD_COMMAND,
    }


def write_frozen_artifacts() -> None:
    FROZEN_DIR.mkdir(parents=True, exist_ok=True)
    for workload in available_workloads():
        artifact_path = FROZEN_DIR / f"{workload['id']}.json"
        artifact = build_workload_artifact(
            workload["id"],
            mode="frozen",
            artifact_path=artifact_path.relative_to(REPO_ROOT).as_posix(),
        )
        artifact_path.write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
    MANIFEST_PATH.write_text(json.dumps(build_manifest(), indent=2) + "\n", encoding="utf-8")


def read_frozen_manifest() -> dict[str, Any]:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def read_frozen_artifact(workload_id: str) -> dict[str, Any]:
    path = FROZEN_DIR / f"{workload_id}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def write_runtime_artifact(workload_id: str, runtime_dir: Path) -> dict[str, Any]:
    runtime_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = runtime_dir / f"{workload_id}.json"
    artifact = build_workload_artifact(
        workload_id,
        mode="local_rerun",
        artifact_path=artifact_path.relative_to(REPO_ROOT).as_posix(),
    )
    artifact["proof_files"] = [
        {
            "label": "Local replay artifact",
            "path": artifact_path.relative_to(REPO_ROOT).as_posix(),
        },
        {
            "label": "Local replay config",
            "path": (runtime_dir / "config.json").relative_to(REPO_ROOT).as_posix(),
        },
        {
            "label": "Local replay commands",
            "path": (runtime_dir / "commands.txt").relative_to(REPO_ROOT).as_posix(),
        },
        {
            "label": "Local replay build log",
            "path": (runtime_dir / "build.log").relative_to(REPO_ROOT).as_posix(),
        },
        *_common_proof_files(),
    ]
    artifact_path.write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
    (runtime_dir / "config.json").write_text(
        json.dumps(
            {
                "generated_at": artifact["generated_at"],
                "workload_id": workload_id,
                "workload_label": artifact["workload_label"],
                "budget_presets": artifact["budget_presets"],
                "source_reports": [file["path"] for file in _common_proof_files()],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (runtime_dir / "commands.txt").write_text(BUILD_COMMAND + f" --workload {workload_id}\n", encoding="utf-8")
    (runtime_dir / "build.log").write_text(
        "\n".join(
            [
                f"generated_at={artifact['generated_at']}",
                f"workload_id={workload_id}",
                f"operations={artifact['operation_count']}",
                f"raw_peak_resident_bytes={artifact['systems']['raw']['full_run']['peak_resident_bytes']}",
                f"ramlab_peak_resident_bytes={artifact['systems']['ramlab']['full_run']['peak_resident_bytes']}",
                "ramlab_effective_capacity_proxy="
                f"{artifact['systems']['ramlab']['full_run'].get('effective_capacity_proxy', artifact['systems']['ramlab']['full_run'].get('compression_factor'))}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return artifact


def allowed_proof_paths() -> set[str]:
    paths = set(ALLOWED_PROOF_FILE_PATHS)
    if MANIFEST_PATH.exists():
        paths.add(MANIFEST_PATH.relative_to(REPO_ROOT).as_posix())
    for workload in available_workloads():
        frozen_path = FROZEN_DIR / f"{workload['id']}.json"
        if frozen_path.exists():
            paths.add(frozen_path.relative_to(REPO_ROOT).as_posix())
    return paths


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Build frozen RAMLab replay demo artifacts.")
    parser.add_argument("--write-frozen-artifacts", action="store_true")
    parser.add_argument("--workload", default="")
    args = parser.parse_args()
    if args.write_frozen_artifacts:
        write_frozen_artifacts()
    elif args.workload:
        print(json.dumps(build_workload_artifact(args.workload, mode="preview", artifact_path="preview.json"), indent=2))
    else:
        parser.error("use --write-frozen-artifacts or --workload")
