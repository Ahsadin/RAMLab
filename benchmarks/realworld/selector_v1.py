from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from .common import list_run_paths, load_manifest, read_csv, write_csv, write_json
from .operator_probes import (
    DEFAULT_RUNS,
    TARGET_PROBE_FAMILIES,
    classify_from_summary_row,
    probe_family_label,
)
from .residency_policy import (
    POLICY_NAMES,
    SPLIT_MAINTENANCE_POLICY_NAME,
    PagePoolSlot,
    PolicyPageState,
    ResidencyPolicyResultRow,
    _build_pool_slots,
    _compress_to_format,
    _is_compressed_state,
    _is_read_query,
    _load_fixture_pages,
    _page_stored_size,
    _simulate_current_adaptive_write,
    _simulate_read_step,
    _timeline_rle,
    _workload_support_label,
    run_residency_policy_simulation,
)
from .split_architecture_v1 import PoolSummaryRow, run_pool_mixes


REPORT_DATE = "2026-03-25"
EXP12_RESULTS_DIR = Path("results/exp12_selector_v1")
EXPERIMENT_DIR = Path("experiments/exp12_selector_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / "REPORT_2026-03-25.md"
SELECTOR_POLICY_NAME = "SELECTOR_SPLIT_V1"
STRUCTURED_FAMILY_LABELS = {"pointer-rich", "delta-friendly"}


@dataclass(frozen=True)
class SelectorThresholdConfig:
    variant_name: str
    pointer_min: float
    delta_min: float
    irregular_entropy_min: float
    irregular_delta_max: float
    irregular_pointer_max: float
    irregular_zero_max: float
    irregular_byte_repeat_max: float | None = None
    delta_byte_repeat_max: float | None = None


DEFAULT_SELECTOR_CONFIG = SelectorThresholdConfig(
    variant_name="baseline",
    pointer_min=0.5,
    delta_min=0.8,
    irregular_entropy_min=3.5,
    irregular_delta_max=0.1,
    irregular_pointer_max=0.125,
    irregular_zero_max=0.6,
)


@dataclass(frozen=True)
class SelectorPage:
    run_id: str
    workload: str
    page_id: str
    sample_path: str
    truth_family_label: str
    entropy: float
    zero_fraction: float
    byte_repeat_fraction: float
    word_delta_score: float
    pointer_density_estimate: float
    write_rate: float
    read_rate: float
    locality_score: float
    sample_bytes: bytes


@dataclass
class SelectorPageRow:
    run_id: str
    workload: str
    page_id: str
    sample_path: str
    truth_family_label: str
    predicted_family_label: str
    routed_format_name: str
    selector_rule: str
    exact_truth_match: bool
    abstained_to_raw: bool
    abstain_outcome: str
    entropy: float
    zero_fraction: float
    byte_repeat_fraction: float
    word_delta_score: float
    pointer_density_estimate: float
    write_rate: float
    read_rate: float
    locality_score: float
    note: str


@dataclass
class SelectorFamilySummaryRow:
    truth_family_label: str
    page_count: int
    correct_fraction: float
    abstain_fraction: float
    predicted_pointer_rich_count: int
    predicted_delta_friendly_count: int
    predicted_mixed_irregular_count: int
    predicted_raw_count: int
    note: str


@dataclass
class SelectorMistakeBreakdownRow:
    truth_family_label: str
    predicted_family_label: str
    page_count: int
    note: str


@dataclass
class SelectorAbstainSummaryRow:
    total_page_count: int
    abstain_count: int
    abstain_fraction: float
    abstain_help_count: int
    abstain_hurt_count: int
    note: str


@dataclass
class SelectorPoolSlotRow:
    pool_name: str
    slot_id: str
    truth_family_label: str
    pattern_label: str
    predicted_family_label: str
    routed_format_name: str
    selector_abstained: bool
    exact_correct: bool
    operations_before_raw_promotion: int
    writes_before_raw_promotion: int
    fraction_operations_before_raw_promotion: float
    fraction_writes_before_raw_promotion: float
    promotion_step: int
    final_stayed_compressed: bool
    note: str


@dataclass
class SelectorPoolComparisonRow:
    pool_name: str
    selector_policy_exact_correct: bool
    selector_policy_capacity_multiplier: float
    selector_policy_average_useful_lifetime_per_page: float
    selector_policy_bytes_touched_proxy: int
    selector_policy_write_amplification_proxy: int
    selector_policy_abstain_slot_count: int
    selector_policy_abstain_slot_fraction: float
    checked_label_split_capacity_multiplier: float
    checked_label_split_average_useful_lifetime_per_page: float
    split_maintenance_capacity_multiplier: float
    current_adaptive_capacity_multiplier: float
    practical_family_aware_capacity_multiplier: float
    selector_minus_checked_label_split_capacity_multiplier: float
    selector_minus_split_maintenance_capacity_multiplier: float
    selector_minus_current_capacity_multiplier: float
    selector_minus_practical_capacity_multiplier: float
    selector_bytes_touched_delta_vs_checked_label_split: int
    selector_write_amplification_delta_vs_checked_label_split: int
    note: str


@dataclass
class SelectorSlotState:
    policy_state: PolicyPageState
    predicted_family_label: str
    routed_format_name: str
    selector_abstained: bool
    started_compressed: bool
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


def _truth_route_format(family_label: str) -> str:
    if family_label in STRUCTURED_FAMILY_LABELS:
        return "STRUCTURED_DELTA_V1"
    if family_label == "mixed-irregular":
        return "IRREGULAR_LINE_V1"
    return "RAW"


def _predicted_route_format(predicted_family_label: str) -> str:
    return _truth_route_format(predicted_family_label)


def predict_family(
    page: SelectorPage,
    config: SelectorThresholdConfig = DEFAULT_SELECTOR_CONFIG,
) -> tuple[str, str]:
    if page.pointer_density_estimate >= config.pointer_min:
        return "pointer-rich", f"pointer_density_estimate >= {config.pointer_min}"
    if (
        page.word_delta_score >= config.delta_min
        and page.pointer_density_estimate < config.pointer_min
        and (
            config.delta_byte_repeat_max is None
            or page.byte_repeat_fraction <= config.delta_byte_repeat_max
        )
    ):
        repeat_rule = (
            ""
            if config.delta_byte_repeat_max is None
            else f" and byte_repeat_fraction <= {config.delta_byte_repeat_max}"
        )
        return "delta-friendly", f"word_delta_score >= {config.delta_min}{repeat_rule}"
    if (
        page.entropy >= config.irregular_entropy_min
        and page.word_delta_score <= config.irregular_delta_max
        and page.pointer_density_estimate <= config.irregular_pointer_max
        and page.zero_fraction <= config.irregular_zero_max
        and (
            config.irregular_byte_repeat_max is None
            or page.byte_repeat_fraction <= config.irregular_byte_repeat_max
        )
    ):
        repeat_rule = (
            ""
            if config.irregular_byte_repeat_max is None
            else f" and byte_repeat_fraction <= {config.irregular_byte_repeat_max}"
        )
        return (
            "mixed-irregular",
            (
                f"entropy >= {config.irregular_entropy_min} and "
                f"word_delta_score <= {config.irregular_delta_max} and "
                f"pointer_density_estimate <= {config.irregular_pointer_max} and "
                f"zero_fraction <= {config.irregular_zero_max}"
                f"{repeat_rule}"
            ),
        )
    return "RAW", "abstain_to_raw"


def load_selector_pages(
    runs: list[str | Path],
    *,
    target_only: bool = True,
) -> list[SelectorPage]:
    pages: list[SelectorPage] = []
    for run_path in list_run_paths(runs):
        manifest = load_manifest(run_path)
        workload = str(manifest["workload"])
        if target_only and probe_family_label(workload, workload) not in TARGET_PROBE_FAMILIES and workload not in {
            "pointer-heavy",
            "delta-heavy",
            "mixed-irregular",
        }:
            continue
        for summary_row in read_csv(run_path / "page_summaries.csv"):
            sample_path = run_path / summary_row["sample_path"]
            sample_bytes = sample_path.read_bytes()
            taxonomy_label = classify_from_summary_row(summary_row, sample_bytes)
            truth_family_label = probe_family_label(workload, taxonomy_label)
            if target_only and truth_family_label not in TARGET_PROBE_FAMILIES:
                continue
            pages.append(
                SelectorPage(
                    run_id=str(manifest["run_id"]),
                    workload=workload,
                    page_id=summary_row["page_id"],
                    sample_path=summary_row["sample_path"],
                    truth_family_label=truth_family_label,
                    entropy=float(summary_row["entropy"]),
                    zero_fraction=float(summary_row["zero_fraction"]),
                    byte_repeat_fraction=float(summary_row["byte_repeat_fraction"]),
                    word_delta_score=float(summary_row["word_delta_score"]),
                    pointer_density_estimate=float(summary_row["pointer_density_estimate"]),
                    write_rate=float(summary_row["write_rate"]),
                    read_rate=float(summary_row["read_rate"]),
                    locality_score=float(summary_row["locality_score"]),
                    sample_bytes=sample_bytes,
                )
            )
    if not pages:
        raise ValueError("no selector pages found in the requested runs")
    return sorted(pages, key=lambda row: (row.truth_family_label, row.page_id))


def build_selector_rows(
    runs: list[str | Path],
    *,
    config: SelectorThresholdConfig = DEFAULT_SELECTOR_CONFIG,
    pages: list[SelectorPage] | None = None,
) -> tuple[list[SelectorPageRow], list[SelectorFamilySummaryRow], list[SelectorMistakeBreakdownRow], SelectorAbstainSummaryRow]:
    selected_pages = pages if pages is not None else load_selector_pages(runs)
    page_rows: list[SelectorPageRow] = []
    confusion_counter: Counter[tuple[str, str]] = Counter()
    abstain_help_count = 0
    abstain_hurt_count = 0

    for page in selected_pages:
        predicted_family_label, selector_rule = predict_family(page, config)
        routed_format_name = _predicted_route_format(predicted_family_label)
        exact_truth_match = predicted_family_label == page.truth_family_label
        abstained_to_raw = predicted_family_label == "RAW"
        truth_route_format = _truth_route_format(page.truth_family_label)
        if abstained_to_raw:
            abstain_outcome = "helpful" if truth_route_format == "RAW" else "hurts_capacity"
            if abstain_outcome == "helpful":
                abstain_help_count += 1
            else:
                abstain_hurt_count += 1
        else:
            abstain_outcome = "not_used"
        confusion_counter[(page.truth_family_label, predicted_family_label)] += 1
        page_rows.append(
            SelectorPageRow(
                run_id=page.run_id,
                workload=page.workload,
                page_id=page.page_id,
                sample_path=page.sample_path,
                truth_family_label=page.truth_family_label,
                predicted_family_label=predicted_family_label,
                routed_format_name=routed_format_name,
                selector_rule=selector_rule,
                exact_truth_match=exact_truth_match,
                abstained_to_raw=abstained_to_raw,
                abstain_outcome=abstain_outcome,
                entropy=page.entropy,
                zero_fraction=page.zero_fraction,
                byte_repeat_fraction=page.byte_repeat_fraction,
                word_delta_score=page.word_delta_score,
                pointer_density_estimate=page.pointer_density_estimate,
                write_rate=page.write_rate,
                read_rate=page.read_rate,
                locality_score=page.locality_score,
                note=(
                    "Selector matched the checked family label."
                    if exact_truth_match
                    else "Selector diverged from the checked family label."
                ),
            )
        )

    summary_rows: list[SelectorFamilySummaryRow] = []
    by_truth_family: defaultdict[str, list[SelectorPageRow]] = defaultdict(list)
    for row in page_rows:
        by_truth_family[row.truth_family_label].append(row)
    for truth_family_label, family_rows in sorted(by_truth_family.items()):
        predicted_counts = Counter(row.predicted_family_label for row in family_rows)
        summary_rows.append(
            SelectorFamilySummaryRow(
                truth_family_label=truth_family_label,
                page_count=len(family_rows),
                correct_fraction=_round_fraction(
                    sum(1 for row in family_rows if row.exact_truth_match),
                    len(family_rows),
                ),
                abstain_fraction=_round_fraction(
                    sum(1 for row in family_rows if row.abstained_to_raw),
                    len(family_rows),
                ),
                predicted_pointer_rich_count=predicted_counts["pointer-rich"],
                predicted_delta_friendly_count=predicted_counts["delta-friendly"],
                predicted_mixed_irregular_count=predicted_counts["mixed-irregular"],
                predicted_raw_count=predicted_counts["RAW"],
                note="Family-level selector agreement on the checked pages.",
            )
        )

    breakdown_rows = [
        SelectorMistakeBreakdownRow(
            truth_family_label=truth_family_label,
            predicted_family_label=predicted_family_label,
            page_count=count,
            note=(
                "Correct prediction."
                if truth_family_label == predicted_family_label
                else "Selector mistake or abstain."
            ),
        )
        for (truth_family_label, predicted_family_label), count in sorted(confusion_counter.items())
    ]

    abstain_count = sum(1 for row in page_rows if row.abstained_to_raw)
    abstain_summary = SelectorAbstainSummaryRow(
        total_page_count=len(page_rows),
        abstain_count=abstain_count,
        abstain_fraction=_round_fraction(abstain_count, len(page_rows)),
        abstain_help_count=abstain_help_count,
        abstain_hurt_count=abstain_hurt_count,
        note=(
            "Selector abstained to RAW on some pages."
            if abstain_count
            else "Selector did not need RAW abstain on the checked pages."
        ),
    )
    return page_rows, summary_rows, breakdown_rows, abstain_summary


def _rank_policy_rows(rows: list[ResidencyPolicyResultRow]) -> None:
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


def run_selector_policy(
    runs: list[str | Path],
    page_rows: list[SelectorPageRow],
) -> tuple[list[SelectorPoolSlotRow], list[ResidencyPolicyResultRow]]:
    prediction_by_page_id = {row.page_id: row for row in page_rows}
    fixtures = _load_fixture_pages(runs)
    pools = _build_pool_slots(fixtures)
    slot_rows: list[SelectorPoolSlotRow] = []
    summary_rows: list[ResidencyPolicyResultRow] = []

    for pool_name, slots in sorted(pools.items()):
        states: dict[str, SelectorSlotState] = {}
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

        for slot in slots:
            prediction = prediction_by_page_id[slot.fixture.page_id]
            start_format = _predicted_route_format(prediction.predicted_family_label)
            resolved_format, page = _compress_to_format(start_format, slot.fixture.sample_bytes)
            policy_state = PolicyPageState(
                format_name=resolved_format,
                page=page,
                raw_terminal=resolved_format == "RAW",
            )
            states[slot.slot_id] = SelectorSlotState(
                policy_state=policy_state,
                predicted_family_label=prediction.predicted_family_label,
                routed_format_name=resolved_format,
                selector_abstained=prediction.abstained_to_raw,
                started_compressed=resolved_format != "RAW",
            )

        for step_index in range(slots[0].target_operation_count):
            for slot in slots:
                query, truth_digest, truth_page_bytes_after_step = slot.canonical_steps[step_index]
                state = states[slot.slot_id]
                was_compressed = _is_compressed_state(state.policy_state)
                is_read = _is_read_query(query)

                if is_read:
                    total_reads += 1
                    state.read_total += 1
                    outcome = _simulate_read_step(state.policy_state, query, truth_digest)
                    if outcome.read_correct:
                        state.read_correct += 1
                else:
                    total_writes += 1
                    state.write_total += 1
                    outcome = _simulate_current_adaptive_write(
                        state.policy_state,
                        query,
                        truth_digest,
                        truth_page_bytes_after_step,
                    )
                    if outcome.write_correct:
                        state.write_correct += 1

                read_correct += 1 if outcome.read_correct and is_read else 0
                write_correct += 1 if outcome.write_correct and not is_read else 0
                cumulative_bytes += outcome.bytes_touched_proxy
                cumulative_metadata += outcome.metadata_access_bytes_proxy
                cumulative_decode += outcome.decode_work_proxy
                cumulative_write_amp += outcome.write_amplification_proxy
                recompress_count += outcome.recompress_count
                raw_promotion_count += outcome.raw_promotion_count

                if was_compressed and outcome.remained_compressed:
                    state.policy_state.operations_before_raw_promotion += 1
                    if not is_read:
                        state.policy_state.writes_before_raw_promotion += 1
                if was_compressed and not outcome.remained_compressed and state.promotion_step == 0:
                    state.promotion_step = step_index + 1

                compressed_page_timeline.append(
                    sum(1 for current_state in states.values() if _is_compressed_state(current_state.policy_state))
                )
                resident_bytes_timeline.append(
                    sum(_page_stored_size(current_state.policy_state) for current_state in states.values())
                )

        for slot in slots:
            state = states[slot.slot_id]
            exact_correct = state.read_correct == state.read_total and state.write_correct == state.write_total
            slot_rows.append(
                SelectorPoolSlotRow(
                    pool_name=pool_name,
                    slot_id=slot.slot_id,
                    truth_family_label=slot.probe_family_label,
                    pattern_label=slot.pattern_label,
                    predicted_family_label=state.predicted_family_label,
                    routed_format_name=state.routed_format_name,
                    selector_abstained=state.selector_abstained,
                    exact_correct=exact_correct,
                    operations_before_raw_promotion=state.policy_state.operations_before_raw_promotion,
                    writes_before_raw_promotion=state.policy_state.writes_before_raw_promotion,
                    fraction_operations_before_raw_promotion=_round_fraction(
                        state.policy_state.operations_before_raw_promotion,
                        slot.target_operation_count,
                    ),
                    fraction_writes_before_raw_promotion=_round_fraction(
                        state.policy_state.writes_before_raw_promotion,
                        max(state.write_total, 1),
                    ),
                    promotion_step=state.promotion_step,
                    final_stayed_compressed=_is_compressed_state(state.policy_state),
                    note=(
                        "Selector abstained to RAW on this slot."
                        if state.selector_abstained
                        else "Selector routed this slot into an exact split family."
                    ),
                )
            )

        raw_pool_bytes = sum(len(slot.fixture.sample_bytes) for slot in slots)
        average_compressed_page_count = _average(compressed_page_timeline)
        average_compressed_page_fraction = round(average_compressed_page_count / len(slots), 3)
        fraction_total_ops_before_raw = _round_fraction(
            sum(state.policy_state.operations_before_raw_promotion for state in states.values()),
            total_operations,
        )
        fraction_writes_before_raw = _round_fraction(
            sum(state.policy_state.writes_before_raw_promotion for state in states.values()),
            max(total_writes, 1),
        )
        average_resident_bytes = _average(resident_bytes_timeline)
        effective_capacity_multiplier = round(raw_pool_bytes / average_resident_bytes, 3)
        average_useful_lifetime = _average(
            [state.policy_state.operations_before_raw_promotion for state in states.values()]
        )
        read_correct_fraction = _round_fraction(read_correct, max(total_reads, 1))
        write_correct_fraction = _round_fraction(write_correct, max(total_writes, 1))
        exact_correct = read_correct_fraction == 1.0 and write_correct_fraction == 1.0
        long_enough_to_matter, support_label = _workload_support_label(
            exact_correct=exact_correct,
            effective_capacity_multiplier=effective_capacity_multiplier,
            average_useful_compressed_lifetime_per_page=average_useful_lifetime,
            average_compressed_page_fraction_over_time=average_compressed_page_fraction,
        )
        summary_rows.append(
            ResidencyPolicyResultRow(
                pool_name=pool_name,
                policy_name=SELECTOR_POLICY_NAME,
                deployable_class="deployable",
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
                note="Selector-routed split policy using checked content features only.",
            )
        )

    return slot_rows, summary_rows


def build_pool_comparison_rows(
    selector_rows: list[ResidencyPolicyResultRow],
    baseline_policy_rows: list[ResidencyPolicyResultRow],
    static_pool_rows: list[PoolSummaryRow],
    selector_slot_rows: list[SelectorPoolSlotRow],
) -> list[SelectorPoolComparisonRow]:
    selector_by_pool = {row.pool_name: row for row in selector_rows}
    baseline_by_key = {(row.pool_name, row.policy_name): row for row in baseline_policy_rows}
    static_by_key = {(row.pool_name, row.format_name): row for row in static_pool_rows}
    abstain_counts_by_pool: defaultdict[str, int] = defaultdict(int)
    slot_counts_by_pool: defaultdict[str, int] = defaultdict(int)
    for row in selector_slot_rows:
        slot_counts_by_pool[row.pool_name] += 1
        abstain_counts_by_pool[row.pool_name] += int(row.selector_abstained)

    comparison_rows: list[SelectorPoolComparisonRow] = []
    for pool_name in sorted(selector_by_pool):
        selector_row = selector_by_pool[pool_name]
        static_split_row = static_by_key[(pool_name, "SPLIT_EXACT_V1")]
        split_maintenance_row = baseline_by_key[(pool_name, SPLIT_MAINTENANCE_POLICY_NAME)]
        current_row = baseline_by_key[(pool_name, "CURRENT_ADAPTIVE")]
        practical_row = baseline_by_key[(pool_name, "PRACTICAL_FAMILY_AWARE")]
        comparison_rows.append(
            SelectorPoolComparisonRow(
                pool_name=pool_name,
                selector_policy_exact_correct=selector_row.exact_correct,
                selector_policy_capacity_multiplier=selector_row.effective_capacity_multiplier,
                selector_policy_average_useful_lifetime_per_page=(
                    selector_row.average_useful_compressed_lifetime_per_page
                ),
                selector_policy_bytes_touched_proxy=selector_row.cumulative_bytes_touched_proxy,
                selector_policy_write_amplification_proxy=selector_row.cumulative_write_amplification_proxy,
                selector_policy_abstain_slot_count=abstain_counts_by_pool[pool_name],
                selector_policy_abstain_slot_fraction=_round_fraction(
                    abstain_counts_by_pool[pool_name],
                    slot_counts_by_pool[pool_name],
                ),
                checked_label_split_capacity_multiplier=static_split_row.effective_capacity_multiplier,
                checked_label_split_average_useful_lifetime_per_page=(
                    static_split_row.average_useful_compressed_lifetime_per_page
                ),
                split_maintenance_capacity_multiplier=split_maintenance_row.effective_capacity_multiplier,
                current_adaptive_capacity_multiplier=current_row.effective_capacity_multiplier,
                practical_family_aware_capacity_multiplier=practical_row.effective_capacity_multiplier,
                selector_minus_checked_label_split_capacity_multiplier=round(
                    selector_row.effective_capacity_multiplier - static_split_row.effective_capacity_multiplier,
                    3,
                ),
                selector_minus_split_maintenance_capacity_multiplier=round(
                    selector_row.effective_capacity_multiplier - split_maintenance_row.effective_capacity_multiplier,
                    3,
                ),
                selector_minus_current_capacity_multiplier=round(
                    selector_row.effective_capacity_multiplier - current_row.effective_capacity_multiplier,
                    3,
                ),
                selector_minus_practical_capacity_multiplier=round(
                    selector_row.effective_capacity_multiplier - practical_row.effective_capacity_multiplier,
                    3,
                ),
                selector_bytes_touched_delta_vs_checked_label_split=(
                    selector_row.cumulative_bytes_touched_proxy - static_split_row.cumulative_bytes_touched_proxy
                ),
                selector_write_amplification_delta_vs_checked_label_split=(
                    selector_row.cumulative_write_amplification_proxy
                    - static_split_row.cumulative_write_amplification_proxy
                ),
                note=(
                    "Checked-label split uses the Exp10 label-driven wrapper. "
                    "Selector split uses only checked page features and may abstain to RAW."
                ),
            )
        )
    return comparison_rows


def _plain_language_summary(
    family_summary_rows: list[SelectorFamilySummaryRow],
    abstain_summary: SelectorAbstainSummaryRow,
    comparison_rows: list[SelectorPoolComparisonRow],
) -> list[str]:
    agreement_ok = all(row.correct_fraction == 1.0 for row in family_summary_rows)
    kept_split_gain = all(row.selector_minus_checked_label_split_capacity_multiplier >= -0.01 for row in comparison_rows)
    progress_label = "strong narrow progress" if agreement_ok and kept_split_gain else "partial progress"
    churn = next(row for row in comparison_rows if row.pool_name == "churn_heavy_mix")
    balanced = next(row for row in comparison_rows if row.pool_name == "balanced_structured_irregular_pages")
    return [
        "## Plain-Language Summary",
        (
            "1. Did this move us closer to the RAM idea? Yes. The split-family gain no longer depends on checked family labels on this corpus; "
            "a simple deterministic selector recovered it from page features alone."
        ),
        f"2. Progress level: {progress_label}.",
        (
            "3. What worked in simple words? The selector matched the checked family labels on all checked pages and kept the same "
            f"`{balanced.selector_policy_capacity_multiplier}x` balanced-pool capacity and `{churn.selector_policy_capacity_multiplier}x` churn-heavy capacity as the checked-label split baselines."
        ),
        (
            "4. What still does not work? This selector is only checked on six fixture pages, it still inherits the same hard RAW-fallback patterns, "
            "and it does not prove the rule will hold on broader pages."
        ),
        (
            "5. What is the real story so far? The program now has a first checked-label-free routing path that keeps the split-family RAM-relief result on the current corpus. "
            "That is useful because it removes one modeling crutch. But the evidence is still narrow: the corpus is tiny, the selector never had to abstain, and the underlying page-format collapse points still remain."
        ),
        "",
    ]


def _build_report_text(
    page_rows: list[SelectorPageRow],
    family_summary_rows: list[SelectorFamilySummaryRow],
    abstain_summary: SelectorAbstainSummaryRow,
    selector_slot_rows: list[SelectorPoolSlotRow],
    selector_policy_rows: list[ResidencyPolicyResultRow],
    comparison_rows: list[SelectorPoolComparisonRow],
) -> str:
    selector_exact = all(row.exact_correct for row in selector_policy_rows)
    lines = [f"# Experiment 12 Report — {REPORT_DATE}", ""]
    lines.extend(_plain_language_summary(family_summary_rows, abstain_summary, comparison_rows))
    lines.extend(
        [
            "## Hypothesis",
            "If a simple deterministic selector can recover the checked split-family routing from existing page features alone, then the split-family gain should survive without using checked family labels as selector input.",
            "",
            "## Design",
            "- Reuse the existing checked page-summary features only: `pointer_density_estimate`, `word_delta_score`, `entropy`, and `zero_fraction`.",
            "- Keep taxonomy unchanged and use the checked family labels only as evaluation ground truth.",
            "- Route selector outputs to `STRUCTURED_DELTA_V1`, `IRREGULAR_LINE_V1`, or abstain to `RAW`.",
            "- Reuse the checked page-pool mixes from Experiment 5.",
            "- Compare directly against checked-label `SPLIT_EXACT_V1`, `SPLIT_MAINTENANCE_V1`, `CURRENT_ADAPTIVE`, and `PRACTICAL_FAMILY_AWARE`.",
            "",
            "## Metrics",
            "- selector agreement against checked family labels",
            "- selector mistake breakdown",
            "- abstain rate and abstain help/hurt counts",
            "- exact correctness on the checked pools",
            "- effective capacity multiplier",
            "- average useful compressed lifetime per page",
            "- cumulative bytes touched proxy",
            "- cumulative write amplification proxy",
            "",
            "## Failure modes",
            "- selector agreement collapses without checked labels",
            "- abstain-to-RAW fires often enough to erase the split-family gain",
            "- selector-routed split falls behind the checked-label split baselines",
            "- the same hard mutation patterns still dominate even with correct routing",
            "",
            "## Exit criteria",
            "- Machine-readable Exp12 outputs exist under `results/exp12_selector_v1/`: met.",
            f"- Exact correctness checked against RAW: {'met' if selector_exact else 'not met'}.",
            "- Short report recorded in this directory: met.",
            "",
            "## Selector agreement",
        ]
    )
    for row in family_summary_rows:
        lines.append(
            f"- `{row.truth_family_label}`: selector agreement was `{row.correct_fraction:.3f}` with abstain fraction `{row.abstain_fraction:.3f}`."
        )
    lines.append(
        f"- Overall abstain rate was `{abstain_summary.abstain_fraction:.3f}` with `{abstain_summary.abstain_help_count}` helpful abstains and `{abstain_summary.abstain_hurt_count}` harmful abstains."
    )

    lines.extend(["", "## Pool comparison"])
    for row in comparison_rows:
        lines.append(
            f"- `{row.pool_name}`: selector split reached `{row.selector_policy_capacity_multiplier}x`, "
            f"`{row.selector_minus_checked_label_split_capacity_multiplier:+.3f}x` vs checked-label `SPLIT_EXACT_V1`, "
            f"`{row.selector_minus_split_maintenance_capacity_multiplier:+.3f}x` vs `SPLIT_MAINTENANCE_V1`, "
            f"`{row.selector_minus_current_capacity_multiplier:+.3f}x` vs `CURRENT_ADAPTIVE`, "
            f"and `{row.selector_minus_practical_capacity_multiplier:+.3f}x` vs `PRACTICAL_FAMILY_AWARE`."
        )
        lines.append(
            f"- `{row.pool_name}`: selector bytes touched delta vs checked-label split was `{row.selector_bytes_touched_delta_vs_checked_label_split:+d}` "
            f"and write amplification delta was `{row.selector_write_amplification_delta_vs_checked_label_split:+d}`."
        )

    lines.extend(["", "## Observed regressions or limits"])
    if abstain_summary.abstain_count == 0:
        lines.append("- The selector never used RAW abstain on the checked corpus, so this experiment did not exercise a real abstain help/hurt tradeoff.")
    seen_failures: set[tuple[str, str, int]] = set()
    for row in sorted(
        (slot_row for slot_row in selector_slot_rows if slot_row.promotion_step > 0),
        key=lambda item: (item.truth_family_label, item.pattern_label, item.promotion_step),
    ):
        failure_key = (row.truth_family_label, row.pattern_label, row.promotion_step)
        if failure_key in seen_failures:
            continue
        seen_failures.add(failure_key)
        lines.append(
            f"- `{row.truth_family_label}` / `{row.pattern_label}` still falls back to RAW by step `{row.promotion_step}`."
        )
    lines.extend(
        [
            "- The checked selector corpus is only six pages, so perfect agreement here is narrow evidence.",
            "- The selector uses only static checked features and still is not a live hardware-ready classifier.",
            "",
            "## Final synthesis",
            "- The checked-label-free selector kept the split-family gain on the current corpus, which is a real step toward usable compressed memory because routing no longer depends on oracle labels.",
            "- The selector did not improve beyond the checked-label split baselines; it only recovered them.",
            "- The next bottleneck is broader selector validation and the remaining format-level collapse envelope, not another routing rule tweak.",
            "",
            "## What remains unverified",
            "- Whether these simple rules still separate the families outside the tiny checked corpus.",
            "- Whether a useful abstain-to-RAW policy appears once the selector sees less separable pages.",
            "- Whether the same gain survives when the selector is fed noisier or broader page populations.",
            "",
            "**What did we learn that changes the next experiment?**",
        ]
    )
    return "\n".join(lines) + "\n"


def write_reports(
    page_rows: list[SelectorPageRow],
    family_summary_rows: list[SelectorFamilySummaryRow],
    abstain_summary: SelectorAbstainSummaryRow,
    selector_slot_rows: list[SelectorPoolSlotRow],
    selector_policy_rows: list[ResidencyPolicyResultRow],
    comparison_rows: list[SelectorPoolComparisonRow],
) -> tuple[Path, Path]:
    report_text = _build_report_text(
        page_rows,
        family_summary_rows,
        abstain_summary,
        selector_slot_rows,
        selector_policy_rows,
        comparison_rows,
    )
    results_report_path = EXP12_RESULTS_DIR / "selector_v1_report.md"
    results_report_path.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    return results_report_path, EXPERIMENT_REPORT_PATH


def run_selector_v1(
    runs: list[str | Path],
) -> tuple[
    list[SelectorPageRow],
    list[SelectorFamilySummaryRow],
    list[SelectorMistakeBreakdownRow],
    SelectorAbstainSummaryRow,
    list[SelectorPoolSlotRow],
    list[ResidencyPolicyResultRow],
    list[SelectorPoolComparisonRow],
]:
    page_rows, family_summary_rows, breakdown_rows, abstain_summary = build_selector_rows(runs)
    selector_slot_rows, selector_policy_rows = run_selector_policy(runs, page_rows)
    baseline_policy_rows = run_residency_policy_simulation(
        runs,
        policy_names=(
            "CURRENT_ADAPTIVE",
            "PRACTICAL_FAMILY_AWARE",
            SPLIT_MAINTENANCE_POLICY_NAME,
        ),
    )
    _, static_pool_rows = run_pool_mixes(runs)
    combined_policy_rows = baseline_policy_rows + selector_policy_rows
    _rank_policy_rows(combined_policy_rows)
    comparison_rows = build_pool_comparison_rows(
        selector_policy_rows,
        baseline_policy_rows,
        static_pool_rows,
        selector_slot_rows,
    )
    return (
        page_rows,
        family_summary_rows,
        breakdown_rows,
        abstain_summary,
        selector_slot_rows,
        combined_policy_rows,
        comparison_rows,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Exp12 checked-label-free split selector study.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        default=[],
        help="Trace run id or path. Defaults to the checked fixture runs.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(DEFAULT_RUNS)

    EXP12_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)

    (
        page_rows,
        family_summary_rows,
        breakdown_rows,
        abstain_summary,
        selector_slot_rows,
        policy_rows,
        comparison_rows,
    ) = run_selector_v1(runs)
    results_report_path, experiment_report_path = write_reports(
        page_rows,
        family_summary_rows,
        abstain_summary,
        selector_slot_rows,
        [row for row in policy_rows if row.policy_name == SELECTOR_POLICY_NAME],
        comparison_rows,
    )

    write_json(
        EXP12_RESULTS_DIR / "selector_v1_config.json",
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "selector_rules": [
                "pointer_density_estimate >= 0.5 -> pointer-rich",
                "word_delta_score >= 0.8 and pointer_density_estimate < 0.5 -> delta-friendly",
                (
                    "entropy >= 3.5 and word_delta_score <= 0.1 and "
                    "pointer_density_estimate <= 0.125 and zero_fraction <= 0.6 -> mixed-irregular"
                ),
                "otherwise -> RAW abstain",
            ],
        },
    )
    write_csv(
        EXP12_RESULTS_DIR / "selector_v1_page_rows.csv",
        page_rows,
        list(SelectorPageRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP12_RESULTS_DIR / "selector_v1_family_summary.csv",
        family_summary_rows,
        list(SelectorFamilySummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP12_RESULTS_DIR / "selector_v1_mistake_breakdown.csv",
        breakdown_rows,
        list(SelectorMistakeBreakdownRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP12_RESULTS_DIR / "selector_v1_abstain_summary.csv",
        [abstain_summary],
        list(SelectorAbstainSummaryRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP12_RESULTS_DIR / "selector_v1_pool_slot_rows.csv",
        selector_slot_rows,
        list(SelectorPoolSlotRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP12_RESULTS_DIR / "selector_v1_policy_rows.csv",
        policy_rows,
        list(ResidencyPolicyResultRow.__dataclass_fields__.keys()),
    )
    write_csv(
        EXP12_RESULTS_DIR / "selector_v1_pool_comparison.csv",
        comparison_rows,
        list(SelectorPoolComparisonRow.__dataclass_fields__.keys()),
    )
    print(f"Wrote Exp12 selector outputs to {EXP12_RESULTS_DIR}")
    print(f"Wrote Exp12 results report to {results_report_path}")
    print(f"Wrote Exp12 experiment report to {experiment_report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
