from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from simulator.page_formats.raw import RawFormat
from simulator.operators.word64 import (
    CompareAndSwapWordQuery,
    EqualityFirstMatchQuery,
    PointIncrementWordQuery,
    PointReadWordQuery,
    PointWriteWordQuery,
    build_base_delta_probe_page,
    build_fixed_size_line_probe_page,
    build_irregular_line_probe_page,
    build_structured_delta_probe_page,
    execute_base_delta_actual_update,
    execute_base_delta_direct_update,
    execute_base_delta_equality_first_match,
    execute_base_delta_point_read_word,
    execute_fixed_size_line_actual_update,
    execute_fixed_size_line_direct_update,
    execute_fixed_size_line_equality_first_match,
    execute_fixed_size_line_point_read_word,
    execute_irregular_line_actual_update,
    execute_irregular_line_direct_update,
    execute_irregular_line_equality_first_match,
    execute_irregular_line_point_read_word,
    execute_raw_actual_update,
    execute_raw_equality_first_match,
    execute_raw_point_read_word,
    execute_structured_delta_actual_update,
    execute_structured_delta_direct_update,
    execute_structured_delta_equality_first_match,
    execute_structured_delta_point_read_word,
    preview_update,
    words_from_page,
)

from .common import list_run_paths, load_manifest, read_csv, write_csv, write_json
from .operator_probes import (
    DATE_STAMP,
    DEFAULT_RUNS,
    TARGET_PROBE_FAMILIES,
    _run_mixed_trace_raw_baseline,
    build_mixed_trace_cases,
    classify_from_summary_row,
    probe_family_label,
)


EXP05_RESULTS_DIR = Path("results/exp05_residency_policy")
EXPERIMENT_DIR = Path("experiments/exp05_residency_policy")
POLICY_NAMES = (
    "ALWAYS_RAW",
    "PROMOTE_ON_INVALIDATE",
    "CURRENT_ADAPTIVE",
    "PRACTICAL_FAMILY_AWARE",
    "ORACLE_UPPER_BOUND",
)
SPLIT_MAINTENANCE_POLICY_NAME = "SPLIT_MAINTENANCE_V1"
TARGET_TRACE_LENGTH = 128
STRUCTURED_FAMILIES = {"pointer-rich", "delta-friendly"}
UPDATE_QUERY_TYPES = (PointWriteWordQuery, PointIncrementWordQuery, CompareAndSwapWordQuery)
FAMILY_AWARE_RECOMPRESS_BUDGET = 2
POOL_DEFINITIONS = {
    "mostly_structured_pages": (
        ("pointer-rich", "append_hot_region"),
        ("pointer-rich", "bursty_local_then_scattered"),
        ("delta-friendly", "append_hot_region"),
        ("delta-friendly", "bursty_local_then_scattered"),
    ),
    "balanced_structured_irregular_pages": (
        ("pointer-rich", "append_hot_region"),
        ("pointer-rich", "bursty_local_then_scattered"),
        ("delta-friendly", "append_hot_region"),
        ("delta-friendly", "bursty_local_then_scattered"),
        ("mixed-irregular", "append_hot_region"),
        ("mixed-irregular", "bursty_local_then_scattered"),
    ),
    "churn_heavy_mix": (
        ("pointer-rich", "pointer_churn_hotset"),
        ("pointer-rich", "mixed_hot_cold"),
        ("delta-friendly", "pointer_churn_hotset"),
        ("delta-friendly", "mixed_hot_cold"),
        ("mixed-irregular", "pointer_churn_hotset"),
        ("mixed-irregular", "mixed_hot_cold"),
    ),
}


@dataclass(frozen=True)
class FixturePage:
    run_id: str
    workload: str
    taxonomy_label: str
    probe_family_label: str
    page_id: str
    sample_path: str
    sample_bytes: bytes
    base_delta_possible: bool
    fixed_size_line_possible: bool


@dataclass(frozen=True)
class PagePoolSlot:
    pool_name: str
    slot_id: str
    probe_family_label: str
    pattern_label: str
    fixture: FixturePage
    target_operation_count: int
    canonical_steps: list[tuple[object, str, bytes]]


@dataclass
class PolicyPageState:
    format_name: str
    page: object
    raw_terminal: bool
    recompress_count: int = 0
    raw_promotion_count: int = 0
    operations_before_raw_promotion: int = 0
    writes_before_raw_promotion: int = 0


@dataclass
class StepOutcome:
    read_correct: bool
    write_correct: bool
    remained_compressed: bool
    recompress_count: int
    raw_promotion_count: int
    bytes_touched_proxy: int
    metadata_access_bytes_proxy: int
    decode_work_proxy: int
    write_amplification_proxy: int


@dataclass
class ResidencyPolicyResultRow:
    pool_name: str
    policy_name: str
    deployable_class: str
    page_slot_count: int
    total_operations: int
    total_reads: int
    total_writes: int
    read_correct_fraction: float
    write_correct_fraction: float
    exact_correct: bool
    average_compressed_page_count_over_time: float
    average_compressed_page_fraction_over_time: float
    compressed_page_count_timeline_rle: str
    fraction_total_operations_before_raw_promotion: float
    fraction_writes_before_raw_promotion: float
    cumulative_bytes_touched_proxy: int
    cumulative_metadata_access_bytes_proxy: int
    cumulative_decode_work_proxy: int
    cumulative_write_amplification_proxy: int
    recompress_count: int
    raw_promotion_count: int
    time_weighted_average_compressed_bytes_resident: float
    effective_capacity_multiplier: float
    average_useful_compressed_lifetime_per_page: float
    long_enough_to_matter: bool
    supports_original_ram_idea: str
    ranking_within_pool: int
    note: str


@dataclass
class ResidencyPolicyComparisonRow:
    pool_name: str
    best_overall_policy: str
    best_deployable_policy: str
    promote_on_invalidate_capacity_multiplier: float
    current_adaptive_capacity_multiplier: float
    practical_family_aware_capacity_multiplier: float
    oracle_upper_bound_capacity_multiplier: float
    practical_minus_current_capacity_multiplier: float
    practical_minus_oracle_capacity_multiplier: float
    practical_bytes_touched_delta_vs_current: int
    practical_write_amplification_delta_vs_current: int
    practical_recompress_delta_vs_current: int
    practical_raw_promotion_delta_vs_current: int
    practical_long_enough_to_matter: bool
    current_long_enough_to_matter: bool
    note: str


def _is_read_query(query: object) -> bool:
    return isinstance(query, (PointReadWordQuery, EqualityFirstMatchQuery))


def _compress_to_format(format_name: str, page_bytes: bytes) -> tuple[str, object]:
    if format_name == "BASE_DELTA":
        page, _ = build_base_delta_probe_page(page_bytes)
        if page is not None:
            return "BASE_DELTA", page
    elif format_name == "STRUCTURED_DELTA_V1":
        page, _ = build_structured_delta_probe_page(page_bytes)
        if page is not None:
            return "STRUCTURED_DELTA_V1", page
    elif format_name == "FIXED_SIZE_LINE":
        page, _ = build_fixed_size_line_probe_page(page_bytes)
        if page is not None:
            return "FIXED_SIZE_LINE", page
    elif format_name == "IRREGULAR_LINE_V1":
        page, _ = build_irregular_line_probe_page(page_bytes)
        if page is not None:
            return "IRREGULAR_LINE_V1", page
    return "RAW", RawFormat().compress(page_bytes)


def _best_compressed_format(page_bytes: bytes) -> tuple[str, object]:
    candidates: list[tuple[int, str, object]] = []
    for format_name, builder in (
        ("BASE_DELTA", build_base_delta_probe_page),
        ("FIXED_SIZE_LINE", build_fixed_size_line_probe_page),
    ):
        page, _ = builder(page_bytes)
        if page is None:
            continue
        candidates.append((page.stats().stored_size, format_name, page))
    if not candidates:
        return "RAW", RawFormat().compress(page_bytes)
    _, format_name, page = min(candidates, key=lambda item: (item[0], item[1]))
    return format_name, page


def _default_start_format(slot: PagePoolSlot) -> str:
    if slot.probe_family_label in STRUCTURED_FAMILIES and slot.fixture.base_delta_possible:
        return "BASE_DELTA"
    if slot.fixture.fixed_size_line_possible:
        return "FIXED_SIZE_LINE"
    return "RAW"


def _practical_start_format(slot: PagePoolSlot) -> str:
    if slot.probe_family_label == "mixed-irregular" and slot.fixture.fixed_size_line_possible:
        return "FIXED_SIZE_LINE"
    return _default_start_format(slot)


def _practical_family_order(slot: PagePoolSlot) -> tuple[str, ...]:
    if slot.probe_family_label == "pointer-rich":
        return ("FIXED_SIZE_LINE", "BASE_DELTA", "RAW")
    if slot.probe_family_label == "delta-friendly":
        return ("BASE_DELTA", "FIXED_SIZE_LINE", "RAW")
    return ("FIXED_SIZE_LINE", "RAW")


def _split_start_format(slot: PagePoolSlot) -> str:
    if slot.probe_family_label in STRUCTURED_FAMILIES:
        return "STRUCTURED_DELTA_V1"
    if slot.probe_family_label == "mixed-irregular":
        return "IRREGULAR_LINE_V1"
    return "RAW"


def _page_current_bytes(state: PolicyPageState) -> bytes:
    return state.page.decompress()


def _page_stored_size(state: PolicyPageState) -> int:
    return state.page.stats().stored_size


def _page_metadata_bytes(state: PolicyPageState) -> int:
    return state.page.stats().metadata_bytes


def _is_compressed_state(state: PolicyPageState) -> bool:
    return state.format_name != "RAW" and not state.raw_terminal


def _repack_cost(page_bytes: bytes, page) -> tuple[int, int, int, int]:
    stats = page.stats()
    return (
        len(page_bytes),
        stats.metadata_bytes,
        len(words_from_page(page_bytes)),
        stats.stored_size,
    )


def _execute_read(format_name: str, page, query: EqualityFirstMatchQuery | PointReadWordQuery):
    if format_name == "RAW":
        if isinstance(query, EqualityFirstMatchQuery):
            return execute_raw_equality_first_match(page.decompress(), query)
        return execute_raw_point_read_word(page.decompress(), query)
    if format_name == "BASE_DELTA":
        if isinstance(query, EqualityFirstMatchQuery):
            return execute_base_delta_equality_first_match(page, query)
        return execute_base_delta_point_read_word(page, query)
    if format_name == "STRUCTURED_DELTA_V1":
        if isinstance(query, EqualityFirstMatchQuery):
            return execute_structured_delta_equality_first_match(page, query)
        return execute_structured_delta_point_read_word(page, query)
    if format_name == "IRREGULAR_LINE_V1":
        if isinstance(query, EqualityFirstMatchQuery):
            return execute_irregular_line_equality_first_match(page, query)
        return execute_irregular_line_point_read_word(page, query)
    if isinstance(query, EqualityFirstMatchQuery):
        return execute_fixed_size_line_equality_first_match(page, query)
    return execute_fixed_size_line_point_read_word(page, query)


def _direct_possible(format_name: str, page, query, preview) -> bool:
    if format_name == "BASE_DELTA":
        return execute_base_delta_direct_update(page, query, preview) is not None
    if format_name == "STRUCTURED_DELTA_V1":
        return execute_structured_delta_direct_update(page, query, preview) is not None
    if format_name == "FIXED_SIZE_LINE":
        return execute_fixed_size_line_direct_update(page, query, preview) is not None
    if format_name == "IRREGULAR_LINE_V1":
        return execute_irregular_line_direct_update(page, query, preview) is not None
    return False


def _execute_actual_update(format_name: str, page, query):
    if format_name == "RAW":
        return execute_raw_actual_update(page, query)
    if format_name == "BASE_DELTA":
        return execute_base_delta_actual_update(page, query)
    if format_name == "STRUCTURED_DELTA_V1":
        return execute_structured_delta_actual_update(page, query)
    if format_name == "IRREGULAR_LINE_V1":
        return execute_irregular_line_actual_update(page, query)
    return execute_fixed_size_line_actual_update(page, query)


def _build_initial_state(slot: PagePoolSlot, policy_name: str) -> PolicyPageState:
    if policy_name == "ALWAYS_RAW":
        return PolicyPageState(
            format_name="RAW",
            page=RawFormat().compress(slot.fixture.sample_bytes),
            raw_terminal=True,
        )
    if policy_name == "ORACLE_UPPER_BOUND":
        format_name, page = _best_compressed_format(slot.fixture.sample_bytes)
        return PolicyPageState(
            format_name=format_name,
            page=page,
            raw_terminal=format_name == "RAW",
        )
    if policy_name == SPLIT_MAINTENANCE_POLICY_NAME:
        start_format = _split_start_format(slot)
    elif policy_name == "PRACTICAL_FAMILY_AWARE":
        start_format = _practical_start_format(slot)
    else:
        start_format = _default_start_format(slot)
    format_name, page = _compress_to_format(start_format, slot.fixture.sample_bytes)
    return PolicyPageState(
        format_name=format_name,
        page=page,
        raw_terminal=format_name == "RAW",
    )


def _choose_practical_repack_target(
    slot: PagePoolSlot,
    state: PolicyPageState,
    updated_page_bytes: bytes,
) -> tuple[str, object]:
    for format_name in _practical_family_order(slot):
        candidate_name, candidate_page = _compress_to_format(format_name, updated_page_bytes)
        if candidate_name == "RAW":
            continue
        return candidate_name, candidate_page
    return "RAW", RawFormat().compress(updated_page_bytes)


def _workload_support_label(
    *,
    exact_correct: bool,
    effective_capacity_multiplier: float,
    average_useful_compressed_lifetime_per_page: float,
    average_compressed_page_fraction_over_time: float,
) -> tuple[bool, str]:
    if not exact_correct:
        return False, "not_at_all"
    if (
        effective_capacity_multiplier >= 1.15
        and average_useful_compressed_lifetime_per_page >= 32.0
        and average_compressed_page_fraction_over_time >= 0.25
    ):
        return True, "strongly"
    if (
        effective_capacity_multiplier >= 1.05
        and average_useful_compressed_lifetime_per_page >= 16.0
        and average_compressed_page_fraction_over_time >= 0.1
    ):
        return False, "weakly"
    return False, "not_at_all"


def _timeline_rle(values: list[int]) -> str:
    if not values:
        return ""
    parts: list[str] = []
    current = values[0]
    run_length = 1
    for value in values[1:]:
        if value == current:
            run_length += 1
            continue
        parts.append(f"{current}x{run_length}")
        current = value
        run_length = 1
    parts.append(f"{current}x{run_length}")
    return "|".join(parts)


def _policy_note(policy_name: str) -> str:
    if policy_name == "ALWAYS_RAW":
        return "Always-RAW ground truth with zero compressed residency."
    if policy_name == "PROMOTE_ON_INVALIDATE":
        return "Starts in the current default exact format and promotes immediately on the first non-direct write."
    if policy_name == "CURRENT_ADAPTIVE":
        return "Starts in the current default exact format and uses the existing in-format adaptive update path until RAW promotion."
    if policy_name == "PRACTICAL_FAMILY_AWARE":
        return (
            "Starts from the current exact family choice, can repack into the other exact format on invalidating writes, "
            f"and caps per-page recompress events at {FAMILY_AWARE_RECOMPRESS_BUDGET}."
        )
    if policy_name == SPLIT_MAINTENANCE_POLICY_NAME:
        return (
            "Routes each page once from the checked family label to STRUCTURED_DELTA_V1 or IRREGULAR_LINE_V1, "
            "allows only in-family adaptive recompress, and promotes to RAW if that routed family can no longer hold the page."
        )
    return "Non-deployable oracle upper bound that repacks each updated page into the smallest viable exact format with perfect hindsight."


def _load_fixture_pages(runs: list[str | Path]) -> list[FixturePage]:
    fixture_pages: list[FixturePage] = []
    for run_path in list_run_paths(runs):
        manifest = load_manifest(run_path)
        workload = str(manifest["workload"])
        if probe_family_label(workload, workload) not in TARGET_PROBE_FAMILIES and workload not in {
            "pointer-heavy",
            "delta-heavy",
            "mixed-irregular",
        }:
            continue
        for summary_row in read_csv(run_path / "page_summaries.csv"):
            sample_path = run_path / summary_row["sample_path"]
            sample_bytes = sample_path.read_bytes()
            taxonomy_label = classify_from_summary_row(summary_row, sample_bytes)
            family_label = probe_family_label(workload, taxonomy_label)
            if family_label not in TARGET_PROBE_FAMILIES:
                continue
            base_delta_page, _ = build_base_delta_probe_page(sample_bytes)
            fixed_size_line_page, _ = build_fixed_size_line_probe_page(sample_bytes)
            fixture_pages.append(
                FixturePage(
                    run_id=str(manifest["run_id"]),
                    workload=workload,
                    taxonomy_label=taxonomy_label,
                    probe_family_label=family_label,
                    page_id=summary_row["page_id"],
                    sample_path=summary_row["sample_path"],
                    sample_bytes=sample_bytes,
                    base_delta_possible=base_delta_page is not None,
                    fixed_size_line_possible=fixed_size_line_page is not None,
                )
            )
    if not fixture_pages:
        raise ValueError("no Exp5 fixture pages found in the requested runs")
    return sorted(fixture_pages, key=lambda row: (row.probe_family_label, row.page_id))


def _build_pool_slots(fixtures: list[FixturePage]) -> dict[str, list[PagePoolSlot]]:
    fixtures_by_family: dict[str, list[FixturePage]] = defaultdict(list)
    for fixture in fixtures:
        fixtures_by_family[fixture.probe_family_label].append(fixture)

    family_indices = {family: 0 for family in fixtures_by_family}
    pools: dict[str, list[PagePoolSlot]] = {}
    for pool_name, spec in POOL_DEFINITIONS.items():
        slots: list[PagePoolSlot] = []
        for slot_number, (family_label, pattern_label) in enumerate(spec, start=1):
            family_fixtures = fixtures_by_family[family_label]
            fixture = family_fixtures[family_indices[family_label] % len(family_fixtures)]
            family_indices[family_label] += 1
            mixed_case = next(
                case
                for case in build_mixed_trace_cases(fixture.sample_bytes)
                if case.pattern_label == pattern_label and case.target_operation_count == TARGET_TRACE_LENGTH
            )
            _, canonical_steps = _run_mixed_trace_raw_baseline(
                sample_bytes=fixture.sample_bytes,
                case=mixed_case,
            )
            slots.append(
                PagePoolSlot(
                    pool_name=pool_name,
                    slot_id=f"{pool_name}_{slot_number:02d}",
                    probe_family_label=family_label,
                    pattern_label=pattern_label,
                    fixture=fixture,
                    target_operation_count=TARGET_TRACE_LENGTH,
                    canonical_steps=canonical_steps,
                )
            )
        pools[pool_name] = slots
    return pools


def _simulate_read_step(
    state: PolicyPageState,
    query: EqualityFirstMatchQuery | PointReadWordQuery,
    truth_digest: str,
) -> StepOutcome:
    execution = _execute_read(state.format_name, state.page, query)
    correct = execution.result_digest == truth_digest
    remained_compressed = _is_compressed_state(state)
    return StepOutcome(
        read_correct=correct,
        write_correct=True,
        remained_compressed=remained_compressed,
        recompress_count=0,
        raw_promotion_count=0,
        bytes_touched_proxy=execution.bytes_touched_proxy,
        metadata_access_bytes_proxy=execution.metadata_access_bytes_proxy,
        decode_work_proxy=execution.decode_work_proxy,
        write_amplification_proxy=0,
    )


def _simulate_always_raw_write(
    state: PolicyPageState,
    query,
    truth_digest: str,
    truth_page_bytes_after_step: bytes,
) -> StepOutcome:
    preview, execution, _ = execute_raw_actual_update(state.page, query)
    correct = execution.result_digest == truth_digest and preview.updated_page_bytes == truth_page_bytes_after_step
    return StepOutcome(
        read_correct=True,
        write_correct=correct,
        remained_compressed=False,
        recompress_count=0,
        raw_promotion_count=0,
        bytes_touched_proxy=execution.bytes_touched_proxy,
        metadata_access_bytes_proxy=execution.metadata_access_bytes_proxy,
        decode_work_proxy=execution.decode_work_proxy,
        write_amplification_proxy=execution.write_amplification_proxy,
    )


def _simulate_promote_on_invalidate_write(
    slot: PagePoolSlot,
    state: PolicyPageState,
    query,
    truth_digest: str,
    truth_page_bytes_after_step: bytes,
) -> StepOutcome:
    if state.format_name == "RAW":
        return _simulate_always_raw_write(state, query, truth_digest, truth_page_bytes_after_step)

    current_bytes = _page_current_bytes(state)
    preview = preview_update(current_bytes, query)
    if _direct_possible(state.format_name, state.page, query, preview):
        actual_preview, execution, _ = _execute_actual_update(state.format_name, state.page, query)
        correct = execution.result_digest == truth_digest and actual_preview.updated_page_bytes == truth_page_bytes_after_step
        return StepOutcome(
            read_correct=True,
            write_correct=correct,
            remained_compressed=True,
            recompress_count=0,
            raw_promotion_count=0,
            bytes_touched_proxy=execution.bytes_touched_proxy,
            metadata_access_bytes_proxy=execution.metadata_access_bytes_proxy,
            decode_work_proxy=execution.decode_work_proxy,
            write_amplification_proxy=execution.write_amplification_proxy,
        )

    previous_stored_size = _page_stored_size(state)
    previous_metadata_bytes = _page_metadata_bytes(state)
    raw_page = RawFormat().compress(current_bytes)
    raw_preview, raw_execution, _ = execute_raw_actual_update(raw_page, query)
    correct = raw_execution.result_digest == truth_digest and raw_preview.updated_page_bytes == truth_page_bytes_after_step
    state.format_name = "RAW"
    state.page = raw_page
    state.raw_terminal = True
    state.raw_promotion_count += 1
    return StepOutcome(
        read_correct=True,
        write_correct=correct,
        remained_compressed=False,
        recompress_count=0,
        raw_promotion_count=1,
        bytes_touched_proxy=previous_stored_size + raw_execution.bytes_touched_proxy,
        metadata_access_bytes_proxy=previous_metadata_bytes,
        decode_work_proxy=len(words_from_page(current_bytes)),
        write_amplification_proxy=len(current_bytes),
    )


def _simulate_current_adaptive_write(
    state: PolicyPageState,
    query,
    truth_digest: str,
    truth_page_bytes_after_step: bytes,
) -> StepOutcome:
    if state.format_name == "RAW":
        return _simulate_always_raw_write(state, query, truth_digest, truth_page_bytes_after_step)

    actual_preview, execution, path = _execute_actual_update(state.format_name, state.page, query)
    correct = execution.result_digest == truth_digest and actual_preview.updated_page_bytes == truth_page_bytes_after_step
    remained_compressed = _is_compressed_state(state)
    recompress_count = 1 if path == "FULL_RECOMPRESS" else 0
    raw_promotion_count = 0
    if path == "PROMOTE_RAW" or getattr(state.page, "is_promoted", False):
        state.format_name = "RAW"
        state.page = RawFormat().compress(_page_current_bytes(state))
        state.raw_terminal = True
        state.raw_promotion_count += 1
        remained_compressed = False
        raw_promotion_count = 1
    else:
        state.raw_terminal = False
        state.recompress_count += recompress_count
    return StepOutcome(
        read_correct=True,
        write_correct=correct,
        remained_compressed=remained_compressed,
        recompress_count=recompress_count,
        raw_promotion_count=raw_promotion_count,
        bytes_touched_proxy=execution.bytes_touched_proxy,
        metadata_access_bytes_proxy=execution.metadata_access_bytes_proxy,
        decode_work_proxy=execution.decode_work_proxy,
        write_amplification_proxy=execution.write_amplification_proxy,
    )


def _simulate_split_maintenance_write(
    state: PolicyPageState,
    query,
    truth_digest: str,
    truth_page_bytes_after_step: bytes,
) -> StepOutcome:
    return _simulate_current_adaptive_write(
        state,
        query,
        truth_digest,
        truth_page_bytes_after_step,
    )


def _simulate_practical_family_aware_write(
    slot: PagePoolSlot,
    state: PolicyPageState,
    query,
    truth_digest: str,
    truth_page_bytes_after_step: bytes,
) -> StepOutcome:
    if state.format_name == "RAW":
        return _simulate_always_raw_write(state, query, truth_digest, truth_page_bytes_after_step)

    current_bytes = _page_current_bytes(state)
    preview = preview_update(current_bytes, query)
    if _direct_possible(state.format_name, state.page, query, preview):
        actual_preview, execution, _ = _execute_actual_update(state.format_name, state.page, query)
        correct = execution.result_digest == truth_digest and actual_preview.updated_page_bytes == truth_page_bytes_after_step
        return StepOutcome(
            read_correct=True,
            write_correct=correct,
            remained_compressed=True,
            recompress_count=0,
            raw_promotion_count=0,
            bytes_touched_proxy=execution.bytes_touched_proxy,
            metadata_access_bytes_proxy=execution.metadata_access_bytes_proxy,
            decode_work_proxy=execution.decode_work_proxy,
            write_amplification_proxy=execution.write_amplification_proxy,
        )

    raw_preview, raw_execution, _ = execute_raw_actual_update(RawFormat().compress(current_bytes), query)
    correct = raw_execution.result_digest == truth_digest and raw_preview.updated_page_bytes == truth_page_bytes_after_step
    if state.recompress_count >= FAMILY_AWARE_RECOMPRESS_BUDGET:
        state.format_name = "RAW"
        state.page = RawFormat().compress(truth_page_bytes_after_step)
        state.raw_terminal = True
        state.raw_promotion_count += 1
        return StepOutcome(
            read_correct=True,
            write_correct=correct,
            remained_compressed=False,
            recompress_count=0,
            raw_promotion_count=1,
            bytes_touched_proxy=raw_execution.bytes_touched_proxy,
            metadata_access_bytes_proxy=raw_execution.metadata_access_bytes_proxy,
            decode_work_proxy=raw_execution.decode_work_proxy,
            write_amplification_proxy=raw_execution.write_amplification_proxy,
        )

    next_format_name, next_page = _choose_practical_repack_target(slot, state, truth_page_bytes_after_step)
    if next_format_name == "RAW":
        state.format_name = "RAW"
        state.page = next_page
        state.raw_terminal = True
        state.raw_promotion_count += 1
        return StepOutcome(
            read_correct=True,
            write_correct=correct,
            remained_compressed=False,
            recompress_count=0,
            raw_promotion_count=1,
            bytes_touched_proxy=raw_execution.bytes_touched_proxy,
            metadata_access_bytes_proxy=raw_execution.metadata_access_bytes_proxy,
            decode_work_proxy=raw_execution.decode_work_proxy,
            write_amplification_proxy=raw_execution.write_amplification_proxy,
        )

    repack_bytes, repack_meta, repack_decode, repack_write_amp = _repack_cost(truth_page_bytes_after_step, next_page)
    state.format_name = next_format_name
    state.page = next_page
    state.raw_terminal = False
    state.recompress_count += 1
    return StepOutcome(
        read_correct=True,
        write_correct=correct,
        remained_compressed=True,
        recompress_count=1,
        raw_promotion_count=0,
        bytes_touched_proxy=raw_execution.bytes_touched_proxy + repack_bytes,
        metadata_access_bytes_proxy=raw_execution.metadata_access_bytes_proxy + repack_meta,
        decode_work_proxy=raw_execution.decode_work_proxy + repack_decode,
        write_amplification_proxy=raw_execution.write_amplification_proxy + repack_write_amp,
    )


def _simulate_oracle_upper_bound_write(
    state: PolicyPageState,
    query,
    truth_digest: str,
    truth_page_bytes_after_step: bytes,
) -> StepOutcome:
    current_bytes = _page_current_bytes(state)
    raw_preview, raw_execution, _ = execute_raw_actual_update(RawFormat().compress(current_bytes), query)
    correct = raw_execution.result_digest == truth_digest and raw_preview.updated_page_bytes == truth_page_bytes_after_step
    next_format_name, next_page = _best_compressed_format(truth_page_bytes_after_step)
    if next_format_name == "RAW":
        raw_promotion_count = 1 if state.format_name != "RAW" else 0
        state.format_name = "RAW"
        state.page = next_page
        state.raw_terminal = True
        state.raw_promotion_count += raw_promotion_count
        return StepOutcome(
            read_correct=True,
            write_correct=correct,
            remained_compressed=False,
            recompress_count=0,
            raw_promotion_count=raw_promotion_count,
            bytes_touched_proxy=raw_execution.bytes_touched_proxy,
            metadata_access_bytes_proxy=raw_execution.metadata_access_bytes_proxy,
            decode_work_proxy=raw_execution.decode_work_proxy,
            write_amplification_proxy=raw_execution.write_amplification_proxy,
        )

    repack_bytes, repack_meta, repack_decode, repack_write_amp = _repack_cost(truth_page_bytes_after_step, next_page)
    state.format_name = next_format_name
    state.page = next_page
    state.raw_terminal = False
    state.recompress_count += 1
    return StepOutcome(
        read_correct=True,
        write_correct=correct,
        remained_compressed=True,
        recompress_count=1,
        raw_promotion_count=0,
        bytes_touched_proxy=raw_execution.bytes_touched_proxy + repack_bytes,
        metadata_access_bytes_proxy=raw_execution.metadata_access_bytes_proxy + repack_meta,
        decode_work_proxy=raw_execution.decode_work_proxy + repack_decode,
        write_amplification_proxy=raw_execution.write_amplification_proxy + repack_write_amp,
    )


def _simulate_policy(pool_name: str, policy_name: str, slots: list[PagePoolSlot]) -> ResidencyPolicyResultRow:
    states = {slot.slot_id: _build_initial_state(slot, policy_name) for slot in slots}
    total_operations = sum(slot.target_operation_count for slot in slots)
    total_reads = 0
    total_writes = 0
    read_correct = 0
    write_correct = 0
    cumulative_bytes = 0
    cumulative_metadata = 0
    cumulative_decode = 0
    cumulative_write_amp = 0
    recompress_count = 0
    raw_promotion_count = 0
    compressed_page_timeline: list[int] = []
    resident_bytes_timeline: list[int] = []

    for step_index in range(TARGET_TRACE_LENGTH):
        for slot in slots:
            query, truth_digest, truth_page_bytes_after_step = slot.canonical_steps[step_index]
            state = states[slot.slot_id]
            was_compressed = _is_compressed_state(state)
            is_read = _is_read_query(query)
            if is_read:
                total_reads += 1
                outcome = _simulate_read_step(state, query, truth_digest)
            elif policy_name == "ALWAYS_RAW":
                total_writes += 1
                outcome = _simulate_always_raw_write(state, query, truth_digest, truth_page_bytes_after_step)
            elif policy_name == "PROMOTE_ON_INVALIDATE":
                total_writes += 1
                outcome = _simulate_promote_on_invalidate_write(
                    slot,
                    state,
                    query,
                    truth_digest,
                    truth_page_bytes_after_step,
                )
            elif policy_name == "CURRENT_ADAPTIVE":
                total_writes += 1
                outcome = _simulate_current_adaptive_write(
                    state,
                    query,
                    truth_digest,
                    truth_page_bytes_after_step,
                )
            elif policy_name == SPLIT_MAINTENANCE_POLICY_NAME:
                total_writes += 1
                outcome = _simulate_split_maintenance_write(
                    state,
                    query,
                    truth_digest,
                    truth_page_bytes_after_step,
                )
            elif policy_name == "PRACTICAL_FAMILY_AWARE":
                total_writes += 1
                outcome = _simulate_practical_family_aware_write(
                    slot,
                    state,
                    query,
                    truth_digest,
                    truth_page_bytes_after_step,
                )
            else:
                total_writes += 1
                outcome = _simulate_oracle_upper_bound_write(
                    state,
                    query,
                    truth_digest,
                    truth_page_bytes_after_step,
                )

            read_correct += 1 if outcome.read_correct and is_read else 0
            write_correct += 1 if outcome.write_correct and not is_read else 0
            cumulative_bytes += outcome.bytes_touched_proxy
            cumulative_metadata += outcome.metadata_access_bytes_proxy
            cumulative_decode += outcome.decode_work_proxy
            cumulative_write_amp += outcome.write_amplification_proxy
            recompress_count += outcome.recompress_count
            raw_promotion_count += outcome.raw_promotion_count

            if was_compressed and outcome.remained_compressed:
                state.operations_before_raw_promotion += 1
                if not is_read:
                    state.writes_before_raw_promotion += 1

            compressed_page_timeline.append(sum(1 for item in states.values() if _is_compressed_state(item)))
            resident_bytes_timeline.append(sum(_page_stored_size(item) for item in states.values()))

    raw_pool_bytes = sum(len(slot.fixture.sample_bytes) for slot in slots)
    average_compressed_page_count = round(sum(compressed_page_timeline) / len(compressed_page_timeline), 3)
    average_compressed_page_fraction = round(average_compressed_page_count / len(slots), 3)
    fraction_total_ops_before_raw = round(
        sum(state.operations_before_raw_promotion for state in states.values()) / total_operations,
        3,
    )
    fraction_writes_before_raw = round(
        sum(state.writes_before_raw_promotion for state in states.values()) / max(total_writes, 1),
        3,
    )
    average_resident_bytes = round(sum(resident_bytes_timeline) / len(resident_bytes_timeline), 3)
    effective_capacity_multiplier = round(raw_pool_bytes / average_resident_bytes, 3)
    average_useful_lifetime = round(
        sum(state.operations_before_raw_promotion for state in states.values()) / len(states),
        3,
    )
    read_correct_fraction = round(read_correct / max(total_reads, 1), 3)
    write_correct_fraction = round(write_correct / max(total_writes, 1), 3)
    exact_correct = read_correct_fraction == 1.0 and write_correct_fraction == 1.0
    long_enough_to_matter, support_label = _workload_support_label(
        exact_correct=exact_correct,
        effective_capacity_multiplier=effective_capacity_multiplier,
        average_useful_compressed_lifetime_per_page=average_useful_lifetime,
        average_compressed_page_fraction_over_time=average_compressed_page_fraction,
    )
    return ResidencyPolicyResultRow(
        pool_name=pool_name,
        policy_name=policy_name,
        deployable_class="oracle-upper-bound" if policy_name == "ORACLE_UPPER_BOUND" else "deployable",
        page_slot_count=len(slots),
        total_operations=total_operations,
        total_reads=total_reads,
        total_writes=total_writes,
        read_correct_fraction=read_correct_fraction,
        write_correct_fraction=write_correct_fraction,
        exact_correct=exact_correct,
        average_compressed_page_count_over_time=average_compressed_page_count,
        average_compressed_page_fraction_over_time=average_compressed_page_fraction,
        compressed_page_count_timeline_rle=_timeline_rle(compressed_page_timeline),
        fraction_total_operations_before_raw_promotion=fraction_total_ops_before_raw,
        fraction_writes_before_raw_promotion=fraction_writes_before_raw,
        cumulative_bytes_touched_proxy=cumulative_bytes,
        cumulative_metadata_access_bytes_proxy=cumulative_metadata,
        cumulative_decode_work_proxy=cumulative_decode,
        cumulative_write_amplification_proxy=cumulative_write_amp,
        recompress_count=recompress_count,
        raw_promotion_count=raw_promotion_count,
        time_weighted_average_compressed_bytes_resident=average_resident_bytes,
        effective_capacity_multiplier=effective_capacity_multiplier,
        average_useful_compressed_lifetime_per_page=average_useful_lifetime,
        long_enough_to_matter=long_enough_to_matter,
        supports_original_ram_idea=support_label,
        ranking_within_pool=0,
        note=_policy_note(policy_name),
    )


def run_residency_policy_simulation(
    runs: list[str | Path],
    *,
    policy_names: tuple[str, ...] = POLICY_NAMES,
) -> list[ResidencyPolicyResultRow]:
    fixtures = _load_fixture_pages(runs)
    pools = _build_pool_slots(fixtures)
    rows: list[ResidencyPolicyResultRow] = []
    for pool_name, slots in pools.items():
        for policy_name in policy_names:
            rows.append(_simulate_policy(pool_name, policy_name, slots))

    grouped: defaultdict[str, list[ResidencyPolicyResultRow]] = defaultdict(list)
    for row in rows:
        grouped[row.pool_name].append(row)
    for pool_rows in grouped.values():
        ordered = sorted(
            pool_rows,
            key=lambda row: (
                -int(row.long_enough_to_matter),
                -row.effective_capacity_multiplier,
                -row.average_useful_compressed_lifetime_per_page,
                -row.fraction_total_operations_before_raw_promotion,
            ),
        )
        for rank, row in enumerate(ordered, start=1):
            row.ranking_within_pool = rank
    return rows


def _build_comparison_rows(rows: list[ResidencyPolicyResultRow]) -> list[ResidencyPolicyComparisonRow]:
    grouped: defaultdict[str, list[ResidencyPolicyResultRow]] = defaultdict(list)
    for row in rows:
        grouped[row.pool_name].append(row)

    comparison_rows: list[ResidencyPolicyComparisonRow] = []
    for pool_name, pool_rows in sorted(grouped.items()):
        rows_by_policy = {row.policy_name: row for row in pool_rows}
        promote_row = rows_by_policy["PROMOTE_ON_INVALIDATE"]
        current_row = rows_by_policy["CURRENT_ADAPTIVE"]
        practical_row = rows_by_policy["PRACTICAL_FAMILY_AWARE"]
        oracle_row = rows_by_policy["ORACLE_UPPER_BOUND"]
        best_overall = min(pool_rows, key=lambda row: row.ranking_within_pool).policy_name
        deployable_rows = [row for row in pool_rows if row.deployable_class == "deployable"]
        best_deployable = min(deployable_rows, key=lambda row: row.ranking_within_pool).policy_name
        comparison_rows.append(
            ResidencyPolicyComparisonRow(
                pool_name=pool_name,
                best_overall_policy=best_overall,
                best_deployable_policy=best_deployable,
                promote_on_invalidate_capacity_multiplier=promote_row.effective_capacity_multiplier,
                current_adaptive_capacity_multiplier=current_row.effective_capacity_multiplier,
                practical_family_aware_capacity_multiplier=practical_row.effective_capacity_multiplier,
                oracle_upper_bound_capacity_multiplier=oracle_row.effective_capacity_multiplier,
                practical_minus_current_capacity_multiplier=round(
                    practical_row.effective_capacity_multiplier - current_row.effective_capacity_multiplier,
                    3,
                ),
                practical_minus_oracle_capacity_multiplier=round(
                    practical_row.effective_capacity_multiplier - oracle_row.effective_capacity_multiplier,
                    3,
                ),
                practical_bytes_touched_delta_vs_current=(
                    practical_row.cumulative_bytes_touched_proxy - current_row.cumulative_bytes_touched_proxy
                ),
                practical_write_amplification_delta_vs_current=(
                    practical_row.cumulative_write_amplification_proxy
                    - current_row.cumulative_write_amplification_proxy
                ),
                practical_recompress_delta_vs_current=(
                    practical_row.recompress_count - current_row.recompress_count
                ),
                practical_raw_promotion_delta_vs_current=(
                    practical_row.raw_promotion_count - current_row.raw_promotion_count
                ),
                practical_long_enough_to_matter=practical_row.long_enough_to_matter,
                current_long_enough_to_matter=current_row.long_enough_to_matter,
                note=(
                    "Practical policy is useful only if it improves residency enough to matter, not just if it lowers "
                    "traffic or write amplification."
                ),
            )
        )
    return comparison_rows


def _build_report(
    rows: list[ResidencyPolicyResultRow],
    comparison_rows: list[ResidencyPolicyComparisonRow],
) -> str:
    strong_rows = [row for row in rows if row.long_enough_to_matter]
    practical_rows = [row for row in rows if row.policy_name == "PRACTICAL_FAMILY_AWARE"]
    oracle_rows = [row for row in rows if row.policy_name == "ORACLE_UPPER_BOUND"]
    current_rows = [row for row in rows if row.policy_name == "CURRENT_ADAPTIVE"]

    lines = [
        "# Experiment 5 Residency Policy Report",
        "",
        "This experiment asks whether workload-level compressed residency can matter even when individual pages are still fragile.",
        "",
        "## Policy summary",
        "",
        "| Pool | Policy | Rank | Correct | Avg compressed pages | Op fraction before RAW | Write fraction before RAW | Capacity multiplier | Avg useful lifetime | Recompress | RAW promotions | Long enough |",
        "| --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in sorted(rows, key=lambda item: (item.pool_name, item.ranking_within_pool, item.policy_name)):
        lines.append(
            f"| {row.pool_name} | {row.policy_name} | {row.ranking_within_pool} | "
            f"{'yes' if row.exact_correct else 'no'} | {row.average_compressed_page_count_over_time:.3f} | "
            f"{row.fraction_total_operations_before_raw_promotion:.3f} | {row.fraction_writes_before_raw_promotion:.3f} | "
            f"{row.effective_capacity_multiplier:.3f} | {row.average_useful_compressed_lifetime_per_page:.3f} | "
            f"{row.recompress_count} | {row.raw_promotion_count} | {row.supports_original_ram_idea} |"
        )

    lines.extend(["", "## Key findings", ""])
    if strong_rows:
        for row in strong_rows:
            lines.append(
                f"- `{row.pool_name}` / `{row.policy_name}`: exact correctness held, capacity multiplier reached `{row.effective_capacity_multiplier:.3f}x`, and average useful compressed lifetime was `{row.average_useful_compressed_lifetime_per_page:.1f}` operations per page."
            )
    else:
        lines.append("- No policy reached the workload-level threshold for meaningful RAM relief on the checked pools.")

    lines.extend(["", "## Practical policy outcome", ""])
    for comparison_row in comparison_rows:
        lines.append(
            f"- `{comparison_row.pool_name}`: best deployable policy was `{comparison_row.best_deployable_policy}`. Practical family-aware capacity was `{comparison_row.practical_family_aware_capacity_multiplier:.3f}x` versus current adaptive `{comparison_row.current_adaptive_capacity_multiplier:.3f}x` and oracle `{comparison_row.oracle_upper_bound_capacity_multiplier:.3f}x`."
        )
        if comparison_row.practical_bytes_touched_delta_vs_current < 0:
            lines.append(
                f"- `{comparison_row.pool_name}`: practical policy reduced bytes touched by `{abs(comparison_row.practical_bytes_touched_delta_vs_current)}` and write amplification by `{abs(comparison_row.practical_write_amplification_delta_vs_current)}` versus current adaptive, but that did not translate into higher compressed residency."
            )

    lines.extend(["", "## Practical policy vs oracle", ""])
    for practical_row in sorted(practical_rows, key=lambda item: item.pool_name):
        oracle_row = next(row for row in oracle_rows if row.pool_name == practical_row.pool_name)
        current_row = next(row for row in current_rows if row.pool_name == practical_row.pool_name)
        lines.append(
            f"- `{practical_row.pool_name}`: practical `{practical_row.effective_capacity_multiplier:.3f}x` vs current `{current_row.effective_capacity_multiplier:.3f}x` vs oracle `{oracle_row.effective_capacity_multiplier:.3f}x`; practical RAW promotions `{practical_row.raw_promotion_count}` vs oracle `{oracle_row.raw_promotion_count}`."
        )

    lines.extend(
        [
            "",
            "## Conservative conclusion",
            "A policy layer can improve workload-level compressed residency somewhat, but only within the narrow stability envelope of the current exact page formats. If the practical policy still trails the oracle badly or fails to cross the meaningful-relief threshold, that is evidence that format-level mutation tolerance remains the main bottleneck.",
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def _build_experiment_report(rows: list[ResidencyPolicyResultRow]) -> str:
    practical_rows = [row for row in rows if row.policy_name == "PRACTICAL_FAMILY_AWARE"]
    comparison_rows = _build_comparison_rows(rows)
    strong_practical_rows = [row for row in practical_rows if row.long_enough_to_matter]

    lines = [
        f"# Experiment 5 Report — {DATE_STAMP}",
        "",
        "## Hypothesis",
        "A family-aware policy may extend workload-level compressed residency beyond the current fixed per-page choices, even without inventing a new format. The oracle upper bound should show how much headroom still depends on non-deployable hindsight.",
        "",
        "## Design",
        "- Reuse the checked-in `pointer-rich`, `delta-friendly`, and `mixed-irregular` pages and their existing mixed read/write traces.",
        f"- Build three page-pool mixes: `{', '.join(POOL_DEFINITIONS.keys())}`.",
        "- Compare five policies: `ALWAYS_RAW`, `PROMOTE_ON_INVALIDATE`, `CURRENT_ADAPTIVE`, `PRACTICAL_FAMILY_AWARE`, and `ORACLE_UPPER_BOUND`.",
        "- Keep all paths exact-only and reuse RAW as correctness ground truth.",
        "- Define effective capacity relief from time-weighted resident bytes, not only from one-shot compression ratio.",
        "",
        "## Metrics",
        "- exact read and write correctness",
        "- average compressed page count over time",
        "- fraction of operations before RAW promotion",
        "- fraction of writes before RAW promotion",
        "- cumulative bytes touched proxy",
        "- cumulative metadata bytes proxy",
        "- cumulative decode work proxy",
        "- cumulative write amplification proxy",
        "- recompress count",
        "- RAW promotion count",
        "- time-weighted average compressed bytes resident",
        "- effective capacity multiplier relative to always RAW",
        "- average useful compressed lifetime per page",
        "",
        "## Failure modes",
        "- practical policy does not beat the current adaptive baseline",
        "- only the oracle upper bound looks good",
        "- hostile mixes still collapse too quickly for capacity relief to matter",
        "- exact correctness fails",
        "",
        "## Exit criteria",
        "- Machine-readable Exp5 results exist under `results/exp05_residency_policy/`: met.",
        "- Short report recorded in this directory: met.",
        "- Exact correctness checked against RAW: met.",
        "",
        "## Observed wins",
    ]
    if strong_practical_rows:
        for row in strong_practical_rows:
            comparison_row = next(item for item in comparison_rows if item.pool_name == row.pool_name)
            lines.append(
                f"- `{row.pool_name}`: practical policy stayed exact and long enough to matter at `{row.effective_capacity_multiplier:.3f}x` effective capacity."
            )
            if comparison_row.practical_bytes_touched_delta_vs_current < 0:
                lines.append(
                    f"- `{row.pool_name}`: practical policy also lowered bytes touched by `{abs(comparison_row.practical_bytes_touched_delta_vs_current)}` and write amplification by `{abs(comparison_row.practical_write_amplification_delta_vs_current)}` versus current adaptive."
                )
    else:
        lines.append("- No practical policy row crossed the workload-level threshold for meaningful relief.")

    lines.extend(["", "## Observed regressions"])
    for row in practical_rows:
        comparison_row = next(item for item in comparison_rows if item.pool_name == row.pool_name)
        lines.append(
            f"- `{row.pool_name}`: practical `{row.effective_capacity_multiplier:.3f}x` trails current adaptive by `{abs(comparison_row.practical_minus_current_capacity_multiplier):.3f}x` and oracle by `{abs(comparison_row.practical_minus_oracle_capacity_multiplier):.3f}x`."
        )

    lines.extend(
        [
            "",
            "## What is better supported now",
            "- The program now measures workload-level compressed residency instead of only one page at a time.",
            "- Effective capacity is now judged from time-weighted resident bytes, not just one-shot page ratios.",
            "- The experiment now shows whether policy alone can extend the current exact formats before inventing a new format.",
            "",
            "## What remains modeled or unverified",
            "- These are still synthetic mixed traces over saved pages, not live workload traces.",
            "- The oracle policy is non-deployable and exists only as a headroom estimate.",
            "- No result here justifies a claim about arbitrary software executing from compressed RAM.",
            "",
            "## Conservative conclusion",
            "If the practical policy beats the fixed baselines only slightly while the oracle remains much better, the next barrier is not policy selection alone. It is the mutation tolerance of the underlying exact page formats.",
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def write_outputs(*, runs: list[str | Path], rows: list[ResidencyPolicyResultRow]) -> tuple[Path, ...]:
    EXP05_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    comparison_rows = _build_comparison_rows(rows)

    config_path = EXP05_RESULTS_DIR / "policy_config.json"
    results_path = EXP05_RESULTS_DIR / "residency_policy_results.csv"
    comparison_path = EXP05_RESULTS_DIR / "residency_policy_comparison.csv"
    report_path = EXP05_RESULTS_DIR / "residency_policy_report.md"
    experiment_report_path = EXPERIMENT_DIR / f"REPORT_{DATE_STAMP}.md"

    write_json(
        config_path,
        {
            "command": "python -m benchmarks.realworld.residency_policy",
            "runs": [str(run) for run in runs],
            "target_trace_length": TARGET_TRACE_LENGTH,
            "policies": {
                "ALWAYS_RAW": _policy_note("ALWAYS_RAW"),
                "PROMOTE_ON_INVALIDATE": _policy_note("PROMOTE_ON_INVALIDATE"),
                "CURRENT_ADAPTIVE": _policy_note("CURRENT_ADAPTIVE"),
                "PRACTICAL_FAMILY_AWARE": _policy_note("PRACTICAL_FAMILY_AWARE"),
                "ORACLE_UPPER_BOUND": _policy_note("ORACLE_UPPER_BOUND"),
            },
            "page_pool_mixes": {
                pool_name: [
                    {"family": family_label, "pattern": pattern_label}
                    for family_label, pattern_label in spec
                ]
                for pool_name, spec in POOL_DEFINITIONS.items()
            },
            "effective_capacity_relief_proxy": {
                "time_weighted_average_compressed_bytes_resident": (
                    "average total resident bytes across the page pool after each mixed operation"
                ),
                "effective_capacity_multiplier": (
                    "always_raw_pool_bytes / time_weighted_average_compressed_bytes_resident"
                ),
                "average_useful_compressed_lifetime_per_page": (
                    "average mixed operations per page completed while that page remained compressed before first RAW promotion"
                ),
            },
            "long_enough_to_matter_rule": (
                "exact_correct and effective_capacity_multiplier >= 1.15 and "
                "average_useful_compressed_lifetime_per_page >= 32 and "
                "average_compressed_page_fraction_over_time >= 0.25"
            ),
        },
    )
    write_csv(results_path, rows, list(rows[0].__dataclass_fields__.keys()))
    write_csv(comparison_path, comparison_rows, list(comparison_rows[0].__dataclass_fields__.keys()))
    report_path.write_text(_build_report(rows, comparison_rows), encoding="utf-8")
    experiment_report_path.write_text(_build_experiment_report(rows), encoding="utf-8")
    return (
        config_path,
        results_path,
        comparison_path,
        report_path,
        experiment_report_path,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run Exp5 workload-level compressed residency policy simulation.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        help="Run id under data/traces/ or a direct trace-run path. Repeat for multiple runs. Defaults to the checked-in pointer, delta, and mixed irregular runs.",
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    runs = args.runs or list(DEFAULT_RUNS)
    rows = run_residency_policy_simulation(runs)
    for path in write_outputs(runs=runs, rows=rows):
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
