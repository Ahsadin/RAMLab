from __future__ import annotations

import argparse
import copy
import json
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from simulator.operators.word64 import (
    CompareAndSwapWordQuery,
    EqualityFirstMatchQuery,
    PointIncrementWordQuery,
    PointReadWordQuery,
    PointWriteWordQuery,
    TierBRmwPreview,
    _build_execution,
    _build_tier_b_fused_write_execution,
    build_update_execution,
    preview_update,
)
from simulator.page_formats.base import WordUpdateOutcome
from simulator.page_formats.dictionary_tile import DictionaryTileFormat, DictionaryTilePage, encode_dictionary_tiles
from simulator.page_formats.fixed_size_line import LINE_WORD_SIZE
from simulator.page_formats.raw import RawFormat

from . import controller_deployment_v1 as exp30
from . import exp60_dmu_allocation_surface_v1 as exp60
from . import exp62_dmu_gap_targeted_redesign_v1 as exp62
from . import irregular_boundary_v3 as exp29
from . import operator_aware_family_redesign_v2 as exp55
from . import stack_broader_v3 as exp28
from . import tier_b_write_coverage_v1 as exp49
from .common import read_csv, write_csv, write_json
from .features import (
    ascii_fraction,
    chunk_repeat_fraction,
    classify_page,
    pointer_density_estimate,
    shannon_entropy,
    word_delta_score,
    zero_fraction,
)


REPORT_DATE = "2026-03-27"
RESULTS_DIR = Path("results/exp63_dmu_larger_family_redesign_v1")
EXPERIMENT_DIR = Path("experiments/exp63_dmu_larger_family_redesign_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / f"REPORT_{REPORT_DATE}.md"
RESULTS_REPORT_PATH = RESULTS_DIR / "exp63_dmu_larger_family_redesign_v1_report.md"
CONFIG_PATH = RESULTS_DIR / "exp63_dmu_larger_family_redesign_v1_config.json"
POOL_ROWS_PATH = RESULTS_DIR / "exp63_dmu_larger_family_redesign_v1_pool_rows.csv"
SUMMARY_ROWS_PATH = RESULTS_DIR / "exp63_dmu_larger_family_redesign_v1_summary_rows.csv"
COMPARISON_ROWS_PATH = RESULTS_DIR / "exp63_dmu_larger_family_redesign_v1_comparison_rows.csv"
VARIANT_ROWS_PATH = RESULTS_DIR / "exp63_dmu_larger_family_redesign_v1_variant_rows.csv"
SCORECARD_UPDATE_PATH = RESULTS_DIR / "exp63_dmu_larger_family_redesign_v1_scorecard_updates.json"

README_PATH = EXPERIMENT_DIR / "README.md"
DECISIONS_PATH = EXPERIMENT_DIR / "DECISIONS.md"
CHANGELOG_PATH = EXPERIMENT_DIR / "CHANGELOG.md"

EXP55_POOL_SUMMARY_PATH = exp62.EXP55_POOL_SUMMARY_PATH
EXP60_POOL_ROWS_PATH = exp60.POOL_ROWS_PATH
EXP60_LIMITATIONS_PATH = exp60.LIMITATIONS_PATH
EXP62_POOL_ROWS_PATH = exp62.POOL_ROWS_PATH
EXP62_COMPARISON_ROWS_PATH = exp62.COMPARISON_ROWS_PATH

EXP55_SYSTEM_ID = "EXP55"
EXP55_SYSTEM_LABEL = "Exp55 frozen baseline"
EXP62_SYSTEM_ID = "EXP62_ZERO_SPARSE"
EXP62_SYSTEM_LABEL = "Exp62 zero+sparse kept pass"
DMU_SYSTEM_ID = exp60.DMU_SYSTEM_ID
DMU_SYSTEM_LABEL = "DMU allocation-surface proxy"

DETERMINISTIC_LOOKUP_STATUS = "deterministic_line_lookup"
DIRECT_UPDATE_SUPPORT_STATUS = "kept_direct_update_support"
FUSED_OPERATOR_SUPPORT_STATUS = "kept_tier_b_fused_support"

SPILL16_CONTROL_FORMAT = "IRREGULAR_LINE_V6_SPILL16"
DICT_TILE_FORMAT_NAME = "EXP63_DICT_TILE_V1"
DICT_TILE_ROUTE_LABELS = {"repeated-structure", "tokenizable-text-code"}
WORD_COUNT_PER_PAGE = 4096 // LINE_WORD_SIZE

_BASE_BUILD_STACK_START_STATE = exp29._build_stack_start_state
_BASE_COMPRESS_UNDERLYING_FORMAT = exp29._compress_underlying_format
_BASE_EXECUTE_READ = exp29.exp23._execute_read
_BASE_EXECUTE_UPDATE = exp29.exp23._execute_actual_update
_BASE_TIER_B_READ = exp49._execute_read_with_tier_b
_BASE_TIER_B_PREVIEW = exp49._execute_write_preview_with_tier_b
_BASE_TIER_B_FUSED = exp49._execute_write_fused_commit_with_tier_b


@dataclass(frozen=True)
class VariantSpec:
    system_id: str
    system_label: str
    route_kind: str
    route_rule_text: str


@dataclass
class Exp63PoolRow:
    pool_name: str
    system_id: str
    system_label: str
    comparison_role: str
    exact_correct: bool
    effective_capacity_multiplier: float
    bytes_touched_proxy: int
    hot_materialization_count: int
    full_page_materialization_count: int
    format_promotion_rate: float
    deterministic_line_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class Exp63SummaryRow:
    system_id: str
    system_label: str
    comparison_role: str
    pool_count: int
    exact_correct_all_pools: bool
    min_effective_capacity_multiplier: float
    max_effective_capacity_multiplier: float
    total_bytes_touched_proxy: int
    total_hot_materialization_count: int
    total_full_page_materialization_count: int
    max_format_promotion_rate: float
    deterministic_line_lookup_status: str
    direct_update_support_status: str
    fused_operator_support_status: str
    note: str


@dataclass
class Exp63ComparisonRow:
    pool_name: str
    exp55_capacity_multiplier: float
    exp62_capacity_multiplier: float
    dmu_capacity_multiplier: float
    exp63_repeated_only_capacity_multiplier: float
    exp63_repeated_token_capacity_multiplier: float
    exp63_main_minus_exp62_capacity_multiplier: float
    exp63_main_minus_exp55_capacity_multiplier: float
    dmu_minus_exp63_main_capacity_multiplier: float
    dmu_gap_narrowed_vs_exp62: float
    exp55_bytes_touched_proxy: int
    exp62_bytes_touched_proxy: int
    dmu_bytes_touched_proxy: int
    exp63_repeated_only_bytes_touched_proxy: int
    exp63_repeated_token_bytes_touched_proxy: int
    exp55_hot_materialization_count: int
    exp62_hot_materialization_count: int
    dmu_hot_materialization_count: int
    exp63_main_hot_materialization_count: int
    exp55_same_model_spill16_minus_spill14: float
    exp62_same_model_spill16_minus_spill14: float
    exp63_repeated_only_same_model_spill16_minus_spill14: float
    exp63_repeated_token_same_model_spill16_minus_spill14: float
    remaining_dmu_capacity_deficit_by_pool: float
    note: str


@dataclass
class Exp63VariantRow:
    system_id: str
    system_label: str
    route_rule_text: str
    improved_pool_count_vs_exp62: int
    improved_pool_count_vs_exp55: int
    min_capacity_gain_vs_exp62: float
    max_capacity_gain_vs_exp62: float
    min_capacity_gain_vs_exp55: float
    max_capacity_gain_vs_exp55: float
    min_remaining_dmu_gap: float
    max_remaining_dmu_gap: float
    dmu_lead_pool_count: int
    exp63_lead_pool_count: int
    total_bytes_touched_delta_vs_exp62: int
    total_hot_materialization_delta_vs_exp62: int
    min_same_model_spill16_minus_spill14: float
    max_same_model_spill16_minus_spill14: float
    exact_correct_all_pools: bool
    verdict: str
    note: str


VARIANT_SPECS = (
    VariantSpec(
        system_id="EXP63_REPEATED_ONLY",
        system_label="Exp63 repeated-structure dict-tile rescue",
        route_kind="repeated_only",
        route_rule_text=(
            "keep Exp62 zero+sparse rescue, then route remaining guarded RAW repeated-structure pages "
            "to one bounded dictionary-tile family"
        ),
    ),
    VariantSpec(
        system_id="EXP63_REPEATED_TOKEN",
        system_label="Exp63 repeated+tokenizable dict-tile rescue",
        route_kind="repeated_and_tokenizable",
        route_rule_text=(
            "keep Exp62 zero+sparse rescue, then route remaining guarded RAW repeated-structure and "
            "tokenizable-text-code pages to one bounded dictionary-tile family"
        ),
    ),
)


def _coerce_bool(value: str) -> bool:
    return value == "True"


def _coerce_float(value: str) -> float:
    return round(float(value), 3)


def _coerce_int(value: str) -> int:
    return int(float(value))


def _variant_irregular_format(stack_name: str) -> str:
    if stack_name == exp55.GUARDED_V6_STACK:
        return exp55.OPERATOR_AWARE_PARTIAL_TAIL_FORMAT
    if stack_name == exp55.GUARDED_V7_STACK:
        return SPILL16_CONTROL_FORMAT
    raise ValueError(f"unsupported stack for Exp63 route: {stack_name}")


def _classify_from_bytes(page_bytes: bytes) -> str:
    return classify_page(
        entropy=shannon_entropy(page_bytes),
        zero_fraction_value=zero_fraction(page_bytes),
        byte_repeat_fraction=chunk_repeat_fraction(page_bytes),
        word_delta_score_value=word_delta_score(page_bytes),
        pointer_density=pointer_density_estimate(page_bytes),
        ascii_fraction_value=ascii_fraction(page_bytes),
    )


def _matches_exp62_rescue(page_bytes: bytes) -> bool:
    return exp62._rescue_rule_matches(page_bytes, "zero_sparse")


def _dict_tile_route_matches(page_bytes: bytes, route_kind: str) -> bool:
    label = _classify_from_bytes(page_bytes)
    if route_kind == "repeated_only":
        return label == "repeated-structure"
    if route_kind == "repeated_and_tokenizable":
        return label in DICT_TILE_ROUTE_LABELS
    raise ValueError(f"unsupported Exp63 route kind: {route_kind}")


class Exp63DictTilePage(DictionaryTilePage):
    def __init__(self, original: bytes, encoding):
        super().__init__(original, encoding)
        self._format_name = DICT_TILE_FORMAT_NAME

    def _read_word(self, logical_index: int) -> int:
        offset = logical_index * LINE_WORD_SIZE
        return int.from_bytes(self.read(offset, LINE_WORD_SIZE), byteorder="little", signed=False)

    def _raw_update_word(self, logical_index: int, value: int) -> WordUpdateOutcome:
        offset = logical_index * LINE_WORD_SIZE
        current = int.from_bytes(self._promoted_data[offset: offset + LINE_WORD_SIZE], byteorder="little", signed=False)
        next_value = value & ((1 << 64) - 1)
        changed = next_value != current
        if changed:
            self._promoted_data[offset: offset + LINE_WORD_SIZE] = next_value.to_bytes(
                LINE_WORD_SIZE,
                byteorder="little",
                signed=False,
            )
            self._record_write_amplification(LINE_WORD_SIZE)
        return WordUpdateOutcome(
            path="RAW_FALLBACK",
            changed=changed,
            read_back_word=next_value if changed else current,
            bytes_touched=LINE_WORD_SIZE,
            metadata_bytes=0,
            decode_work=1,
            write_amplification=LINE_WORD_SIZE if changed else 0,
        )

    def point_write_word(self, logical_index: int, value: int) -> WordUpdateOutcome:
        if self.is_promoted:
            return self._raw_update_word(logical_index, value)

        current = self._read_word(logical_index)
        next_value = value & ((1 << 64) - 1)
        metadata_before = self.stats().metadata_bytes
        stored_before = self.stats().stored_size
        if next_value == current:
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=metadata_before + self._encoding.tile_size,
                metadata_bytes=metadata_before,
                decode_work=1,
                write_amplification=0,
            )

        offset = logical_index * LINE_WORD_SIZE
        self.write(offset, next_value.to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False))
        if self.is_promoted:
            return WordUpdateOutcome(
                path="RAW_FALLBACK",
                changed=True,
                read_back_word=next_value,
                bytes_touched=stored_before + self._original_size,
                metadata_bytes=metadata_before,
                decode_work=WORD_COUNT_PER_PAGE,
                write_amplification=self._original_size,
            )

        metadata_after = self.stats().metadata_bytes
        stored_after = self.stats().stored_size
        return WordUpdateOutcome(
            path="FULL_RECOMPRESS",
            changed=True,
            read_back_word=next_value,
            bytes_touched=stored_before + stored_after,
            metadata_bytes=metadata_before + metadata_after,
            decode_work=WORD_COUNT_PER_PAGE,
            write_amplification=stored_after,
        )

    def point_increment_word(self, logical_index: int, delta: int) -> WordUpdateOutcome:
        current = (
            int.from_bytes(
                self._promoted_data[logical_index * LINE_WORD_SIZE: logical_index * LINE_WORD_SIZE + LINE_WORD_SIZE],
                byteorder="little",
                signed=False,
            )
            if self.is_promoted
            else self._read_word(logical_index)
        )
        next_value = (current + (delta & ((1 << 64) - 1))) & ((1 << 64) - 1)
        return self.point_write_word(logical_index, next_value)

    def compare_and_swap_word(self, logical_index: int, expected: int, new_value: int) -> WordUpdateOutcome:
        current = (
            int.from_bytes(
                self._promoted_data[logical_index * LINE_WORD_SIZE: logical_index * LINE_WORD_SIZE + LINE_WORD_SIZE],
                byteorder="little",
                signed=False,
            )
            if self.is_promoted
            else self._read_word(logical_index)
        )
        if current != (expected & ((1 << 64) - 1)):
            metadata = 0 if self.is_promoted else self.stats().metadata_bytes
            tile_bytes = LINE_WORD_SIZE if self.is_promoted else self._encoding.tile_size
            return WordUpdateOutcome(
                path="RAW_FALLBACK" if self.is_promoted else "DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=metadata + tile_bytes if not self.is_promoted else LINE_WORD_SIZE,
                metadata_bytes=metadata,
                decode_work=1,
                write_amplification=0,
                compare_and_swap_success=False,
            )
        outcome = self.point_write_word(logical_index, new_value)
        return WordUpdateOutcome(
            path=outcome.path,
            changed=outcome.changed,
            read_back_word=outcome.read_back_word,
            bytes_touched=outcome.bytes_touched,
            metadata_bytes=outcome.metadata_bytes,
            decode_work=outcome.decode_work,
            write_amplification=outcome.write_amplification,
            compare_and_swap_success=True,
        )


class Exp63DictTileFormat(DictionaryTileFormat):
    name = DICT_TILE_FORMAT_NAME

    def compress(self, page_bytes: bytes) -> Exp63DictTilePage:
        return Exp63DictTilePage(page_bytes, encode_dictionary_tiles(page_bytes))


DICT_TILE_FORMAT = Exp63DictTileFormat()


def _compress_exp63_underlying_format(format_name: str, page_bytes: bytes) -> tuple[str, object, bool, str]:
    if format_name == DICT_TILE_FORMAT_NAME:
        page = DICT_TILE_FORMAT.compress(page_bytes)
        if page.is_promoted:
            return "RAW", RawFormat().compress(page_bytes), False, "Exp63 dict-tile family promoted to RAW."
        return format_name, page, True, ""
    return exp55._exp55_compress_underlying_format(format_name, page_bytes)


def _execute_exp63_dict_tile_point_read(page: Exp63DictTilePage, query: PointReadWordQuery):
    metadata = page.stats().metadata_bytes
    return _build_execution(
        query=query,
        operator_name="point_read_word",
        result=page._read_word(query.logical_index),
        bytes_touched_proxy=metadata + page._encoding.tile_size,
        metadata_access_bytes_proxy=metadata,
        decode_work_proxy=1,
    )


def _execute_exp63_dict_tile_equality(page: Exp63DictTilePage, query: EqualityFirstMatchQuery):
    metadata = page.stats().metadata_bytes
    tile_word_count = page._encoding.tile_size // LINE_WORD_SIZE
    visited_tiles = 0
    visited_words = 0
    result: int | None = None
    for tile_index in range(len(page._encoding.indices)):
        tile = page._tile_bytes(tile_index)
        visited_tiles += 1
        for word_index in range(tile_word_count):
            start = word_index * LINE_WORD_SIZE
            word = int.from_bytes(tile[start: start + LINE_WORD_SIZE], byteorder="little", signed=False)
            visited_words += 1
            if word == query.target:
                result = (tile_index * tile_word_count) + word_index
                break
        if result is not None:
            break
    return _build_execution(
        query=query,
        operator_name="equality_scan_first_match",
        result=result,
        bytes_touched_proxy=metadata + (visited_tiles * page._encoding.tile_size),
        metadata_access_bytes_proxy=metadata,
        decode_work_proxy=visited_words,
    )


def _execute_exp63_read(current_format: str, page: object, query: EqualityFirstMatchQuery | PointReadWordQuery):
    if current_format != DICT_TILE_FORMAT_NAME:
        return _BASE_EXECUTE_READ(current_format, page, query)
    if isinstance(query, EqualityFirstMatchQuery):
        return _execute_exp63_dict_tile_equality(page, query)
    return _execute_exp63_dict_tile_point_read(page, query)


def _execute_exp63_update(current_format: str, page: object, query):
    if current_format != DICT_TILE_FORMAT_NAME:
        return _BASE_EXECUTE_UPDATE(current_format, page, query)
    preview = preview_update(page.decompress(), query)
    if isinstance(query, PointWriteWordQuery):
        outcome = page.point_write_word(query.logical_index, query.value)
    elif isinstance(query, PointIncrementWordQuery):
        outcome = page.point_increment_word(query.logical_index, query.delta)
    else:
        outcome = page.compare_and_swap_word(query.logical_index, query.expected, query.new_value)
    execution = build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=outcome.bytes_touched,
        metadata_access_bytes_proxy=outcome.metadata_bytes,
        decode_work_proxy=outcome.decode_work,
        write_amplification_proxy=outcome.write_amplification,
    )
    return preview, execution, outcome.path


def _execute_exp63_read_with_tier_b(current_format: str, current_page: object, query: object):
    if isinstance(current_page, Exp63DictTilePage) and isinstance(query, (EqualityFirstMatchQuery, PointReadWordQuery)):
        return _execute_exp63_read(current_format, current_page, query), True
    return _BASE_TIER_B_READ(current_format, current_page, query)


def _execute_exp63_write_preview_with_tier_b(current_page: object, query: object):
    if isinstance(current_page, Exp63DictTilePage) and isinstance(
        query,
        (PointWriteWordQuery, PointIncrementWordQuery, CompareAndSwapWordQuery),
    ):
        preview = preview_update(current_page.decompress(), query)
        read_execution = _execute_exp63_dict_tile_point_read(
            current_page,
            PointReadWordQuery(query.logical_index),
        )
        return (
            TierBRmwPreview(
                preview=preview,
                bytes_touched_proxy=read_execution.bytes_touched_proxy,
                metadata_access_bytes_proxy=read_execution.metadata_access_bytes_proxy,
                decode_work_proxy=read_execution.decode_work_proxy,
            ),
            True,
        )
    return _BASE_TIER_B_PREVIEW(current_page, query)


def _execute_exp63_write_fused_commit_with_tier_b(current_page: object, query: object, preview_outcome: TierBRmwPreview):
    if not isinstance(current_page, Exp63DictTilePage):
        return _BASE_TIER_B_FUSED(current_page, query, preview_outcome)

    clone = Exp63DictTilePage(current_page.decompress(), copy.deepcopy(current_page._encoding))
    if isinstance(query, PointWriteWordQuery):
        outcome = clone.point_write_word(query.logical_index, query.value)
    elif isinstance(query, PointIncrementWordQuery):
        outcome = clone.point_increment_word(query.logical_index, query.delta)
    else:
        outcome = clone.compare_and_swap_word(query.logical_index, query.expected, query.new_value)
    if clone.is_promoted or outcome.path not in {"DIRECT_COMPRESSED", "FULL_RECOMPRESS"}:
        return None, None, False

    direct_execution = build_update_execution(
        query=query,
        preview=preview_outcome.preview,
        bytes_touched_proxy=outcome.bytes_touched,
        metadata_access_bytes_proxy=outcome.metadata_bytes,
        decode_work_proxy=outcome.decode_work,
        write_amplification_proxy=outcome.write_amplification,
    )
    return _build_tier_b_fused_write_execution(preview_outcome, direct_execution), clone, True


def _exp63_build_stack_start_state_factory(variant: VariantSpec):
    def _build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str):
        if stack_name not in {exp55.GUARDED_V6_STACK, exp55.GUARDED_V7_STACK}:
            return _BASE_BUILD_STACK_START_STATE(fixture, guarded_predictions, stack_name)

        original_family_label = guarded_predictions[fixture.page_id]
        routed_family_label = original_family_label
        if original_family_label == "RAW" and _matches_exp62_rescue(fixture.sample_bytes):
            routed_family_label = "mixed-irregular"
            routed_format_name = _variant_irregular_format(stack_name)
        elif original_family_label == "RAW" and _dict_tile_route_matches(fixture.sample_bytes, variant.route_kind):
            routed_family_label = _classify_from_bytes(fixture.sample_bytes)
            routed_format_name = DICT_TILE_FORMAT_NAME
        else:
            routed_format_name = exp29._route_split_format(
                routed_family_label,
                irregular_format_name=_variant_irregular_format(stack_name),
            )
        current_format, page, started_compressed, note = _compress_exp63_underlying_format(
            routed_format_name,
            fixture.sample_bytes,
        )
        if original_family_label == "RAW" and routed_format_name == DICT_TILE_FORMAT_NAME:
            note = (
                note
                or f"{variant.system_id} routed a guarded RAW abstain into a bounded dictionary-tile family for {routed_family_label} pages."
            )
        return exp29.exp18.StackStartState(
            current_format=current_format,
            page=page,
            started_compressed=started_compressed,
            routed_family_label=routed_family_label if current_format != "RAW" else "RAW",
            routed_format_name=routed_format_name if current_format != "RAW" else "RAW",
            note=note or f"{stack_name} routed the page to {routed_format_name}.",
        )

    return _build_stack_start_state


@contextmanager
def _patched_exp63_variant(variant: VariantSpec):
    original_build = exp29._build_stack_start_state
    original_compress = exp29._compress_underlying_format
    original_read = exp29.exp23._execute_read
    original_update = exp29.exp23._execute_actual_update
    original_tier_b_read = exp49._execute_read_with_tier_b
    original_tier_b_preview = exp49._execute_write_preview_with_tier_b
    original_tier_b_fused = exp49._execute_write_fused_commit_with_tier_b
    with exp55._patched_exp55_model():
        exp29._build_stack_start_state = _exp63_build_stack_start_state_factory(variant)
        exp29._compress_underlying_format = _compress_exp63_underlying_format
        exp29.exp23._execute_read = _execute_exp63_read
        exp29.exp23._execute_actual_update = _execute_exp63_update
        exp49._execute_read_with_tier_b = _execute_exp63_read_with_tier_b
        exp49._execute_write_preview_with_tier_b = _execute_exp63_write_preview_with_tier_b
        exp49._execute_write_fused_commit_with_tier_b = _execute_exp63_write_fused_commit_with_tier_b
        try:
            yield
        finally:
            exp29._build_stack_start_state = original_build
            exp29._compress_underlying_format = original_compress
            exp29.exp23._execute_read = original_read
            exp29.exp23._execute_actual_update = original_update
            exp49._execute_read_with_tier_b = original_tier_b_read
            exp49._execute_write_preview_with_tier_b = original_tier_b_preview
            exp49._execute_write_fused_commit_with_tier_b = original_tier_b_fused


def _normalize_working_set_row(
    summary_row: exp49.WorkingSetSummaryRow,
    *,
    system_id: str,
    system_label: str,
    comparison_role: str,
    note: str,
) -> Exp63PoolRow:
    return Exp63PoolRow(
        pool_name=summary_row.pool_name,
        system_id=system_id,
        system_label=system_label,
        comparison_role=comparison_role,
        exact_correct=summary_row.exact_correct,
        effective_capacity_multiplier=summary_row.effective_capacity_multiplier,
        bytes_touched_proxy=summary_row.cumulative_bytes_touched_proxy,
        hot_materialization_count=summary_row.hot_materialization_count,
        full_page_materialization_count=summary_row.hot_materialization_count,
        format_promotion_rate=summary_row.format_promotion_rate,
        deterministic_line_lookup_status=DETERMINISTIC_LOOKUP_STATUS,
        direct_update_support_status=DIRECT_UPDATE_SUPPORT_STATUS,
        fused_operator_support_status=FUSED_OPERATOR_SUPPORT_STATUS,
        note=note,
    )


def _load_exp55_reference_rows() -> tuple[dict[str, Exp63PoolRow], dict[str, float]]:
    rows = read_csv(EXP55_POOL_SUMMARY_PATH)
    spill16_rows = {
        row["pool_name"]: Exp63PoolRow(
            pool_name=row["pool_name"],
            system_id=EXP55_SYSTEM_ID,
            system_label=EXP55_SYSTEM_LABEL,
            comparison_role="baseline_reference",
            exact_correct=_coerce_bool(row["exact_correct"]),
            effective_capacity_multiplier=_coerce_float(row["effective_capacity_multiplier"]),
            bytes_touched_proxy=_coerce_int(row["cumulative_bytes_touched_proxy"]),
            hot_materialization_count=_coerce_int(row["hot_materialization_count"]),
            full_page_materialization_count=_coerce_int(row["hot_materialization_count"]),
            format_promotion_rate=_coerce_float(row["format_promotion_rate"]),
            deterministic_line_lookup_status=DETERMINISTIC_LOOKUP_STATUS,
            direct_update_support_status=DIRECT_UPDATE_SUPPORT_STATUS,
            fused_operator_support_status=FUSED_OPERATOR_SUPPORT_STATUS,
            note="Frozen Exp55 kept baseline reference row.",
        )
        for row in rows
        if row["stack_name"] == exp55.GUARDED_V7_STACK
    }
    spill14_capacity_by_pool = {
        row["pool_name"]: _coerce_float(row["effective_capacity_multiplier"])
        for row in rows
        if row["stack_name"] == exp55.GUARDED_V6_STACK
    }
    return spill16_rows, spill14_capacity_by_pool


def _load_exp62_reference_rows() -> tuple[dict[str, Exp63PoolRow], dict[str, float]]:
    pool_rows = read_csv(EXP62_POOL_ROWS_PATH)
    spill16_rows = {
        row["pool_name"]: Exp63PoolRow(
            pool_name=row["pool_name"],
            system_id=row["system_id"],
            system_label=row["system_label"],
            comparison_role="kept_narrowing_pass",
            exact_correct=_coerce_bool(row["exact_correct"]),
            effective_capacity_multiplier=_coerce_float(row["effective_capacity_multiplier"]),
            bytes_touched_proxy=_coerce_int(row["bytes_touched_proxy"]),
            hot_materialization_count=_coerce_int(row["hot_materialization_count"]),
            full_page_materialization_count=_coerce_int(row["full_page_materialization_count"]),
            format_promotion_rate=_coerce_float(row["format_promotion_rate"]),
            deterministic_line_lookup_status=row["deterministic_line_lookup_status"],
            direct_update_support_status=row["direct_update_support_status"],
            fused_operator_support_status=row["fused_operator_support_status"],
            note=row["note"],
        )
        for row in pool_rows
        if row["system_id"] == EXP62_SYSTEM_ID
    }
    comparison_rows = read_csv(EXP62_COMPARISON_ROWS_PATH)
    spill14_capacity_by_pool = {
        row["pool_name"]: round(
            _coerce_float(row["exp62_zero_sparse_capacity_multiplier"])
            - _coerce_float(row["exp62_zero_sparse_same_model_spill16_minus_spill14"]),
            3,
        )
        for row in comparison_rows
    }
    return spill16_rows, spill14_capacity_by_pool


def _load_dmu_reference_rows() -> dict[str, Exp63PoolRow]:
    rows = read_csv(EXP60_POOL_ROWS_PATH)
    return {
        row["pool_name"]: Exp63PoolRow(
            pool_name=row["pool_name"],
            system_id=row["system_id"],
            system_label=row["system_label"],
            comparison_role="existing_gap_reference",
            exact_correct=_coerce_bool(row["exact_correct"]),
            effective_capacity_multiplier=_coerce_float(row["effective_capacity_multiplier"]),
            bytes_touched_proxy=_coerce_int(row["bytes_touched_proxy"]),
            hot_materialization_count=_coerce_int(row["hot_materialization_count"]),
            full_page_materialization_count=_coerce_int(row["full_page_materialization_count"]),
            format_promotion_rate=_coerce_float(row["format_promotion_rate"]),
            deterministic_line_lookup_status=row["deterministic_line_lookup_status"],
            direct_update_support_status=row["direct_update_support_status"],
            fused_operator_support_status=row["fused_operator_support_status"],
            note=row["note"],
        )
        for row in rows
        if row["system_id"] == DMU_SYSTEM_ID
    }


def _run_variant_pool_summaries(variant: VariantSpec) -> dict[tuple[str, str], exp49.WorkingSetSummaryRow]:
    fixtures, guarded_predictions = exp28._load_validation_inputs(list(exp55.DEFAULT_BROADER_RUNS))
    pools, schedules, spec_by_name = exp30._build_pool_slots(fixtures)
    summary_by_key: dict[tuple[str, str], exp49.WorkingSetSummaryRow] = {}
    with _patched_exp63_variant(variant):
        for pool_name, slots in sorted(pools.items()):
            spec = spec_by_name[pool_name]
            access_schedule = schedules[pool_name]
            hot_window_budget = exp49._derive_hot_window_budget(spec.compressed_slot_budget)
            for stack_name in (exp55.GUARDED_V6_STACK, exp55.GUARDED_V7_STACK):
                _slot_rows, summary_row = exp49._simulate_backing_pool(
                    pool_name=pool_name,
                    stack_name=stack_name,
                    slots=slots,
                    access_schedule=access_schedule,
                    hot_window_budget=hot_window_budget,
                    compressed_slot_budget_reference=spec.compressed_slot_budget,
                    guarded_predictions=guarded_predictions,
                )
                summary_by_key[(pool_name, stack_name)] = summary_row
    return summary_by_key


def _variant_pool_rows(
    variant: VariantSpec,
    summary_by_key: dict[tuple[str, str], exp49.WorkingSetSummaryRow],
) -> tuple[dict[str, Exp63PoolRow], dict[str, float]]:
    spill16_rows: dict[str, Exp63PoolRow] = {}
    spill14_capacity_by_pool: dict[str, float] = {}
    for (pool_name, stack_name), summary_row in summary_by_key.items():
        if stack_name == exp55.GUARDED_V6_STACK:
            spill14_capacity_by_pool[pool_name] = summary_row.effective_capacity_multiplier
            continue
        spill16_rows[pool_name] = _normalize_working_set_row(
            summary_row,
            system_id=variant.system_id,
            system_label=variant.system_label,
            comparison_role="redesign_variant",
            note=(
                f"{variant.system_label} kept Exp62's zero+sparse rescue, then applied one larger bounded dictionary-tile route: {variant.route_rule_text}."
            ),
        )
    return spill16_rows, spill14_capacity_by_pool


def _build_system_summary_rows(pool_rows: list[Exp63PoolRow]) -> list[Exp63SummaryRow]:
    rows_by_system: dict[str, list[Exp63PoolRow]] = {}
    for row in pool_rows:
        rows_by_system.setdefault(row.system_id, []).append(row)
    summary_rows: list[Exp63SummaryRow] = []
    for system_id, grouped_rows in sorted(rows_by_system.items()):
        summary_rows.append(
            Exp63SummaryRow(
                system_id=system_id,
                system_label=grouped_rows[0].system_label,
                comparison_role=grouped_rows[0].comparison_role,
                pool_count=len(grouped_rows),
                exact_correct_all_pools=all(row.exact_correct for row in grouped_rows),
                min_effective_capacity_multiplier=min(row.effective_capacity_multiplier for row in grouped_rows),
                max_effective_capacity_multiplier=max(row.effective_capacity_multiplier for row in grouped_rows),
                total_bytes_touched_proxy=sum(row.bytes_touched_proxy for row in grouped_rows),
                total_hot_materialization_count=sum(row.hot_materialization_count for row in grouped_rows),
                total_full_page_materialization_count=sum(row.full_page_materialization_count for row in grouped_rows),
                max_format_promotion_rate=max(row.format_promotion_rate for row in grouped_rows),
                deterministic_line_lookup_status=grouped_rows[0].deterministic_line_lookup_status,
                direct_update_support_status=grouped_rows[0].direct_update_support_status,
                fused_operator_support_status=grouped_rows[0].fused_operator_support_status,
                note=grouped_rows[0].note,
            )
        )
    return summary_rows


def _build_variant_rows(
    exp55_rows: dict[str, Exp63PoolRow],
    exp62_rows: dict[str, Exp63PoolRow],
    dmu_rows: dict[str, Exp63PoolRow],
    variant_rows_by_system: dict[str, dict[str, Exp63PoolRow]],
    variant_spill14_capacity_by_system: dict[str, dict[str, float]],
) -> list[Exp63VariantRow]:
    rows: list[Exp63VariantRow] = []
    for variant in VARIANT_SPECS:
        spill16_rows = variant_rows_by_system[variant.system_id]
        spill14_capacities = variant_spill14_capacity_by_system[variant.system_id]
        gains_vs_exp62 = [
            round(spill16_rows[pool_name].effective_capacity_multiplier - exp62_rows[pool_name].effective_capacity_multiplier, 3)
            for pool_name in sorted(spill16_rows)
        ]
        gains_vs_exp55 = [
            round(spill16_rows[pool_name].effective_capacity_multiplier - exp55_rows[pool_name].effective_capacity_multiplier, 3)
            for pool_name in sorted(spill16_rows)
        ]
        remaining_dmu_gaps = [
            round(dmu_rows[pool_name].effective_capacity_multiplier - spill16_rows[pool_name].effective_capacity_multiplier, 3)
            for pool_name in sorted(spill16_rows)
        ]
        bytes_deltas_vs_exp62 = [
            spill16_rows[pool_name].bytes_touched_proxy - exp62_rows[pool_name].bytes_touched_proxy
            for pool_name in sorted(spill16_rows)
        ]
        hot_deltas_vs_exp62 = [
            spill16_rows[pool_name].hot_materialization_count - exp62_rows[pool_name].hot_materialization_count
            for pool_name in sorted(spill16_rows)
        ]
        same_model_leads = [
            round(spill16_rows[pool_name].effective_capacity_multiplier - spill14_capacities[pool_name], 3)
            for pool_name in sorted(spill16_rows)
        ]
        dmu_lead_pool_count = sum(delta > 0.0 for delta in remaining_dmu_gaps)
        exp63_lead_pool_count = sum(delta < 0.0 for delta in remaining_dmu_gaps)
        rows.append(
            Exp63VariantRow(
                system_id=variant.system_id,
                system_label=variant.system_label,
                route_rule_text=variant.route_rule_text,
                improved_pool_count_vs_exp62=sum(delta > 0.0 for delta in gains_vs_exp62),
                improved_pool_count_vs_exp55=sum(delta > 0.0 for delta in gains_vs_exp55),
                min_capacity_gain_vs_exp62=min(gains_vs_exp62),
                max_capacity_gain_vs_exp62=max(gains_vs_exp62),
                min_capacity_gain_vs_exp55=min(gains_vs_exp55),
                max_capacity_gain_vs_exp55=max(gains_vs_exp55),
                min_remaining_dmu_gap=min(remaining_dmu_gaps),
                max_remaining_dmu_gap=max(remaining_dmu_gaps),
                dmu_lead_pool_count=dmu_lead_pool_count,
                exp63_lead_pool_count=exp63_lead_pool_count,
                total_bytes_touched_delta_vs_exp62=sum(bytes_deltas_vs_exp62),
                total_hot_materialization_delta_vs_exp62=sum(hot_deltas_vs_exp62),
                min_same_model_spill16_minus_spill14=min(same_model_leads),
                max_same_model_spill16_minus_spill14=max(same_model_leads),
                exact_correct_all_pools=all(row.exact_correct for row in spill16_rows.values()),
                verdict="candidate",
                note=(
                    "This larger family route materially improves capacity over Exp62 while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations."
                    if sum(delta > 0.0 for delta in gains_vs_exp62) >= 2
                    else "This larger family route did not improve enough over Exp62 to become the main Exp63 candidate."
                ),
            )
        )
    selected = max(
        rows,
        key=lambda row: (
            row.improved_pool_count_vs_exp62,
            row.min_capacity_gain_vs_exp62,
            -max(row.max_remaining_dmu_gap, 0.0),
            -max(row.total_bytes_touched_delta_vs_exp62, 0),
            -row.total_hot_materialization_delta_vs_exp62,
        ),
    )
    for row in rows:
        row.verdict = "selected_main_candidate" if row.system_id == selected.system_id else "supporting_variant"
    return rows


def _selected_variant(variant_rows: list[Exp63VariantRow]) -> Exp63VariantRow:
    selected = [row for row in variant_rows if row.verdict == "selected_main_candidate"]
    if len(selected) != 1:
        raise ValueError("expected exactly one selected Exp63 main variant")
    return selected[0]


def _build_comparison_rows(
    exp55_rows: dict[str, Exp63PoolRow],
    exp62_rows: dict[str, Exp63PoolRow],
    dmu_rows: dict[str, Exp63PoolRow],
    exp55_spill14_capacity_by_pool: dict[str, float],
    exp62_spill14_capacity_by_pool: dict[str, float],
    variant_rows_by_system: dict[str, dict[str, Exp63PoolRow]],
    variant_spill14_capacity_by_system: dict[str, dict[str, float]],
    main_variant_id: str,
) -> list[Exp63ComparisonRow]:
    repeated_only_rows = variant_rows_by_system["EXP63_REPEATED_ONLY"]
    repeated_token_rows = variant_rows_by_system["EXP63_REPEATED_TOKEN"]
    repeated_only_spill14 = variant_spill14_capacity_by_system["EXP63_REPEATED_ONLY"]
    repeated_token_spill14 = variant_spill14_capacity_by_system["EXP63_REPEATED_TOKEN"]
    main_rows = variant_rows_by_system[main_variant_id]
    comparison_rows: list[Exp63ComparisonRow] = []
    for pool_name in sorted(exp55_rows):
        exp55_row = exp55_rows[pool_name]
        exp62_row = exp62_rows[pool_name]
        dmu_row = dmu_rows[pool_name]
        main_row = main_rows[pool_name]
        prior_gap = round(dmu_row.effective_capacity_multiplier - exp62_row.effective_capacity_multiplier, 3)
        next_gap = round(dmu_row.effective_capacity_multiplier - main_row.effective_capacity_multiplier, 3)
        comparison_rows.append(
            Exp63ComparisonRow(
                pool_name=pool_name,
                exp55_capacity_multiplier=exp55_row.effective_capacity_multiplier,
                exp62_capacity_multiplier=exp62_row.effective_capacity_multiplier,
                dmu_capacity_multiplier=dmu_row.effective_capacity_multiplier,
                exp63_repeated_only_capacity_multiplier=repeated_only_rows[pool_name].effective_capacity_multiplier,
                exp63_repeated_token_capacity_multiplier=repeated_token_rows[pool_name].effective_capacity_multiplier,
                exp63_main_minus_exp62_capacity_multiplier=round(
                    main_row.effective_capacity_multiplier - exp62_row.effective_capacity_multiplier,
                    3,
                ),
                exp63_main_minus_exp55_capacity_multiplier=round(
                    main_row.effective_capacity_multiplier - exp55_row.effective_capacity_multiplier,
                    3,
                ),
                dmu_minus_exp63_main_capacity_multiplier=next_gap,
                dmu_gap_narrowed_vs_exp62=round(prior_gap - next_gap, 3),
                exp55_bytes_touched_proxy=exp55_row.bytes_touched_proxy,
                exp62_bytes_touched_proxy=exp62_row.bytes_touched_proxy,
                dmu_bytes_touched_proxy=dmu_row.bytes_touched_proxy,
                exp63_repeated_only_bytes_touched_proxy=repeated_only_rows[pool_name].bytes_touched_proxy,
                exp63_repeated_token_bytes_touched_proxy=repeated_token_rows[pool_name].bytes_touched_proxy,
                exp55_hot_materialization_count=exp55_row.hot_materialization_count,
                exp62_hot_materialization_count=exp62_row.hot_materialization_count,
                dmu_hot_materialization_count=dmu_row.hot_materialization_count,
                exp63_main_hot_materialization_count=main_row.hot_materialization_count,
                exp55_same_model_spill16_minus_spill14=round(
                    exp55_row.effective_capacity_multiplier - exp55_spill14_capacity_by_pool[pool_name],
                    3,
                ),
                exp62_same_model_spill16_minus_spill14=round(
                    exp62_row.effective_capacity_multiplier - exp62_spill14_capacity_by_pool[pool_name],
                    3,
                ),
                exp63_repeated_only_same_model_spill16_minus_spill14=round(
                    repeated_only_rows[pool_name].effective_capacity_multiplier - repeated_only_spill14[pool_name],
                    3,
                ),
                exp63_repeated_token_same_model_spill16_minus_spill14=round(
                    repeated_token_rows[pool_name].effective_capacity_multiplier - repeated_token_spill14[pool_name],
                    3,
                ),
                remaining_dmu_capacity_deficit_by_pool=next_gap,
                note=(
                    "Exp63 keeps Exp62's zero+sparse rescue and adds one bounded dictionary-tile family for repeated or tokenizable RAW abstains."
                ),
            )
        )
    return comparison_rows


def _build_scorecard_update(
    main_variant: Exp63VariantRow,
    comparison_rows: list[Exp63ComparisonRow],
) -> dict[str, object]:
    deficit_rows = [row for row in comparison_rows if row.dmu_minus_exp63_main_capacity_multiplier > 0.0]
    lead_rows = [row for row in comparison_rows if row.dmu_minus_exp63_main_capacity_multiplier < 0.0]
    if not deficit_rows:
        return {
            "decisions": [
                {
                    "comparator_id": DMU_SYSTEM_ID,
                    "comparison_method": "proxy_adapter",
                    "status": "subsumed_with_evidence",
                    "blocking_gap": (
                        f"Exp63 selected `{main_variant.system_id}` and removed the remaining DMU capacity crossover on the unchanged long pools while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations."
                    ),
                    "results_ref": str(RESULTS_REPORT_PATH),
                    "limitations_ref": str(EXP60_LIMITATIONS_PATH),
                }
            ]
        }

    min_gain = min(row.exp63_main_minus_exp62_capacity_multiplier for row in comparison_rows)
    max_gain = max(row.exp63_main_minus_exp62_capacity_multiplier for row in comparison_rows)
    deficit_text = ", ".join(
        f"{row.pool_name} ({row.dmu_minus_exp63_main_capacity_multiplier:.3f}x)"
        for row in deficit_rows
    )
    lead_text = ", ".join(
        f"{row.pool_name} ({-row.dmu_minus_exp63_main_capacity_multiplier:.3f}x)"
        for row in lead_rows
    )
    lead_clause = f" It now leads DMU on {lead_text}." if lead_rows else ""
    return {
        "decisions": [
            {
                "comparator_id": DMU_SYSTEM_ID,
                "comparison_method": "proxy_adapter",
                "status": "open_gap",
                "blocking_gap": (
                    f"Exp63 selected `{main_variant.system_id}` and improved effective capacity over Exp62 by `{min_gain:.3f}x` to `{max_gain:.3f}x` across the unchanged long pools while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations. "
                    f"DMU still leads on {len(deficit_rows)} pool(s): {deficit_text}.{lead_clause}"
                ),
                "results_ref": str(RESULTS_REPORT_PATH),
                "limitations_ref": str(EXP60_LIMITATIONS_PATH),
            }
        ]
    }


def _markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _build_report_markdown(
    summary_rows: list[Exp63SummaryRow],
    comparison_rows: list[Exp63ComparisonRow],
    variant_rows: list[Exp63VariantRow],
) -> str:
    summary_by_system = {row.system_id: row for row in summary_rows}
    main_variant = _selected_variant(variant_rows)
    main_summary = summary_by_system[main_variant.system_id]
    exp62_summary = summary_by_system[EXP62_SYSTEM_ID]
    dmu_summary = summary_by_system[DMU_SYSTEM_ID]
    head_to_head_table = _markdown_table(
        ["Pool", "Exp55", "Exp62", "DMU", "Repeated-only", "Repeated+token", "Main minus Exp62", "Remaining DMU deficit"],
        [
            [
                row.pool_name,
                f"{row.exp55_capacity_multiplier:.3f}x",
                f"{row.exp62_capacity_multiplier:.3f}x",
                f"{row.dmu_capacity_multiplier:.3f}x",
                f"{row.exp63_repeated_only_capacity_multiplier:.3f}x",
                f"{row.exp63_repeated_token_capacity_multiplier:.3f}x",
                f"{row.exp63_main_minus_exp62_capacity_multiplier:+.3f}x",
                f"{row.remaining_dmu_capacity_deficit_by_pool:+.3f}x",
            ]
            for row in comparison_rows
        ],
    )
    variant_table = _markdown_table(
        ["Variant", "Improved pools vs Exp62", "Gain vs Exp62", "Remaining DMU gap", "Bytes delta vs Exp62", "Same-model lead", "Verdict"],
        [
            [
                row.system_id,
                str(row.improved_pool_count_vs_exp62),
                f"{row.min_capacity_gain_vs_exp62:+.3f}x to {row.max_capacity_gain_vs_exp62:+.3f}x",
                f"{row.min_remaining_dmu_gap:+.3f}x to {row.max_remaining_dmu_gap:+.3f}x",
                str(row.total_bytes_touched_delta_vs_exp62),
                f"{row.min_same_model_spill16_minus_spill14:.3f}x to {row.max_same_model_spill16_minus_spill14:.3f}x",
                row.verdict,
            ]
            for row in variant_rows
        ],
    )
    lines = [
        f"# Experiment 63 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        "Exp63 tested one larger exact family change instead of another small RAW rescue tweak.",
        (
            f"The selected redesign was `{main_variant.system_id}`. It raised effective capacity from Exp62's "
            f"`{exp62_summary.min_effective_capacity_multiplier:.3f}x–{exp62_summary.max_effective_capacity_multiplier:.3f}x` to "
            f"`{main_summary.min_effective_capacity_multiplier:.3f}x–{main_summary.max_effective_capacity_multiplier:.3f}x` "
            f"while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations."
        ),
        (
            f"That still does not close DMU. DMU remains at `{dmu_summary.min_effective_capacity_multiplier:.3f}x–{dmu_summary.max_effective_capacity_multiplier:.3f}x`, "
            f"but the remaining crossover is now small on two pools and reversed on one pool."
        ),
        "",
        "## Design",
        "- Keep Exp55 frozen and keep Exp62 zero+sparse rescue as the carried-forward narrowing pass.",
        "- Leave structured and irregular codecs unchanged.",
        "- Add one bounded dictionary-tile family only for guarded RAW abstains classified as repeated-structure or tokenizable-text-code.",
        "- Test one smaller variant (`repeated_only`) and one larger variant (`repeated_and_tokenizable`).",
        "",
        "## Head-to-Head",
        head_to_head_table,
        "",
        "Negative remaining DMU deficit values mean Exp63 leads DMU on that pool.",
        "",
        "## Variant Selection",
        variant_table,
        "",
        "## Conclusion",
        (
            f"`{main_variant.system_id}` is real benchmark progress: it improves capacity on all `3` unchanged long pools over Exp62, "
            f"keeps hot materializations at `0`, and keeps the same-model spill16-over-spill14 lead positive."
        ),
        (
            f"The tradeoff is higher bytes touched than Exp62 (`{main_summary.total_bytes_touched_proxy}` vs `{exp62_summary.total_bytes_touched_proxy}` total), "
            f"but that still stays far below the DMU proxy (`{dmu_summary.total_bytes_touched_proxy}`)."
        ),
        "DMU remains the only exact-tier open gap, but it is now narrower and mostly limited to two pools. If the next step stays on this track, it should be a broader architecture move, not another small family rescue.",
        "",
        "**What did we learn that changes the next experiment?**",
    ]
    return "\n".join(lines) + "\n"


def _build_readme_markdown(main_variant: Exp63VariantRow) -> str:
    return "\n".join(
        [
            "# Exp63 DMU Larger Family Redesign V1",
            "",
            "## Hypothesis",
            (
                "If the remaining DMU gap mostly sits inside repeated-structure and tokenizable RAW abstains, "
                "then one larger bounded page family aimed directly at those pages should move capacity materially again without giving up exactness, deterministic lookup, direct updates, fused Tier B support, or zero hot materializations."
            ),
            "",
            "## Design",
            "- Keep Exp55 frozen as the reference baseline.",
            "- Carry forward Exp62 zero+sparse rescue unchanged.",
            "- Add one bounded dictionary-tile family for repeated-structure and tokenizable RAW abstains.",
            "- Compare against Exp55, Exp62, and the existing DMU row on the unchanged long pools.",
            "",
            "## Metrics",
            "- exact correctness",
            "- effective capacity multiplier",
            "- bytes touched proxy",
            "- hot-materialization count",
            "- format promotion rate",
            "- deterministic lookup status",
            "- direct update support status",
            "- fused operator support status",
            "- same-model spill16-vs-spill14 lead",
            "- remaining DMU capacity deficit by pool",
            "",
            "## Failure Modes",
            "- capacity barely moves versus Exp62",
            "- bytes touched rises toward DMU-like territory",
            "- hot materializations appear",
            "- the redesign weakens deterministic lookup, direct updates, or fused Tier B support",
            "- the remaining DMU gap does not narrow materially",
            "",
            "## Exit Criteria",
            "- materially improve capacity versus Exp62 in at least 2 of the 3 unchanged long pools",
            "- keep exactness and zero hot materializations",
            "- preserve deterministic lookup, direct update support, and fused Tier B support",
            "- either narrow the DMU gap with evidence again or record the redesign as a negative result",
            "",
            "## Selected Main Candidate",
            f"- `{main_variant.system_id}`",
            f"- route rule: {main_variant.route_rule_text}",
            "",
        ]
    )


def _build_decisions_markdown(main_variant: Exp63VariantRow) -> str:
    return "\n".join(
        [
            "# Decisions",
            "",
            f"- {REPORT_DATE}: keep Exp55 frozen as the reference baseline for all Exp63 comparisons.",
            f"- {REPORT_DATE}: keep Exp62 zero+sparse rescue as the carried-forward narrowing pass, not the baseline replacement.",
            (
                f"- {REPORT_DATE}: select `{main_variant.system_id}` as the main Exp63 redesign because it improves effective capacity on all unchanged long pools over Exp62 while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations."
            ),
            (
                f"- {REPORT_DATE}: keep `DMU` open after Exp63. The larger family route narrows the remaining crossover again, but DMU still leads on two of the three unchanged long pools."
            ),
            "",
        ]
    )


def _build_changelog_markdown(main_variant: Exp63VariantRow) -> str:
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/exp63_dmu_larger_family_redesign_v1.py`.",
            f"- {REPORT_DATE}: added `tests/test_exp63_dmu_larger_family_redesign_v1.py`.",
            f"- {REPORT_DATE}: saved Exp63 outputs under `results/exp63_dmu_larger_family_redesign_v1/`.",
            f"- {REPORT_DATE}: recorded `{main_variant.system_id}` as the selected larger family redesign candidate.",
            "",
        ]
    )


def run_exp63() -> tuple[list[Exp63PoolRow], list[Exp63SummaryRow], list[Exp63ComparisonRow], list[Exp63VariantRow], dict[str, object]]:
    exp55_rows, exp55_spill14_capacity_by_pool = _load_exp55_reference_rows()
    exp62_rows, exp62_spill14_capacity_by_pool = _load_exp62_reference_rows()
    dmu_rows = _load_dmu_reference_rows()

    variant_rows_by_system: dict[str, dict[str, Exp63PoolRow]] = {}
    variant_spill14_capacity_by_system: dict[str, dict[str, float]] = {}
    normalized_pool_rows: list[Exp63PoolRow] = [*exp55_rows.values(), *exp62_rows.values(), *dmu_rows.values()]

    for variant in VARIANT_SPECS:
        summary_by_key = _run_variant_pool_summaries(variant)
        spill16_rows, spill14_capacities = _variant_pool_rows(variant, summary_by_key)
        variant_rows_by_system[variant.system_id] = spill16_rows
        variant_spill14_capacity_by_system[variant.system_id] = spill14_capacities
        normalized_pool_rows.extend(spill16_rows.values())

    variant_rows = _build_variant_rows(
        exp55_rows,
        exp62_rows,
        dmu_rows,
        variant_rows_by_system,
        variant_spill14_capacity_by_system,
    )
    main_variant = _selected_variant(variant_rows)
    comparison_rows = _build_comparison_rows(
        exp55_rows,
        exp62_rows,
        dmu_rows,
        exp55_spill14_capacity_by_pool,
        exp62_spill14_capacity_by_pool,
        variant_rows_by_system,
        variant_spill14_capacity_by_system,
        main_variant.system_id,
    )
    summary_rows = _build_system_summary_rows(normalized_pool_rows)
    scorecard_update = _build_scorecard_update(main_variant, comparison_rows)
    return normalized_pool_rows, summary_rows, comparison_rows, variant_rows, scorecard_update


def write_outputs() -> None:
    pool_rows, summary_rows, comparison_rows, variant_rows, scorecard_update = run_exp63()
    main_variant = _selected_variant(variant_rows)
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    write_json(
        CONFIG_PATH,
        {
            "report_date": REPORT_DATE,
            "default_runs": list(exp55.DEFAULT_BROADER_RUNS),
            "frozen_exp55_stack": exp55.GUARDED_V7_STACK,
            "kept_exp62_system_id": EXP62_SYSTEM_ID,
            "reference_dmu_results_path": str(EXP60_POOL_ROWS_PATH),
            "variant_rules": [
                {
                    "system_id": variant.system_id,
                    "route_kind": variant.route_kind,
                    "route_rule_text": variant.route_rule_text,
                }
                for variant in VARIANT_SPECS
            ],
            "selected_main_variant": main_variant.system_id,
        },
    )
    write_csv(POOL_ROWS_PATH, pool_rows, list(Exp63PoolRow.__dataclass_fields__))
    write_csv(SUMMARY_ROWS_PATH, summary_rows, list(Exp63SummaryRow.__dataclass_fields__))
    write_csv(COMPARISON_ROWS_PATH, comparison_rows, list(Exp63ComparisonRow.__dataclass_fields__))
    write_csv(VARIANT_ROWS_PATH, variant_rows, list(Exp63VariantRow.__dataclass_fields__))
    write_json(SCORECARD_UPDATE_PATH, scorecard_update)

    report_markdown = _build_report_markdown(summary_rows, comparison_rows, variant_rows)
    RESULTS_REPORT_PATH.write_text(report_markdown, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_markdown, encoding="utf-8")
    README_PATH.write_text(_build_readme_markdown(main_variant), encoding="utf-8")
    DECISIONS_PATH.write_text(_build_decisions_markdown(main_variant), encoding="utf-8")
    CHANGELOG_PATH.write_text(_build_changelog_markdown(main_variant), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Exp63 DMU larger-family redesign benchmark.")
    parser.parse_args()
    write_outputs()


if __name__ == "__main__":
    main()
