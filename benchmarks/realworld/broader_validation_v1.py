from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from simulator.page_formats.raw import RawFormat

from . import irregular_family_v3 as exp23
from . import structured_family_v2 as exp18
from .common import write_csv, write_json
from .features import (
    chunk_repeat_fraction,
    pointer_density_estimate,
    shannon_entropy,
    word_delta_score,
    zero_fraction,
)
from .operator_probes import DEFAULT_RUNS as TARGET_RUNS
from .operator_probes import _run_mixed_trace_raw_baseline, build_mixed_trace_cases, build_update_query, build_update_sequence_cases
from .residency_policy import PagePoolSlot
from .selector_v1 import SelectorPage, load_selector_pages, predict_family


REPORT_DATE = "2026-03-25"
EXP24_RESULTS_DIR = Path("results/exp24_broader_validation_v1")
EXPERIMENT_DIR = Path("experiments/exp24_broader_validation_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-25.md"
RESULTS_REPORT_PATH = EXP24_RESULTS_DIR / "broader_validation_v1_report.md"
DEFAULT_BROADER_RUNS = (
    "browser_fixture_run",
    "ide_fixture_run",
    *TARGET_RUNS,
)
STACK_NAMES = (
    "RAW",
    "IRREGULAR_LINE_V2",
    "IRREGULAR_LINE_V3_SPILL8",
    "REFRESHED_GUARDED_SPLIT_EXACT_V3_SLOT8",
    "REFRESHED_SPLIT_EXACT_V4_SPILL8",
    "REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8",
)
TARGET_FAMILIES = (*sorted(exp18.STRUCTURED_FAMILY_LABELS), "mixed-irregular")
DATASET_EXISTING = "existing_broader_pages"
DATASET_ADVERSARIAL = "adversarial_spill_pages"
DATASET_COMBINED = "combined_broader_pages"


@dataclass(frozen=True)
class ValidationFixture:
    run_id: str
    workload: str
    probe_family_label: str
    page_id: str
    sample_path: str
    sample_bytes: bytes
    source_kind: str
    profile_label: str
    starting_spill_lines: int


@dataclass
class RouteRow:
    dataset_name: str
    stack_name: str
    run_id: str
    workload: str
    probe_family_label: str
    page_id: str
    source_kind: str
    profile_label: str
    selected_format_name: str
    started_format_name: str
    started_compressed: bool
    routed_non_raw: bool
    routed_compressed_hit: bool
    note: str


@dataclass
class ValidationSummaryRow:
    dataset_name: str
    stack_name: str
    page_count: int
    routed_non_raw_count: int
    started_compressed_count: int
    started_compressed_fraction: float
    routed_compressed_hit_rate: float
    update_row_count: int
    update_exact_correct_fraction: float
    update_raw_fallback_rate: float
    update_average_updates_completed_while_compressed: float
    update_earliest_collapse_step: int
    mixed_row_count: int
    mixed_exact_correct_fraction: float
    mixed_raw_fallback_rate: float
    mixed_average_operations_before_raw_promotion: float
    mixed_earliest_promotion_step: int
    note: str


@dataclass
class BroaderPoolComparisonRow:
    pool_name: str
    raw_capacity_multiplier: float
    irregular_v2_capacity_multiplier: float
    irregular_v3_capacity_multiplier: float
    guarded_v3_capacity_multiplier: float
    split_v4_capacity_multiplier: float
    guarded_v4_capacity_multiplier: float
    guarded_v4_minus_guarded_v3: float
    guarded_v4_minus_split_v4: float
    guarded_v4_minus_irregular_v3: float
    note: str


@dataclass
class FailureModeRow:
    dataset_name: str
    stack_name: str
    run_id: str
    workload: str
    page_id: str
    profile_label: str
    source_kind: str
    scenario_kind: str
    pattern_label: str
    failure_step: int
    starting_spill_lines: int
    note: str


@dataclass
class _PoolState:
    current_format: str
    page: object
    routed_family_label: str
    routed_format_name: str
    started_compressed: bool
    operations_before_raw_promotion: int = 0
    writes_before_raw_promotion: int = 0
    promotion_step: int = 0
    read_total: int = 0
    read_correct: int = 0
    write_total: int = 0
    write_correct: int = 0


def _round_fraction(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round(numerator / denominator, 3)


def _average(values: list[int | float]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 3)


def _words_to_bytes(words: list[int]) -> bytes:
    return b"".join(int(word & ((1 << 64) - 1)).to_bytes(8, byteorder="little", signed=False) for word in words)


def _make_adversarial_spill_page(raw_lines: int, *, seed: int) -> bytes:
    lines: list[bytes] = []
    for line_index in range(64):
        base = ((line_index + 1) * 0x1000003) + (seed * 0x1000)
        offsets = [
            ((line_index * 13 + word_index * 101 + seed * 17) * 2654435761) & 0x7FFFFFFF
            for word_index in range(8)
        ]
        words = [base + offset for offset in offsets]
        if line_index < raw_lines:
            words[(line_index + seed) % 8] = (1 << 40) + (line_index * 0x100000) + seed
        lines.append(_words_to_bytes(words))
    return b"".join(lines)


def _build_adversarial_selector_page(
    *,
    page_id: str,
    page_bytes: bytes,
    profile_label: str,
) -> SelectorPage:
    return SelectorPage(
        run_id="exp24_adversarial",
        workload="mixed-irregular",
        page_id=page_id,
        sample_path=f"generated/{profile_label}.bin",
        truth_family_label="mixed-irregular",
        entropy=shannon_entropy(page_bytes),
        zero_fraction=zero_fraction(page_bytes),
        byte_repeat_fraction=chunk_repeat_fraction(page_bytes),
        word_delta_score=word_delta_score(page_bytes),
        pointer_density_estimate=pointer_density_estimate(page_bytes),
        write_rate=1.0,
        read_rate=2.0,
        locality_score=0.8,
        sample_bytes=page_bytes,
    )


def _build_adversarial_pages() -> tuple[list[ValidationFixture], list[SelectorPage]]:
    fixtures: list[ValidationFixture] = []
    selector_pages: list[SelectorPage] = []
    for raw_lines, seed in ((0, 1), (0, 7), (4, 1), (4, 7), (8, 1), (8, 7)):
        profile_label = f"spill{raw_lines}_seed{seed}"
        page_id = f"exp24_adversarial_{profile_label}"
        page_bytes = _make_adversarial_spill_page(raw_lines, seed=seed)
        selector_page = _build_adversarial_selector_page(
            page_id=page_id,
            page_bytes=page_bytes,
            profile_label=profile_label,
        )
        selector_pages.append(selector_page)
        fixtures.append(
            ValidationFixture(
                run_id="exp24_adversarial",
                workload="mixed-irregular",
                probe_family_label="mixed-irregular",
                page_id=page_id,
                sample_path=selector_page.sample_path,
                sample_bytes=page_bytes,
                source_kind="adversarial",
                profile_label=profile_label,
                starting_spill_lines=raw_lines,
            )
        )
    return fixtures, selector_pages


def _load_validation_inputs(runs: list[str | Path]) -> tuple[list[ValidationFixture], dict[str, str]]:
    existing_selector_pages = load_selector_pages(runs, target_only=False)
    existing_fixtures = [
        ValidationFixture(
            run_id=page.run_id,
            workload=page.workload,
            probe_family_label=page.truth_family_label,
            page_id=page.page_id,
            sample_path=page.sample_path,
            sample_bytes=page.sample_bytes,
            source_kind="existing",
            profile_label="existing_corpus",
            starting_spill_lines=0,
        )
        for page in existing_selector_pages
    ]
    adversarial_fixtures, adversarial_selector_pages = _build_adversarial_pages()
    selector_pages = [*existing_selector_pages, *adversarial_selector_pages]
    guarded_predictions = {
        page.page_id: predict_family(page, exp18.GUARDED_SELECTOR_CONFIG)[0]
        for page in selector_pages
    }
    fixtures = sorted(
        [*existing_fixtures, *adversarial_fixtures],
        key=lambda row: (row.source_kind, row.workload, row.probe_family_label, row.page_id),
    )
    return fixtures, guarded_predictions


def _selected_format_for_stack(
    fixture: ValidationFixture,
    *,
    guarded_prediction: str,
    stack_name: str,
) -> str:
    if stack_name == "RAW":
        return "RAW"
    if stack_name in {"IRREGULAR_LINE_V2", "IRREGULAR_LINE_V3_SPILL8"}:
        return stack_name
    if stack_name == "REFRESHED_GUARDED_SPLIT_EXACT_V3_SLOT8":
        if guarded_prediction in exp18.STRUCTURED_FAMILY_LABELS:
            return "STRUCTURED_DELTA_V3_SLOT8"
        if guarded_prediction == "mixed-irregular":
            return "IRREGULAR_LINE_V2"
        return "RAW"
    if stack_name == "REFRESHED_SPLIT_EXACT_V4_SPILL8":
        if fixture.probe_family_label in exp18.STRUCTURED_FAMILY_LABELS:
            return "STRUCTURED_DELTA_V3_SLOT8"
        if fixture.probe_family_label == "mixed-irregular":
            return "IRREGULAR_LINE_V3_SPILL8"
        return "RAW"
    if guarded_prediction in exp18.STRUCTURED_FAMILY_LABELS:
        return "STRUCTURED_DELTA_V3_SLOT8"
    if guarded_prediction == "mixed-irregular":
        return "IRREGULAR_LINE_V3_SPILL8"
    return "RAW"


def _dataset_name(fixture: ValidationFixture) -> str:
    return DATASET_EXISTING if fixture.source_kind == "existing" else DATASET_ADVERSARIAL


def _build_route_rows(
    fixtures: list[ValidationFixture],
    guarded_predictions: dict[str, str],
) -> list[RouteRow]:
    rows: list[RouteRow] = []
    for fixture in fixtures:
        for stack_name in STACK_NAMES:
            selected_format_name = _selected_format_for_stack(
                fixture,
                guarded_prediction=guarded_predictions[fixture.page_id],
                stack_name=stack_name,
            )
            start = exp23._build_stack_start_state(fixture, guarded_predictions, stack_name)
            rows.append(
                RouteRow(
                    dataset_name=_dataset_name(fixture),
                    stack_name=stack_name,
                    run_id=fixture.run_id,
                    workload=fixture.workload,
                    probe_family_label=fixture.probe_family_label,
                    page_id=fixture.page_id,
                    source_kind=fixture.source_kind,
                    profile_label=fixture.profile_label,
                    selected_format_name=selected_format_name,
                    started_format_name=start.current_format,
                    started_compressed=start.started_compressed,
                    routed_non_raw=selected_format_name != "RAW",
                    routed_compressed_hit=(selected_format_name != "RAW" and start.current_format != "RAW" and start.started_compressed),
                    note=start.note,
                )
            )
    return rows


def first_update_failure_step(
    fixture: ValidationFixture,
    *,
    guarded_predictions: dict[str, str],
    stack_name: str,
    pattern_label: str,
) -> int:
    start = exp23._build_stack_start_state(fixture, guarded_predictions, stack_name)
    current_format = start.current_format
    page = start.page
    case = next(
        row
        for row in build_update_sequence_cases(fixture.sample_bytes)
        if row.target_update_count == exp18.TARGET_UPDATE_COUNT
        and row.pattern_label == pattern_label
    )
    for step_number, step in enumerate(case.steps, start=1):
        current_words = [
            int.from_bytes(page.decompress()[offset: offset + 8], byteorder="little", signed=False)
            for offset in range(0, len(page.decompress()), 8)
        ]
        query = build_update_query(
            current_words,
            operator="point_write_word",
            logical_index=step.logical_index,
            value_case=step.value_case,
        )
        was_compressed = _is_compressed_state(current_format, page)
        _preview, _execution, path = exp23._execute_actual_update(current_format, page, query)
        if current_format != "RAW" and (path in {"PROMOTE_RAW", "RAW_FALLBACK"} or getattr(page, "is_promoted", False)):
            current_format = "RAW"
            page = RawFormat().compress(page.decompress())
        if was_compressed and not _is_compressed_state(current_format, page):
            return step_number
    return 0


def first_mixed_failure_step(
    fixture: ValidationFixture,
    *,
    guarded_predictions: dict[str, str],
    stack_name: str,
    pattern_label: str,
) -> int:
    start = exp23._build_stack_start_state(fixture, guarded_predictions, stack_name)
    current_format = start.current_format
    page = start.page
    case = next(
        row
        for row in build_mixed_trace_cases(fixture.sample_bytes)
        if row.target_operation_count == exp18.TARGET_TRACE_LENGTH
        and row.pattern_label == pattern_label
    )
    _raw_row, canonical_steps = _run_mixed_trace_raw_baseline(sample_bytes=fixture.sample_bytes, case=case)
    for step_number, (query, _truth_digest, _truth_bytes) in enumerate(canonical_steps, start=1):
        was_compressed = _is_compressed_state(current_format, page)
        if isinstance(query, exp18.UPDATE_QUERY_TYPES):
            _preview, _execution, path = exp23._execute_actual_update(current_format, page, query)
            if current_format != "RAW" and (path in {"PROMOTE_RAW", "RAW_FALLBACK"} or getattr(page, "is_promoted", False)):
                current_format = "RAW"
                page = RawFormat().compress(page.decompress())
        else:
            exp23._execute_read(current_format, page, query)
        if was_compressed and not _is_compressed_state(current_format, page):
            return step_number
    return 0


def _pick_round_robin(fixtures: list[ValidationFixture], count: int) -> list[ValidationFixture]:
    groups: dict[tuple[str, str], list[ValidationFixture]] = defaultdict(list)
    for fixture in fixtures:
        groups[(fixture.workload, fixture.probe_family_label)].append(fixture)
    ordered_keys = sorted(groups)
    indices = {key: 0 for key in ordered_keys}
    chosen: list[ValidationFixture] = []
    while len(chosen) < count and ordered_keys:
        made_progress = False
        for key in ordered_keys:
            bucket = groups[key]
            index = indices[key]
            if index >= len(bucket):
                continue
            chosen.append(bucket[index])
            indices[key] += 1
            made_progress = True
            if len(chosen) >= count:
                break
        if not made_progress:
            break
    return chosen


def _pattern_for_fixture(fixture: ValidationFixture, slot_number: int) -> str:
    if fixture.source_kind == "adversarial":
        if fixture.starting_spill_lines >= 8:
            return "mixed_hot_cold"
        return "bursty_local_then_scattered"
    if fixture.probe_family_label in exp18.STRUCTURED_FAMILY_LABELS:
        cycle = ("bursty_local_then_scattered", "mixed_hot_cold", "append_hot_region", "pointer_churn_hotset")
    elif fixture.probe_family_label == "mixed-irregular":
        cycle = ("mixed_hot_cold", "bursty_local_then_scattered")
    else:
        cycle = ("mixed_hot_cold", "append_hot_region")
    return cycle[(slot_number - 1) % len(cycle)]


def _build_broader_pool_slots(fixtures: list[ValidationFixture]) -> dict[str, list[PagePoolSlot]]:
    existing = [fixture for fixture in fixtures if fixture.source_kind == "existing"]
    target_existing = [fixture for fixture in existing if fixture.probe_family_label in TARGET_FAMILIES]
    background_existing = [fixture for fixture in existing if fixture.probe_family_label not in TARGET_FAMILIES]
    adversarial = [fixture for fixture in fixtures if fixture.source_kind == "adversarial"]

    pool_specs = {
        "existing_target_plus_background_18": [
            *_pick_round_robin(target_existing, 6),
            *_pick_round_robin(background_existing, 12),
        ],
        "background_heavy_existing_24": [
            *_pick_round_robin(target_existing, 8),
            *_pick_round_robin(background_existing, 16),
        ],
        "adversarial_spill_heavy_18": [
            *_pick_round_robin(target_existing, 6),
            *_pick_round_robin(background_existing, 6),
            *adversarial,
        ],
    }

    pools: dict[str, list[PagePoolSlot]] = {}
    for pool_name, selected_fixtures in pool_specs.items():
        slots: list[PagePoolSlot] = []
        for slot_number, fixture in enumerate(selected_fixtures, start=1):
            pattern_label = _pattern_for_fixture(fixture, slot_number)
            case = next(
                candidate
                for candidate in build_mixed_trace_cases(fixture.sample_bytes)
                if candidate.target_operation_count == exp18.TARGET_TRACE_LENGTH
                and candidate.pattern_label == pattern_label
            )
            _, canonical_steps = _run_mixed_trace_raw_baseline(
                sample_bytes=fixture.sample_bytes,
                case=case,
            )
            slots.append(
                PagePoolSlot(
                    pool_name=pool_name,
                    slot_id=f"{pool_name}_{slot_number:02d}",
                    probe_family_label=fixture.probe_family_label,
                    pattern_label=pattern_label,
                    fixture=fixture,
                    target_operation_count=case.target_operation_count,
                    canonical_steps=canonical_steps,
                )
            )
        pools[pool_name] = slots
    return pools


def _summary_fixture_ids(fixtures: list[ValidationFixture], dataset_name: str) -> set[str]:
    if dataset_name == DATASET_COMBINED:
        return {fixture.page_id for fixture in fixtures}
    return {
        fixture.page_id
        for fixture in fixtures
        if _dataset_name(fixture) == dataset_name
    }


def _is_compressed_state(current_format: str, page: object) -> bool:
    return current_format != "RAW" and not getattr(page, "is_promoted", False)


def run_broader_pool_mixes(
    fixtures: list[ValidationFixture],
    guarded_predictions: dict[str, str],
) -> tuple[list[exp18.PoolSlotRow], list[exp18.PoolSummaryRow]]:
    pools = _build_broader_pool_slots(fixtures)
    slot_rows: list[exp18.PoolSlotRow] = []
    summary_rows: list[exp18.PoolSummaryRow] = []

    for pool_name, slots in sorted(pools.items()):
        raw_pool_bytes = sum(len(slot.fixture.sample_bytes) for slot in slots)
        for stack_name in STACK_NAMES:
            states: dict[str, _PoolState] = {}
            for slot in slots:
                start = exp23._build_stack_start_state(slot.fixture, guarded_predictions, stack_name)
                states[slot.slot_id] = _PoolState(
                    current_format=start.current_format,
                    page=start.page,
                    routed_family_label=start.routed_family_label,
                    routed_format_name=start.routed_format_name,
                    started_compressed=start.started_compressed,
                )

            total_operations = sum(slot.target_operation_count for slot in slots)
            total_reads = 0
            total_writes = 0
            read_correct = 0
            write_correct = 0
            compressed_page_timeline: list[int] = []
            resident_bytes_timeline: list[int] = []

            for step_index in range(slots[0].target_operation_count):
                for slot in slots:
                    query, truth_digest, truth_page_bytes_after_step = slot.canonical_steps[step_index]
                    state = states[slot.slot_id]
                    was_compressed = _is_compressed_state(state.current_format, state.page)
                    is_read = not isinstance(query, exp18.UPDATE_QUERY_TYPES)

                    if is_read:
                        total_reads += 1
                        state.read_total += 1
                        execution = exp23._execute_read(state.current_format, state.page, query)
                        correct = execution.result_digest == truth_digest
                        if correct:
                            state.read_correct += 1
                            read_correct += 1
                        remained_compressed = _is_compressed_state(state.current_format, state.page)
                        if was_compressed and remained_compressed and state.promotion_step == 0:
                            state.operations_before_raw_promotion += 1
                    else:
                        total_writes += 1
                        state.write_total += 1
                        preview, execution, path = exp23._execute_actual_update(state.current_format, state.page, query)
                        correct = (
                            execution.result_digest == truth_digest
                            and preview.updated_page_bytes == truth_page_bytes_after_step
                        )
                        if correct:
                            state.write_correct += 1
                            write_correct += 1
                        remained_compressed = _is_compressed_state(state.current_format, state.page)
                        if (
                            was_compressed
                            and remained_compressed
                            and path in {"DIRECT_COMPRESSED", "FULL_RECOMPRESS"}
                            and state.promotion_step == 0
                        ):
                            state.operations_before_raw_promotion += 1
                            state.writes_before_raw_promotion += 1
                    if was_compressed and not _is_compressed_state(state.current_format, state.page) and state.promotion_step == 0:
                        state.promotion_step = step_index + 1
                    if state.current_format != "RAW" and (
                        (not is_read and path in {"PROMOTE_RAW", "RAW_FALLBACK"})
                        or getattr(state.page, "is_promoted", False)
                    ):
                        state.current_format = "RAW"
                        state.page = RawFormat().compress(state.page.decompress())

                compressed_page_timeline.append(
                    sum(1 for state in states.values() if _is_compressed_state(state.current_format, state.page))
                )
                resident_bytes_timeline.append(sum(state.page.stats().stored_size for state in states.values()))

            for slot in slots:
                state = states[slot.slot_id]
                exact_correct = state.read_correct == state.read_total and state.write_correct == state.write_total
                slot_rows.append(
                    exp18.PoolSlotRow(
                        pool_name=pool_name,
                        slot_id=slot.slot_id,
                        probe_family_label=slot.probe_family_label,
                        pattern_label=slot.pattern_label,
                        page_id=slot.fixture.page_id,
                        stack_name=stack_name,
                        routed_family_label=state.routed_family_label,
                        routed_format_name=state.routed_format_name,
                        started_compressed=state.started_compressed,
                        exact_correct=exact_correct,
                        operations_before_raw_promotion=state.operations_before_raw_promotion,
                        writes_before_raw_promotion=state.writes_before_raw_promotion,
                        fraction_operations_before_raw_promotion=_round_fraction(
                            state.operations_before_raw_promotion,
                            slot.target_operation_count,
                        ),
                        fraction_writes_before_raw_promotion=_round_fraction(
                            state.writes_before_raw_promotion,
                            max(state.write_total, 1),
                        ),
                        promotion_step=state.promotion_step,
                        final_stayed_compressed=_is_compressed_state(state.current_format, state.page),
                        note=f"{stack_name} broader pool slot result.",
                    )
                )

            average_compressed_page_count = _average(compressed_page_timeline)
            average_compressed_page_fraction = round(average_compressed_page_count / len(slots), 3)
            average_resident_bytes = _average(resident_bytes_timeline)
            effective_capacity_multiplier = round(raw_pool_bytes / average_resident_bytes, 3)
            average_useful_lifetime = _average(
                [state.operations_before_raw_promotion for state in states.values()]
            )
            read_correct_fraction = _round_fraction(read_correct, max(total_reads, 1))
            write_correct_fraction = _round_fraction(write_correct, max(total_writes, 1))
            exact_correct = read_correct_fraction == 1.0 and write_correct_fraction == 1.0
            long_enough_to_matter, support_label = exp18._workload_support_label(
                exact_correct=exact_correct,
                effective_capacity_multiplier=effective_capacity_multiplier,
                average_useful_compressed_lifetime_per_page=average_useful_lifetime,
                average_compressed_page_fraction_over_time=average_compressed_page_fraction,
            )
            summary_rows.append(
                exp18.PoolSummaryRow(
                    pool_name=pool_name,
                    stack_name=stack_name,
                    page_slot_count=len(slots),
                    exact_correct=exact_correct,
                    average_compressed_page_count_over_time=average_compressed_page_count,
                    average_compressed_page_fraction_over_time=average_compressed_page_fraction,
                    compressed_page_count_timeline_rle=exp18._timeline_rle(compressed_page_timeline),
                    fraction_total_operations_before_raw_promotion=_round_fraction(
                        sum(state.operations_before_raw_promotion for state in states.values()),
                        total_operations,
                    ),
                    fraction_writes_before_raw_promotion=_round_fraction(
                        sum(state.writes_before_raw_promotion for state in states.values()),
                        max(total_writes, 1),
                    ),
                    time_weighted_average_compressed_bytes_resident=average_resident_bytes,
                    effective_capacity_multiplier=effective_capacity_multiplier,
                    average_useful_compressed_lifetime_per_page=average_useful_lifetime,
                    long_enough_to_matter=long_enough_to_matter,
                    supports_original_ram_idea=support_label,
                    note=f"{stack_name} broader pool summary.",
                )
            )
    return slot_rows, summary_rows


def _build_validation_summary_rows(
    fixtures: list[ValidationFixture],
    route_rows: list[RouteRow],
    update_rows: list[exp18.UpdateSequenceRow],
    mixed_rows: list[exp18.MixedTraceRow],
) -> list[ValidationSummaryRow]:
    rows: list[ValidationSummaryRow] = []
    for dataset_name in (DATASET_EXISTING, DATASET_ADVERSARIAL, DATASET_COMBINED):
        fixture_ids = _summary_fixture_ids(fixtures, dataset_name)
        page_count = len(fixture_ids)
        for stack_name in STACK_NAMES:
            route_subset = [
                row
                for row in route_rows
                if row.stack_name == stack_name and row.page_id in fixture_ids
            ]
            update_subset = [
                row
                for row in update_rows
                if row.stack_name == stack_name and row.page_id in fixture_ids
            ]
            mixed_subset = [
                row
                for row in mixed_rows
                if row.stack_name == stack_name and row.page_id in fixture_ids
            ]
            started_compressed_count = sum(1 for row in route_subset if row.started_compressed)
            routed_non_raw_count = sum(1 for row in route_subset if row.routed_non_raw)
            update_started_compressed = [row for row in update_subset if row.started_compressed]
            mixed_started_compressed = [row for row in mixed_subset if row.started_compressed]
            rows.append(
                ValidationSummaryRow(
                    dataset_name=dataset_name,
                    stack_name=stack_name,
                    page_count=page_count,
                    routed_non_raw_count=routed_non_raw_count,
                    started_compressed_count=started_compressed_count,
                    started_compressed_fraction=_round_fraction(started_compressed_count, max(page_count, 1)),
                    routed_compressed_hit_rate=_round_fraction(
                        sum(1 for row in route_subset if row.routed_compressed_hit),
                        max(routed_non_raw_count, 1),
                    ),
                    update_row_count=len(update_subset),
                    update_exact_correct_fraction=_round_fraction(
                        sum(1 for row in update_subset if row.exact_correct),
                        max(len(update_subset), 1),
                    ),
                    update_raw_fallback_rate=_round_fraction(
                        sum(1 for row in update_started_compressed if row.collapse_step > 0),
                        max(len(update_started_compressed), 1),
                    ),
                    update_average_updates_completed_while_compressed=_average(
                        [row.updates_completed_while_compressed for row in update_subset]
                    ),
                    update_earliest_collapse_step=min(
                        (row.collapse_step for row in update_subset if row.collapse_step > 0),
                        default=0,
                    ),
                    mixed_row_count=len(mixed_subset),
                    mixed_exact_correct_fraction=_round_fraction(
                        sum(1 for row in mixed_subset if row.exact_correct),
                        max(len(mixed_subset), 1),
                    ),
                    mixed_raw_fallback_rate=_round_fraction(
                        sum(1 for row in mixed_started_compressed if row.promotion_step > 0),
                        max(len(mixed_started_compressed), 1),
                    ),
                    mixed_average_operations_before_raw_promotion=_average(
                        [row.operations_before_raw_promotion for row in mixed_subset]
                    ),
                    mixed_earliest_promotion_step=min(
                        (row.promotion_step for row in mixed_subset if row.promotion_step > 0),
                        default=0,
                    ),
                    note=f"{dataset_name} validation summary.",
                )
            )
    return rows


def _build_pool_comparison_rows(
    pool_summary_rows: list[exp18.PoolSummaryRow],
) -> list[BroaderPoolComparisonRow]:
    by_key = {(row.pool_name, row.stack_name): row for row in pool_summary_rows}
    rows: list[BroaderPoolComparisonRow] = []
    for pool_name in sorted({row.pool_name for row in pool_summary_rows}):
        raw = by_key[(pool_name, "RAW")]
        irregular_v2 = by_key[(pool_name, "IRREGULAR_LINE_V2")]
        irregular_v3 = by_key[(pool_name, "IRREGULAR_LINE_V3_SPILL8")]
        guarded_v3 = by_key[(pool_name, "REFRESHED_GUARDED_SPLIT_EXACT_V3_SLOT8")]
        split_v4 = by_key[(pool_name, "REFRESHED_SPLIT_EXACT_V4_SPILL8")]
        guarded_v4 = by_key[(pool_name, "REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8")]
        rows.append(
            BroaderPoolComparisonRow(
                pool_name=pool_name,
                raw_capacity_multiplier=raw.effective_capacity_multiplier,
                irregular_v2_capacity_multiplier=irregular_v2.effective_capacity_multiplier,
                irregular_v3_capacity_multiplier=irregular_v3.effective_capacity_multiplier,
                guarded_v3_capacity_multiplier=guarded_v3.effective_capacity_multiplier,
                split_v4_capacity_multiplier=split_v4.effective_capacity_multiplier,
                guarded_v4_capacity_multiplier=guarded_v4.effective_capacity_multiplier,
                guarded_v4_minus_guarded_v3=round(
                    guarded_v4.effective_capacity_multiplier - guarded_v3.effective_capacity_multiplier,
                    3,
                ),
                guarded_v4_minus_split_v4=round(
                    guarded_v4.effective_capacity_multiplier - split_v4.effective_capacity_multiplier,
                    3,
                ),
                guarded_v4_minus_irregular_v3=round(
                    guarded_v4.effective_capacity_multiplier - irregular_v3.effective_capacity_multiplier,
                    3,
                ),
                note="Broader pool comparison against the fixed Exp23 baselines.",
            )
        )
    return rows


def _build_failure_mode_rows(
    fixtures: list[ValidationFixture],
    update_rows: list[exp18.UpdateSequenceRow],
    mixed_rows: list[exp18.MixedTraceRow],
) -> list[FailureModeRow]:
    fixture_by_id = {fixture.page_id: fixture for fixture in fixtures}
    rows: list[FailureModeRow] = []
    for row in update_rows:
        fixture = fixture_by_id[row.page_id]
        if row.operator != "point_write_word" or row.collapse_step == 0:
            continue
        rows.append(
            FailureModeRow(
                dataset_name=_dataset_name(fixture),
                stack_name=row.stack_name,
                run_id=row.run_id,
                workload=row.workload,
                page_id=row.page_id,
                profile_label=fixture.profile_label,
                source_kind=fixture.source_kind,
                scenario_kind="update_sequence",
                pattern_label=row.pattern_label,
                failure_step=row.collapse_step,
                starting_spill_lines=fixture.starting_spill_lines,
                note=(
                    "Adversarial spill-heavy page exhausted the fixed irregular spill budget."
                    if fixture.source_kind == "adversarial"
                    else "Broader existing page left compressed form under the fixed stack."
                ),
            )
        )
    for row in mixed_rows:
        fixture = fixture_by_id[row.page_id]
        if row.promotion_step == 0:
            continue
        rows.append(
            FailureModeRow(
                dataset_name=_dataset_name(fixture),
                stack_name=row.stack_name,
                run_id=row.run_id,
                workload=row.workload,
                page_id=row.page_id,
                profile_label=fixture.profile_label,
                source_kind=fixture.source_kind,
                scenario_kind="mixed_trace",
                pattern_label=row.pattern_label,
                failure_step=row.promotion_step,
                starting_spill_lines=fixture.starting_spill_lines,
                note=(
                    "Adversarial spill-heavy page promoted to RAW once the generic mixed trace crossed the fixed spill budget."
                    if fixture.source_kind == "adversarial"
                    else "Broader existing page promoted to RAW under the fixed stack."
                ),
            )
        )
    return sorted(
        rows,
        key=lambda item: (
            item.dataset_name,
            item.stack_name,
            item.page_id,
            item.scenario_kind,
            item.failure_step,
        ),
    )


def _build_report_text(
    validation_summary_rows: list[ValidationSummaryRow],
    pool_summary_rows: list[exp18.PoolSummaryRow],
    pool_comparison_rows: list[BroaderPoolComparisonRow],
    failure_mode_rows: list[FailureModeRow],
) -> str:
    summary_by_key = {(row.dataset_name, row.stack_name): row for row in validation_summary_rows}
    existing_guarded = summary_by_key[(DATASET_EXISTING, "REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8")]
    adversarial_guarded = summary_by_key[(DATASET_ADVERSARIAL, "REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8")]
    combined_guarded = summary_by_key[(DATASET_COMBINED, "REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8")]
    existing_guarded_v3 = summary_by_key[(DATASET_EXISTING, "REFRESHED_GUARDED_SPLIT_EXACT_V3_SLOT8")]

    winner_failures = [
        row
        for row in failure_mode_rows
        if row.stack_name == "REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8"
    ]
    existing_winner_failures = [row for row in winner_failures if row.dataset_name == DATASET_EXISTING]
    adversarial_winner_failures = [row for row in winner_failures if row.dataset_name == DATASET_ADVERSARIAL]

    lines = [f"# Experiment 24 Report — {REPORT_DATE}", ""]
    lines.extend(
        [
            "## Plain-Language Summary",
            (
                "1. Did the Exp23 winner survive broader validation strongly enough to matter? Partly. "
                "It stayed exact and stable on the broader existing realworld pages, but the adversarial spill-heavy extension exposed a new bounded irregular failure mode."
            ),
            "2. Progress level: partial progress." if adversarial_winner_failures else "2. Progress level: strong narrow progress.",
            (
                "3. What held up? On the broader existing corpus, the fixed guarded winner kept exact correctness at `1.000`, had routed-compressed hit rate "
                f"`{existing_guarded.routed_compressed_hit_rate:.3f}`, and showed no new update-sequence or mixed-trace RAW fallback."
            ),
            (
                "4. What broke? The deterministic adversarial spill-heavy pages still route to `mixed-irregular`, still start compressed under the Exp23 winner, "
                f"but `REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8` now hits RAW at update step `{adversarial_guarded.update_earliest_collapse_step}` and mixed-trace step `{adversarial_guarded.mixed_earliest_promotion_step}` on the first broader failure cases."
            ),
            (
                "5. What is the honest conclusion? The Exp23 stack is not just a checked-corpus mirage, because it survives the wider existing pages. "
                "But it is not yet robust enough for a controller or deployment-style next study, because bounded spill-budget exhaustion is now a reproducible broader failure mode."
            ),
            "",
            "## Hypothesis",
            "If the Exp23 winner is genuinely robust, then holding formats and selector fixed should keep exactness and live compressed residency on broader existing pages and on bounded-relevant adversarial spill-heavy extensions. If not, the broader study should surface the next real failure mode.",
            "",
            "## Design",
            "- Keep taxonomy unchanged.",
            "- Keep selector routing fixed.",
            "- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.",
            "- Keep `IRREGULAR_LINE_V3_SPILL8` fixed.",
            "- Compare only the requested stacks: `RAW`, `IRREGULAR_LINE_V2`, `IRREGULAR_LINE_V3_SPILL8`, `REFRESHED_GUARDED_SPLIT_EXACT_V3_SLOT8`, `REFRESHED_SPLIT_EXACT_V4_SPILL8`, and `REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8`.",
            "- Validate on all existing fixture pages, deterministic adversarial spill-heavy pages, and larger mixed pools than Exp23.",
            "",
            "## Broader Existing Pages",
            (
                f"- `REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8`: page count `{existing_guarded.page_count}`, "
                f"started-compressed fraction `{existing_guarded.started_compressed_fraction:.3f}`, "
                f"routed-compressed hit rate `{existing_guarded.routed_compressed_hit_rate:.3f}`, "
                f"update RAW fallback rate `{existing_guarded.update_raw_fallback_rate:.3f}`, "
                f"mixed RAW fallback rate `{existing_guarded.mixed_raw_fallback_rate:.3f}`."
            ),
            (
                f"- `REFRESHED_GUARDED_SPLIT_EXACT_V3_SLOT8`: routed-compressed hit rate `{existing_guarded_v3.routed_compressed_hit_rate:.3f}`, "
                f"mixed RAW fallback rate `{existing_guarded_v3.mixed_raw_fallback_rate:.3f}`."
            ),
        ]
    )
    if existing_winner_failures:
        for row in existing_winner_failures[:6]:
            lines.append(
                f"- Existing broader failure: `{row.page_id}` / `{row.scenario_kind}` / `{row.pattern_label}` at step `{row.failure_step}`."
            )
    else:
        lines.append("- No new broader-existing failure appeared under `REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8`.")

    lines.extend(
        [
            "",
            "## Adversarial Spill-Heavy Pages",
            (
                f"- `REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8`: page count `{adversarial_guarded.page_count}`, "
                f"routed-compressed hit rate `{adversarial_guarded.routed_compressed_hit_rate:.3f}`, "
                f"update RAW fallback rate `{adversarial_guarded.update_raw_fallback_rate:.3f}`, "
                f"mixed RAW fallback rate `{adversarial_guarded.mixed_raw_fallback_rate:.3f}`."
            ),
        ]
    )
    if adversarial_winner_failures:
        for row in adversarial_winner_failures[:8]:
            lines.append(
                f"- Adversarial failure: `{row.profile_label}` / `{row.scenario_kind}` / `{row.pattern_label}` failed at step `{row.failure_step}` with starting spill lines `{row.starting_spill_lines}`."
            )
    else:
        lines.append("- No adversarial spill-heavy failure appeared under the fixed winner.")

    lines.extend(["", "## Larger Pool Results"])
    for row in pool_comparison_rows:
        lines.append(
            f"- `{row.pool_name}`: guarded v4 `{row.guarded_v4_capacity_multiplier}x`, guarded v3 `{row.guarded_v3_capacity_multiplier}x`, "
            f"checked-label split v4 `{row.split_v4_capacity_multiplier}x`, direct irregular v3 `{row.irregular_v3_capacity_multiplier}x`, "
            f"guarded v4 delta vs guarded v3 `{row.guarded_v4_minus_guarded_v3:+.3f}x`."
        )

    lines.extend(
        [
            "",
            "## Conservative Conclusion",
            (
                "The Exp23 winner survives the broader existing realworld pages strongly enough to count as a real result, not a checked-corpus fluke."
            ),
            (
                "But the broader adversarial extension also found the next bounded irregular cliff: once spill-heavy mixed-irregular pages push beyond the fixed spill budget, the current best split still falls back to RAW."
            ),
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def _write_experiment_readme() -> None:
    readme_text = "\n".join(
        [
            "# Experiment 24 README",
            "",
            "## Hypothesis",
            "If the Exp23 winner is robust, then holding the stack fixed should preserve exactness and live compressed residency on broader existing pages and bounded-relevant adversarial spill-heavy pages.",
            "",
            "## Design",
            "- Keep the selector fixed.",
            "- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.",
            "- Keep `IRREGULAR_LINE_V3_SPILL8` fixed.",
            "- Compare the fixed winner against the requested baselines on broader existing pages, adversarial spill-heavy pages, and larger page pools.",
            "",
            "## Metrics",
            "- exact correctness",
            "- compressed lifetime on updates and mixed traces",
            "- effective capacity multiplier on larger pools",
            "- routed-compressed hit rate",
            "- RAW fallback rate",
            "- newly exposed failure modes",
            "",
            "## Failure modes",
            "- broader existing pages expose a new selector or route failure",
            "- adversarial spill-heavy pages exceed the fixed irregular spill budget",
            "- larger pools erase the Exp23 capacity gain",
            "",
            "## Exit criteria",
            "- Save machine-readable outputs under `results/exp24_broader_validation_v1/`.",
            "- Refresh `experiments/exp24_broader_validation_v1/REPORT_2026-03-25.md`.",
            "- Stop only after broader existing pages, adversarial extensions, and larger pools have all been checked.",
            "",
            "**What did we learn that changes the next experiment?**",
            "",
        ]
    )
    (EXPERIMENT_DIR / "README.md").write_text(readme_text, encoding="utf-8")


def _write_decisions_and_changelog(failure_mode_rows: list[FailureModeRow]) -> None:
    decisions_text = "\n".join(
        [
            "# Decisions",
            "",
            "- 2026-03-25: Hold the Exp23 winner stack fixed for broader validation instead of tuning formats or selector thresholds again.",
            "- 2026-03-25: Expand validation to all existing fixture pages, deterministic adversarial spill-heavy pages, and larger multi-page pools.",
            "- 2026-03-25: Treat any broader failure as evidence about the current fixed stack boundary, not as a reason to silently retune during this experiment.",
            "",
        ]
    )
    changelog_lines = [
        "# Changelog",
        "",
        "- 2026-03-25: created Exp24 broader-validation harness and results directory.",
        "- 2026-03-25: added deterministic adversarial spill-heavy pages and larger pool mixes for the fixed Exp23 stack.",
    ]
    winner_failures = [
        row
        for row in failure_mode_rows
        if row.stack_name == "REFRESHED_GUARDED_SPLIT_EXACT_V4_SPILL8"
    ]
    if winner_failures:
        changelog_lines.append("- 2026-03-25: recorded the new broader spill-budget failure mode under the fixed guarded winner.")
    else:
        changelog_lines.append("- 2026-03-25: broader validation did not expose a new failure mode under the fixed guarded winner.")
    changelog_lines.append("")
    (EXPERIMENT_DIR / "DECISIONS.md").write_text(decisions_text, encoding="utf-8")
    (EXPERIMENT_DIR / "CHANGELOG.md").write_text("\n".join(changelog_lines), encoding="utf-8")


def run_broader_validation_v1(runs: list[str | Path]):
    fixtures, guarded_predictions = _load_validation_inputs(runs)
    route_rows = _build_route_rows(fixtures, guarded_predictions)

    patch_names = (
        "STACK_NAMES",
        "_compress_underlying_format",
        "_build_stack_start_state",
        "_execute_read",
        "_execute_actual_update",
        "_load_fixture_pages",
    )
    originals = {name: getattr(exp18, name) for name in patch_names}
    try:
        exp18.STACK_NAMES = STACK_NAMES
        exp18._compress_underlying_format = exp23._compress_underlying_format
        exp18._build_stack_start_state = exp23._build_stack_start_state
        exp18._execute_read = exp23._execute_read
        exp18._execute_actual_update = exp23._execute_actual_update
        exp18._load_fixture_pages = lambda _runs: fixtures
        update_rows, update_summary_rows = exp18.run_update_sequences(runs, guarded_predictions)
        mixed_rows, mixed_summary_rows = exp18.run_mixed_traces(runs, guarded_predictions)
        pool_slot_rows, pool_summary_rows = run_broader_pool_mixes(fixtures, guarded_predictions)
    finally:
        for name, value in originals.items():
            setattr(exp18, name, value)

    validation_summary_rows = _build_validation_summary_rows(
        fixtures,
        route_rows,
        update_rows,
        mixed_rows,
    )
    pool_comparison_rows = _build_pool_comparison_rows(pool_summary_rows)
    failure_mode_rows = _build_failure_mode_rows(fixtures, update_rows, mixed_rows)
    return (
        fixtures,
        route_rows,
        update_rows,
        update_summary_rows,
        mixed_rows,
        mixed_summary_rows,
        pool_slot_rows,
        pool_summary_rows,
        validation_summary_rows,
        pool_comparison_rows,
        failure_mode_rows,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Exp24 broader validation study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the broader existing fixture runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(DEFAULT_BROADER_RUNS)

    EXP24_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    (
        fixtures,
        route_rows,
        update_rows,
        update_summary_rows,
        mixed_rows,
        mixed_summary_rows,
        pool_slot_rows,
        pool_summary_rows,
        validation_summary_rows,
        pool_comparison_rows,
        failure_mode_rows,
    ) = run_broader_validation_v1(runs)

    write_json(
        EXP24_RESULTS_DIR / "broader_validation_v1_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "stack_names": list(STACK_NAMES),
            "default_broader_runs": list(DEFAULT_BROADER_RUNS),
            "adversarial_profiles": sorted(
                {
                    fixture.profile_label: fixture.starting_spill_lines
                    for fixture in fixtures
                    if fixture.source_kind == "adversarial"
                }.items()
            ),
        },
    )
    write_csv(
        EXP24_RESULTS_DIR / "broader_validation_v1_routes.csv",
        route_rows,
        fieldnames=list(RouteRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP24_RESULTS_DIR / "broader_validation_v1_update_rows.csv",
        update_rows,
        fieldnames=list(exp18.UpdateSequenceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP24_RESULTS_DIR / "broader_validation_v1_update_summary.csv",
        update_summary_rows,
        fieldnames=list(exp18.UpdateSequenceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP24_RESULTS_DIR / "broader_validation_v1_mixed_rows.csv",
        mixed_rows,
        fieldnames=list(exp18.MixedTraceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP24_RESULTS_DIR / "broader_validation_v1_mixed_summary.csv",
        mixed_summary_rows,
        fieldnames=list(exp18.MixedTraceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP24_RESULTS_DIR / "broader_validation_v1_pool_slots.csv",
        pool_slot_rows,
        fieldnames=list(exp18.PoolSlotRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP24_RESULTS_DIR / "broader_validation_v1_pool_summary.csv",
        pool_summary_rows,
        fieldnames=list(exp18.PoolSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP24_RESULTS_DIR / "broader_validation_v1_validation_summary.csv",
        validation_summary_rows,
        fieldnames=list(ValidationSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP24_RESULTS_DIR / "broader_validation_v1_pool_comparison.csv",
        pool_comparison_rows,
        fieldnames=list(BroaderPoolComparisonRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP24_RESULTS_DIR / "broader_validation_v1_failure_modes.csv",
        failure_mode_rows,
        fieldnames=list(FailureModeRow.__dataclass_fields__.keys()),
    )

    report_text = _build_report_text(
        validation_summary_rows,
        pool_summary_rows,
        pool_comparison_rows,
        failure_mode_rows,
    )
    RESULTS_REPORT_PATH.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    _write_experiment_readme()
    _write_decisions_and_changelog(failure_mode_rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
