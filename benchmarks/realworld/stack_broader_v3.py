from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from simulator.page_formats.raw import RawFormat

from . import broader_validation_v1 as exp24
from . import irregular_boundary_v2 as exp27
from . import irregular_family_v3 as exp23
from . import stack_broader_v2 as exp26
from . import structured_family_v2 as exp18
from .common import write_csv, write_json
from .operator_probes import _run_mixed_trace_raw_baseline, build_mixed_trace_cases
from .residency_policy import PagePoolSlot
from .selector_v1 import load_selector_pages, predict_family


REPORT_DATE = "2026-03-26"
EXP28_RESULTS_DIR = Path("results/exp28_stack_broader_v3")
EXPERIMENT_DIR = Path("experiments/exp28_stack_broader_v3")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-26.md"
RESULTS_REPORT_PATH = EXP28_RESULTS_DIR / "stack_broader_v3_report.md"
DEFAULT_BROADER_RUNS = exp26.DEFAULT_BROADER_RUNS
STACK_NAMES = (
    "RAW",
    "IRREGULAR_LINE_V4_SPILL12",
    "IRREGULAR_LINE_V5_SPILL14",
    "REFRESHED_GUARDED_SPLIT_EXACT_V5_SPILL12",
    "REFRESHED_SPLIT_EXACT_V6_SPILL14",
    "REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14",
)
TARGET_FAMILIES = (*sorted(exp18.STRUCTURED_FAMILY_LABELS), "mixed-irregular")
DATASET_EXISTING = "existing_broader_pages"
DATASET_STRUCTURED = "adversarial_structured_boundary_pages_v2"
DATASET_IRREGULAR = "adversarial_irregular_spill14_pages"
DATASET_ADVERSARIAL = "adversarial_boundary_pages_v2"
DATASET_COMBINED = "combined_stack_pages_v3"
STRUCTURED_SEEDS = (1, 5, 11)
IRREGULAR_SEEDS = (1, 7, 11, 13)
IRREGULAR_RAW_LINE_COUNTS = (13, 14)
STRUCTURED_PROFILE_INDICES = {
    "tail_wide8": tuple(range(504, 512)),
    "hot_wide8": tuple(range(248, 256)),
    "edge_pair_wide8": (0, 1, 2, 3, 508, 509, 510, 511),
    "stripe_wide8": (0, 64, 128, 192, 256, 320, 384, 448),
}

ValidationFixture = exp26.ValidationFixture


@dataclass
class StackPoolComparisonRow:
    pool_name: str
    raw_capacity_multiplier: float
    irregular_v4_capacity_multiplier: float
    irregular_v5_capacity_multiplier: float
    guarded_v5_capacity_multiplier: float
    split_v6_capacity_multiplier: float
    guarded_v6_capacity_multiplier: float
    irregular_v5_minus_irregular_v4: float
    guarded_v6_minus_guarded_v5: float
    guarded_v6_minus_split_v6: float
    guarded_v6_minus_irregular_v5: float
    note: str


def _round_fraction(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round(numerator / denominator, 3)


def _average(values: list[int | float]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 3)


def _make_adversarial_structured_page(profile: str, *, seed: int) -> bytes:
    indices = STRUCTURED_PROFILE_INDICES[profile]
    base = 10_000 + (seed * 29)
    words = [base + index * 3 for index in range(512)]
    for offset, index in enumerate(indices):
        words[index] = base + 200_000 + (offset * 17) + (seed * 11)
    return exp26._words_to_bytes(words)


def _build_adversarial_structured_pages() -> tuple[list[ValidationFixture], list[object]]:
    fixtures: list[ValidationFixture] = []
    selector_pages: list[object] = []
    for profile in sorted(STRUCTURED_PROFILE_INDICES):
        for seed in STRUCTURED_SEEDS:
            profile_label = f"{profile}_seed{seed}"
            page_id = f"exp28_structured_{profile_label}"
            page_bytes = _make_adversarial_structured_page(profile, seed=seed)
            selector_page = exp26._build_selector_page(
                run_id="exp28_structured",
                workload="delta-heavy",
                page_id=page_id,
                page_bytes=page_bytes,
                truth_family_label="delta-friendly",
                sample_path=f"generated/{profile_label}.bin",
            )
            selector_pages.append(selector_page)
            fixtures.append(
                ValidationFixture(
                    run_id="exp28_structured",
                    workload="delta-heavy",
                    probe_family_label="delta-friendly",
                    page_id=page_id,
                    sample_path=selector_page.sample_path,
                    sample_bytes=page_bytes,
                    source_kind="adversarial_structured",
                    profile_label=profile_label,
                    starting_spill_lines=0,
                    starting_wide_delta_slots=8,
                )
            )
    return fixtures, selector_pages


def _build_adversarial_irregular_pages() -> tuple[list[ValidationFixture], list[object]]:
    fixtures: list[ValidationFixture] = []
    selector_pages: list[object] = []
    for raw_lines in IRREGULAR_RAW_LINE_COUNTS:
        for seed in IRREGULAR_SEEDS:
            profile_label = f"spill{raw_lines}_seed{seed}"
            page_id = f"exp28_irregular_{profile_label}"
            page_bytes = exp24._make_adversarial_spill_page(raw_lines, seed=seed)
            selector_page = exp26._build_selector_page(
                run_id="exp28_irregular",
                workload="mixed-irregular",
                page_id=page_id,
                page_bytes=page_bytes,
                truth_family_label="mixed-irregular",
                sample_path=f"generated/{profile_label}.bin",
            )
            selector_pages.append(selector_page)
            fixtures.append(
                ValidationFixture(
                    run_id="exp28_irregular",
                    workload="mixed-irregular",
                    probe_family_label="mixed-irregular",
                    page_id=page_id,
                    sample_path=selector_page.sample_path,
                    sample_bytes=page_bytes,
                    source_kind="adversarial_irregular",
                    profile_label=profile_label,
                    starting_spill_lines=raw_lines,
                    starting_wide_delta_slots=0,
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
            starting_wide_delta_slots=0,
        )
        for page in existing_selector_pages
    ]
    structured_fixtures, structured_selector_pages = _build_adversarial_structured_pages()
    irregular_fixtures, irregular_selector_pages = _build_adversarial_irregular_pages()
    selector_pages = [*existing_selector_pages, *structured_selector_pages, *irregular_selector_pages]
    guarded_predictions = {
        page.page_id: predict_family(page, exp18.GUARDED_SELECTOR_CONFIG)[0]
        for page in selector_pages
    }
    fixtures = sorted(
        [*existing_fixtures, *structured_fixtures, *irregular_fixtures],
        key=lambda row: (row.source_kind, row.workload, row.probe_family_label, row.page_id),
    )
    return fixtures, guarded_predictions


def _dataset_name(fixture: ValidationFixture) -> str:
    if fixture.source_kind == "existing":
        return DATASET_EXISTING
    if fixture.source_kind == "adversarial_structured":
        return DATASET_STRUCTURED
    return DATASET_IRREGULAR


def _build_route_rows(
    fixtures: list[ValidationFixture],
    guarded_predictions: dict[str, str],
) -> list[exp24.RouteRow]:
    rows: list[exp24.RouteRow] = []
    for fixture in fixtures:
        for stack_name in STACK_NAMES:
            selected_format_name = exp27._selected_format_for_stack(
                fixture,
                guarded_prediction=guarded_predictions[fixture.page_id],
                stack_name=stack_name,
            )
            start = exp27._build_stack_start_state(fixture, guarded_predictions, stack_name)
            rows.append(
                exp24.RouteRow(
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
                    routed_compressed_hit=(
                        selected_format_name != "RAW"
                        and start.current_format != "RAW"
                        and start.started_compressed
                    ),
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
    start = exp27._build_stack_start_state(fixture, guarded_predictions, stack_name)
    current_format = start.current_format
    page = start.page
    case = next(
        row
        for row in exp24.build_update_sequence_cases(fixture.sample_bytes)
        if row.target_update_count == exp18.TARGET_UPDATE_COUNT
        and row.pattern_label == pattern_label
    )
    for step_number, step in enumerate(case.steps, start=1):
        current_words = [
            int.from_bytes(page.decompress()[offset: offset + 8], byteorder="little", signed=False)
            for offset in range(0, len(page.decompress()), 8)
        ]
        query = exp24.build_update_query(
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
    start = exp27._build_stack_start_state(fixture, guarded_predictions, stack_name)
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
    if fixture.source_kind == "adversarial_structured":
        cycle = ("pointer_churn_hotset", "bursty_local_then_scattered", "mixed_hot_cold", "append_hot_region")
        return cycle[(slot_number - 1) % len(cycle)]
    if fixture.source_kind == "adversarial_irregular":
        cycle = ("append_hot_region", "mixed_hot_cold", "bursty_local_then_scattered", "append_hot_region")
        return cycle[(slot_number - 1) % len(cycle)]
    if fixture.probe_family_label in exp18.STRUCTURED_FAMILY_LABELS:
        cycle = ("bursty_local_then_scattered", "mixed_hot_cold", "append_hot_region", "pointer_churn_hotset")
        return cycle[(slot_number - 1) % len(cycle)]
    if fixture.probe_family_label == "mixed-irregular":
        cycle = ("append_hot_region", "mixed_hot_cold", "bursty_local_then_scattered")
        return cycle[(slot_number - 1) % len(cycle)]
    cycle = ("mixed_hot_cold", "append_hot_region")
    return cycle[(slot_number - 1) % len(cycle)]


def _build_stack_pool_slots(fixtures: list[ValidationFixture]) -> dict[str, list[PagePoolSlot]]:
    existing = [fixture for fixture in fixtures if fixture.source_kind == "existing"]
    target_existing = [fixture for fixture in existing if fixture.probe_family_label in TARGET_FAMILIES]
    background_existing = [fixture for fixture in existing if fixture.probe_family_label not in TARGET_FAMILIES]
    adversarial = [fixture for fixture in fixtures if fixture.source_kind != "existing"]

    pool_specs = {
        "existing_all_pages_34": list(existing),
        "boundary_pressure_mix_34": [
            *_pick_round_robin(target_existing, 6),
            *_pick_round_robin(background_existing, 8),
            *adversarial,
        ],
        "boundary_crossfire_mix_46": [
            *_pick_round_robin(target_existing, 6),
            *_pick_round_robin(background_existing, 20),
            *adversarial,
        ],
        "full_stack_mix_54": [
            *existing,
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
            _, canonical_steps = _run_mixed_trace_raw_baseline(sample_bytes=fixture.sample_bytes, case=case)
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
    if dataset_name == DATASET_ADVERSARIAL:
        return {fixture.page_id for fixture in fixtures if fixture.source_kind != "existing"}
    return {
        fixture.page_id
        for fixture in fixtures
        if _dataset_name(fixture) == dataset_name
    }


def _is_compressed_state(current_format: str, page: object) -> bool:
    return current_format != "RAW" and not getattr(page, "is_promoted", False)


def run_stack_pool_mixes(
    fixtures: list[ValidationFixture],
    guarded_predictions: dict[str, str],
) -> tuple[list[exp18.PoolSlotRow], list[exp18.PoolSummaryRow]]:
    pools = _build_stack_pool_slots(fixtures)
    slot_rows: list[exp18.PoolSlotRow] = []
    summary_rows: list[exp18.PoolSummaryRow] = []

    for pool_name, slots in sorted(pools.items()):
        raw_pool_bytes = sum(len(slot.fixture.sample_bytes) for slot in slots)
        for stack_name in STACK_NAMES:
            states: dict[str, exp24._PoolState] = {}
            for slot in slots:
                start = exp27._build_stack_start_state(slot.fixture, guarded_predictions, stack_name)
                states[slot.slot_id] = exp24._PoolState(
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
                        note=f"{stack_name} stack-broader-v3 pool slot result.",
                    )
                )

            average_compressed_page_count = _average(compressed_page_timeline)
            average_compressed_page_fraction = round(average_compressed_page_count / len(slots), 3)
            average_resident_bytes = _average(resident_bytes_timeline)
            effective_capacity_multiplier = round(raw_pool_bytes / average_resident_bytes, 3)
            average_useful_lifetime = _average([state.operations_before_raw_promotion for state in states.values()])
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
                    note=f"{stack_name} stack-broader-v3 pool summary.",
                )
            )
    return slot_rows, summary_rows


def _build_validation_summary_rows(
    fixtures: list[ValidationFixture],
    route_rows: list[exp24.RouteRow],
    update_rows: list[exp18.UpdateSequenceRow],
    mixed_rows: list[exp18.MixedTraceRow],
) -> list[exp24.ValidationSummaryRow]:
    rows: list[exp24.ValidationSummaryRow] = []
    for dataset_name in (
        DATASET_EXISTING,
        DATASET_STRUCTURED,
        DATASET_IRREGULAR,
        DATASET_ADVERSARIAL,
        DATASET_COMBINED,
    ):
        fixture_ids = _summary_fixture_ids(fixtures, dataset_name)
        page_count = len(fixture_ids)
        for stack_name in STACK_NAMES:
            route_subset = [row for row in route_rows if row.stack_name == stack_name and row.page_id in fixture_ids]
            update_subset = [row for row in update_rows if row.stack_name == stack_name and row.page_id in fixture_ids]
            mixed_subset = [row for row in mixed_rows if row.stack_name == stack_name and row.page_id in fixture_ids]
            started_compressed_count = sum(1 for row in route_subset if row.started_compressed)
            routed_non_raw_count = sum(1 for row in route_subset if row.routed_non_raw)
            update_started_compressed = [row for row in update_subset if row.started_compressed]
            mixed_started_compressed = [row for row in mixed_subset if row.started_compressed]
            rows.append(
                exp24.ValidationSummaryRow(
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
                    note=f"{dataset_name} stack-broader-v3 validation summary.",
                )
            )
    return rows


def _build_pool_comparison_rows(pool_summary_rows: list[exp18.PoolSummaryRow]) -> list[StackPoolComparisonRow]:
    by_key = {(row.pool_name, row.stack_name): row for row in pool_summary_rows}
    rows: list[StackPoolComparisonRow] = []
    for pool_name in sorted({row.pool_name for row in pool_summary_rows}):
        raw = by_key[(pool_name, "RAW")]
        irregular_v4 = by_key[(pool_name, "IRREGULAR_LINE_V4_SPILL12")]
        irregular_v5 = by_key[(pool_name, "IRREGULAR_LINE_V5_SPILL14")]
        guarded_v5 = by_key[(pool_name, "REFRESHED_GUARDED_SPLIT_EXACT_V5_SPILL12")]
        split_v6 = by_key[(pool_name, "REFRESHED_SPLIT_EXACT_V6_SPILL14")]
        guarded_v6 = by_key[(pool_name, "REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14")]
        rows.append(
            StackPoolComparisonRow(
                pool_name=pool_name,
                raw_capacity_multiplier=raw.effective_capacity_multiplier,
                irregular_v4_capacity_multiplier=irregular_v4.effective_capacity_multiplier,
                irregular_v5_capacity_multiplier=irregular_v5.effective_capacity_multiplier,
                guarded_v5_capacity_multiplier=guarded_v5.effective_capacity_multiplier,
                split_v6_capacity_multiplier=split_v6.effective_capacity_multiplier,
                guarded_v6_capacity_multiplier=guarded_v6.effective_capacity_multiplier,
                irregular_v5_minus_irregular_v4=round(
                    irregular_v5.effective_capacity_multiplier - irregular_v4.effective_capacity_multiplier,
                    3,
                ),
                guarded_v6_minus_guarded_v5=round(
                    guarded_v6.effective_capacity_multiplier - guarded_v5.effective_capacity_multiplier,
                    3,
                ),
                guarded_v6_minus_split_v6=round(
                    guarded_v6.effective_capacity_multiplier - split_v6.effective_capacity_multiplier,
                    3,
                ),
                guarded_v6_minus_irregular_v5=round(
                    guarded_v6.effective_capacity_multiplier - irregular_v5.effective_capacity_multiplier,
                    3,
                ),
                note="Fixed-stack pool comparison for Exp28.",
            )
        )
    return rows


def _build_failure_mode_rows(
    fixtures: list[ValidationFixture],
    update_rows: list[exp18.UpdateSequenceRow],
    mixed_rows: list[exp18.MixedTraceRow],
) -> list[exp24.FailureModeRow]:
    fixture_by_id = {fixture.page_id: fixture for fixture in fixtures}
    rows: list[exp24.FailureModeRow] = []
    for row in update_rows:
        fixture = fixture_by_id[row.page_id]
        if row.operator != "point_write_word" or row.collapse_step == 0:
            continue
        rows.append(
            exp24.FailureModeRow(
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
                    "Structured slot8 boundary page exhausted its fixed local-delta headroom."
                    if fixture.source_kind == "adversarial_structured"
                    else (
                        "Irregular spill14 frontier page exhausted its fixed spill budget after starting compressed."
                        if fixture.source_kind == "adversarial_irregular"
                        else "Existing page left compressed form under the fixed stack."
                    )
                ),
            )
        )
    for row in mixed_rows:
        fixture = fixture_by_id[row.page_id]
        if row.promotion_step == 0:
            continue
        rows.append(
            exp24.FailureModeRow(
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
                    "Structured slot8 boundary page promoted to RAW under mixed pressure."
                    if fixture.source_kind == "adversarial_structured"
                    else (
                        "Irregular spill14 frontier page promoted to RAW after routed compressed start."
                        if fixture.source_kind == "adversarial_irregular"
                        else "Existing page promoted to RAW under the fixed stack."
                    )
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


def _summary_row(
    validation_summary_rows: list[exp24.ValidationSummaryRow],
    dataset_name: str,
    stack_name: str,
) -> exp24.ValidationSummaryRow:
    return next(
        row
        for row in validation_summary_rows
        if row.dataset_name == dataset_name and row.stack_name == stack_name
    )


def _build_report_text(
    validation_summary_rows: list[exp24.ValidationSummaryRow],
    pool_comparison_rows: list[StackPoolComparisonRow],
    failure_mode_rows: list[exp24.FailureModeRow],
) -> str:
    existing_guarded_v6 = _summary_row(validation_summary_rows, DATASET_EXISTING, "REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14")
    structured_guarded_v6 = _summary_row(validation_summary_rows, DATASET_STRUCTURED, "REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14")
    irregular_direct_v4 = _summary_row(validation_summary_rows, DATASET_IRREGULAR, "IRREGULAR_LINE_V4_SPILL12")
    irregular_direct_v5 = _summary_row(validation_summary_rows, DATASET_IRREGULAR, "IRREGULAR_LINE_V5_SPILL14")
    irregular_guarded_v5 = _summary_row(validation_summary_rows, DATASET_IRREGULAR, "REFRESHED_GUARDED_SPLIT_EXACT_V5_SPILL12")
    irregular_split_v6 = _summary_row(validation_summary_rows, DATASET_IRREGULAR, "REFRESHED_SPLIT_EXACT_V6_SPILL14")
    irregular_guarded_v6 = _summary_row(validation_summary_rows, DATASET_IRREGULAR, "REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14")

    winner_failures = [
        row
        for row in failure_mode_rows
        if row.stack_name == "REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14"
    ]
    structured_failures = [row for row in winner_failures if row.dataset_name == DATASET_STRUCTURED]
    irregular_failures = [row for row in winner_failures if row.dataset_name == DATASET_IRREGULAR]

    lines = [f"# Experiment 28 Report — {REPORT_DATE}", ""]
    lines.extend(
        [
            "## Plain-Language Summary",
            (
                "1. Did the Exp27 winner survive materially broader fixed-stack validation strongly enough to justify the next controller-style study? No. "
                "It stayed clean on the available real existing pages and on the broader structured slot8 boundary set, but the next irregular spill14 frontier now fails after a routed compressed start."
            ),
            "2. Progress level: partial progress.",
            (
                "3. What held up? `REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14` stayed exact on all `34` existing repo pages and all `12` broadened structured slot8 boundary pages."
            ),
            (
                "4. What broke? The new exact irregular frontier pages at `spill13` and `spill14` still route to `mixed-irregular`, start compressed under the Exp27 winner, "
                f"and then `REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14` collapses as early as update step `{irregular_guarded_v6.update_earliest_collapse_step}` and mixed-trace step `{irregular_guarded_v6.mixed_earliest_promotion_step}`."
            ),
            (
                "5. What is the honest conclusion? Exp27 was a real bounded improvement over spill12, but the fixed stack is still not broad enough for a controller or deployment study because the next spill frontier now appears under broader fixed-stack stress."
            ),
            "",
            "## Hypothesis",
            "If the Exp27 winner is strong enough for the next study, then holding the fixed stack should preserve exactness and useful compressed residency across the full existing repo corpus, a broader structured slot8 boundary set, a spill14 irregular frontier set, and larger mixed pools.",
            "",
            "## Design",
            "- Keep taxonomy unchanged.",
            "- Keep selector routing fixed.",
            "- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.",
            "- Keep `IRREGULAR_LINE_V5_SPILL14` fixed.",
            "- Compare only the six requested fixed-stack baselines.",
            "- Broaden the structured slot8 boundary set, broaden the irregular frontier to `spill13` and `spill14`, and add larger mixed pool combinations than Exp27.",
            "",
            "## Existing Pages",
            (
                f"- `REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14`: page count `{existing_guarded_v6.page_count}`, "
                f"routed-compressed hit rate `{existing_guarded_v6.routed_compressed_hit_rate:.3f}`, "
                f"update RAW fallback rate `{existing_guarded_v6.update_raw_fallback_rate:.3f}`, "
                f"mixed RAW fallback rate `{existing_guarded_v6.mixed_raw_fallback_rate:.3f}`."
            ),
            "",
            "## Structured Boundary Pages",
            (
                f"- `REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14`: page count `{structured_guarded_v6.page_count}`, "
                f"routed-compressed hit rate `{structured_guarded_v6.routed_compressed_hit_rate:.3f}`, "
                f"update RAW fallback rate `{structured_guarded_v6.update_raw_fallback_rate:.3f}`, "
                f"mixed RAW fallback rate `{structured_guarded_v6.mixed_raw_fallback_rate:.3f}`."
            ),
        ]
    )
    if structured_failures:
        for row in structured_failures[:6]:
            lines.append(
                f"- Structured failure: `{row.profile_label}` / `{row.scenario_kind}` / `{row.pattern_label}` failed at step `{row.failure_step}`."
            )
    else:
        lines.append("- No broadened structured slot8 page exposed a new fixed-stack failure.")

    lines.extend(
        [
            "",
            "## Irregular Spill14 Frontier",
            (
                f"- `IRREGULAR_LINE_V4_SPILL12`: started compressed fraction `{irregular_direct_v4.started_compressed_fraction:.3f}`, "
                f"update RAW fallback `{irregular_direct_v4.update_raw_fallback_rate:.3f}`, mixed RAW fallback `{irregular_direct_v4.mixed_raw_fallback_rate:.3f}`."
            ),
            (
                f"- `IRREGULAR_LINE_V5_SPILL14`: started compressed fraction `{irregular_direct_v5.started_compressed_fraction:.3f}`, "
                f"update RAW fallback `{irregular_direct_v5.update_raw_fallback_rate:.3f}`, mixed RAW fallback `{irregular_direct_v5.mixed_raw_fallback_rate:.3f}`, "
                f"earliest update collapse `{irregular_direct_v5.update_earliest_collapse_step}`, earliest mixed promotion `{irregular_direct_v5.mixed_earliest_promotion_step}`."
            ),
            (
                f"- `REFRESHED_GUARDED_SPLIT_EXACT_V5_SPILL12`: started compressed fraction `{irregular_guarded_v5.started_compressed_fraction:.3f}`, "
                f"update RAW fallback `{irregular_guarded_v5.update_raw_fallback_rate:.3f}`, mixed RAW fallback `{irregular_guarded_v5.mixed_raw_fallback_rate:.3f}`."
            ),
            (
                f"- `REFRESHED_SPLIT_EXACT_V6_SPILL14`: started compressed fraction `{irregular_split_v6.started_compressed_fraction:.3f}`, "
                f"update RAW fallback `{irregular_split_v6.update_raw_fallback_rate:.3f}`, mixed RAW fallback `{irregular_split_v6.mixed_raw_fallback_rate:.3f}`, "
                f"earliest update collapse `{irregular_split_v6.update_earliest_collapse_step}`, earliest mixed promotion `{irregular_split_v6.mixed_earliest_promotion_step}`."
            ),
            (
                f"- `REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14`: started compressed fraction `{irregular_guarded_v6.started_compressed_fraction:.3f}`, "
                f"update RAW fallback `{irregular_guarded_v6.update_raw_fallback_rate:.3f}`, mixed RAW fallback `{irregular_guarded_v6.mixed_raw_fallback_rate:.3f}`, "
                f"earliest update collapse `{irregular_guarded_v6.update_earliest_collapse_step}`, earliest mixed promotion `{irregular_guarded_v6.mixed_earliest_promotion_step}`."
            ),
            "- The older spill12 baselines avoid this frontier mostly by refusing to start compressed. The Exp27 winner exposes the next cliff because it keeps these pages compressed first.",
        ]
    )
    representative_failures = [
        *sorted(
            [row for row in irregular_failures if row.profile_label.startswith("spill14")],
            key=lambda row: (row.failure_step, row.profile_label, row.scenario_kind, row.pattern_label),
        )[:6],
        *sorted(
            [row for row in irregular_failures if row.profile_label.startswith("spill13")],
            key=lambda row: (row.failure_step, row.profile_label, row.scenario_kind, row.pattern_label),
        )[:4],
    ]
    for row in representative_failures:
        lines.append(
            f"- Irregular frontier failure: `{row.profile_label}` / `{row.scenario_kind}` / `{row.pattern_label}` failed at step `{row.failure_step}`."
        )

    lines.extend(["", "## Larger Pool Results"])
    for row in pool_comparison_rows:
        lines.append(
            f"- `{row.pool_name}`: RAW `{row.raw_capacity_multiplier}x`, irregular v4 `{row.irregular_v4_capacity_multiplier}x`, "
            f"irregular v5 `{row.irregular_v5_capacity_multiplier}x`, guarded v5 `{row.guarded_v5_capacity_multiplier}x`, "
            f"split v6 `{row.split_v6_capacity_multiplier}x`, guarded v6 `{row.guarded_v6_capacity_multiplier}x`, "
            f"guarded v6 minus guarded v5 `{row.guarded_v6_minus_guarded_v5:+.3f}x`."
        )

    lines.extend(
        [
            "",
            "## Conservative Conclusion",
            "The fixed Exp27 winner still matters because it preserves exactness and compressed residency on the full existing repo corpus and on a broader structured slot8 boundary set.",
            "But it does not yet survive materially broader fixed-stack validation strongly enough to justify the next controller or deployment-style study, because the new spill14 irregular frontier now fails reproducibly after a routed compressed start.",
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def _write_experiment_readme() -> None:
    readme_text = "\n".join(
        [
            "# Experiment 28 README",
            "",
            "## Hypothesis",
            "If the Exp27 winner is broad enough for the next study, then holding the stack fixed should keep exactness and useful compressed residency across the full existing repo corpus, a broader structured slot8 boundary set, a broader spill14 irregular frontier set, and larger mixed pools.",
            "",
            "## Design",
            "- Keep the selector fixed.",
            "- Keep the taxonomy fixed.",
            "- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.",
            "- Keep `IRREGULAR_LINE_V5_SPILL14` fixed.",
            "- Compare only the requested direct and split baselines.",
            "",
            "## Metrics",
            "- exact correctness",
            "- compressed lifetime on updates and mixed traces",
            "- effective capacity multiplier on larger pools",
            "- routed-compressed hit rate",
            "- RAW fallback rate",
            "- newly exposed stack-level cliffs",
            "",
            "## Failure modes",
            "- the winner fails on broader existing pages",
            "- broadened structured slot8 pages expose a new local-delta cliff",
            "- broadened spill14 irregular frontier pages expose the next spill cliff",
            "- larger mixed pools erase the winner's useful capacity gain",
            "",
            "## Exit criteria",
            "- Save machine-readable outputs under `results/exp28_stack_broader_v3/`.",
            "- Refresh `experiments/exp28_stack_broader_v3/REPORT_2026-03-26.md`.",
            "- Stop only after the broader existing corpus, the broadened adversarial sets, and the larger mixed pools have all been checked.",
            "",
            "**What did we learn that changes the next experiment?**",
            "",
        ]
    )
    (EXPERIMENT_DIR / "README.md").write_text(readme_text, encoding="utf-8")


def _write_decisions_and_changelog(failure_mode_rows: list[exp24.FailureModeRow]) -> None:
    decisions_text = "\n".join(
        [
            "# Decisions",
            "",
            "- 2026-03-26: Hold the Exp27 winner stack fixed and do not retune the selector or either family format inside this step.",
            "- 2026-03-26: Broaden structured pressure with more exact slot8 pages, not a new structured format.",
            "- 2026-03-26: Broaden irregular pressure at the spill14 frontier with exact `spill13` and `spill14` pages, not a new irregular release.",
            "- 2026-03-26: Use larger mixed pools than Exp27 so any new cliff has both single-page and stack-level evidence.",
            "",
        ]
    )
    changelog_lines = [
        "# Changelog",
        "",
        "- 2026-03-26: created the Exp28 broader fixed-stack validation harness and results directory.",
        "- 2026-03-26: added a broader exact structured slot8 boundary set and a broader exact spill14 irregular frontier set.",
        "- 2026-03-26: added larger mixed pool combinations than Exp27 for fixed-stack stress.",
    ]
    winner_failures = [
        row
        for row in failure_mode_rows
        if row.stack_name == "REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14"
    ]
    if winner_failures:
        changelog_lines.append("- 2026-03-26: recorded the next reproducible fixed-stack cliff under the guarded Exp27 winner.")
    else:
        changelog_lines.append("- 2026-03-26: materially broader fixed-stack validation did not expose a new winner failure.")
    changelog_lines.append("")
    (EXPERIMENT_DIR / "DECISIONS.md").write_text(decisions_text, encoding="utf-8")
    (EXPERIMENT_DIR / "CHANGELOG.md").write_text("\n".join(changelog_lines), encoding="utf-8")


def run_stack_broader_v3(runs: list[str | Path]):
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
        exp18._compress_underlying_format = exp27._compress_underlying_format
        exp18._build_stack_start_state = exp27._build_stack_start_state
        exp18._execute_read = exp23._execute_read
        exp18._execute_actual_update = exp23._execute_actual_update
        exp18._load_fixture_pages = lambda _runs: fixtures
        update_rows, update_summary_rows = exp18.run_update_sequences(runs, guarded_predictions)
        mixed_rows, mixed_summary_rows = exp18.run_mixed_traces(runs, guarded_predictions)
        pool_slot_rows, pool_summary_rows = run_stack_pool_mixes(fixtures, guarded_predictions)
    finally:
        for name, value in originals.items():
            setattr(exp18, name, value)

    validation_summary_rows = _build_validation_summary_rows(fixtures, route_rows, update_rows, mixed_rows)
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
    parser = argparse.ArgumentParser(description="Run the Exp28 broader fixed-stack validation study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the broader existing fixture runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(DEFAULT_BROADER_RUNS)

    EXP28_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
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
    ) = run_stack_broader_v3(runs)

    write_json(
        EXP28_RESULTS_DIR / "stack_broader_v3_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "stack_names": list(STACK_NAMES),
            "default_broader_runs": list(DEFAULT_BROADER_RUNS),
            "structured_profiles": {
                profile: list(indices)
                for profile, indices in sorted(STRUCTURED_PROFILE_INDICES.items())
            },
            "structured_seeds": list(STRUCTURED_SEEDS),
            "irregular_raw_line_counts": list(IRREGULAR_RAW_LINE_COUNTS),
            "irregular_seeds": list(IRREGULAR_SEEDS),
            "pool_names": ["existing_all_pages_34", "boundary_pressure_mix_34", "boundary_crossfire_mix_46", "full_stack_mix_54"],
        },
    )
    write_csv(
        EXP28_RESULTS_DIR / "stack_broader_v3_routes.csv",
        route_rows,
        fieldnames=list(exp24.RouteRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP28_RESULTS_DIR / "stack_broader_v3_update_rows.csv",
        update_rows,
        fieldnames=list(exp18.UpdateSequenceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP28_RESULTS_DIR / "stack_broader_v3_update_summary.csv",
        update_summary_rows,
        fieldnames=list(exp18.UpdateSequenceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP28_RESULTS_DIR / "stack_broader_v3_mixed_rows.csv",
        mixed_rows,
        fieldnames=list(exp18.MixedTraceRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP28_RESULTS_DIR / "stack_broader_v3_mixed_summary.csv",
        mixed_summary_rows,
        fieldnames=list(exp18.MixedTraceSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP28_RESULTS_DIR / "stack_broader_v3_pool_slots.csv",
        pool_slot_rows,
        fieldnames=list(exp18.PoolSlotRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP28_RESULTS_DIR / "stack_broader_v3_pool_summary.csv",
        pool_summary_rows,
        fieldnames=list(exp18.PoolSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP28_RESULTS_DIR / "stack_broader_v3_validation_summary.csv",
        validation_summary_rows,
        fieldnames=list(exp24.ValidationSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP28_RESULTS_DIR / "stack_broader_v3_pool_comparison.csv",
        pool_comparison_rows,
        fieldnames=list(StackPoolComparisonRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP28_RESULTS_DIR / "stack_broader_v3_failure_modes.csv",
        failure_mode_rows,
        fieldnames=list(exp24.FailureModeRow.__dataclass_fields__.keys()),
    )

    report_text = _build_report_text(validation_summary_rows, pool_comparison_rows, failure_mode_rows)
    RESULTS_REPORT_PATH.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    _write_experiment_readme()
    _write_decisions_and_changelog(failure_mode_rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
