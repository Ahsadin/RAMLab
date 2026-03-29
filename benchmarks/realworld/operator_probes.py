from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from simulator.page_formats.raw import RawFormat
from simulator.operators.word64 import (
    EqualityFirstMatchQuery,
    EqualityScanQuery,
    CompareAndSwapWordQuery,
    PointReadWordQuery,
    PointIncrementWordQuery,
    PointWriteWordQuery,
    RangeCompareCountQuery,
    RangeCompareQuery,
    UINT64_MASK,
    build_base_delta_probe_page,
    build_default_queries,
    build_fixed_size_line_probe_page,
    choose_no_match_target,
    execute_base_delta_actual_update,
    execute_base_delta_direct_update,
    execute_base_delta_equality_first_match,
    execute_base_delta_point_read_word,
    execute_base_delta_range_compare_count,
    execute_base_delta_tier_a,
    execute_base_delta_tier_b,
    execute_fixed_size_line_actual_update,
    execute_fixed_size_line_direct_update,
    execute_fixed_size_line_equality_first_match,
    execute_fixed_size_line_point_read_word,
    execute_fixed_size_line_range_compare_count,
    execute_fixed_size_line_tier_a,
    execute_fixed_size_line_tier_b,
    execute_raw_actual_update,
    execute_raw_equality_first_match,
    execute_raw_full,
    execute_raw_point_read_word,
    execute_raw_range_compare_count,
    execute_raw_update,
    preview_update,
    read_latency_proxy,
    words_from_page,
)

from .common import list_run_paths, load_manifest, read_csv, write_csv, write_json
from .features import POINTER_MAX, POINTER_MIN, ascii_fraction, classify_page


DATE_STAMP = "2026-03-24"
DEFAULT_RUNS = [
    "pointer_heavy_fixture_run",
    "delta_heavy_fixture_run",
    "mixed_irregular_fixture_run",
]
TARGET_PROBE_FAMILIES = {"pointer-rich", "delta-friendly", "mixed-irregular"}
PROBE_FAMILY_BY_WORKLOAD = {
    "pointer-heavy": "pointer-rich",
    "delta-heavy": "delta-friendly",
    "mixed-irregular": "mixed-irregular",
}
EXP04_RESULTS_DIR = Path("results/exp04_operator_probes")
EXPERIMENT_DIR = Path("experiments/exp04_operator_probes")
TRACE_SEQUENCE_LENGTHS = (8, 32, 128)
TRACE_PATTERN_LABELS = (
    "append_hot_region",
    "pointer_churn_hotset",
    "mixed_hot_cold",
    "bursty_local_then_scattered",
)
MIXED_TRACE_OPERATOR_CYCLE = (
    "point_read_word",
    "equality_scan_first_match",
    "point_write_word",
    "point_increment_word",
    "compare_and_swap_word",
)
READ_OPERATOR_NAMES = {"point_read_word", "equality_scan_first_match"}
UPDATE_OPERATOR_NAMES = {"point_write_word", "point_increment_word", "compare_and_swap_word"}
MIXED_BASELINE_NAMES = (
    "ALWAYS_RAW",
    "PROMOTE_ON_INVALIDATE",
    "CURRENT_ADAPTIVE",
)


@dataclass
class OperatorCorpusRow:
    run_id: str
    workload: str
    taxonomy_label: str
    probe_family_label: str
    page_id: str
    sample_path: str
    original_size: int
    word_count: int
    base_delta_possible: bool
    base_delta_stored_size: int
    base_delta_compression_ratio: float
    base_delta_read_latency_proxy: int
    fixed_size_line_possible: bool
    fixed_size_line_stored_size: int
    fixed_size_line_compression_ratio: float
    fixed_size_line_read_latency_proxy: int
    equality_target: str
    range_lower: str
    range_upper: str
    selective_range_threshold: str
    selective_point_random_index: int


@dataclass
class OperatorProbeRow:
    run_id: str
    workload: str
    taxonomy_label: str
    probe_family_label: str
    page_id: str
    sample_path: str
    format_name: str
    tier: str
    operator: str
    query_spec: str
    possible: bool
    correct_vs_raw: bool
    bytes_touched_proxy: int
    metadata_access_bytes_proxy: int
    decode_work_proxy: int
    read_latency_proxy: int
    bytes_reduction_vs_raw: float
    result_digest: str
    result_cardinality: int
    result_value: str
    note: str


@dataclass
class OperatorSummaryRow:
    probe_family_label: str
    format_name: str
    operator: str
    page_count: int
    raw_avg_bytes_touched_proxy: float
    raw_avg_metadata_access_bytes_proxy: float
    raw_avg_read_latency_proxy: float
    tier_a_possible: bool
    tier_a_possible_fraction: float
    tier_a_correct_fraction: float
    tier_a_avg_bytes_touched_proxy: float
    tier_a_avg_metadata_access_bytes_proxy: float
    tier_a_avg_decode_work_proxy: float
    tier_a_avg_read_latency_proxy: float
    tier_a_bytes_reduction_vs_raw: float
    tier_b_possible: bool
    tier_b_possible_fraction: float
    tier_b_correct_fraction: float
    tier_b_avg_bytes_touched_proxy: float
    tier_b_avg_metadata_access_bytes_proxy: float
    tier_b_avg_decode_work_proxy: float
    tier_b_avg_read_latency_proxy: float
    tier_b_bytes_reduction_vs_raw: float


@dataclass
class OperatorComparisonRow:
    probe_family_label: str
    operator: str
    base_delta_tier_a_possible: bool
    base_delta_tier_a_bytes_touched_proxy: float
    fixed_size_line_tier_a_possible: bool
    fixed_size_line_tier_a_bytes_touched_proxy: float
    tier_a_winner: str
    base_delta_tier_b_possible: bool
    base_delta_tier_b_bytes_touched_proxy: float
    fixed_size_line_tier_b_possible: bool
    fixed_size_line_tier_b_bytes_touched_proxy: float
    tier_b_winner: str
    note: str


@dataclass(frozen=True)
class SelectiveCase:
    probe_mode: str
    operator: str
    case_label: str
    query: EqualityFirstMatchQuery | RangeCompareCountQuery | PointReadWordQuery


@dataclass
class SelectiveProbeRow:
    run_id: str
    workload: str
    taxonomy_label: str
    probe_family_label: str
    page_id: str
    sample_path: str
    format_name: str
    probe_mode: str
    operator: str
    case_label: str
    query_spec: str
    possible: bool
    correct_vs_raw: bool
    full_scan_bytes_touched_proxy: int
    full_scan_read_latency_proxy: int
    bytes_touched_proxy: int
    metadata_access_bytes_proxy: int
    decode_work_proxy: int
    read_latency_proxy: int
    bytes_reduction_vs_full_scan: float
    result_digest: str
    result_cardinality: int
    result_value: str
    note: str


@dataclass
class SelectiveSummaryRow:
    probe_family_label: str
    format_name: str
    operator: str
    probe_mode: str
    case_count: int
    possible_fraction: float
    correct_fraction: float
    full_scan_bytes_touched_proxy: float
    full_scan_read_latency_proxy: float
    best_case_label: str
    best_bytes_touched_proxy: int
    best_metadata_access_bytes_proxy: int
    best_decode_work_proxy: int
    best_read_latency_proxy: int
    best_bytes_reduction_vs_full_scan: float
    median_case_label: str
    median_bytes_touched_proxy: int
    median_metadata_access_bytes_proxy: int
    median_decode_work_proxy: int
    median_read_latency_proxy: int
    median_bytes_reduction_vs_full_scan: float
    worst_case_label: str
    worst_bytes_touched_proxy: int
    worst_metadata_access_bytes_proxy: int
    worst_decode_work_proxy: int
    worst_read_latency_proxy: int
    worst_bytes_reduction_vs_full_scan: float
    note: str


@dataclass(frozen=True)
class UpdateCase:
    operator: str
    index_case: str
    value_case: str
    query: PointWriteWordQuery | PointIncrementWordQuery | CompareAndSwapWordQuery


@dataclass
class UpdateProbeRow:
    run_id: str
    workload: str
    taxonomy_label: str
    probe_family_label: str
    page_id: str
    sample_path: str
    format_name: str
    operator: str
    index_case: str
    value_case: str
    query_spec: str
    structural_direct_estimate: bool
    actual_path: str
    true_bounded_compressed_write: bool
    required_full_recompress: bool
    recompress_without_raw_promotion: bool
    promotes_to_raw: bool
    stayed_compressed_after_update: bool
    structural_matches_actual: bool
    bytes_touched_proxy: int
    metadata_access_bytes_proxy: int
    decode_work_proxy: int
    write_amplification_proxy: int
    read_back_correct_vs_raw: bool
    read_back_word_hex: str
    supports_original_ram_idea: str
    note: str


@dataclass
class UpdateSummaryRow:
    probe_family_label: str
    format_name: str
    operator: str
    case_count: int
    structural_direct_estimate_fraction: float
    true_bounded_compressed_write_fraction: float
    full_recompress_fraction: float
    recompress_without_raw_promotion_fraction: float
    promotes_to_raw_fraction: float
    stayed_compressed_after_update_fraction: float
    structural_match_fraction: float
    read_back_correct_fraction: float
    strong_fraction: float
    weak_fraction: float
    not_at_all_fraction: float
    best_case_label: str
    best_bytes_touched_proxy: int
    best_write_amplification_proxy: int
    median_case_label: str
    median_bytes_touched_proxy: int
    median_write_amplification_proxy: int
    worst_case_label: str
    worst_bytes_touched_proxy: int
    worst_write_amplification_proxy: int
    note: str


@dataclass(frozen=True)
class UpdateSequenceStep:
    logical_index: int
    value_case: str


@dataclass(frozen=True)
class UpdateSequenceCase:
    pattern_label: str
    sequence_label: str
    target_update_count: int
    steps: list[UpdateSequenceStep]


@dataclass
class UpdateSequenceProbeRow:
    run_id: str
    workload: str
    taxonomy_label: str
    probe_family_label: str
    page_id: str
    sample_path: str
    format_name: str
    operator: str
    pattern_label: str
    sequence_label: str
    target_update_count: int
    executed_update_count: int
    structural_direct_estimate_fraction: float
    true_bounded_compressed_write_fraction: float
    full_recompress_fraction: float
    raw_transition_fraction: float
    raw_fallback_fraction: float
    stayed_compressed_after_step_fraction: float
    final_stayed_compressed: bool
    first_non_compressed_step: int
    total_bytes_touched_proxy: int
    total_metadata_access_bytes_proxy: int
    total_decode_work_proxy: int
    total_write_amplification_proxy: int
    correct_fraction: float
    final_correct_vs_raw: bool
    supports_original_ram_idea: str
    note: str


@dataclass
class UpdateSequenceSummaryRow:
    probe_family_label: str
    format_name: str
    operator: str
    pattern_label: str
    target_update_count: int
    page_count: int
    average_executed_update_count: float
    structural_direct_estimate_fraction: float
    true_bounded_compressed_write_fraction: float
    full_recompress_fraction: float
    raw_transition_fraction: float
    raw_fallback_fraction: float
    stayed_compressed_after_step_fraction: float
    final_survival_fraction: float
    correct_fraction: float
    strong_fraction: float
    weak_fraction: float
    not_at_all_fraction: float
    earliest_collapse_step: int
    best_sequence_label: str
    best_total_bytes_touched_proxy: int
    best_total_write_amplification_proxy: int
    worst_sequence_label: str
    worst_total_bytes_touched_proxy: int
    worst_total_write_amplification_proxy: int
    note: str


@dataclass
class StabilityFrontierRow:
    probe_family_label: str
    format_name: str
    operator: str
    pattern_label: str
    page_count: int
    max_updates_stayed_compressed: int
    max_updates_without_raw_promotion: int
    max_updates_without_full_recompress_dominating: int
    note: str


@dataclass(frozen=True)
class MixedTraceStep:
    operator: str
    logical_index: int
    value_case: str | None


@dataclass(frozen=True)
class MixedTraceCase:
    pattern_label: str
    trace_label: str
    target_operation_count: int
    steps: list[MixedTraceStep]


@dataclass
class MixedTraceProbeRow:
    run_id: str
    workload: str
    taxonomy_label: str
    probe_family_label: str
    page_id: str
    sample_path: str
    format_name: str
    baseline_name: str
    pattern_label: str
    trace_label: str
    target_operation_count: int
    executed_operation_count: int
    read_correct_fraction: float
    write_correct_fraction: float
    operations_before_raw_promotion: int
    reads_before_raw_promotion: int
    writes_before_raw_promotion: int
    fraction_operations_before_raw_promotion: float
    final_stayed_compressed: bool
    promotion_step: int
    cumulative_bytes_touched_proxy: int
    cumulative_metadata_access_bytes_proxy: int
    cumulative_decode_work_proxy: int
    cumulative_write_amplification_proxy: int
    supports_original_ram_idea: str
    note: str


@dataclass
class MixedTraceSummaryRow:
    probe_family_label: str
    format_name: str
    baseline_name: str
    pattern_label: str
    target_operation_count: int
    page_count: int
    read_correct_fraction: float
    write_correct_fraction: float
    average_operations_before_raw_promotion: float
    average_reads_before_raw_promotion: float
    average_writes_before_raw_promotion: float
    fraction_operations_before_raw_promotion: float
    final_survival_fraction: float
    earliest_promotion_step: int
    average_promotion_step: float
    average_cumulative_bytes_touched_proxy: float
    average_cumulative_metadata_access_bytes_proxy: float
    average_cumulative_decode_work_proxy: float
    average_cumulative_write_amplification_proxy: float
    strong_fraction: float
    weak_fraction: float
    not_at_all_fraction: float
    long_enough_for_capacity_relief_fraction: float
    note: str


@dataclass
class CompressedResidencySummaryRow:
    probe_family_label: str
    format_name: str
    baseline_name: str
    trace_count: int
    average_fraction_operations_before_raw_promotion: float
    average_effective_compressed_lifetime_ops: float
    average_compressed_reads_before_raw_promotion: float
    average_compressed_writes_before_raw_promotion: float
    average_final_survival_fraction: float
    long_enough_for_capacity_relief_fraction: float
    useful_residency_rank: int
    note: str


def classify_from_summary_row(row: dict[str, str], sample_bytes: bytes) -> str:
    return classify_page(
        entropy=float(row["entropy"]),
        zero_fraction_value=float(row["zero_fraction"]),
        byte_repeat_fraction=float(row["byte_repeat_fraction"]),
        word_delta_score_value=float(row["word_delta_score"]),
        pointer_density=float(row["pointer_density_estimate"]),
        ascii_fraction_value=ascii_fraction(sample_bytes),
    )


def probe_family_label(workload: str, taxonomy_label: str) -> str:
    return PROBE_FAMILY_BY_WORKLOAD.get(workload, taxonomy_label)


def _average_field(rows: list[object], field: str) -> float:
    if not rows:
        return 0.0
    return round(sum(getattr(row, field) for row in rows) / len(rows), 3)


def _fraction(rows: list[object], field: str) -> float:
    if not rows:
        return 0.0
    return round(sum(1 for row in rows if getattr(row, field)) / len(rows), 3)


def _query_hex_strings(queries: list[object]) -> tuple[str, str, str]:
    equality = next(query for query in queries if isinstance(query, EqualityScanQuery))
    range_query = next(query for query in queries if isinstance(query, RangeCompareQuery))
    return (
        f"0x{equality.target:016x}",
        f"0x{range_query.lower:016x}",
        f"0x{range_query.upper:016x}",
    )


def _comparison_winner(
    left_possible: bool,
    left_bytes: float,
    left_latency: float,
    right_possible: bool,
    right_bytes: float,
    right_latency: float,
) -> str:
    if left_possible and not right_possible:
        return "BASE_DELTA"
    if right_possible and not left_possible:
        return "FIXED_SIZE_LINE"
    if not left_possible and not right_possible:
        return "tie-impossible"
    if left_bytes < right_bytes:
        return "BASE_DELTA"
    if right_bytes < left_bytes:
        return "FIXED_SIZE_LINE"
    if left_latency < right_latency:
        return "BASE_DELTA"
    if right_latency < left_latency:
        return "FIXED_SIZE_LINE"
    return "tie"


def _format_note(note: str) -> str:
    return note if note else ""


def _first_match_targets(words: list[int]) -> dict[str, int]:
    first_occurrence: dict[int, int] = {}
    for index, word in enumerate(words):
        first_occurrence.setdefault(word, index)
    ordered = sorted((index, word) for word, index in first_occurrence.items())
    beginning_index, beginning_word = ordered[0]
    end_index, end_word = ordered[-1]
    midpoint = len(words) // 2
    middle_index, middle_word = min(
        ordered,
        key=lambda item: (abs(item[0] - midpoint), item[0]),
    )
    return {
        "beginning_match": beginning_word,
        "middle_match": middle_word,
        "end_match": end_word,
        "no_match": choose_no_match_target(words),
    }


def build_selective_cases(page_bytes: bytes) -> list[SelectiveCase]:
    words = words_from_page(page_bytes)
    first_match_targets = _first_match_targets(words)
    threshold = words[len(words) // 2]
    random_index = 137 % len(words)
    return [
        SelectiveCase(
            probe_mode="EARLY_STOP",
            operator="equality_scan_first_match",
            case_label="beginning_match",
            query=EqualityFirstMatchQuery(target=first_match_targets["beginning_match"]),
        ),
        SelectiveCase(
            probe_mode="EARLY_STOP",
            operator="equality_scan_first_match",
            case_label="middle_match",
            query=EqualityFirstMatchQuery(target=first_match_targets["middle_match"]),
        ),
        SelectiveCase(
            probe_mode="EARLY_STOP",
            operator="equality_scan_first_match",
            case_label="end_match",
            query=EqualityFirstMatchQuery(target=first_match_targets["end_match"]),
        ),
        SelectiveCase(
            probe_mode="EARLY_STOP",
            operator="equality_scan_first_match",
            case_label="no_match",
            query=EqualityFirstMatchQuery(target=first_match_targets["no_match"]),
        ),
        SelectiveCase(
            probe_mode="FULL_SCAN",
            operator="range_compare_count",
            case_label="middle_word_threshold",
            query=RangeCompareCountQuery(threshold=threshold),
        ),
        SelectiveCase(
            probe_mode="POINT_SELECTIVE",
            operator="point_read_word",
            case_label="first_word",
            query=PointReadWordQuery(logical_index=0),
        ),
        SelectiveCase(
            probe_mode="POINT_SELECTIVE",
            operator="point_read_word",
            case_label="middle_word",
            query=PointReadWordQuery(logical_index=len(words) // 2),
        ),
        SelectiveCase(
            probe_mode="POINT_SELECTIVE",
            operator="point_read_word",
            case_label="last_word",
            query=PointReadWordQuery(logical_index=len(words) - 1),
        ),
        SelectiveCase(
            probe_mode="POINT_SELECTIVE",
            operator="point_read_word",
            case_label="pseudorandom_word_137",
            query=PointReadWordQuery(logical_index=random_index),
        ),
    ]


def _small_write_value(current: int) -> int:
    return (current + 1) & UINT64_MASK if current != UINT64_MASK else (current - 1) & UINT64_MASK


def _boundary_write_value(words: list[int], current: int) -> int:
    return 0 if min(words) > 0 else UINT64_MASK


def _structural_write_value(current: int) -> int:
    candidate = current ^ 0xA5A5A5A5A5A5A5A5
    if candidate == current:
        candidate = (current + 0x1111111111111111) & UINT64_MASK
    return candidate


def _small_increment_delta(current: int) -> int:
    return 1 if current != UINT64_MASK else UINT64_MASK


def _overflow_increment_delta(current: int) -> int:
    return (UINT64_MASK - current + 7) & UINT64_MASK


def _structural_increment_delta() -> int:
    return 0x1111111111111111


def build_update_query(
    words: list[int],
    *,
    operator: str,
    logical_index: int,
    value_case: str,
) -> PointWriteWordQuery | PointIncrementWordQuery | CompareAndSwapWordQuery:
    current = words[logical_index]
    write_values = {
        "no_op_update": current,
        "small_in_range_update": _small_write_value(current),
        "boundary_crossing_update": _boundary_write_value(words, current),
        "structure_shift_update": _structural_write_value(current),
    }
    increment_values = {
        "no_op_update": 0,
        "small_in_range_update": _small_increment_delta(current),
        "boundary_crossing_update": _overflow_increment_delta(current),
        "structure_shift_update": _structural_increment_delta(),
    }
    if operator == "point_write_word":
        return PointWriteWordQuery(logical_index=logical_index, value=write_values[value_case])
    if operator == "compare_and_swap_word":
        return CompareAndSwapWordQuery(
            logical_index=logical_index,
            expected=current,
            new_value=write_values[value_case],
        )
    return PointIncrementWordQuery(logical_index=logical_index, delta=increment_values[value_case])


def build_update_cases(page_bytes: bytes) -> list[UpdateCase]:
    words = words_from_page(page_bytes)
    index_cases = {
        "first_word": 0,
        "middle_word": len(words) // 2,
        "last_word": len(words) - 1,
        "pseudorandom_word_137": 137 % len(words),
    }
    operators = ("point_write_word", "compare_and_swap_word", "point_increment_word")
    value_cases = (
        "no_op_update",
        "small_in_range_update",
        "boundary_crossing_update",
        "structure_shift_update",
    )
    cases: list[UpdateCase] = []
    for index_case, logical_index in index_cases.items():
        for operator in operators:
            for value_case in value_cases:
                cases.append(
                    UpdateCase(
                        operator=operator,
                        index_case=index_case,
                        value_case=value_case,
                        query=build_update_query(
                            words,
                            operator=operator,
                            logical_index=logical_index,
                            value_case=value_case,
                        ),
                    )
                )
    return cases


def _pointer_like_indices(words: list[int]) -> list[int]:
    indices: list[int] = []
    for index, value in enumerate(words):
        if value == 0:
            continue
        if value % 8 != 0:
            continue
        if POINTER_MIN <= value < POINTER_MAX:
            indices.append(index)
    return indices


def _hot_region_indices(word_count: int, *, width: int = 16) -> list[int]:
    width = max(1, min(width, word_count))
    midpoint = word_count // 2
    start = max(0, midpoint - (width // 2))
    start = (start // 8) * 8
    if start + width > word_count:
        start = max(0, word_count - width)
    return list(range(start, start + width))


def _scattered_indices(word_count: int, *, count: int, exclude: set[int]) -> list[int]:
    if word_count <= 1:
        return [0] * count
    chosen: list[int] = []
    used = set(exclude)
    candidate_count = max(count * 4, count)
    for step in range(candidate_count):
        index = ((word_count - 1) * step) // max(candidate_count - 1, 1)
        if index in used:
            continue
        chosen.append(index)
        used.add(index)
        if len(chosen) >= count:
            break
    if not chosen:
        chosen = [0]
    while len(chosen) < count:
        chosen.append(chosen[len(chosen) % len(chosen)])
    return chosen


def _build_trace_pattern_masters(words: list[int]) -> dict[str, list[UpdateSequenceStep]]:
    word_count = len(words)
    hot_region = _hot_region_indices(word_count, width=16)
    hot_quartet = hot_region[: max(1, min(4, len(hot_region)))]
    pointer_hot = _pointer_like_indices(words)[:4] or hot_quartet
    cold_indices = _scattered_indices(word_count, count=16, exclude=set(hot_region))

    append_steps: list[UpdateSequenceStep] = []
    pointer_steps: list[UpdateSequenceStep] = []
    mixed_steps: list[UpdateSequenceStep] = []
    burst_steps: list[UpdateSequenceStep] = []

    for step in range(max(TRACE_SEQUENCE_LENGTHS)):
        append_index = hot_region[min(step % len(hot_region), len(hot_region) - 1)]
        if step >= 96 and step % 24 == 23:
            append_value_case = "boundary_crossing_update"
        elif step >= 32 and step % 8 == 7:
            append_value_case = "structure_shift_update"
        else:
            append_value_case = "small_in_range_update"
        append_steps.append(
            UpdateSequenceStep(logical_index=append_index, value_case=append_value_case)
        )

        pointer_index = pointer_hot[step % len(pointer_hot)]
        if step >= 96 and step % 24 == 23:
            pointer_value_case = "boundary_crossing_update"
        elif step >= 16 and step % 4 == 3:
            pointer_value_case = "structure_shift_update"
        else:
            pointer_value_case = "small_in_range_update"
        pointer_steps.append(
            UpdateSequenceStep(logical_index=pointer_index, value_case=pointer_value_case)
        )

        if step % 4 in {0, 1}:
            mixed_index = hot_quartet[step % len(hot_quartet)]
            mixed_value_case = "small_in_range_update"
        else:
            cold_index = cold_indices[step % len(cold_indices)]
            mixed_index = cold_index
            if step >= 96 and step % 24 == 23:
                mixed_value_case = "boundary_crossing_update"
            elif step >= 16 and step % 4 == 2:
                mixed_value_case = "structure_shift_update"
            else:
                mixed_value_case = "small_in_range_update"
        mixed_steps.append(
            UpdateSequenceStep(logical_index=mixed_index, value_case=mixed_value_case)
        )

        if step < 24:
            burst_index = hot_region[step % len(hot_region)]
            burst_value_case = "small_in_range_update"
        else:
            burst_index = cold_indices[(step - 24) % len(cold_indices)]
            if step >= 96 and step % 24 == 23:
                burst_value_case = "boundary_crossing_update"
            elif step >= 32 and step % 6 == 5:
                burst_value_case = "structure_shift_update"
            else:
                burst_value_case = "small_in_range_update"
        burst_steps.append(
            UpdateSequenceStep(logical_index=burst_index, value_case=burst_value_case)
        )

    return {
        "append_hot_region": append_steps,
        "pointer_churn_hotset": pointer_steps,
        "mixed_hot_cold": mixed_steps,
        "bursty_local_then_scattered": burst_steps,
    }


def build_update_sequence_cases(page_bytes: bytes) -> list[UpdateSequenceCase]:
    words = words_from_page(page_bytes)
    pattern_steps = _build_trace_pattern_masters(words)
    cases: list[UpdateSequenceCase] = []
    for pattern_label in TRACE_PATTERN_LABELS:
        master_steps = pattern_steps[pattern_label]
        for target_update_count in TRACE_SEQUENCE_LENGTHS:
            cases.append(
                UpdateSequenceCase(
                    pattern_label=pattern_label,
                    sequence_label=f"{pattern_label}_{target_update_count}",
                    target_update_count=target_update_count,
                    steps=master_steps[:target_update_count],
                )
            )
    return cases


def build_mixed_trace_cases(page_bytes: bytes) -> list[MixedTraceCase]:
    words = words_from_page(page_bytes)
    pattern_steps = _build_trace_pattern_masters(words)
    cases: list[MixedTraceCase] = []
    max_length = max(TRACE_SEQUENCE_LENGTHS)
    for pattern_label in TRACE_PATTERN_LABELS:
        anchor_steps = pattern_steps[pattern_label]
        master_steps = [
            MixedTraceStep(
                operator=MIXED_TRACE_OPERATOR_CYCLE[step % len(MIXED_TRACE_OPERATOR_CYCLE)],
                logical_index=anchor_steps[step].logical_index,
                value_case=anchor_steps[step].value_case,
            )
            for step in range(max_length)
        ]
        for target_operation_count in TRACE_SEQUENCE_LENGTHS:
            cases.append(
                MixedTraceCase(
                    pattern_label=pattern_label,
                    trace_label=f"{pattern_label}_{target_operation_count}",
                    target_operation_count=target_operation_count,
                    steps=master_steps[:target_operation_count],
                )
            )
    return cases


def _support_label(
    *,
    true_bounded_compressed_write: bool,
    recompress_without_raw_promotion: bool,
    promotes_to_raw: bool,
    read_back_correct_vs_raw: bool,
    stayed_compressed_after_update: bool,
    bytes_touched_proxy: int,
    write_amplification_proxy: int,
) -> str:
    if not read_back_correct_vs_raw or promotes_to_raw:
        return "not_at_all"
    if (
        true_bounded_compressed_write
        and stayed_compressed_after_update
        and bytes_touched_proxy <= 128
        and write_amplification_proxy <= 64
    ):
        return "strongly"
    if recompress_without_raw_promotion and stayed_compressed_after_update:
        return "weakly"
    return "not_at_all"


def _update_note(actual_path: str, structural_direct_estimate: bool, preview, base_note: str) -> str:
    if base_note:
        return base_note
    if not preview.changed:
        return "No-op case can be rejected locally after reading the target word."
    if actual_path == "DIRECT_COMPRESSED":
        if structural_direct_estimate:
            return "A true bounded compressed write executed end to end and matched the earlier structural estimate."
        return "A true bounded compressed write executed end to end even though the earlier estimate missed it."
    if actual_path == "FULL_RECOMPRESS":
        return "This case stays compressed only by full-page recompress, so it supports the RAM idea weakly."
    if actual_path == "RAW_FALLBACK":
        return "This page was already in RAW fallback, so this step no longer supports compressed-RAM behavior."
    return "This case falls back to RAW, so it does not yet support the RAM idea strongly."


def _sequence_support_label(
    *,
    correct_fraction: float,
    true_bounded_fraction: float,
    full_recompress_fraction: float,
    raw_transition_fraction: float,
    raw_fallback_fraction: float,
    final_stayed_compressed: bool,
) -> str:
    if correct_fraction < 1.0:
        return "not_at_all"
    if (
        final_stayed_compressed
        and raw_transition_fraction == 0.0
        and raw_fallback_fraction == 0.0
        and true_bounded_fraction >= 0.75
        and full_recompress_fraction <= 0.25
    ):
        return "strongly"
    if (
        final_stayed_compressed
        and raw_transition_fraction == 0.0
        and raw_fallback_fraction == 0.0
        and (true_bounded_fraction > 0.0 or full_recompress_fraction > 0.0)
    ):
        return "weakly"
    return "not_at_all"


def _sequence_note(
    pattern_label: str,
    target_update_count: int,
    executed_update_count: int,
    first_non_compressed_step: int,
    final_stayed_compressed: bool,
) -> str:
    if final_stayed_compressed:
        return (
            f"The `{pattern_label}` trace-shaped stream stayed compressed through its "
            f"`{target_update_count}`-update target."
        )
    if first_non_compressed_step > 0:
        return (
            f"The `{pattern_label}` trace-shaped stream collapsed at update "
            f"{first_non_compressed_step} of `{target_update_count}`."
        )
    return (
        f"The `{pattern_label}` trace-shaped stream never stayed compressed within its "
        f"`{executed_update_count}` executed updates."
    )


def _build_mixed_query(
    words: list[int],
    step: MixedTraceStep,
) -> EqualityFirstMatchQuery | PointReadWordQuery | PointWriteWordQuery | PointIncrementWordQuery | CompareAndSwapWordQuery:
    if step.operator == "point_read_word":
        return PointReadWordQuery(logical_index=step.logical_index)
    if step.operator == "equality_scan_first_match":
        return EqualityFirstMatchQuery(target=words[step.logical_index])
    if step.value_case is None:
        raise ValueError(f"mixed update operator {step.operator} is missing a value case")
    return build_update_query(
        words,
        operator=step.operator,
        logical_index=step.logical_index,
        value_case=step.value_case,
    )


def _execute_mixed_raw_read(
    page_bytes: bytes,
    query: EqualityFirstMatchQuery | PointReadWordQuery,
):
    if isinstance(query, EqualityFirstMatchQuery):
        return execute_raw_equality_first_match(page_bytes, query)
    return execute_raw_point_read_word(page_bytes, query)


def _execute_mixed_format_read(
    format_name: str,
    page,
    query: EqualityFirstMatchQuery | PointReadWordQuery,
):
    if format_name == "BASE_DELTA":
        if isinstance(query, EqualityFirstMatchQuery):
            return execute_base_delta_equality_first_match(page, query)
        return execute_base_delta_point_read_word(page, query)
    if isinstance(query, EqualityFirstMatchQuery):
        return execute_fixed_size_line_equality_first_match(page, query)
    return execute_fixed_size_line_point_read_word(page, query)


def _compressed_metadata_bytes(format_name: str, page) -> int:
    if format_name == "BASE_DELTA":
        return 16
    return page._encoding.metadata_bytes


def _compressed_stored_size(page) -> int:
    return page.stats().stored_size


def _matters_for_capacity_relief(
    *,
    read_correct_fraction: float,
    write_correct_fraction: float,
    fraction_operations_before_raw_promotion: float,
    average_effective_compressed_lifetime_ops: float,
    average_compressed_writes_before_raw_promotion: float,
) -> bool:
    return (
        read_correct_fraction == 1.0
        and write_correct_fraction == 1.0
        and fraction_operations_before_raw_promotion >= 0.5
        and average_effective_compressed_lifetime_ops >= 32.0
        and average_compressed_writes_before_raw_promotion >= 8.0
    )


def _mixed_support_label(
    *,
    read_correct_fraction: float,
    write_correct_fraction: float,
    fraction_operations_before_raw_promotion: float,
    operations_before_raw_promotion: int,
    reads_before_raw_promotion: int,
    writes_before_raw_promotion: int,
    target_operation_count: int,
    final_stayed_compressed: bool,
) -> str:
    if read_correct_fraction < 1.0 or write_correct_fraction < 1.0:
        return "not_at_all"
    if (
        fraction_operations_before_raw_promotion == 1.0
        and final_stayed_compressed
        and target_operation_count >= 32
        and reads_before_raw_promotion > 0
        and writes_before_raw_promotion > 0
    ):
        return "strongly"
    if (
        operations_before_raw_promotion > 0
        and fraction_operations_before_raw_promotion >= 0.25
        and reads_before_raw_promotion > 0
        and writes_before_raw_promotion > 0
    ):
        return "weakly"
    return "not_at_all"


def _mixed_note(
    baseline_name: str,
    pattern_label: str,
    target_operation_count: int,
    promotion_step: int,
    final_stayed_compressed: bool,
) -> str:
    if baseline_name == "ALWAYS_RAW":
        return "Always-RAW baseline has no compressed residency."
    if promotion_step == 0 and final_stayed_compressed:
        return (
            f"The `{baseline_name}` path stayed compressed through the full "
            f"`{pattern_label}` trace at `{target_operation_count}` operations."
        )
    if promotion_step > 0:
        return (
            f"The `{baseline_name}` path left compressed residency at operation "
            f"{promotion_step} in `{pattern_label}`."
        )
    return (
        f"The `{baseline_name}` path had no usable compressed residency on "
        f"`{pattern_label}`."
    )


def _build_update_summary(rows: list[UpdateProbeRow]) -> UpdateSummaryRow:
    ordered_rows = sorted(
        rows,
        key=lambda row: (row.bytes_touched_proxy, row.write_amplification_proxy, row.index_case, row.value_case),
    )
    best_row = ordered_rows[0]
    median_row = ordered_rows[len(ordered_rows) // 2]
    worst_row = ordered_rows[-1]
    return UpdateSummaryRow(
        probe_family_label=best_row.probe_family_label,
        format_name=best_row.format_name,
        operator=best_row.operator,
        case_count=len(rows),
        structural_direct_estimate_fraction=_fraction(rows, "structural_direct_estimate"),
        true_bounded_compressed_write_fraction=_fraction(rows, "true_bounded_compressed_write"),
        full_recompress_fraction=_fraction(rows, "required_full_recompress"),
        recompress_without_raw_promotion_fraction=_fraction(rows, "recompress_without_raw_promotion"),
        promotes_to_raw_fraction=_fraction(rows, "promotes_to_raw"),
        stayed_compressed_after_update_fraction=_fraction(rows, "stayed_compressed_after_update"),
        structural_match_fraction=_fraction(rows, "structural_matches_actual"),
        read_back_correct_fraction=_fraction(rows, "read_back_correct_vs_raw"),
        strong_fraction=round(sum(1 for row in rows if row.supports_original_ram_idea == "strongly") / len(rows), 3),
        weak_fraction=round(sum(1 for row in rows if row.supports_original_ram_idea == "weakly") / len(rows), 3),
        not_at_all_fraction=round(
            sum(1 for row in rows if row.supports_original_ram_idea == "not_at_all") / len(rows),
            3,
        ),
        best_case_label=f"{best_row.index_case}:{best_row.value_case}",
        best_bytes_touched_proxy=best_row.bytes_touched_proxy,
        best_write_amplification_proxy=best_row.write_amplification_proxy,
        median_case_label=f"{median_row.index_case}:{median_row.value_case}",
        median_bytes_touched_proxy=median_row.bytes_touched_proxy,
        median_write_amplification_proxy=median_row.write_amplification_proxy,
        worst_case_label=f"{worst_row.index_case}:{worst_row.value_case}",
        worst_bytes_touched_proxy=worst_row.bytes_touched_proxy,
        worst_write_amplification_proxy=worst_row.write_amplification_proxy,
        note=best_row.note,
    )


def _build_update_sequence_summary(rows: list[UpdateSequenceProbeRow]) -> UpdateSequenceSummaryRow:
    ordered_rows = sorted(
        rows,
        key=lambda row: (
            row.total_bytes_touched_proxy,
            row.total_write_amplification_proxy,
            row.sequence_label,
        ),
    )
    best_row = ordered_rows[0]
    worst_row = ordered_rows[-1]
    return UpdateSequenceSummaryRow(
        probe_family_label=best_row.probe_family_label,
        format_name=best_row.format_name,
        operator=best_row.operator,
        pattern_label=best_row.pattern_label,
        target_update_count=best_row.target_update_count,
        page_count=len(rows),
        average_executed_update_count=_average_field(rows, "executed_update_count"),
        structural_direct_estimate_fraction=_average_field(rows, "structural_direct_estimate_fraction"),
        true_bounded_compressed_write_fraction=_average_field(rows, "true_bounded_compressed_write_fraction"),
        full_recompress_fraction=_average_field(rows, "full_recompress_fraction"),
        raw_transition_fraction=_average_field(rows, "raw_transition_fraction"),
        raw_fallback_fraction=_average_field(rows, "raw_fallback_fraction"),
        stayed_compressed_after_step_fraction=_average_field(rows, "stayed_compressed_after_step_fraction"),
        final_survival_fraction=_fraction(rows, "final_stayed_compressed"),
        correct_fraction=_average_field(rows, "correct_fraction"),
        strong_fraction=round(
            sum(1 for row in rows if row.supports_original_ram_idea == "strongly") / len(rows),
            3,
        ),
        weak_fraction=round(
            sum(1 for row in rows if row.supports_original_ram_idea == "weakly") / len(rows),
            3,
        ),
        not_at_all_fraction=round(
            sum(1 for row in rows if row.supports_original_ram_idea == "not_at_all") / len(rows),
            3,
        ),
        earliest_collapse_step=min(
            (row.first_non_compressed_step for row in rows if row.first_non_compressed_step > 0),
            default=0,
        ),
        best_sequence_label=best_row.sequence_label,
        best_total_bytes_touched_proxy=best_row.total_bytes_touched_proxy,
        best_total_write_amplification_proxy=best_row.total_write_amplification_proxy,
        worst_sequence_label=worst_row.sequence_label,
        worst_total_bytes_touched_proxy=worst_row.total_bytes_touched_proxy,
        worst_total_write_amplification_proxy=worst_row.total_write_amplification_proxy,
        note=best_row.note,
    )


def _build_stability_frontier(rows: list[UpdateSequenceSummaryRow]) -> StabilityFrontierRow:
    ordered_rows = sorted(rows, key=lambda row: row.target_update_count)

    def _max_target(predicate) -> int:
        targets = [row.target_update_count for row in ordered_rows if predicate(row)]
        return max(targets, default=0)

    return StabilityFrontierRow(
        probe_family_label=ordered_rows[0].probe_family_label,
        format_name=ordered_rows[0].format_name,
        operator=ordered_rows[0].operator,
        pattern_label=ordered_rows[0].pattern_label,
        page_count=ordered_rows[0].page_count,
        max_updates_stayed_compressed=_max_target(
            lambda row: row.final_survival_fraction == 1.0
        ),
        max_updates_without_raw_promotion=_max_target(
            lambda row: row.final_survival_fraction == 1.0
            and row.raw_transition_fraction == 0.0
            and row.raw_fallback_fraction == 0.0
        ),
        max_updates_without_full_recompress_dominating=_max_target(
            lambda row: row.final_survival_fraction == 1.0
            and row.raw_transition_fraction == 0.0
            and row.raw_fallback_fraction == 0.0
            and row.full_recompress_fraction <= row.true_bounded_compressed_write_fraction
        ),
        note=ordered_rows[0].note,
    )


def _build_mixed_trace_summary(rows: list[MixedTraceProbeRow]) -> MixedTraceSummaryRow:
    promotion_steps = [row.promotion_step for row in rows if row.promotion_step > 0]
    average_operations_before = _average_field(rows, "operations_before_raw_promotion")
    average_reads_before = _average_field(rows, "reads_before_raw_promotion")
    average_writes_before = _average_field(rows, "writes_before_raw_promotion")
    average_fraction_before = _average_field(rows, "fraction_operations_before_raw_promotion")
    read_correct = _average_field(rows, "read_correct_fraction")
    write_correct = _average_field(rows, "write_correct_fraction")
    long_enough_fraction = round(
        sum(
            1
            for row in rows
            if _matters_for_capacity_relief(
                read_correct_fraction=row.read_correct_fraction,
                write_correct_fraction=row.write_correct_fraction,
                fraction_operations_before_raw_promotion=row.fraction_operations_before_raw_promotion,
                average_effective_compressed_lifetime_ops=row.operations_before_raw_promotion,
                average_compressed_writes_before_raw_promotion=row.writes_before_raw_promotion,
            )
        )
        / len(rows),
        3,
    )
    return MixedTraceSummaryRow(
        probe_family_label=rows[0].probe_family_label,
        format_name=rows[0].format_name,
        baseline_name=rows[0].baseline_name,
        pattern_label=rows[0].pattern_label,
        target_operation_count=rows[0].target_operation_count,
        page_count=len(rows),
        read_correct_fraction=read_correct,
        write_correct_fraction=write_correct,
        average_operations_before_raw_promotion=average_operations_before,
        average_reads_before_raw_promotion=average_reads_before,
        average_writes_before_raw_promotion=average_writes_before,
        fraction_operations_before_raw_promotion=average_fraction_before,
        final_survival_fraction=_fraction(rows, "final_stayed_compressed"),
        earliest_promotion_step=min(promotion_steps, default=0),
        average_promotion_step=round(sum(promotion_steps) / len(promotion_steps), 3) if promotion_steps else 0.0,
        average_cumulative_bytes_touched_proxy=_average_field(rows, "cumulative_bytes_touched_proxy"),
        average_cumulative_metadata_access_bytes_proxy=_average_field(rows, "cumulative_metadata_access_bytes_proxy"),
        average_cumulative_decode_work_proxy=_average_field(rows, "cumulative_decode_work_proxy"),
        average_cumulative_write_amplification_proxy=_average_field(
            rows,
            "cumulative_write_amplification_proxy",
        ),
        strong_fraction=round(
            sum(1 for row in rows if row.supports_original_ram_idea == "strongly") / len(rows),
            3,
        ),
        weak_fraction=round(
            sum(1 for row in rows if row.supports_original_ram_idea == "weakly") / len(rows),
            3,
        ),
        not_at_all_fraction=round(
            sum(1 for row in rows if row.supports_original_ram_idea == "not_at_all") / len(rows),
            3,
        ),
        long_enough_for_capacity_relief_fraction=long_enough_fraction,
        note=rows[0].note,
    )


def _build_residency_summary(rows: list[MixedTraceSummaryRow]) -> list[CompressedResidencySummaryRow]:
    grouped: defaultdict[tuple[str, str, str], list[MixedTraceSummaryRow]] = defaultdict(list)
    for row in rows:
        grouped[(row.probe_family_label, row.format_name, row.baseline_name)].append(row)

    residency_rows: list[CompressedResidencySummaryRow] = []
    for _, grouped_rows in sorted(grouped.items()):
        residency_rows.append(
            CompressedResidencySummaryRow(
                probe_family_label=grouped_rows[0].probe_family_label,
                format_name=grouped_rows[0].format_name,
                baseline_name=grouped_rows[0].baseline_name,
                trace_count=len(grouped_rows),
                average_fraction_operations_before_raw_promotion=_average_field(
                    grouped_rows,
                    "fraction_operations_before_raw_promotion",
                ),
                average_effective_compressed_lifetime_ops=_average_field(
                    grouped_rows,
                    "average_operations_before_raw_promotion",
                ),
                average_compressed_reads_before_raw_promotion=_average_field(
                    grouped_rows,
                    "average_reads_before_raw_promotion",
                ),
                average_compressed_writes_before_raw_promotion=_average_field(
                    grouped_rows,
                    "average_writes_before_raw_promotion",
                ),
                average_final_survival_fraction=_average_field(grouped_rows, "final_survival_fraction"),
                long_enough_for_capacity_relief_fraction=_average_field(
                    grouped_rows,
                    "long_enough_for_capacity_relief_fraction",
                ),
                useful_residency_rank=0,
                note=grouped_rows[0].note,
            )
        )

    ordered_rows = sorted(
        residency_rows,
        key=lambda row: (
            -row.long_enough_for_capacity_relief_fraction,
            -row.average_fraction_operations_before_raw_promotion,
            -row.average_effective_compressed_lifetime_ops,
            -row.average_compressed_writes_before_raw_promotion,
        ),
    )
    for rank, row in enumerate(ordered_rows, start=1):
        row.useful_residency_rank = rank
    return residency_rows


def _full_scan_reference(
    corpus_row: OperatorCorpusRow,
    format_name: str,
) -> tuple[bool, int, int]:
    if format_name == "BASE_DELTA":
        return (
            corpus_row.base_delta_possible,
            corpus_row.base_delta_stored_size,
            corpus_row.base_delta_read_latency_proxy,
        )
    return (
        corpus_row.fixed_size_line_possible,
        corpus_row.fixed_size_line_stored_size,
        corpus_row.fixed_size_line_read_latency_proxy,
    )


def _selective_note(operator: str, base_note: str) -> str:
    if base_note:
        return base_note
    if operator == "range_compare_count":
        return (
            "Exact count still requires an effective full compressed scan on current formats "
            "because no safe global early-stop metadata is encoded."
        )
    return ""


def _append_impossible_rows(
    *,
    probe_rows: list[OperatorProbeRow],
    manifest: dict[str, object],
    taxonomy_label: str,
    family_label: str,
    summary_row: dict[str, str],
    raw_execution,
    format_name: str,
    note: str,
) -> None:
    for tier in ("TIER_A", "TIER_B"):
        probe_rows.append(
            OperatorProbeRow(
                run_id=str(manifest["run_id"]),
                workload=str(manifest["workload"]),
                taxonomy_label=taxonomy_label,
                probe_family_label=family_label,
                page_id=summary_row["page_id"],
                sample_path=summary_row["sample_path"],
                format_name=format_name,
                tier=tier,
                operator=raw_execution.operator,
                query_spec=raw_execution.query_spec,
                possible=False,
                correct_vs_raw=False,
                bytes_touched_proxy=0,
                metadata_access_bytes_proxy=0,
                decode_work_proxy=0,
                read_latency_proxy=0,
                bytes_reduction_vs_raw=0.0,
                result_digest="",
                result_cardinality=0,
                result_value="",
                note=note,
            )
        )


def _append_selective_impossible_rows(
    *,
    selective_rows: list[SelectiveProbeRow],
    manifest: dict[str, object],
    taxonomy_label: str,
    family_label: str,
    summary_row: dict[str, str],
    format_name: str,
    cases: list[SelectiveCase],
    note: str,
) -> None:
    for case in cases:
        selective_rows.append(
            SelectiveProbeRow(
                run_id=str(manifest["run_id"]),
                workload=str(manifest["workload"]),
                taxonomy_label=taxonomy_label,
                probe_family_label=family_label,
                page_id=summary_row["page_id"],
                sample_path=summary_row["sample_path"],
                format_name=format_name,
                probe_mode=case.probe_mode,
                operator=case.operator,
                case_label=case.case_label,
                query_spec="",
                possible=False,
                correct_vs_raw=False,
                full_scan_bytes_touched_proxy=0,
                full_scan_read_latency_proxy=0,
                bytes_touched_proxy=0,
                metadata_access_bytes_proxy=0,
                decode_work_proxy=0,
                read_latency_proxy=0,
                bytes_reduction_vs_full_scan=0.0,
                result_digest="",
                result_cardinality=0,
                result_value="",
                note=note,
            )
        )


def _append_update_impossible_rows(
    *,
    update_rows: list[UpdateProbeRow],
    manifest: dict[str, object],
    taxonomy_label: str,
    family_label: str,
    summary_row: dict[str, str],
    format_name: str,
    cases: list[UpdateCase],
    note: str,
) -> None:
    for case in cases:
        update_rows.append(
            UpdateProbeRow(
                run_id=str(manifest["run_id"]),
                workload=str(manifest["workload"]),
                taxonomy_label=taxonomy_label,
                probe_family_label=family_label,
                page_id=summary_row["page_id"],
                sample_path=summary_row["sample_path"],
                format_name=format_name,
                operator=case.operator,
                index_case=case.index_case,
                value_case=case.value_case,
                query_spec="",
                structural_direct_estimate=False,
                actual_path="UNAVAILABLE",
                true_bounded_compressed_write=False,
                required_full_recompress=False,
                recompress_without_raw_promotion=False,
                promotes_to_raw=False,
                stayed_compressed_after_update=False,
                structural_matches_actual=False,
                bytes_touched_proxy=0,
                metadata_access_bytes_proxy=0,
                decode_work_proxy=0,
                write_amplification_proxy=0,
                read_back_correct_vs_raw=False,
                read_back_word_hex="",
                supports_original_ram_idea="not_at_all",
                note=note,
            )
        )


def _append_update_sequence_impossible_rows(
    *,
    sequence_rows: list[UpdateSequenceProbeRow],
    manifest: dict[str, object],
    taxonomy_label: str,
    family_label: str,
    summary_row: dict[str, str],
    format_name: str,
    operators: tuple[str, ...],
    sequence_cases: list[UpdateSequenceCase],
    note: str,
) -> None:
    for operator in operators:
        for sequence_case in sequence_cases:
            sequence_rows.append(
                UpdateSequenceProbeRow(
                    run_id=str(manifest["run_id"]),
                    workload=str(manifest["workload"]),
                    taxonomy_label=taxonomy_label,
                    probe_family_label=family_label,
                    page_id=summary_row["page_id"],
                    sample_path=summary_row["sample_path"],
                    format_name=format_name,
                    operator=operator,
                    pattern_label=sequence_case.pattern_label,
                    sequence_label=sequence_case.sequence_label,
                    target_update_count=sequence_case.target_update_count,
                    executed_update_count=0,
                    structural_direct_estimate_fraction=0.0,
                    true_bounded_compressed_write_fraction=0.0,
                    full_recompress_fraction=0.0,
                    raw_transition_fraction=0.0,
                    raw_fallback_fraction=0.0,
                    stayed_compressed_after_step_fraction=0.0,
                    final_stayed_compressed=False,
                    first_non_compressed_step=0,
                    total_bytes_touched_proxy=0,
                    total_metadata_access_bytes_proxy=0,
                    total_decode_work_proxy=0,
                    total_write_amplification_proxy=0,
                    correct_fraction=0.0,
                    final_correct_vs_raw=False,
                    supports_original_ram_idea="not_at_all",
                    note=note,
                )
            )


def _execute_selective_raw(page_bytes: bytes, case: SelectiveCase):
    if isinstance(case.query, EqualityFirstMatchQuery):
        return execute_raw_equality_first_match(page_bytes, case.query)
    if isinstance(case.query, RangeCompareCountQuery):
        return execute_raw_range_compare_count(page_bytes, case.query)
    return execute_raw_point_read_word(page_bytes, case.query)


def _execute_selective_format(format_name: str, page, case: SelectiveCase):
    if format_name == "BASE_DELTA":
        if isinstance(case.query, EqualityFirstMatchQuery):
            return execute_base_delta_equality_first_match(page, case.query)
        if isinstance(case.query, RangeCompareCountQuery):
            return execute_base_delta_range_compare_count(page, case.query)
        return execute_base_delta_point_read_word(page, case.query)
    if isinstance(case.query, EqualityFirstMatchQuery):
        return execute_fixed_size_line_equality_first_match(page, case.query)
    if isinstance(case.query, RangeCompareCountQuery):
        return execute_fixed_size_line_range_compare_count(page, case.query)
    return execute_fixed_size_line_point_read_word(page, case.query)


def _build_selective_summary(rows: list[SelectiveProbeRow]) -> SelectiveSummaryRow:
    ordered_rows = sorted(
        rows,
        key=lambda row: (row.bytes_touched_proxy, row.read_latency_proxy, row.case_label),
    )
    best_row = ordered_rows[0]
    median_row = ordered_rows[len(ordered_rows) // 2]
    worst_row = ordered_rows[-1]
    return SelectiveSummaryRow(
        probe_family_label=best_row.probe_family_label,
        format_name=best_row.format_name,
        operator=best_row.operator,
        probe_mode=best_row.probe_mode,
        case_count=len(rows),
        possible_fraction=_fraction(rows, "possible"),
        correct_fraction=_fraction(rows, "correct_vs_raw"),
        full_scan_bytes_touched_proxy=_average_field(rows, "full_scan_bytes_touched_proxy"),
        full_scan_read_latency_proxy=_average_field(rows, "full_scan_read_latency_proxy"),
        best_case_label=best_row.case_label,
        best_bytes_touched_proxy=best_row.bytes_touched_proxy,
        best_metadata_access_bytes_proxy=best_row.metadata_access_bytes_proxy,
        best_decode_work_proxy=best_row.decode_work_proxy,
        best_read_latency_proxy=best_row.read_latency_proxy,
        best_bytes_reduction_vs_full_scan=best_row.bytes_reduction_vs_full_scan,
        median_case_label=median_row.case_label,
        median_bytes_touched_proxy=median_row.bytes_touched_proxy,
        median_metadata_access_bytes_proxy=median_row.metadata_access_bytes_proxy,
        median_decode_work_proxy=median_row.decode_work_proxy,
        median_read_latency_proxy=median_row.read_latency_proxy,
        median_bytes_reduction_vs_full_scan=median_row.bytes_reduction_vs_full_scan,
        worst_case_label=worst_row.case_label,
        worst_bytes_touched_proxy=worst_row.bytes_touched_proxy,
        worst_metadata_access_bytes_proxy=worst_row.metadata_access_bytes_proxy,
        worst_decode_work_proxy=worst_row.decode_work_proxy,
        worst_read_latency_proxy=worst_row.read_latency_proxy,
        worst_bytes_reduction_vs_full_scan=worst_row.bytes_reduction_vs_full_scan,
        note=best_row.note,
    )


def _current_page_bytes(page) -> bytes:
    return page.decompress()


def _run_mixed_trace_raw_baseline(
    *,
    sample_bytes: bytes,
    case: MixedTraceCase,
) -> tuple[MixedTraceProbeRow, list[tuple[object, str, bytes]]]:
    raw_page = RawFormat().compress(sample_bytes)
    canonical_steps: list[tuple[object, str, bytes]] = []
    read_total = 0
    read_correct = 0
    write_total = 0
    write_correct = 0
    total_bytes = 0
    total_metadata = 0
    total_decode = 0
    total_write_amp = 0

    for step in case.steps:
        current_bytes = raw_page.decompress()
        query = _build_mixed_query(words_from_page(current_bytes), step)
        if step.operator in READ_OPERATOR_NAMES:
            execution = _execute_mixed_raw_read(current_bytes, query)
            canonical_steps.append((query, execution.result_digest, current_bytes))
            read_total += 1
            read_correct += 1
            total_bytes += execution.bytes_touched_proxy
            total_metadata += execution.metadata_access_bytes_proxy
            total_decode += execution.decode_work_proxy
        else:
            preview, execution, _ = execute_raw_actual_update(raw_page, query)
            canonical_steps.append((query, execution.result_digest, preview.updated_page_bytes))
            write_total += 1
            write_correct += 1
            total_bytes += execution.bytes_touched_proxy
            total_metadata += execution.metadata_access_bytes_proxy
            total_decode += execution.decode_work_proxy
            total_write_amp += execution.write_amplification_proxy

    row = MixedTraceProbeRow(
        run_id="",
        workload="",
        taxonomy_label="",
        probe_family_label="",
        page_id="",
        sample_path="",
        format_name="RAW",
        baseline_name="ALWAYS_RAW",
        pattern_label=case.pattern_label,
        trace_label=case.trace_label,
        target_operation_count=case.target_operation_count,
        executed_operation_count=case.target_operation_count,
        read_correct_fraction=1.0 if read_total else 1.0,
        write_correct_fraction=1.0 if write_total else 1.0,
        operations_before_raw_promotion=0,
        reads_before_raw_promotion=0,
        writes_before_raw_promotion=0,
        fraction_operations_before_raw_promotion=0.0,
        final_stayed_compressed=False,
        promotion_step=0,
        cumulative_bytes_touched_proxy=total_bytes,
        cumulative_metadata_access_bytes_proxy=total_metadata,
        cumulative_decode_work_proxy=total_decode,
        cumulative_write_amplification_proxy=total_write_amp,
        supports_original_ram_idea="not_at_all",
        note="Always-RAW baseline has no compressed residency.",
    )
    return row, canonical_steps


def _run_mixed_trace_baseline(
    *,
    format_name: str,
    baseline_name: str,
    compressed_page,
    sample_bytes: bytes,
    canonical_steps: list[tuple[object, str, bytes]],
    case: MixedTraceCase,
) -> MixedTraceProbeRow:
    if compressed_page is None:
        page = RawFormat().compress(sample_bytes)
        raw_mode = True
    else:
        page = compressed_page
        raw_mode = False

    read_total = 0
    read_correct = 0
    write_total = 0
    write_correct = 0
    operations_before_promotion = 0
    reads_before_promotion = 0
    writes_before_promotion = 0
    promotion_step = 0
    total_bytes = 0
    total_metadata = 0
    total_decode = 0
    total_write_amp = 0

    for step_number, (query, truth_digest, truth_page_bytes_after_step) in enumerate(canonical_steps, start=1):
        is_read = not isinstance(query, (PointWriteWordQuery, PointIncrementWordQuery, CompareAndSwapWordQuery))
        if is_read:
            read_total += 1
        else:
            write_total += 1

        was_compressed = not raw_mode
        step_counts_toward_compressed = False

        if raw_mode:
            if is_read:
                execution = _execute_mixed_raw_read(_current_page_bytes(page), query)
                correct = execution.result_digest == truth_digest
                if correct:
                    read_correct += 1
            else:
                preview, execution, _ = execute_raw_actual_update(page, query)
                correct = execution.result_digest == truth_digest and preview.updated_page_bytes == truth_page_bytes_after_step
                if correct:
                    write_correct += 1
                total_write_amp += execution.write_amplification_proxy
            total_bytes += execution.bytes_touched_proxy
            total_metadata += execution.metadata_access_bytes_proxy
            total_decode += execution.decode_work_proxy
            continue

        if is_read:
            execution = _execute_mixed_format_read(format_name, page, query)
            correct = execution.result_digest == truth_digest
            if correct:
                read_correct += 1
            total_bytes += execution.bytes_touched_proxy
            total_metadata += execution.metadata_access_bytes_proxy
            total_decode += execution.decode_work_proxy
            step_counts_toward_compressed = True
        else:
            current_bytes = _current_page_bytes(page)
            preview = preview_update(current_bytes, query)
            if baseline_name == "PROMOTE_ON_INVALIDATE":
                if format_name == "BASE_DELTA":
                    direct_possible = execute_base_delta_direct_update(page, query, preview) is not None
                else:
                    direct_possible = execute_fixed_size_line_direct_update(page, query, preview) is not None
                if direct_possible:
                    if format_name == "BASE_DELTA":
                        actual_preview, execution, _ = execute_base_delta_actual_update(page, query)
                    else:
                        actual_preview, execution, _ = execute_fixed_size_line_actual_update(page, query)
                    correct = (
                        execution.result_digest == truth_digest
                        and actual_preview.updated_page_bytes == truth_page_bytes_after_step
                    )
                    if correct:
                        write_correct += 1
                    total_bytes += execution.bytes_touched_proxy
                    total_metadata += execution.metadata_access_bytes_proxy
                    total_decode += execution.decode_work_proxy
                    total_write_amp += execution.write_amplification_proxy
                    step_counts_toward_compressed = True
                else:
                    compressed_bytes = current_bytes
                    compressed_stored_size = _compressed_stored_size(page)
                    compressed_metadata = _compressed_metadata_bytes(format_name, page)
                    raw_page = RawFormat().compress(compressed_bytes)
                    raw_preview, raw_execution, _ = execute_raw_actual_update(raw_page, query)
                    correct = (
                        raw_execution.result_digest == truth_digest
                        and raw_preview.updated_page_bytes == truth_page_bytes_after_step
                    )
                    if correct:
                        write_correct += 1
                    total_bytes += compressed_stored_size + raw_execution.bytes_touched_proxy
                    total_metadata += compressed_metadata
                    total_decode += len(words_from_page(compressed_bytes))
                    total_write_amp += len(compressed_bytes)
                    page = raw_page
                    raw_mode = True
                    if promotion_step == 0:
                        promotion_step = step_number
            else:
                if format_name == "BASE_DELTA":
                    actual_preview, execution, path = execute_base_delta_actual_update(page, query)
                else:
                    actual_preview, execution, path = execute_fixed_size_line_actual_update(page, query)
                correct = (
                    execution.result_digest == truth_digest
                    and actual_preview.updated_page_bytes == truth_page_bytes_after_step
                )
                if correct:
                    write_correct += 1
                total_bytes += execution.bytes_touched_proxy
                total_metadata += execution.metadata_access_bytes_proxy
                total_decode += execution.decode_work_proxy
                total_write_amp += execution.write_amplification_proxy
                if path in {"DIRECT_COMPRESSED", "FULL_RECOMPRESS"} and not page.is_promoted:
                    step_counts_toward_compressed = True
                if path == "PROMOTE_RAW" or page.is_promoted:
                    page = RawFormat().compress(_current_page_bytes(page))
                    raw_mode = True
                    if promotion_step == 0:
                        promotion_step = step_number

        if was_compressed and step_counts_toward_compressed and promotion_step == 0:
            operations_before_promotion += 1
            if is_read:
                reads_before_promotion += 1
            else:
                writes_before_promotion += 1

    final_stayed_compressed = not raw_mode
    read_correct_fraction = round(read_correct / read_total, 3) if read_total else 1.0
    write_correct_fraction = round(write_correct / write_total, 3) if write_total else 1.0
    fraction_before = round(operations_before_promotion / case.target_operation_count, 3)
    support_label = _mixed_support_label(
        read_correct_fraction=read_correct_fraction,
        write_correct_fraction=write_correct_fraction,
        fraction_operations_before_raw_promotion=fraction_before,
        operations_before_raw_promotion=operations_before_promotion,
        reads_before_raw_promotion=reads_before_promotion,
        writes_before_raw_promotion=writes_before_promotion,
        target_operation_count=case.target_operation_count,
        final_stayed_compressed=final_stayed_compressed,
    )
    return MixedTraceProbeRow(
        run_id="",
        workload="",
        taxonomy_label="",
        probe_family_label="",
        page_id="",
        sample_path="",
        format_name=format_name,
        baseline_name=baseline_name,
        pattern_label=case.pattern_label,
        trace_label=case.trace_label,
        target_operation_count=case.target_operation_count,
        executed_operation_count=case.target_operation_count,
        read_correct_fraction=read_correct_fraction,
        write_correct_fraction=write_correct_fraction,
        operations_before_raw_promotion=operations_before_promotion,
        reads_before_raw_promotion=reads_before_promotion,
        writes_before_raw_promotion=writes_before_promotion,
        fraction_operations_before_raw_promotion=fraction_before,
        final_stayed_compressed=final_stayed_compressed,
        promotion_step=promotion_step,
        cumulative_bytes_touched_proxy=total_bytes,
        cumulative_metadata_access_bytes_proxy=total_metadata,
        cumulative_decode_work_proxy=total_decode,
        cumulative_write_amplification_proxy=total_write_amp,
        supports_original_ram_idea=support_label,
        note=_mixed_note(
            baseline_name,
            case.pattern_label,
            case.target_operation_count,
            promotion_step,
            final_stayed_compressed,
        ),
    )


def probe_trace_runs(
    runs: list[str | Path],
) -> tuple[
    list[OperatorCorpusRow],
    list[OperatorProbeRow],
    list[OperatorSummaryRow],
    list[OperatorComparisonRow],
    list[SelectiveProbeRow],
    list[SelectiveSummaryRow],
    list[UpdateProbeRow],
    list[UpdateSummaryRow],
    list[UpdateSequenceProbeRow],
    list[UpdateSequenceSummaryRow],
    list[StabilityFrontierRow],
    list[MixedTraceProbeRow],
    list[MixedTraceSummaryRow],
    list[CompressedResidencySummaryRow],
]:
    corpus_rows: list[OperatorCorpusRow] = []
    probe_rows: list[OperatorProbeRow] = []
    selective_rows: list[SelectiveProbeRow] = []
    update_rows: list[UpdateProbeRow] = []
    update_sequence_rows: list[UpdateSequenceProbeRow] = []
    mixed_trace_rows: list[MixedTraceProbeRow] = []

    for run_path in list_run_paths(runs):
        manifest = load_manifest(run_path)
        workload = str(manifest["workload"])
        summary_rows = read_csv(run_path / "page_summaries.csv")
        for summary_row in summary_rows:
            sample_path = run_path / summary_row["sample_path"]
            sample_bytes = sample_path.read_bytes()
            taxonomy_label = classify_from_summary_row(summary_row, sample_bytes)
            family_label = probe_family_label(workload, taxonomy_label)
            if family_label not in TARGET_PROBE_FAMILIES:
                continue

            queries = build_default_queries(sample_bytes)
            selective_cases = build_selective_cases(sample_bytes)
            update_cases = build_update_cases(sample_bytes)
            update_sequence_cases = build_update_sequence_cases(sample_bytes)
            mixed_trace_cases = build_mixed_trace_cases(sample_bytes)
            equality_target, range_lower, range_upper = _query_hex_strings(queries)
            selective_threshold = next(
                case.query.threshold
                for case in selective_cases
                if isinstance(case.query, RangeCompareCountQuery)
            )
            selective_random_index = next(
                case.query.logical_index
                for case in selective_cases
                if case.case_label == "pseudorandom_word_137"
            )

            base_delta_page, base_delta_note = build_base_delta_probe_page(sample_bytes)
            fixed_size_line_page, fixed_size_line_note = build_fixed_size_line_probe_page(sample_bytes)
            word_count = len(words_from_page(sample_bytes))

            if base_delta_page is not None:
                base_delta_stats = base_delta_page.stats()
                base_delta_stored_size = base_delta_stats.stored_size
                base_delta_ratio = round(base_delta_stats.compression_ratio, 3)
                base_delta_latency = read_latency_proxy(base_delta_stored_size, 0)
            else:
                base_delta_stored_size = len(sample_bytes)
                base_delta_ratio = 1.0
                base_delta_latency = read_latency_proxy(len(sample_bytes), 0)

            if fixed_size_line_page is not None:
                fixed_size_line_stats = fixed_size_line_page.stats()
                fixed_size_line_stored_size = fixed_size_line_stats.stored_size
                fixed_size_line_ratio = round(fixed_size_line_stats.compression_ratio, 3)
                fixed_size_line_latency = read_latency_proxy(fixed_size_line_stored_size, 0)
            else:
                fixed_size_line_stored_size = len(sample_bytes)
                fixed_size_line_ratio = 1.0
                fixed_size_line_latency = read_latency_proxy(len(sample_bytes), 0)

            corpus_row = OperatorCorpusRow(
                run_id=str(manifest["run_id"]),
                workload=workload,
                taxonomy_label=taxonomy_label,
                probe_family_label=family_label,
                page_id=summary_row["page_id"],
                sample_path=summary_row["sample_path"],
                original_size=len(sample_bytes),
                word_count=word_count,
                base_delta_possible=base_delta_page is not None,
                base_delta_stored_size=base_delta_stored_size,
                base_delta_compression_ratio=base_delta_ratio,
                base_delta_read_latency_proxy=base_delta_latency,
                fixed_size_line_possible=fixed_size_line_page is not None,
                fixed_size_line_stored_size=fixed_size_line_stored_size,
                fixed_size_line_compression_ratio=fixed_size_line_ratio,
                fixed_size_line_read_latency_proxy=fixed_size_line_latency,
                equality_target=equality_target,
                range_lower=range_lower,
                range_upper=range_upper,
                selective_range_threshold=f"0x{selective_threshold:016x}",
                selective_point_random_index=selective_random_index,
            )
            corpus_rows.append(corpus_row)

            for query in queries:
                raw_execution = execute_raw_full(sample_bytes, query)
                probe_rows.append(
                    OperatorProbeRow(
                        run_id=str(manifest["run_id"]),
                        workload=workload,
                        taxonomy_label=taxonomy_label,
                        probe_family_label=family_label,
                        page_id=summary_row["page_id"],
                        sample_path=summary_row["sample_path"],
                        format_name="RAW",
                        tier="RAW_FULL",
                        operator=raw_execution.operator,
                        query_spec=raw_execution.query_spec,
                        possible=True,
                        correct_vs_raw=True,
                        bytes_touched_proxy=raw_execution.bytes_touched_proxy,
                        metadata_access_bytes_proxy=raw_execution.metadata_access_bytes_proxy,
                        decode_work_proxy=raw_execution.decode_work_proxy,
                        read_latency_proxy=raw_execution.read_latency_proxy,
                        bytes_reduction_vs_raw=0.0,
                        result_digest=raw_execution.result_digest,
                        result_cardinality=raw_execution.result_cardinality,
                        result_value=raw_execution.result_value,
                        note="Full-page RAW materialization ground truth",
                    )
                )

                if base_delta_page is None:
                    _append_impossible_rows(
                        probe_rows=probe_rows,
                        manifest=manifest,
                        taxonomy_label=taxonomy_label,
                        family_label=family_label,
                        summary_row=summary_row,
                        raw_execution=raw_execution,
                        format_name="BASE_DELTA",
                        note=_format_note(base_delta_note),
                    )
                else:
                    for tier, execution in {
                        "TIER_A": execute_base_delta_tier_a(base_delta_page, query),
                        "TIER_B": execute_base_delta_tier_b(base_delta_page, query),
                    }.items():
                        probe_rows.append(
                            OperatorProbeRow(
                                run_id=str(manifest["run_id"]),
                                workload=workload,
                                taxonomy_label=taxonomy_label,
                                probe_family_label=family_label,
                                page_id=summary_row["page_id"],
                                sample_path=summary_row["sample_path"],
                                format_name="BASE_DELTA",
                                tier=tier,
                                operator=execution.operator,
                                query_spec=execution.query_spec,
                                possible=True,
                                correct_vs_raw=execution.result_digest == raw_execution.result_digest,
                                bytes_touched_proxy=execution.bytes_touched_proxy,
                                metadata_access_bytes_proxy=execution.metadata_access_bytes_proxy,
                                decode_work_proxy=execution.decode_work_proxy,
                                read_latency_proxy=execution.read_latency_proxy,
                                bytes_reduction_vs_raw=round(
                                    1.0 - (execution.bytes_touched_proxy / raw_execution.bytes_touched_proxy),
                                    3,
                                ),
                                result_digest=execution.result_digest,
                                result_cardinality=execution.result_cardinality,
                                result_value=execution.result_value,
                                note="",
                            )
                        )

                if fixed_size_line_page is None:
                    _append_impossible_rows(
                        probe_rows=probe_rows,
                        manifest=manifest,
                        taxonomy_label=taxonomy_label,
                        family_label=family_label,
                        summary_row=summary_row,
                        raw_execution=raw_execution,
                        format_name="FIXED_SIZE_LINE",
                        note=_format_note(fixed_size_line_note),
                    )
                else:
                    for tier, execution in {
                        "TIER_A": execute_fixed_size_line_tier_a(fixed_size_line_page, query),
                        "TIER_B": execute_fixed_size_line_tier_b(fixed_size_line_page, query),
                    }.items():
                        probe_rows.append(
                            OperatorProbeRow(
                                run_id=str(manifest["run_id"]),
                                workload=workload,
                                taxonomy_label=taxonomy_label,
                                probe_family_label=family_label,
                                page_id=summary_row["page_id"],
                                sample_path=summary_row["sample_path"],
                                format_name="FIXED_SIZE_LINE",
                                tier=tier,
                                operator=execution.operator,
                                query_spec=execution.query_spec,
                                possible=True,
                                correct_vs_raw=execution.result_digest == raw_execution.result_digest,
                                bytes_touched_proxy=execution.bytes_touched_proxy,
                                metadata_access_bytes_proxy=execution.metadata_access_bytes_proxy,
                                decode_work_proxy=execution.decode_work_proxy,
                                read_latency_proxy=execution.read_latency_proxy,
                                bytes_reduction_vs_raw=round(
                                    1.0 - (execution.bytes_touched_proxy / raw_execution.bytes_touched_proxy),
                                    3,
                                ),
                                result_digest=execution.result_digest,
                                result_cardinality=execution.result_cardinality,
                                result_value=execution.result_value,
                                note="",
                            )
                        )

            for format_name, page, base_note in (
                ("BASE_DELTA", base_delta_page, base_delta_note),
                ("FIXED_SIZE_LINE", fixed_size_line_page, fixed_size_line_note),
            ):
                possible, full_scan_bytes, full_scan_latency = _full_scan_reference(corpus_row, format_name)
                if not possible or page is None:
                    _append_selective_impossible_rows(
                        selective_rows=selective_rows,
                        manifest=manifest,
                        taxonomy_label=taxonomy_label,
                        family_label=family_label,
                        summary_row=summary_row,
                        format_name=format_name,
                        cases=selective_cases,
                        note=_format_note(base_note),
                    )
                    continue
                for case in selective_cases:
                    raw_execution = _execute_selective_raw(sample_bytes, case)
                    execution = _execute_selective_format(format_name, page, case)
                    selective_rows.append(
                        SelectiveProbeRow(
                            run_id=str(manifest["run_id"]),
                            workload=workload,
                            taxonomy_label=taxonomy_label,
                            probe_family_label=family_label,
                            page_id=summary_row["page_id"],
                            sample_path=summary_row["sample_path"],
                            format_name=format_name,
                            probe_mode=case.probe_mode,
                            operator=case.operator,
                            case_label=case.case_label,
                            query_spec=execution.query_spec,
                            possible=True,
                            correct_vs_raw=execution.result_digest == raw_execution.result_digest,
                            full_scan_bytes_touched_proxy=full_scan_bytes,
                            full_scan_read_latency_proxy=full_scan_latency,
                            bytes_touched_proxy=execution.bytes_touched_proxy,
                            metadata_access_bytes_proxy=execution.metadata_access_bytes_proxy,
                            decode_work_proxy=execution.decode_work_proxy,
                            read_latency_proxy=execution.read_latency_proxy,
                            bytes_reduction_vs_full_scan=round(
                                1.0 - (execution.bytes_touched_proxy / full_scan_bytes),
                                3,
                            ),
                            result_digest=execution.result_digest,
                            result_cardinality=execution.result_cardinality,
                            result_value=execution.result_value,
                            note=_selective_note(case.operator, base_note),
                        )
                    )

            for format_name, page, base_note in (
                ("BASE_DELTA", base_delta_page, base_delta_note),
                ("FIXED_SIZE_LINE", fixed_size_line_page, fixed_size_line_note),
            ):
                if page is None:
                    _append_update_impossible_rows(
                        update_rows=update_rows,
                        manifest=manifest,
                        taxonomy_label=taxonomy_label,
                        family_label=family_label,
                        summary_row=summary_row,
                        format_name=format_name,
                        cases=update_cases,
                        note=_format_note(base_note),
                    )
                    _append_update_sequence_impossible_rows(
                        sequence_rows=update_sequence_rows,
                        manifest=manifest,
                        taxonomy_label=taxonomy_label,
                        family_label=family_label,
                        summary_row=summary_row,
                        format_name=format_name,
                        operators=("point_write_word", "point_increment_word", "compare_and_swap_word"),
                        sequence_cases=update_sequence_cases,
                        note=_format_note(base_note),
                    )
                    continue

                for case in update_cases:
                    raw_execution = execute_raw_update(sample_bytes, case.query)

                    if format_name == "BASE_DELTA":
                        rewrite_page = build_base_delta_probe_page(sample_bytes)[0]
                        preview = preview_update(sample_bytes, case.query)
                        structural_estimate = execute_base_delta_direct_update(rewrite_page, case.query, preview) is not None
                        actual_preview, actual_execution, actual_path = execute_base_delta_actual_update(
                            rewrite_page,
                            case.query,
                        )
                    else:
                        rewrite_page = build_fixed_size_line_probe_page(sample_bytes)[0]
                        preview = preview_update(sample_bytes, case.query)
                        structural_estimate = execute_fixed_size_line_direct_update(rewrite_page, case.query, preview) is not None
                        actual_preview, actual_execution, actual_path = execute_fixed_size_line_actual_update(
                            rewrite_page,
                            case.query,
                        )

                    final_bytes = rewrite_page.decompress()
                    true_bounded_compressed_write = actual_path == "DIRECT_COMPRESSED"
                    required_full_recompress = actual_path == "FULL_RECOMPRESS"
                    promotes_to_raw = actual_path == "PROMOTE_RAW"
                    stayed_compressed_after_update = not rewrite_page.is_promoted
                    recompress_without_raw_promotion = (
                        stayed_compressed_after_update and not true_bounded_compressed_write
                    )
                    structural_matches_actual = structural_estimate == true_bounded_compressed_write
                    correct_vs_raw = actual_execution.result_digest == raw_execution.result_digest
                    if final_bytes != actual_preview.updated_page_bytes:
                        correct_vs_raw = False

                    supports_original_ram_idea = _support_label(
                        true_bounded_compressed_write=true_bounded_compressed_write,
                        recompress_without_raw_promotion=recompress_without_raw_promotion,
                        promotes_to_raw=promotes_to_raw,
                        read_back_correct_vs_raw=correct_vs_raw,
                        stayed_compressed_after_update=stayed_compressed_after_update,
                        bytes_touched_proxy=actual_execution.bytes_touched_proxy,
                        write_amplification_proxy=actual_execution.write_amplification_proxy,
                    )
                    update_rows.append(
                        UpdateProbeRow(
                            run_id=str(manifest["run_id"]),
                            workload=workload,
                            taxonomy_label=taxonomy_label,
                            probe_family_label=family_label,
                            page_id=summary_row["page_id"],
                            sample_path=summary_row["sample_path"],
                            format_name=format_name,
                            operator=case.operator,
                            index_case=case.index_case,
                            value_case=case.value_case,
                            query_spec=actual_execution.query_spec,
                            structural_direct_estimate=structural_estimate,
                            actual_path=actual_path,
                            true_bounded_compressed_write=true_bounded_compressed_write,
                            required_full_recompress=required_full_recompress,
                            recompress_without_raw_promotion=recompress_without_raw_promotion,
                            promotes_to_raw=promotes_to_raw,
                            stayed_compressed_after_update=stayed_compressed_after_update,
                            structural_matches_actual=structural_matches_actual,
                            bytes_touched_proxy=actual_execution.bytes_touched_proxy,
                            metadata_access_bytes_proxy=actual_execution.metadata_access_bytes_proxy,
                            decode_work_proxy=actual_execution.decode_work_proxy,
                            write_amplification_proxy=actual_execution.write_amplification_proxy,
                            read_back_correct_vs_raw=correct_vs_raw,
                            read_back_word_hex=f"0x{actual_preview.read_back_word:016x}",
                            supports_original_ram_idea=supports_original_ram_idea,
                            note=_update_note(actual_path, structural_estimate, actual_preview, base_note),
                        )
                    )

                for operator in ("point_write_word", "point_increment_word", "compare_and_swap_word"):
                    for sequence_case in update_sequence_cases:
                        raw_page = RawFormat().compress(sample_bytes)
                        if format_name == "BASE_DELTA":
                            sequence_page = build_base_delta_probe_page(sample_bytes)[0]
                        else:
                            sequence_page = build_fixed_size_line_probe_page(sample_bytes)[0]

                        structural_direct_steps = 0
                        true_bounded_steps = 0
                        full_recompress_steps = 0
                        raw_transition_steps = 0
                        raw_fallback_steps = 0
                        stayed_compressed_steps = 0
                        correct_steps = 0
                        first_non_compressed_step = 0
                        executed_steps = 0
                        total_bytes_touched = 0
                        total_metadata_bytes = 0
                        total_decode_work = 0
                        total_write_amplification = 0

                        for step_number, step in enumerate(sequence_case.steps, start=1):
                            current_bytes = sequence_page.decompress()
                            current_words = words_from_page(current_bytes)
                            query = build_update_query(
                                current_words,
                                operator=operator,
                                logical_index=step.logical_index,
                                value_case=step.value_case,
                            )
                            if format_name == "BASE_DELTA":
                                if sequence_page.is_promoted:
                                    structural_estimate = False
                                else:
                                    structural_estimate = (
                                        execute_base_delta_direct_update(
                                            sequence_page,
                                            query,
                                            preview_update(current_bytes, query),
                                        )
                                        is not None
                                    )
                                actual_preview, actual_execution, actual_path = execute_base_delta_actual_update(
                                    sequence_page,
                                    query,
                                )
                            else:
                                if sequence_page.is_promoted:
                                    structural_estimate = False
                                else:
                                    structural_estimate = (
                                        execute_fixed_size_line_direct_update(
                                            sequence_page,
                                            query,
                                            preview_update(current_bytes, query),
                                        )
                                        is not None
                                    )
                                actual_preview, actual_execution, actual_path = execute_fixed_size_line_actual_update(
                                    sequence_page,
                                    query,
                                )

                            _, raw_execution, _ = execute_raw_actual_update(raw_page, query)
                            final_bytes = sequence_page.decompress()
                            raw_bytes = raw_page.decompress()
                            correct_step = (
                                actual_execution.result_digest == raw_execution.result_digest
                                and final_bytes == actual_preview.updated_page_bytes
                                and final_bytes == raw_bytes
                            )

                            structural_direct_steps += 1 if structural_estimate else 0
                            true_bounded_steps += 1 if actual_path == "DIRECT_COMPRESSED" else 0
                            full_recompress_steps += 1 if actual_path == "FULL_RECOMPRESS" else 0
                            raw_transition_steps += 1 if actual_path == "PROMOTE_RAW" else 0
                            raw_fallback_steps += 1 if actual_path == "RAW_FALLBACK" else 0
                            if not sequence_page.is_promoted:
                                stayed_compressed_steps += 1
                            elif first_non_compressed_step == 0:
                                first_non_compressed_step = step_number
                            executed_steps = step_number
                            correct_steps += 1 if correct_step else 0
                            total_bytes_touched += actual_execution.bytes_touched_proxy
                            total_metadata_bytes += actual_execution.metadata_access_bytes_proxy
                            total_decode_work += actual_execution.decode_work_proxy
                            total_write_amplification += actual_execution.write_amplification_proxy
                            if sequence_page.is_promoted:
                                break

                        executed_steps = max(executed_steps, 0)
                        denominator = max(executed_steps, 1)
                        structural_fraction = round(structural_direct_steps / denominator, 3)
                        true_bounded_fraction = round(true_bounded_steps / denominator, 3)
                        full_recompress_fraction = round(full_recompress_steps / denominator, 3)
                        raw_transition_fraction = round(raw_transition_steps / denominator, 3)
                        raw_fallback_fraction = round(raw_fallback_steps / denominator, 3)
                        stayed_fraction = round(stayed_compressed_steps / denominator, 3)
                        correct_fraction = round(correct_steps / denominator, 3)
                        final_stayed_compressed = not sequence_page.is_promoted
                        final_correct_vs_raw = sequence_page.decompress() == raw_page.decompress()
                        sequence_support = _sequence_support_label(
                            correct_fraction=correct_fraction,
                            true_bounded_fraction=true_bounded_fraction,
                            full_recompress_fraction=full_recompress_fraction,
                            raw_transition_fraction=raw_transition_fraction,
                            raw_fallback_fraction=raw_fallback_fraction,
                            final_stayed_compressed=final_stayed_compressed,
                        )
                        update_sequence_rows.append(
                            UpdateSequenceProbeRow(
                                run_id=str(manifest["run_id"]),
                                workload=workload,
                                taxonomy_label=taxonomy_label,
                                probe_family_label=family_label,
                                page_id=summary_row["page_id"],
                                sample_path=summary_row["sample_path"],
                                format_name=format_name,
                                operator=operator,
                                pattern_label=sequence_case.pattern_label,
                                sequence_label=sequence_case.sequence_label,
                                target_update_count=sequence_case.target_update_count,
                                executed_update_count=executed_steps,
                                structural_direct_estimate_fraction=structural_fraction,
                                true_bounded_compressed_write_fraction=true_bounded_fraction,
                                full_recompress_fraction=full_recompress_fraction,
                                raw_transition_fraction=raw_transition_fraction,
                                raw_fallback_fraction=raw_fallback_fraction,
                                stayed_compressed_after_step_fraction=stayed_fraction,
                                final_stayed_compressed=final_stayed_compressed,
                                first_non_compressed_step=first_non_compressed_step,
                                total_bytes_touched_proxy=total_bytes_touched,
                                total_metadata_access_bytes_proxy=total_metadata_bytes,
                                total_decode_work_proxy=total_decode_work,
                                total_write_amplification_proxy=total_write_amplification,
                                correct_fraction=correct_fraction,
                                final_correct_vs_raw=final_correct_vs_raw,
                                supports_original_ram_idea=sequence_support,
                                note=_sequence_note(
                                    sequence_case.pattern_label,
                                    sequence_case.target_update_count,
                                    executed_steps,
                                    first_non_compressed_step,
                                    final_stayed_compressed,
                                ),
                            )
                        )

            for mixed_case in mixed_trace_cases:
                raw_baseline_row, canonical_steps = _run_mixed_trace_raw_baseline(
                    sample_bytes=sample_bytes,
                    case=mixed_case,
                )
                mixed_trace_rows.append(
                    MixedTraceProbeRow(
                        run_id=str(manifest["run_id"]),
                        workload=workload,
                        taxonomy_label=taxonomy_label,
                        probe_family_label=family_label,
                        page_id=summary_row["page_id"],
                        sample_path=summary_row["sample_path"],
                        format_name=raw_baseline_row.format_name,
                        baseline_name=raw_baseline_row.baseline_name,
                        pattern_label=raw_baseline_row.pattern_label,
                        trace_label=raw_baseline_row.trace_label,
                        target_operation_count=raw_baseline_row.target_operation_count,
                        executed_operation_count=raw_baseline_row.executed_operation_count,
                        read_correct_fraction=raw_baseline_row.read_correct_fraction,
                        write_correct_fraction=raw_baseline_row.write_correct_fraction,
                        operations_before_raw_promotion=raw_baseline_row.operations_before_raw_promotion,
                        reads_before_raw_promotion=raw_baseline_row.reads_before_raw_promotion,
                        writes_before_raw_promotion=raw_baseline_row.writes_before_raw_promotion,
                        fraction_operations_before_raw_promotion=raw_baseline_row.fraction_operations_before_raw_promotion,
                        final_stayed_compressed=raw_baseline_row.final_stayed_compressed,
                        promotion_step=raw_baseline_row.promotion_step,
                        cumulative_bytes_touched_proxy=raw_baseline_row.cumulative_bytes_touched_proxy,
                        cumulative_metadata_access_bytes_proxy=raw_baseline_row.cumulative_metadata_access_bytes_proxy,
                        cumulative_decode_work_proxy=raw_baseline_row.cumulative_decode_work_proxy,
                        cumulative_write_amplification_proxy=raw_baseline_row.cumulative_write_amplification_proxy,
                        supports_original_ram_idea=raw_baseline_row.supports_original_ram_idea,
                        note=raw_baseline_row.note,
                    )
                )

                for format_name in ("BASE_DELTA", "FIXED_SIZE_LINE"):
                    for baseline_name in ("PROMOTE_ON_INVALIDATE", "CURRENT_ADAPTIVE"):
                        if format_name == "BASE_DELTA":
                            baseline_page = build_base_delta_probe_page(sample_bytes)[0]
                        else:
                            baseline_page = build_fixed_size_line_probe_page(sample_bytes)[0]
                        baseline_row = _run_mixed_trace_baseline(
                            format_name=format_name,
                            baseline_name=baseline_name,
                            compressed_page=baseline_page,
                            sample_bytes=sample_bytes,
                            canonical_steps=canonical_steps,
                            case=mixed_case,
                        )
                        mixed_trace_rows.append(
                            MixedTraceProbeRow(
                                run_id=str(manifest["run_id"]),
                                workload=workload,
                                taxonomy_label=taxonomy_label,
                                probe_family_label=family_label,
                                page_id=summary_row["page_id"],
                                sample_path=summary_row["sample_path"],
                                format_name=baseline_row.format_name,
                                baseline_name=baseline_row.baseline_name,
                                pattern_label=baseline_row.pattern_label,
                                trace_label=baseline_row.trace_label,
                                target_operation_count=baseline_row.target_operation_count,
                                executed_operation_count=baseline_row.executed_operation_count,
                                read_correct_fraction=baseline_row.read_correct_fraction,
                                write_correct_fraction=baseline_row.write_correct_fraction,
                                operations_before_raw_promotion=baseline_row.operations_before_raw_promotion,
                                reads_before_raw_promotion=baseline_row.reads_before_raw_promotion,
                                writes_before_raw_promotion=baseline_row.writes_before_raw_promotion,
                                fraction_operations_before_raw_promotion=baseline_row.fraction_operations_before_raw_promotion,
                                final_stayed_compressed=baseline_row.final_stayed_compressed,
                                promotion_step=baseline_row.promotion_step,
                                cumulative_bytes_touched_proxy=baseline_row.cumulative_bytes_touched_proxy,
                                cumulative_metadata_access_bytes_proxy=baseline_row.cumulative_metadata_access_bytes_proxy,
                                cumulative_decode_work_proxy=baseline_row.cumulative_decode_work_proxy,
                                cumulative_write_amplification_proxy=baseline_row.cumulative_write_amplification_proxy,
                                supports_original_ram_idea=baseline_row.supports_original_ram_idea,
                                note=baseline_row.note,
                            )
                        )

    if not corpus_rows:
        raise ValueError("no operator probe pages found in the requested runs")

    summary_grouped: defaultdict[tuple[str, str, str], list[OperatorProbeRow]] = defaultdict(list)
    raw_grouped: defaultdict[tuple[str, str], list[OperatorProbeRow]] = defaultdict(list)
    for row in probe_rows:
        if row.tier == "RAW_FULL":
            raw_grouped[(row.probe_family_label, row.operator)].append(row)
            continue
        summary_grouped[(row.probe_family_label, row.format_name, row.operator)].append(row)

    summary_rows: list[OperatorSummaryRow] = []
    for (family_label, format_name, operator), grouped_rows in sorted(summary_grouped.items()):
        raw_rows = raw_grouped[(family_label, operator)]
        tier_a_rows = [row for row in grouped_rows if row.tier == "TIER_A"]
        tier_b_rows = [row for row in grouped_rows if row.tier == "TIER_B"]
        tier_a_possible_rows = [row for row in tier_a_rows if row.possible]
        tier_b_possible_rows = [row for row in tier_b_rows if row.possible]

        summary_rows.append(
            OperatorSummaryRow(
                probe_family_label=family_label,
                format_name=format_name,
                operator=operator,
                page_count=len(raw_rows),
                raw_avg_bytes_touched_proxy=_average_field(raw_rows, "bytes_touched_proxy"),
                raw_avg_metadata_access_bytes_proxy=_average_field(raw_rows, "metadata_access_bytes_proxy"),
                raw_avg_read_latency_proxy=_average_field(raw_rows, "read_latency_proxy"),
                tier_a_possible=bool(tier_a_possible_rows),
                tier_a_possible_fraction=_fraction(tier_a_rows, "possible"),
                tier_a_correct_fraction=_fraction(tier_a_rows, "correct_vs_raw"),
                tier_a_avg_bytes_touched_proxy=_average_field(tier_a_possible_rows, "bytes_touched_proxy"),
                tier_a_avg_metadata_access_bytes_proxy=_average_field(
                    tier_a_possible_rows,
                    "metadata_access_bytes_proxy",
                ),
                tier_a_avg_decode_work_proxy=_average_field(tier_a_possible_rows, "decode_work_proxy"),
                tier_a_avg_read_latency_proxy=_average_field(tier_a_possible_rows, "read_latency_proxy"),
                tier_a_bytes_reduction_vs_raw=round(
                    1.0
                    - (
                        _average_field(tier_a_possible_rows, "bytes_touched_proxy")
                        / _average_field(raw_rows, "bytes_touched_proxy")
                    ),
                    3,
                )
                if tier_a_possible_rows
                else 0.0,
                tier_b_possible=bool(tier_b_possible_rows),
                tier_b_possible_fraction=_fraction(tier_b_rows, "possible"),
                tier_b_correct_fraction=_fraction(tier_b_rows, "correct_vs_raw"),
                tier_b_avg_bytes_touched_proxy=_average_field(tier_b_possible_rows, "bytes_touched_proxy"),
                tier_b_avg_metadata_access_bytes_proxy=_average_field(
                    tier_b_possible_rows,
                    "metadata_access_bytes_proxy",
                ),
                tier_b_avg_decode_work_proxy=_average_field(tier_b_possible_rows, "decode_work_proxy"),
                tier_b_avg_read_latency_proxy=_average_field(tier_b_possible_rows, "read_latency_proxy"),
                tier_b_bytes_reduction_vs_raw=round(
                    1.0
                    - (
                        _average_field(tier_b_possible_rows, "bytes_touched_proxy")
                        / _average_field(raw_rows, "bytes_touched_proxy")
                    ),
                    3,
                )
                if tier_b_possible_rows
                else 0.0,
            )
        )

    summary_lookup = {
        (row.probe_family_label, row.format_name, row.operator): row
        for row in summary_rows
    }
    comparison_rows: list[OperatorComparisonRow] = []
    family_operator_keys = sorted({(row.probe_family_label, row.operator) for row in summary_rows})
    for family_label, operator in family_operator_keys:
        base_delta_row = summary_lookup[(family_label, "BASE_DELTA", operator)]
        fixed_size_line_row = summary_lookup[(family_label, "FIXED_SIZE_LINE", operator)]
        note = ""
        if family_label == "mixed-irregular":
            note = "Local operator-probe family; taxonomy remains unchanged and still labels this run as incompressible."
        comparison_rows.append(
            OperatorComparisonRow(
                probe_family_label=family_label,
                operator=operator,
                base_delta_tier_a_possible=base_delta_row.tier_a_possible,
                base_delta_tier_a_bytes_touched_proxy=base_delta_row.tier_a_avg_bytes_touched_proxy,
                fixed_size_line_tier_a_possible=fixed_size_line_row.tier_a_possible,
                fixed_size_line_tier_a_bytes_touched_proxy=fixed_size_line_row.tier_a_avg_bytes_touched_proxy,
                tier_a_winner=_comparison_winner(
                    base_delta_row.tier_a_possible,
                    base_delta_row.tier_a_avg_bytes_touched_proxy,
                    base_delta_row.tier_a_avg_read_latency_proxy,
                    fixed_size_line_row.tier_a_possible,
                    fixed_size_line_row.tier_a_avg_bytes_touched_proxy,
                    fixed_size_line_row.tier_a_avg_read_latency_proxy,
                ),
                base_delta_tier_b_possible=base_delta_row.tier_b_possible,
                base_delta_tier_b_bytes_touched_proxy=base_delta_row.tier_b_avg_bytes_touched_proxy,
                fixed_size_line_tier_b_possible=fixed_size_line_row.tier_b_possible,
                fixed_size_line_tier_b_bytes_touched_proxy=fixed_size_line_row.tier_b_avg_bytes_touched_proxy,
                tier_b_winner=_comparison_winner(
                    base_delta_row.tier_b_possible,
                    base_delta_row.tier_b_avg_bytes_touched_proxy,
                    base_delta_row.tier_b_avg_read_latency_proxy,
                    fixed_size_line_row.tier_b_possible,
                    fixed_size_line_row.tier_b_avg_bytes_touched_proxy,
                    fixed_size_line_row.tier_b_avg_read_latency_proxy,
                ),
                note=note,
            )
        )

    selective_grouped: defaultdict[tuple[str, str, str, str], list[SelectiveProbeRow]] = defaultdict(list)
    for row in selective_rows:
        selective_grouped[(row.probe_family_label, row.format_name, row.operator, row.probe_mode)].append(row)
    selective_summary_rows = [
        _build_selective_summary(grouped_rows)
        for _, grouped_rows in sorted(selective_grouped.items())
    ]

    update_grouped: defaultdict[tuple[str, str, str], list[UpdateProbeRow]] = defaultdict(list)
    for row in update_rows:
        update_grouped[(row.probe_family_label, row.format_name, row.operator)].append(row)
    update_summary_rows = [
        _build_update_summary(grouped_rows)
        for _, grouped_rows in sorted(update_grouped.items())
    ]

    update_sequence_grouped: defaultdict[tuple[str, str, str], list[UpdateSequenceProbeRow]] = defaultdict(list)
    for row in update_sequence_rows:
        update_sequence_grouped[
            (row.probe_family_label, row.format_name, row.operator, row.pattern_label, row.target_update_count)
        ].append(row)
    update_sequence_summary_rows = [
        _build_update_sequence_summary(grouped_rows)
        for _, grouped_rows in sorted(update_sequence_grouped.items())
    ]

    frontier_grouped: defaultdict[tuple[str, str, str, str], list[UpdateSequenceSummaryRow]] = defaultdict(list)
    for row in update_sequence_summary_rows:
        frontier_grouped[(row.probe_family_label, row.format_name, row.operator, row.pattern_label)].append(row)
    stability_frontier_rows = [
        _build_stability_frontier(grouped_rows)
        for _, grouped_rows in sorted(frontier_grouped.items())
    ]

    mixed_trace_grouped: defaultdict[tuple[str, str, str, str, int], list[MixedTraceProbeRow]] = defaultdict(list)
    for row in mixed_trace_rows:
        mixed_trace_grouped[
            (
                row.probe_family_label,
                row.format_name,
                row.baseline_name,
                row.pattern_label,
                row.target_operation_count,
            )
        ].append(row)
    mixed_trace_summary_rows = [
        _build_mixed_trace_summary(grouped_rows)
        for _, grouped_rows in sorted(mixed_trace_grouped.items())
    ]
    residency_summary_rows = _build_residency_summary(mixed_trace_summary_rows)

    return (
        corpus_rows,
        probe_rows,
        summary_rows,
        comparison_rows,
        selective_rows,
        selective_summary_rows,
        update_rows,
        update_summary_rows,
        update_sequence_rows,
        update_sequence_summary_rows,
        stability_frontier_rows,
        mixed_trace_rows,
        mixed_trace_summary_rows,
        residency_summary_rows,
    )


def build_report(
    summary_rows: list[OperatorSummaryRow],
    corpus_rows: list[OperatorCorpusRow],
    comparison_rows: list[OperatorComparisonRow],
    selective_summary_rows: list[SelectiveSummaryRow],
    update_rows: list[UpdateProbeRow],
    update_summary_rows: list[UpdateSummaryRow],
    update_sequence_rows: list[UpdateSequenceProbeRow],
    update_sequence_summary_rows: list[UpdateSequenceSummaryRow],
    stability_frontier_rows: list[StabilityFrontierRow],
    mixed_trace_summary_rows: list[MixedTraceSummaryRow],
    residency_summary_rows: list[CompressedResidencySummaryRow],
) -> str:
    selective_evidence_rows = [
        row
        for row in selective_summary_rows
        if row.correct_fraction == 1.0 and row.best_bytes_reduction_vs_full_scan > 0
    ]
    full_scan_rows = [
        row
        for row in selective_summary_rows
        if row.operator == "range_compare_count" and row.possible_fraction > 0
    ]
    impossible_rows = [row for row in selective_summary_rows if row.possible_fraction == 0.0]
    strong_update_rows = [row for row in update_summary_rows if row.strong_fraction > 0.0]
    weak_update_rows = [
        row
        for row in update_summary_rows
        if row.strong_fraction == 0.0 and row.weak_fraction > 0.0
    ]
    promote_rows = [row for row in update_summary_rows if row.promotes_to_raw_fraction > 0.0]
    non_noop_direct_rows = [
        row
        for row in update_rows
        if row.true_bounded_compressed_write
        and row.read_back_correct_vs_raw
        and row.value_case != "no_op_update"
    ]
    repeated_survivor_rows = [
        row
        for row in update_sequence_rows
        if row.correct_fraction == 1.0
        and row.final_stayed_compressed
        and row.true_bounded_compressed_write_fraction > 0.0
    ]
    repeated_collapse_rows = [
        row
        for row in update_sequence_rows
        if not row.final_stayed_compressed or row.raw_transition_fraction > 0.0 or row.raw_fallback_fraction > 0.0
    ]
    strong_frontier_rows = [
        row for row in stability_frontier_rows if row.max_updates_stayed_compressed >= 32
    ]
    meaningful_mixed_rows = [
        row
        for row in mixed_trace_summary_rows
        if row.long_enough_for_capacity_relief_fraction > 0.0
    ]
    mixed_collapse_rows = [
        row
        for row in mixed_trace_summary_rows
        if row.fraction_operations_before_raw_promotion < 0.5
        and row.baseline_name == "CURRENT_ADAPTIVE"
    ]

    lines = [
        "# Experiment 4 Operator Probe Report",
        "",
        "This report keeps the earlier whole-representation and selective-read probes, keeps the trace-shaped write-only frontier, and adds mixed read/write residency probes over the checked-in `pointer-rich`, `delta-friendly`, and local `mixed-irregular` pages.",
        "",
        "## Operator semantics",
        "",
        "- `equality_scan`: return zero-based 64-bit word indices exactly equal to the first word of the page.",
        "- `range_compare`: inclusive unsigned 64-bit compare over `[min_word, min_word + floor((max_word - min_word) / 4)]`.",
        "- `sum`: unsigned 64-bit modular sum over all 64-bit words, with wraparound modulo `2^64`.",
        "- `equality_scan_first_match`: search for a 64-bit target word and return the first matching logical index or `null` for no-match.",
        "- `range_compare_count`: count 64-bit words where `word <= threshold` using unsigned comparison.",
        "- `point_read_word`: return the 64-bit word at one logical index.",
        "- `point_write_word`: replace one logical 64-bit word with the supplied unsigned 64-bit value.",
        "- `point_increment_word`: add an unsigned 64-bit delta modulo `2^64` to one logical word.",
        "- `compare_and_swap_word`: if the current logical word equals `expected`, replace it with `new_value`; otherwise leave it unchanged.",
        "- mixed traces interleave `point_read_word`, `equality_scan_first_match`, `point_write_word`, `point_increment_word`, and `compare_and_swap_word` against canonical RAW-derived trace inputs.",
        "- repeated update patterns are deterministic trace-shaped streams derived from the saved pages.",
        "- `append_hot_region`: append-like growth concentrated in one hot region.",
        "- `pointer_churn_hotset`: pointer-like churn across a small hot set of words.",
        "- `mixed_hot_cold`: mixed hot and cold updates across the page.",
        "- `bursty_local_then_scattered`: bursty local edits followed by scattered edits.",
        "- each pattern is probed at `8`, `32`, and `128` updates, or stops early when the compressed state collapses.",
        "",
        "## Proxy definitions",
        "",
        "- `bytes_touched_proxy`: total bytes inspected from the chosen representation.",
        "- `metadata_access_bytes_proxy`: metadata subset of the touched bytes.",
        "- `decode_work_proxy`: 64-bit words reconstructed in the operator path.",
        "- `read_latency_proxy`: `ceil(bytes_touched_proxy / 64) + ceil(decode_work_proxy / 64)`.",
        "- `write_amplification_proxy`: representation bytes rewritten by the selected update path.",
        "",
        "## Probe corpus",
        "",
        "| Run | Probe Family | Taxonomy Label | Page | BASE_DELTA bytes | FIXED_SIZE_LINE bytes |",
        "| --- | --- | --- | --- | ---: | ---: |",
    ]
    for row in corpus_rows:
        lines.append(
            f"| {row.run_id} | {row.probe_family_label} | {row.taxonomy_label} | {row.sample_path} | {row.base_delta_stored_size} | {row.fixed_size_line_stored_size} |"
        )
    lines.extend(
        [
            "",
            "## Whole-representation baseline",
            "",
            "| Family | Format | Operator | RAW bytes | Tier A bytes | Tier A meta | Tier B bytes | Tier B meta |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for row in summary_rows:
        lines.append(
            f"| {row.probe_family_label} | {row.format_name} | {row.operator} | {row.raw_avg_bytes_touched_proxy:.0f} | "
            f"{row.tier_a_avg_bytes_touched_proxy:.0f} | {row.tier_a_avg_metadata_access_bytes_proxy:.0f} | "
            f"{row.tier_b_avg_bytes_touched_proxy:.0f} | {row.tier_b_avg_metadata_access_bytes_proxy:.0f} |"
        )
    lines.extend(
        [
            "",
            "## Selective-access summary",
            "",
            "| Family | Format | Operator | Mode | Full scan bytes | Best case | Best bytes | Median bytes | Worst bytes |",
            "| --- | --- | --- | --- | ---: | --- | ---: | ---: | ---: |",
        ]
    )
    for row in selective_summary_rows:
        lines.append(
            f"| {row.probe_family_label} | {row.format_name} | {row.operator} | {row.probe_mode} | {row.full_scan_bytes_touched_proxy:.0f} | "
            f"{row.best_case_label} | {row.best_bytes_touched_proxy} | {row.median_bytes_touched_proxy} | {row.worst_bytes_touched_proxy} |"
        )
    lines.extend(
        [
            "",
            "## Whole-scan comparison",
            "",
            "| Family | Operator | Tier A winner | Tier B winner |",
            "| --- | --- | --- | --- |",
        ]
    )
    for row in comparison_rows:
        lines.append(
            f"| {row.probe_family_label} | {row.operator} | {row.tier_a_winner} | {row.tier_b_winner} |"
        )

    lines.extend(
        [
            "",
        "## Selective-update summary",
        "",
        "| Family | Format | Operator | Structural direct | Actual direct | Full recompress | Promote-to-RAW | Stay compressed | Strong | Weak | Best case | Best bytes | Best write amp | Worst case | Worst bytes | Worst write amp |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | --- | ---: | ---: |",
        ]
    )
    for row in update_summary_rows:
        lines.append(
            f"| {row.probe_family_label} | {row.format_name} | {row.operator} | {row.structural_direct_estimate_fraction:.3f} | "
            f"{row.true_bounded_compressed_write_fraction:.3f} | {row.full_recompress_fraction:.3f} | {row.promotes_to_raw_fraction:.3f} | "
            f"{row.stayed_compressed_after_update_fraction:.3f} | {row.strong_fraction:.3f} | {row.weak_fraction:.3f} | {row.best_case_label} | "
            f"{row.best_bytes_touched_proxy} | {row.best_write_amplification_proxy} | {row.worst_case_label} | "
            f"{row.worst_bytes_touched_proxy} | {row.worst_write_amplification_proxy} |"
        )

    lines.extend(
        [
            "",
            "## Trace-shaped repeated-update summary",
            "",
            "| Family | Format | Operator | Pattern | Target | Avg executed | Actual direct | Full recompress | RAW transition | Final survival | Collapse step | Correct | Strong | Weak | Total bytes | Total write amp |",
            "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for row in update_sequence_summary_rows:
        lines.append(
            f"| {row.probe_family_label} | {row.format_name} | {row.operator} | {row.pattern_label} | "
            f"{row.target_update_count} | {row.average_executed_update_count:.1f} | {row.true_bounded_compressed_write_fraction:.3f} | "
            f"{row.full_recompress_fraction:.3f} | {row.raw_transition_fraction:.3f} | {row.final_survival_fraction:.3f} | "
            f"{row.earliest_collapse_step} | {row.correct_fraction:.3f} | {row.strong_fraction:.3f} | {row.weak_fraction:.3f} | "
            f"{row.best_total_bytes_touched_proxy} | {row.best_total_write_amplification_proxy} |"
        )

    lines.extend(
        [
            "",
            "## Stability frontier",
            "",
            "| Family | Format | Operator | Pattern | Stay compressed | No RAW promotion | No recompress domination |",
            "| --- | --- | --- | --- | ---: | ---: | ---: |",
        ]
    )
    for row in stability_frontier_rows:
        lines.append(
            f"| {row.probe_family_label} | {row.format_name} | {row.operator} | {row.pattern_label} | "
            f"{row.max_updates_stayed_compressed} | {row.max_updates_without_raw_promotion} | "
            f"{row.max_updates_without_full_recompress_dominating} |"
        )

    lines.extend(
        [
            "",
            "## Mixed Read/Write Summary",
            "",
            "| Family | Format | Baseline | Pattern | Target ops | Read correct | Write correct | Ops before RAW | Reads before RAW | Writes before RAW | Final survival | Promotion step | Bytes | Write amp | Support |",
            "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
        ]
    )
    for row in mixed_trace_summary_rows:
        support_label = "strongly" if row.strong_fraction > 0 else ("weakly" if row.weak_fraction > 0 else "not_at_all")
        lines.append(
            f"| {row.probe_family_label} | {row.format_name} | {row.baseline_name} | {row.pattern_label} | "
            f"{row.target_operation_count} | {row.read_correct_fraction:.3f} | {row.write_correct_fraction:.3f} | "
            f"{row.average_operations_before_raw_promotion:.1f} | {row.average_reads_before_raw_promotion:.1f} | "
            f"{row.average_writes_before_raw_promotion:.1f} | {row.final_survival_fraction:.3f} | "
            f"{row.earliest_promotion_step} | {row.average_cumulative_bytes_touched_proxy:.0f} | "
            f"{row.average_cumulative_write_amplification_proxy:.0f} | {support_label} |"
        )

    lines.extend(
        [
            "",
            "## Practical Compressed Residency",
            "",
            "| Rank | Family | Format | Baseline | Op fraction before RAW | Compressed lifetime ops | Compressed reads | Compressed writes | Final survival | Long enough to matter |",
            "| ---: | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for row in sorted(residency_summary_rows, key=lambda entry: entry.useful_residency_rank):
        lines.append(
            f"| {row.useful_residency_rank} | {row.probe_family_label} | {row.format_name} | {row.baseline_name} | "
            f"{row.average_fraction_operations_before_raw_promotion:.3f} | {row.average_effective_compressed_lifetime_ops:.1f} | "
            f"{row.average_compressed_reads_before_raw_promotion:.1f} | {row.average_compressed_writes_before_raw_promotion:.1f} | "
            f"{row.average_final_survival_fraction:.3f} | {row.long_enough_for_capacity_relief_fraction:.3f} |"
        )

    lines.extend(["", "## Outcome Against The RAM Idea", ""])
    if selective_evidence_rows:
        lines.append(
            "At least one exact compressed selective read path is correct against RAW and touches fewer bytes than the same format's full compressed scan."
        )
    else:
        lines.append(
            "The selective read probe did not add stronger evidence beyond the earlier whole-representation scan results."
        )
    if meaningful_mixed_rows:
        lines.append(
            "At least one exact compressed family/format combination keeps pages compressed through a meaningful fraction of mixed reads and writes with exact correctness. That is stronger evidence that compressed residency may provide limited RAM relief."
        )
    elif strong_frontier_rows:
        lines.append(
            "At least one exact compressed format now survives trace-shaped repeated updates while staying compressed and correct. That is stronger evidence toward writable compressed memory in limited form."
        )
    elif strong_update_rows:
        lines.append(
            "At least one exact compressed update path is bounded, correct against RAW, and avoids RAW promotion for isolated updates, but the trace-shaped repeated streams still collapse too often to call this RAM-like."
        )
    elif weak_update_rows:
        lines.append(
            "Some updates remain compressed without RAW promotion, but only through heavier recompress paths. That is weak evidence for writable compressed memory."
        )
    else:
        lines.append(
            "Useful updates still collapse to RAW promotion or unavailable paths. This remains read-side evidence only, not strong RAM-like compressed behavior."
        )

    lines.extend(
        [
            "",
            "## Selective wins",
            "",
        ]
    )
    for row in selective_evidence_rows:
        lines.append(
            f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.operator}`: best `{row.best_case_label}` touches `{row.best_bytes_touched_proxy}` bytes versus full compressed `{row.full_scan_bytes_touched_proxy:.0f}`."
        )
    if not selective_evidence_rows:
        lines.append("- None.")

    lines.extend(
        [
            "",
            "## Selective-update wins",
            "",
        ]
    )
    for row in strong_update_rows:
        lines.append(
            f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.operator}`: some checked isolated updates stay compressed with bounded local cost. Best `{row.best_case_label}` touches `{row.best_bytes_touched_proxy}` bytes and rewrites `{row.best_write_amplification_proxy}` bytes."
        )
    if not strong_update_rows:
        lines.append("- None.")
    if non_noop_direct_rows:
        lines.extend(["", "## Non-no-op bounded update examples", ""])
        shown = set()
        for row in non_noop_direct_rows:
            key = (row.probe_family_label, row.format_name, row.operator, row.index_case, row.value_case)
            if key in shown:
                continue
            shown.add(key)
            lines.append(
                f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.operator}` / `{row.index_case}` / `{row.value_case}`: direct compressed update feasible, `{row.bytes_touched_proxy}` bytes touched, `{row.write_amplification_proxy}` bytes rewritten."
            )
            if len(shown) >= 9:
                break
    else:
        lines.extend(["", "## Non-no-op bounded update examples", "", "- None."])

    lines.extend(["", "## Trace-shaped survivors", ""])
    shown_survivors = set()
    for row in repeated_survivor_rows:
        key = (
            row.probe_family_label,
            row.format_name,
            row.operator,
            row.pattern_label,
            row.target_update_count,
        )
        if key in shown_survivors:
            continue
        shown_survivors.add(key)
        lines.append(
            f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.operator}` / `{row.pattern_label}` / `{row.target_update_count}` updates: stayed compressed through all executed updates with direct fraction `{row.true_bounded_compressed_write_fraction:.3f}`."
        )
        if len(shown_survivors) >= 18:
            break
    if not repeated_survivor_rows:
        lines.append("- None.")

    lines.extend(["", "## Trace-shaped collapses", ""])
    shown_collapse = 0
    shown_collapse_keys = set()
    for row in repeated_collapse_rows:
        key = (
            row.probe_family_label,
            row.format_name,
            row.operator,
            row.pattern_label,
            row.target_update_count,
        )
        if key in shown_collapse_keys:
            continue
        shown_collapse_keys.add(key)
        lines.append(
            f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.operator}` / `{row.pattern_label}` / `{row.target_update_count}` updates: collapsed at step `{row.first_non_compressed_step}` after `{row.executed_update_count}` executed updates."
        )
        shown_collapse += 1
        if shown_collapse >= 12:
            break
    if not repeated_collapse_rows:
        lines.append("- None.")

    lines.extend(
        [
            "",
            "## Negative results and limits",
            "",
            "- `range_compare_count` still requires effective full compressed scans on the current formats because no safe global early-stop metadata is encoded.",
            "- `equality_scan_first_match` improves only when the first hit lands early enough. Worst-case no-match or late-match behavior remains close to full compressed scans.",
            "- This experiment now executes true end-to-end fast paths for selected 64-bit updates, but only for the two existing exact baselines and only where their current layouts can absorb the change.",
            "- `BASE_DELTA` local updates are fragile because changing the base word or crossing delta-width boundaries can invalidate the fixed delta layout.",
            "- `FIXED_SIZE_LINE` is more update-tolerant because it isolates work to one line, but stressed updates can still fall back to full-page recompress or RAW.",
            "- `mixed-irregular` is still a local operator-probe family. Taxonomy is unchanged and its taxonomy label remains `incompressible`.",
            "- `BASE_DELTA` remains impossible on `mixed-irregular` because the page promotes to RAW before the operator probe begins.",
            "- A pattern that only survives a few early edits and then collapses at `32` or `128` updates does not yet support the original RAM idea strongly.",
            "- These results do not justify any claim about arbitrary software execution from compressed RAM.",
        ]
    )
    if impossible_rows:
        lines.extend(["", "## Impossible selective cases", ""])
        for row in impossible_rows:
            lines.append(
                f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.operator}`: all checked selective cases remained impossible."
            )
    if full_scan_rows:
        lines.extend(["", "## Operators that still act like full scans", ""])
        for row in full_scan_rows:
            lines.append(
                f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.operator}`: best `{row.best_bytes_touched_proxy}` vs full `{row.full_scan_bytes_touched_proxy:.0f}`."
            )
    if promote_rows:
        lines.extend(["", "## Update cases that promote to RAW", ""])
        for row in promote_rows:
            lines.append(
                f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.operator}`: RAW promotion fraction `{row.promotes_to_raw_fraction:.3f}`."
            )
    return "\n".join(lines) + "\n"


def build_experiment_report(
    summary_rows: list[OperatorSummaryRow],
    comparison_rows: list[OperatorComparisonRow],
    selective_summary_rows: list[SelectiveSummaryRow],
    update_rows: list[UpdateProbeRow],
    update_summary_rows: list[UpdateSummaryRow],
    update_sequence_rows: list[UpdateSequenceProbeRow],
    update_sequence_summary_rows: list[UpdateSequenceSummaryRow],
    stability_frontier_rows: list[StabilityFrontierRow],
    mixed_trace_summary_rows: list[MixedTraceSummaryRow],
    residency_summary_rows: list[CompressedResidencySummaryRow],
) -> str:
    selective_evidence_rows = [
        row
        for row in selective_summary_rows
        if row.correct_fraction == 1.0 and row.best_bytes_reduction_vs_full_scan > 0
    ]
    full_scan_only_rows = [
        row
        for row in selective_summary_rows
        if row.operator == "range_compare_count" and row.possible_fraction > 0
    ]
    impossible_rows = [row for row in selective_summary_rows if row.possible_fraction == 0.0]
    strong_update_rows = [row for row in update_summary_rows if row.strong_fraction > 0.0]
    weak_update_rows = [
        row
        for row in update_summary_rows
        if row.strong_fraction == 0.0 and row.weak_fraction > 0.0
    ]
    promote_rows = [row for row in update_summary_rows if row.promotes_to_raw_fraction > 0.0]
    non_noop_direct_rows = [
        row
        for row in update_rows
        if row.true_bounded_compressed_write
        and row.read_back_correct_vs_raw
        and row.value_case != "no_op_update"
    ]
    repeated_survivor_rows = [
        row
        for row in update_sequence_rows
        if row.correct_fraction == 1.0
        and row.final_stayed_compressed
        and row.true_bounded_compressed_write_fraction > 0.0
    ]
    repeated_collapse_rows = [
        row
        for row in update_sequence_rows
        if not row.final_stayed_compressed or row.raw_transition_fraction > 0.0 or row.raw_fallback_fraction > 0.0
    ]
    strong_frontier_rows = [
        row for row in stability_frontier_rows if row.max_updates_stayed_compressed >= 32
    ]
    meaningful_mixed_rows = [
        row
        for row in mixed_trace_summary_rows
        if row.baseline_name == "CURRENT_ADAPTIVE"
        and row.long_enough_for_capacity_relief_fraction > 0.0
    ]
    fragile_mixed_rows = [
        row
        for row in mixed_trace_summary_rows
        if row.baseline_name == "CURRENT_ADAPTIVE"
        and row.fraction_operations_before_raw_promotion < 0.5
    ]

    lines = [
        f"# Experiment 4 Report — {DATE_STAMP}",
        "",
        "## Hypothesis",
        "The checked-in `pointer-rich` and `delta-friendly` pages may support exact selective reads and exact selective updates on `BASE_DELTA` or `FIXED_SIZE_LINE` with bounded cost and without RAW promotion in at least some cases, and at least one format may retain useful compressed residency under deterministic mixed read/write traces long enough to matter for limited RAM relief. The adversarial mixed irregular page should weaken or break at least one path.",
        "",
        "## Design",
        "- Keep the earlier whole-representation probe as the full compressed baseline.",
        "- Add exact selective probes over saved pages from `pointer_heavy_fixture_run`, `delta_heavy_fixture_run`, and `mixed_irregular_fixture_run`.",
        "- Keep probe targets fixed to `BASE_DELTA` and `FIXED_SIZE_LINE` against RAW correctness checks.",
        "- Use three selective read operators: first-match equality, threshold count, and point word read.",
        "- Add three selective update operators over 64-bit words: point write, modular increment, and compare-and-swap.",
        "- Execute real fast-path updates inside the page objects where the layout can absorb the change; otherwise fall back to full recompress or RAW.",
        "- Add four deterministic trace-shaped update patterns per operator: `append_hot_region`, `pointer_churn_hotset`, `mixed_hot_cold`, and `bursty_local_then_scattered`.",
        "- Probe each pattern at `8`, `32`, and `128` updates, or stop earlier when the compressed state collapses.",
        "- Build mixed traces by interleaving `point_read_word`, `equality_scan_first_match`, `point_write_word`, `point_increment_word`, and `compare_and_swap_word` over the same pattern anchors.",
        "- Compare three baselines: `ALWAYS_RAW`, `PROMOTE_ON_INVALIDATE`, and `CURRENT_ADAPTIVE`.",
        "",
        "## Metrics",
        "- bytes touched proxy",
        "- metadata access bytes proxy",
        "- decode work proxy",
        "- read latency proxy",
        "- write amplification proxy",
        "- correctness against RAW",
        "- bytes reduction versus full compressed scan",
        "- direct compressed update fraction",
        "- recompress-without-RAW-promotion fraction",
        "- promote-to-RAW fraction",
        "- support label versus the RAM idea: strongly, weakly, not at all",
        "- final compressed survival at each target length",
        "- collapse step where the compressed state first fails",
        "- stability frontier: longest target length survived while staying compressed, avoiding RAW promotion, and avoiding recompress domination",
        "- mixed-trace compressed residency: operations, reads, and writes completed before RAW promotion",
        "- practical residency ranking by useful compressed lifetime",
        "",
        "## Failure modes",
        "- selective paths still behave like effective full scans",
        "- update paths only stay correct by promoting to RAW or by heavy recompress",
        "- trace-shaped repeated streams collapse to RAW or recompress too early even when isolated updates looked promising",
        "- mixed read/write traces promote too quickly for compressed residency to matter for capacity relief",
        "- exact results fail against RAW",
        "- one exact format remains impossible on the adversarial family",
        "",
        "## Exit criteria",
        "- Machine-readable selective read, selective update, and mixed read/write outputs exist under `results/exp04_operator_probes/`: met.",
        "- Short experiment report recorded in this directory: met.",
        "- Exact correctness checked against RAW: met.",
        "",
        "## Observed wins",
    ]
    if selective_evidence_rows:
        for row in selective_evidence_rows:
            lines.append(
                f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.operator}`: best case `{row.best_case_label}` touches `{row.best_bytes_touched_proxy}` bytes versus full compressed `{row.full_scan_bytes_touched_proxy:.0f}`."
            )
    else:
        lines.append("- None. No selective compressed path beat full compressed scans on the checked-in corpus.")
    for row in strong_update_rows:
        lines.append(
            f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.operator}`: some checked updates stay compressed with bounded local cost. Best `{row.best_case_label}` touches `{row.best_bytes_touched_proxy}` bytes and rewrites `{row.best_write_amplification_proxy}` bytes."
        )
    if not strong_update_rows:
        lines.append("- No strongly RAM-like update path was found.")
    if non_noop_direct_rows:
        lines.append(
            "- Some bounded update wins are real non-no-op cases, not just trivial no-op checks. These appear mainly as `small_in_range_update` on `pointer-rich` and `delta-friendly`, and also on some `mixed-irregular` `FIXED_SIZE_LINE` cases."
        )
    if strong_frontier_rows:
        lines.append(
            "- At least one trace-shaped repeated stream now survives at least `32` updates while staying compressed, which is stronger evidence than the earlier short-sequence feasibility-only probe."
        )
    if meaningful_mixed_rows:
        lines.append(
            "- At least one mixed read/write adaptive path now completes a meaningful fraction of operations before RAW promotion, which is stronger evidence than the earlier write-only frontier."
        )

    lines.extend(
        [
            "",
            "## Observed regressions",
            "- `range_compare_count` remains an effective full scan on both formats with the current metadata.",
            "- `equality_scan_first_match` collapses toward full-scan cost in the no-match and late-match cases.",
            "- `BASE_DELTA` stays impossible on `mixed-irregular` because it promotes to RAW before selective probing starts.",
            "- Some stressed updates still break the compressed layout and force RAW promotion or full-page recompress.",
            "- Several trace-shaped patterns still collapse by `32` or `128` updates even after the new fast-path update engine is in place.",
            "- Several mixed read/write traces still promote too quickly for compressed residency to matter for real capacity relief.",
            "",
            "## Whole-scan comparison carryover",
        ]
    )
    for row in comparison_rows:
        lines.append(
            f"- `{row.probe_family_label}` / `{row.operator}`: Tier A winner `{row.tier_a_winner}`; Tier B winner `{row.tier_b_winner}`."
        )

    lines.extend(
        [
            "",
            "## What is better supported now",
            "- Point-selective reads are now directly measured instead of inferred from whole-representation scans.",
            "- Early-stop equality behavior is now measured across best, median, and worst cases on the checked-in corpus.",
            "- The experiment now measures true end-to-end bounded compressed updates instead of only structural feasibility estimates.",
            "- The experiment now separates isolated update wins from trace-shaped repeated-update survival at `8`, `32`, and `128` updates.",
            "- The experiment now measures mixed read/write compressed residency instead of only write-side survival.",
            "- The previous claim remains narrow: only these exact baseline encodings and these saved families were tested.",
            "",
            "## What remains modeled or unverified",
            "- Exp2/Exp3 access events are still modeled, not live process-memory traces.",
            "- These proxies are representation-level, not hardware-accurate memory traffic measurements.",
            "- These are still deterministic trace-shaped streams over saved pages, not live application mutation traces.",
            "- Mixed traces are still synthetic interleavings over saved pages, not application-captured read/write traces.",
            "- No claim is justified yet about arbitrary software execution from compressed RAM.",
        ]
    )
    lines.extend(["", "## Cases remaining impossible"])
    for row in impossible_rows:
        lines.append(
            f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.operator}`: all checked selective cases remained impossible."
        )
    lines.extend(["", "## Operators still requiring effective full scans"])
    for row in full_scan_only_rows:
        lines.append(
            f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.operator}`: best `{row.best_bytes_touched_proxy}` bytes, worst `{row.worst_bytes_touched_proxy}` bytes, full compressed `{row.full_scan_bytes_touched_proxy:.0f}`."
        )
    lines.extend(["", "## Update outcomes against the RAM idea"])
    for row in strong_update_rows:
        lines.append(
            f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.operator}`: strong fraction `{row.strong_fraction:.3f}`, promote fraction `{row.promotes_to_raw_fraction:.3f}`."
        )
    for row in weak_update_rows:
        lines.append(
            f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.operator}`: weak fraction `{row.weak_fraction:.3f}` because the page stays compressed only by a heavier recompress path."
        )
    for row in promote_rows:
        lines.append(
            f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.operator}`: RAW promotion fraction `{row.promotes_to_raw_fraction:.3f}`."
        )
    lines.extend(["", "## Trace-shaped repeated-update outcomes"])
    if repeated_survivor_rows:
        for row in repeated_survivor_rows:
            lines.append(
                f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.operator}` / `{row.pattern_label}` / `{row.target_update_count}` updates: stayed compressed through `{row.executed_update_count}` executed updates with direct fraction `{row.true_bounded_compressed_write_fraction:.3f}`."
            )
    else:
        lines.append("- No trace-shaped repeated stream stayed compressed strongly enough to count as RAM-like behavior.")
    shown_collapse = 0
    for row in repeated_collapse_rows:
        lines.append(
            f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.operator}` / `{row.pattern_label}` / `{row.target_update_count}` updates: first left compressed form at step `{row.first_non_compressed_step}`."
        )
        shown_collapse += 1
        if shown_collapse >= 9:
            break
    lines.extend(["", "## Stability frontier"])
    for row in stability_frontier_rows:
        lines.append(
            f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.operator}` / `{row.pattern_label}`: stayed compressed through `{row.max_updates_stayed_compressed}` updates, stayed RAW-free through `{row.max_updates_without_raw_promotion}`, and stayed recompress-balanced through `{row.max_updates_without_full_recompress_dominating}`."
        )
    lines.extend(["", "## Mixed read/write residency"])
    if meaningful_mixed_rows:
        for row in meaningful_mixed_rows:
            lines.append(
                f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.pattern_label}` / `{row.target_operation_count}` ops / `{row.baseline_name}`: exact read fraction `{row.read_correct_fraction:.3f}`, exact write fraction `{row.write_correct_fraction:.3f}`, op fraction before RAW `{row.fraction_operations_before_raw_promotion:.3f}`."
            )
    else:
        lines.append("- No mixed read/write trace kept compressed residency long enough to matter for capacity relief.")
    if fragile_mixed_rows:
        lines.extend(["", "## Mixed traces that remain fragile"])
        shown_fragile = 0
        for row in fragile_mixed_rows:
            lines.append(
                f"- `{row.probe_family_label}` / `{row.format_name}` / `{row.pattern_label}` / `{row.target_operation_count}` ops: RAW promotion arrived after `{row.average_operations_before_raw_promotion:.1f}` compressed operations on average."
            )
            shown_fragile += 1
            if shown_fragile >= 12:
                break
    lines.extend(["", "## Practical compressed-residency ranking"])
    for row in sorted(residency_summary_rows, key=lambda entry: entry.useful_residency_rank):
        lines.append(
            f"- rank `{row.useful_residency_rank}`: `{row.probe_family_label}` / `{row.format_name}` / `{row.baseline_name}` with op fraction before RAW `{row.average_fraction_operations_before_raw_promotion:.3f}` and lifetime `{row.average_effective_compressed_lifetime_ops:.1f}`."
        )
    lines.extend(
        [
            "",
            "## Conservative conclusion",
            "This is still a narrow exact-only feasibility probe. The checked-in results now show stronger evidence for partial direct access on selected exact pages, and they upgrade the write-side story from structural feasibility to actual bounded compressed writes that can survive some mixed repeated use. But early promotion on harder mixed traces, plus the continued RAW fallback on hard cases, shows that the current baselines are still far from a general compressed-RAM design that would provide broad relief.",
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def write_outputs(
    *,
    runs: list[str | Path],
    corpus_rows: list[OperatorCorpusRow],
    probe_rows: list[OperatorProbeRow],
    summary_rows: list[OperatorSummaryRow],
    comparison_rows: list[OperatorComparisonRow],
    selective_rows: list[SelectiveProbeRow],
    selective_summary_rows: list[SelectiveSummaryRow],
    update_rows: list[UpdateProbeRow],
    update_summary_rows: list[UpdateSummaryRow],
    update_sequence_rows: list[UpdateSequenceProbeRow],
    update_sequence_summary_rows: list[UpdateSequenceSummaryRow],
    stability_frontier_rows: list[StabilityFrontierRow],
    mixed_trace_rows: list[MixedTraceProbeRow],
    mixed_trace_summary_rows: list[MixedTraceSummaryRow],
    residency_summary_rows: list[CompressedResidencySummaryRow],
) -> tuple[Path, ...]:
    EXP04_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    config_path = EXP04_RESULTS_DIR / "probe_config.json"
    corpus_path = EXP04_RESULTS_DIR / "operator_probe_corpus.csv"
    results_path = EXP04_RESULTS_DIR / "operator_probe_results.csv"
    summary_path = EXP04_RESULTS_DIR / "operator_probe_summary.csv"
    comparison_path = EXP04_RESULTS_DIR / "operator_probe_comparison.csv"
    selective_results_path = EXP04_RESULTS_DIR / "operator_probe_selective_results.csv"
    selective_summary_path = EXP04_RESULTS_DIR / "operator_probe_selective_summary.csv"
    update_results_path = EXP04_RESULTS_DIR / "operator_probe_update_results.csv"
    update_summary_path = EXP04_RESULTS_DIR / "operator_probe_update_summary.csv"
    update_sequence_results_path = EXP04_RESULTS_DIR / "operator_probe_update_sequence_results.csv"
    update_sequence_summary_path = EXP04_RESULTS_DIR / "operator_probe_update_sequence_summary.csv"
    stability_frontier_path = EXP04_RESULTS_DIR / "operator_probe_stability_frontier.csv"
    mixed_trace_results_path = EXP04_RESULTS_DIR / "operator_probe_mixed_trace_results.csv"
    mixed_trace_summary_path = EXP04_RESULTS_DIR / "operator_probe_mixed_trace_summary.csv"
    residency_summary_path = EXP04_RESULTS_DIR / "operator_probe_compressed_residency_summary.csv"
    report_path = EXP04_RESULTS_DIR / "operator_probe_report.md"
    experiment_report_path = EXPERIMENT_DIR / f"REPORT_{DATE_STAMP}.md"

    write_json(
        config_path,
        {
            "command": "python -m benchmarks.realworld.operator_probes --run pointer_heavy_fixture_run --run delta_heavy_fixture_run --run mixed_irregular_fixture_run",
            "runs": [str(run) for run in runs],
            "probe_formats": ["BASE_DELTA", "FIXED_SIZE_LINE"],
            "baseline": "RAW correctness checks plus existing whole-representation compressed scans",
            "whole_representation_operators": {
                "equality_scan": "zero-based indices where the 64-bit word equals the first word of the page",
                "range_compare": "inclusive unsigned 64-bit compare over [min_word, min_word + floor((max_word - min_word) / 4)]",
                "sum": "unsigned 64-bit modular sum with wraparound modulo 2^64",
            },
            "selective_operators": {
                "equality_scan_first_match": {
                    "semantics": "first matching logical index for the target 64-bit word, or null if absent",
                    "cases": ["beginning_match", "middle_match", "end_match", "no_match"],
                },
                "range_compare_count": {
                    "semantics": "count logical words where word <= threshold under unsigned 64-bit comparison",
                    "cases": ["middle_word_threshold"],
                },
                "point_read_word": {
                    "semantics": "return the logical 64-bit word at the requested index",
                    "cases": ["first_word", "middle_word", "last_word", "pseudorandom_word_137"],
                },
            },
            "update_operators": {
                "point_write_word": {
                    "semantics": "replace one logical 64-bit word with the supplied unsigned 64-bit value",
                    "index_cases": ["first_word", "middle_word", "last_word", "pseudorandom_word_137"],
                    "value_cases": [
                        "no_op_update",
                        "small_in_range_update",
                        "boundary_crossing_update",
                        "structure_shift_update",
                    ],
                },
                "point_increment_word": {
                    "semantics": "add an unsigned 64-bit delta modulo 2^64 to one logical word",
                    "index_cases": ["first_word", "middle_word", "last_word", "pseudorandom_word_137"],
                    "value_cases": [
                        "no_op_update",
                        "small_in_range_update",
                        "boundary_crossing_update",
                        "structure_shift_update",
                    ],
                },
                "compare_and_swap_word": {
                    "semantics": "if the logical word equals expected, replace it with new_value; otherwise leave it unchanged",
                    "index_cases": ["first_word", "middle_word", "last_word", "pseudorandom_word_137"],
                    "value_cases": [
                        "no_op_update",
                        "small_in_range_update",
                        "boundary_crossing_update",
                        "structure_shift_update",
                    ],
                },
            },
            "trace_shaped_update_patterns": {
                "append_hot_region": "append-like growth in one hot region derived from the saved page",
                "pointer_churn_hotset": "pointer-like churn across a small hot set derived from pointer-like words or a fallback hot region",
                "mixed_hot_cold": "mixed hot and cold updates across the page",
                "bursty_local_then_scattered": "bursty local edits followed by scattered edits",
            },
            "mixed_trace_baselines": {
                "ALWAYS_RAW": "page is always kept RAW and never gets compressed residency",
                "PROMOTE_ON_INVALIDATE": "compress once, serve reads in compressed form, and promote immediately on the first write that cannot stay bounded in compressed form",
                "CURRENT_ADAPTIVE": "use the actual current compressed fast path when possible, then fall back to full recompress or RAW promotion when needed",
            },
            "mixed_trace_operator_cycle": list(MIXED_TRACE_OPERATOR_CYCLE),
            "trace_sequence_lengths": list(TRACE_SEQUENCE_LENGTHS),
            "proxies": {
                "bytes_touched_proxy": "total bytes inspected from the chosen representation",
                "metadata_access_bytes_proxy": "metadata subset of the touched bytes",
                "decode_work_proxy": "64-bit words reconstructed in the operator path",
                "read_latency_proxy": "ceil(bytes_touched_proxy / 64) + ceil(decode_work_proxy / 64)",
                "write_amplification_proxy": "representation bytes rewritten by the selected update path",
            },
            "mixed_trace_residency": {
                "operations_before_raw_promotion": "number of interleaved read/write operations served while the page still remained compressed",
                "reads_before_raw_promotion": "number of read operations served while the page still remained compressed",
                "writes_before_raw_promotion": "number of write operations served while the page still remained compressed",
                "long_enough_for_capacity_relief": (
                    "read correctness == 1.0, write correctness == 1.0, "
                    "fraction_operations_before_raw_promotion >= 0.5, "
                    "average_effective_compressed_lifetime_ops >= 32, and "
                    "average_compressed_writes_before_raw_promotion >= 8"
                ),
            },
            "probe_families": {
                "pointer-rich": "taxonomy-derived page family",
                "delta-friendly": "taxonomy-derived page family",
                "mixed-irregular": "local operator-probe family; taxonomy remains unchanged",
            },
            "ram_support_labels": {
                "strongly": "exact update is correct, avoids RAW promotion, and stays bounded enough to look RAM-like on this checked case",
                "weakly": "exact update stays compressed but needs a heavier recompress path, so it only weakly supports the RAM idea",
                "not_at_all": "the case promotes to RAW, is unavailable, or fails correctness",
            },
            "stability_frontier_semantics": {
                "max_updates_stayed_compressed": "largest checked target length where every checked page in the grouped summary stayed compressed to the end",
                "max_updates_without_raw_promotion": "largest checked target length with final compressed survival and no RAW transition or RAW fallback in the grouped summary",
                "max_updates_without_full_recompress_dominating": "largest checked target length with final compressed survival, no RAW promotion, and full-recompress fraction less than or equal to true bounded compressed-write fraction",
            },
        },
    )
    write_csv(corpus_path, corpus_rows, list(corpus_rows[0].__dataclass_fields__.keys()))
    write_csv(results_path, probe_rows, list(probe_rows[0].__dataclass_fields__.keys()))
    write_csv(summary_path, summary_rows, list(summary_rows[0].__dataclass_fields__.keys()))
    write_csv(comparison_path, comparison_rows, list(comparison_rows[0].__dataclass_fields__.keys()))
    write_csv(selective_results_path, selective_rows, list(selective_rows[0].__dataclass_fields__.keys()))
    write_csv(
        selective_summary_path,
        selective_summary_rows,
        list(selective_summary_rows[0].__dataclass_fields__.keys()),
    )
    write_csv(update_results_path, update_rows, list(update_rows[0].__dataclass_fields__.keys()))
    write_csv(
        update_summary_path,
        update_summary_rows,
        list(update_summary_rows[0].__dataclass_fields__.keys()),
    )
    write_csv(
        update_sequence_results_path,
        update_sequence_rows,
        list(update_sequence_rows[0].__dataclass_fields__.keys()),
    )
    write_csv(
        update_sequence_summary_path,
        update_sequence_summary_rows,
        list(update_sequence_summary_rows[0].__dataclass_fields__.keys()),
    )
    write_csv(
        stability_frontier_path,
        stability_frontier_rows,
        list(stability_frontier_rows[0].__dataclass_fields__.keys()),
    )
    write_csv(
        mixed_trace_results_path,
        mixed_trace_rows,
        list(mixed_trace_rows[0].__dataclass_fields__.keys()),
    )
    write_csv(
        mixed_trace_summary_path,
        mixed_trace_summary_rows,
        list(mixed_trace_summary_rows[0].__dataclass_fields__.keys()),
    )
    write_csv(
        residency_summary_path,
        residency_summary_rows,
        list(residency_summary_rows[0].__dataclass_fields__.keys()),
    )
    report_path.write_text(
        build_report(
            summary_rows,
            corpus_rows,
            comparison_rows,
            selective_summary_rows,
            update_rows,
            update_summary_rows,
            update_sequence_rows,
            update_sequence_summary_rows,
            stability_frontier_rows,
            mixed_trace_summary_rows,
            residency_summary_rows,
        ),
        encoding="utf-8",
    )
    experiment_report_path.write_text(
        build_experiment_report(
            summary_rows,
            comparison_rows,
            selective_summary_rows,
            update_rows,
            update_summary_rows,
            update_sequence_rows,
            update_sequence_summary_rows,
            stability_frontier_rows,
            mixed_trace_summary_rows,
            residency_summary_rows,
        ),
        encoding="utf-8",
    )
    return (
        config_path,
        corpus_path,
        results_path,
        summary_path,
        comparison_path,
        selective_results_path,
        selective_summary_path,
        update_results_path,
        update_summary_path,
        update_sequence_results_path,
        update_sequence_summary_path,
        stability_frontier_path,
        mixed_trace_results_path,
        mixed_trace_summary_path,
        residency_summary_path,
        report_path,
        experiment_report_path,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run exact operator probes on saved trace pages.")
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
    (
        corpus_rows,
        probe_rows,
        summary_rows,
        comparison_rows,
        selective_rows,
        selective_summary_rows,
        update_rows,
        update_summary_rows,
        update_sequence_rows,
        update_sequence_summary_rows,
        stability_frontier_rows,
        mixed_trace_rows,
        mixed_trace_summary_rows,
        residency_summary_rows,
    ) = probe_trace_runs(runs)
    for path in write_outputs(
        runs=runs,
        corpus_rows=corpus_rows,
        probe_rows=probe_rows,
        summary_rows=summary_rows,
        comparison_rows=comparison_rows,
        selective_rows=selective_rows,
        selective_summary_rows=selective_summary_rows,
        update_rows=update_rows,
        update_summary_rows=update_summary_rows,
        update_sequence_rows=update_sequence_rows,
        update_sequence_summary_rows=update_sequence_summary_rows,
        stability_frontier_rows=stability_frontier_rows,
        mixed_trace_rows=mixed_trace_rows,
        mixed_trace_summary_rows=mixed_trace_summary_rows,
        residency_summary_rows=residency_summary_rows,
    ):
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
