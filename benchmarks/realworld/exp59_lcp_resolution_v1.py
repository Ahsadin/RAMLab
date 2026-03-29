from __future__ import annotations

import argparse
import json
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from simulator.page_formats.base import CompressionStats, PromotablePage, WordUpdateOutcome, replace_range
from simulator.page_formats.fixed_size_line import LINE_SIZE, LINE_WORD_SIZE, WORDS_PER_LINE, _encode_line
from simulator.page_formats.raw import RawFormat

from . import controller_deployment_v1 as exp30
from . import exact_tier_head_to_head_v1 as exp57
from . import irregular_boundary_v3 as exp29
from . import operator_aware_family_redesign_v2 as exp55
from . import operator_aware_tail_cost_reduction_v1 as exp53
from . import stack_broader_v3 as exp28
from . import tier_b_write_coverage_v1 as exp49
from .common import read_csv, write_csv, write_json


REPORT_DATE = "2026-03-27"
RESULTS_DIR = Path("results/exp59_lcp_resolution_v1")
EXPERIMENT_DIR = Path("experiments/exp59_lcp_resolution_v1")
EXPERIMENT_REPORT_PATH = EXPERIMENT_DIR / f"REPORT_{REPORT_DATE}.md"
RESULTS_REPORT_PATH = RESULTS_DIR / "exp59_lcp_resolution_v1_report.md"
CONFIG_PATH = RESULTS_DIR / "exp59_lcp_resolution_v1_config.json"
POOL_ROWS_PATH = RESULTS_DIR / "exp59_lcp_resolution_v1_pool_rows.csv"
SUMMARY_ROWS_PATH = RESULTS_DIR / "exp59_lcp_resolution_v1_summary_rows.csv"
LIMITATIONS_PATH = RESULTS_DIR / "exp59_lcp_resolution_v1_adapter_limitations.csv"
SCORECARD_UPDATE_PATH = RESULTS_DIR / "exp59_lcp_resolution_v1_scorecard_updates.json"

EXP57_POOL_ROWS_PATH = Path("results/exp57_exact_tier_head_to_head_v1/exact_tier_head_to_head_v1_pool_rows.csv")

EXP55_SYSTEM_ID = exp57.EXP55_SYSTEM_ID
EXP55_SYSTEM_LABEL = exp57.EXP55_SYSTEM_LABEL
LCP_SYSTEM_ID = exp57.LCP_SYSTEM_ID
LCP_STACK_NAME = "LCP_FIXED_PAGE_ALLOCATION_V1"
LCP_METADATA_BYTES = exp57.LCP_METADATA_BYTES
LCP_PHYSICAL_PAGE_BYTES = (512, 1024, 2048, 4096)

_BASE_COMPRESS_UNDERLYING_FORMAT = exp29._compress_underlying_format
_BASE_BUILD_STACK_START_STATE = exp29._build_stack_start_state
_BASE_EXECUTE_READ = exp29.exp23._execute_read
_BASE_EXECUTE_ACTUAL_UPDATE = exp29.exp23._execute_actual_update


@dataclass
class LcpRoundedEncoding:
    slot_size: int
    line_modes: list[int]
    compressed_slots: list[bytes]
    exception_slot_by_line: list[int]
    exception_slots: list[bytes | None]
    exact_stored_bytes: int
    allocated_page_bytes: int
    metadata_bytes: int


def _round_up_lcp_page_bytes(value: int) -> int | None:
    for page_bytes in LCP_PHYSICAL_PAGE_BYTES:
        if value <= page_bytes:
            return page_bytes
    return None


def encode_lcp_fixed_page_allocation(page_bytes: bytes) -> LcpRoundedEncoding | None:
    if len(page_bytes) % LINE_SIZE != 0:
        return None
    encoded_lines: list[tuple[int, bytes] | None] = []
    slot_sizes: set[int] = set()
    for offset in range(0, len(page_bytes), LINE_SIZE):
        encoded = _encode_line(page_bytes[offset: offset + LINE_SIZE])
        encoded_lines.append(encoded)
        if encoded is not None:
            slot_sizes.add(len(encoded[1]))
    if not slot_sizes:
        return None

    line_count = len(encoded_lines)
    best: LcpRoundedEncoding | None = None
    for slot_size in sorted(slot_sizes):
        line_modes: list[int] = []
        compressed_slots: list[bytes] = []
        exception_slot_by_line = [-1] * line_count
        exception_slots: list[bytes | None] = []
        used_exception_count = 0
        for line_index, encoded in enumerate(encoded_lines):
            line_bytes = page_bytes[line_index * LINE_SIZE: (line_index + 1) * LINE_SIZE]
            if encoded is not None and len(encoded[1]) <= slot_size:
                mode, payload = encoded
                line_modes.append(mode)
                compressed_slots.append(payload.ljust(slot_size, b"\x00"))
                continue
            line_modes.append(exp57.RAW_LINE_MODE)
            compressed_slots.append(b"\x00" * slot_size)
            exception_slot_by_line[line_index] = used_exception_count
            exception_slots.append(line_bytes)
            used_exception_count += 1

        exact_stored_bytes = LCP_METADATA_BYTES + (line_count * slot_size) + (used_exception_count * LINE_SIZE)
        allocated_page_bytes = _round_up_lcp_page_bytes(exact_stored_bytes)
        if allocated_page_bytes is None:
            continue
        candidate = LcpRoundedEncoding(
            slot_size=slot_size,
            line_modes=line_modes,
            compressed_slots=compressed_slots,
            exception_slot_by_line=exception_slot_by_line,
            exception_slots=exception_slots,
            exact_stored_bytes=exact_stored_bytes,
            allocated_page_bytes=allocated_page_bytes,
            metadata_bytes=LCP_METADATA_BYTES,
        )
        if best is None or (
            candidate.allocated_page_bytes,
            candidate.exact_stored_bytes,
            len([slot for slot in candidate.exception_slots if slot is not None]),
            candidate.slot_size,
        ) < (
            best.allocated_page_bytes,
            best.exact_stored_bytes,
            len([slot for slot in best.exception_slots if slot is not None]),
            best.slot_size,
        ):
            best = candidate
    return best


class LcpFixedAllocationPage(PromotablePage):
    def __init__(self, original: bytes, encoding: LcpRoundedEncoding | None):
        super().__init__(original, "LCP_FIXED_PAGE_ALLOCATION")
        self._encoding = encoding
        if encoding is None:
            self._promote_to_raw(original)

    def _line_count(self) -> int:
        return len(self._encoding.line_modes)

    def _line_is_exception(self, line_index: int) -> bool:
        return self._encoding.exception_slot_by_line[line_index] >= 0

    def _line_storage_bytes(self, line_index: int) -> int:
        return LINE_SIZE if self._line_is_exception(line_index) else self._encoding.slot_size

    def _decode_line(self, line_index: int) -> bytes:
        if self._line_is_exception(line_index):
            slot_index = self._encoding.exception_slot_by_line[line_index]
            slot = self._encoding.exception_slots[slot_index]
            if slot is None:
                raise ValueError("LCP fixed-allocation exception slot unexpectedly empty")
            return slot
        return exp57._decode_delta_encoded_line(
            self._encoding.line_modes[line_index],
            self._encoding.compressed_slots[line_index],
        )

    def _read_word_value(self, logical_index: int) -> int:
        line_index = logical_index // WORDS_PER_LINE
        word_index = logical_index % WORDS_PER_LINE
        line_bytes = self._decode_line(line_index)
        start = word_index * LINE_WORD_SIZE
        return int.from_bytes(line_bytes[start: start + LINE_WORD_SIZE], byteorder="little", signed=False)

    def _rewrite_page(self, updated_page: bytes) -> WordUpdateOutcome:
        initial_stats = self._stats_compressed()
        next_encoding = encode_lcp_fixed_page_allocation(updated_page)
        if next_encoding is None:
            self._promote_to_raw(updated_page)
            self._record_write_amplification(self._original_size)
            return WordUpdateOutcome(
                path="PROMOTE_RAW",
                changed=True,
                read_back_word=0,
                bytes_touched=initial_stats.stored_size + self._original_size,
                metadata_bytes=initial_stats.metadata_bytes,
                decode_work=self._original_size // LINE_WORD_SIZE,
                write_amplification=self._original_size,
            )
        self._encoding = next_encoding
        self._record_write_amplification(next_encoding.allocated_page_bytes)
        return WordUpdateOutcome(
            path="FULL_RECOMPRESS",
            changed=True,
            read_back_word=0,
            bytes_touched=initial_stats.stored_size + next_encoding.allocated_page_bytes,
            metadata_bytes=initial_stats.metadata_bytes + next_encoding.metadata_bytes,
            decode_work=self._original_size // LINE_WORD_SIZE,
            write_amplification=next_encoding.allocated_page_bytes,
        )

    def _raw_update_word(self, logical_index: int, value: int) -> WordUpdateOutcome:
        offset = logical_index * LINE_WORD_SIZE
        current = int.from_bytes(self._promoted_data[offset: offset + LINE_WORD_SIZE], byteorder="little", signed=False)
        next_value = value & exp57.UINT64_MASK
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
            write_amplification=0 if not changed else LINE_WORD_SIZE,
        )

    def point_write_word(self, logical_index: int, value: int) -> WordUpdateOutcome:
        if self.is_promoted:
            return self._raw_update_word(logical_index, value)

        current = self._read_word_value(logical_index)
        next_value = value & exp57.UINT64_MASK
        line_index = logical_index // WORDS_PER_LINE
        word_index = logical_index % WORDS_PER_LINE
        current_storage_bytes = self._line_storage_bytes(line_index)
        metadata_bytes = self._encoding.metadata_bytes
        if next_value == current:
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=metadata_bytes + current_storage_bytes,
                metadata_bytes=metadata_bytes,
                decode_work=1,
                write_amplification=0,
            )

        words = exp57._line_words(self._decode_line(line_index))
        words[word_index] = next_value
        updated_line = exp57._words_to_line(words)
        encoded = _encode_line(updated_line)

        if encoded is not None and len(encoded[1]) <= self._encoding.slot_size:
            mode, payload = encoded
            self._encoding.line_modes[line_index] = mode
            self._encoding.compressed_slots[line_index] = payload.ljust(self._encoding.slot_size, b"\x00")
            if self._line_is_exception(line_index):
                exception_slot = self._encoding.exception_slot_by_line[line_index]
                self._encoding.exception_slot_by_line[line_index] = -1
                self._encoding.exception_slots[exception_slot] = None
            self._record_write_amplification(self._encoding.slot_size)
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=True,
                read_back_word=next_value,
                bytes_touched=metadata_bytes + max(current_storage_bytes, self._encoding.slot_size),
                metadata_bytes=metadata_bytes,
                decode_work=WORDS_PER_LINE,
                write_amplification=self._encoding.slot_size,
            )

        if self._line_is_exception(line_index):
            exception_slot = self._encoding.exception_slot_by_line[line_index]
            self._encoding.exception_slots[exception_slot] = updated_line
            self._record_write_amplification(LINE_SIZE)
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=True,
                read_back_word=next_value,
                bytes_touched=metadata_bytes + LINE_SIZE,
                metadata_bytes=metadata_bytes,
                decode_work=WORDS_PER_LINE,
                write_amplification=LINE_SIZE,
            )

        free_exception_slots = [
            index for index, slot in enumerate(self._encoding.exception_slots)
            if slot is None
        ]
        if free_exception_slots:
            exception_slot = free_exception_slots[0]
            self._encoding.exception_slot_by_line[line_index] = exception_slot
            self._encoding.exception_slots[exception_slot] = updated_line
            self._encoding.line_modes[line_index] = exp57.RAW_LINE_MODE
            self._encoding.compressed_slots[line_index] = b"\x00" * self._encoding.slot_size
            self._record_write_amplification(LINE_SIZE)
            return WordUpdateOutcome(
                path="DIRECT_COMPRESSED",
                changed=True,
                read_back_word=next_value,
                bytes_touched=metadata_bytes + self._encoding.slot_size + LINE_SIZE,
                metadata_bytes=metadata_bytes,
                decode_work=WORDS_PER_LINE,
                write_amplification=LINE_SIZE,
            )

        updated_page = replace_range(
            self._decompress_compressed(),
            logical_index * LINE_WORD_SIZE,
            next_value.to_bytes(LINE_WORD_SIZE, byteorder="little", signed=False),
        )
        outcome = self._rewrite_page(updated_page)
        outcome.read_back_word = next_value
        return outcome

    def point_increment_word(self, logical_index: int, delta: int) -> WordUpdateOutcome:
        current = (
            int.from_bytes(
                self._promoted_data[logical_index * LINE_WORD_SIZE: logical_index * LINE_WORD_SIZE + LINE_WORD_SIZE],
                byteorder="little",
                signed=False,
            )
            if self.is_promoted
            else self._read_word_value(logical_index)
        )
        next_value = (current + (delta & exp57.UINT64_MASK)) & exp57.UINT64_MASK
        return self.point_write_word(logical_index, next_value)

    def compare_and_swap_word(self, logical_index: int, expected: int, new_value: int) -> WordUpdateOutcome:
        current = (
            int.from_bytes(
                self._promoted_data[logical_index * LINE_WORD_SIZE: logical_index * LINE_WORD_SIZE + LINE_WORD_SIZE],
                byteorder="little",
                signed=False,
            )
            if self.is_promoted
            else self._read_word_value(logical_index)
        )
        if current != (expected & exp57.UINT64_MASK):
            return WordUpdateOutcome(
                path="RAW_FALLBACK" if self.is_promoted else "DIRECT_COMPRESSED",
                changed=False,
                read_back_word=current,
                bytes_touched=(
                    LINE_WORD_SIZE
                    if self.is_promoted
                    else self._encoding.metadata_bytes + self._line_storage_bytes(logical_index // WORDS_PER_LINE)
                ),
                metadata_bytes=0 if self.is_promoted else self._encoding.metadata_bytes,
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

    def _read_compressed(self, offset: int, length: int) -> bytes:
        target_end = offset + length
        cursor = offset
        out = bytearray()
        while cursor < target_end:
            line_index = cursor // LINE_SIZE
            line_offset = cursor % LINE_SIZE
            line_bytes = self._decode_line(line_index)
            take = min(target_end - cursor, LINE_SIZE - line_offset)
            out.extend(line_bytes[line_offset: line_offset + take])
            cursor += take
        return bytes(out)

    def _write_compressed(self, offset: int, data: bytes) -> None:
        if len(data) == LINE_WORD_SIZE and offset % LINE_WORD_SIZE == 0:
            self.point_write_word(
                logical_index=offset // LINE_WORD_SIZE,
                value=int.from_bytes(data, byteorder="little", signed=False),
            )
            return
        updated_page = replace_range(self._decompress_compressed(), offset, data)
        next_encoding = encode_lcp_fixed_page_allocation(updated_page)
        if next_encoding is None:
            self._promote_to_raw(updated_page)
            self._record_write_amplification(self._original_size)
            return
        self._encoding = next_encoding
        self._record_write_amplification(next_encoding.allocated_page_bytes)

    def _stats_compressed(self) -> CompressionStats:
        return CompressionStats(
            format_name="LCP_FIXED_PAGE_ALLOCATION",
            original_size=self._original_size,
            stored_size=self._encoding.allocated_page_bytes,
            metadata_bytes=self._encoding.metadata_bytes,
            random_access_cost=1,
            write_amplification=self._write_amplification,
            promoted_to_raw=False,
            notes={
                "slot_size": self._encoding.slot_size,
                "exact_stored_bytes": self._encoding.exact_stored_bytes,
                "allocated_page_bytes": self._encoding.allocated_page_bytes,
                "allocated_exception_slots": len(self._encoding.exception_slots),
                "used_exception_slots": sum(1 for slot in self._encoding.exception_slots if slot is not None),
            },
        )

    def _decompress_compressed(self) -> bytes:
        out = bytearray()
        for line_index in range(self._line_count()):
            out.extend(self._decode_line(line_index))
        return bytes(out)


def build_lcp_fixed_allocation_probe_page(page_bytes: bytes) -> tuple[LcpFixedAllocationPage | None, str]:
    page = LcpFixedAllocationPage(page_bytes, encode_lcp_fixed_page_allocation(page_bytes))
    if page.is_promoted or page._encoding is None:
        return None, "LCP fixed-allocation adapter promoted to RAW on this page"
    return page, ""


def _exp59_compress_underlying_format(format_name: str, page_bytes: bytes) -> tuple[str, object, bool, str]:
    if format_name == LCP_STACK_NAME:
        page, note = build_lcp_fixed_allocation_probe_page(page_bytes)
        if page is None:
            return "RAW", RawFormat().compress(page_bytes), False, note
        return format_name, page, True, ""
    return _BASE_COMPRESS_UNDERLYING_FORMAT(format_name, page_bytes)


def _exp59_build_stack_start_state(fixture, guarded_predictions: dict[str, str], stack_name: str):
    if stack_name != LCP_STACK_NAME:
        return _BASE_BUILD_STACK_START_STATE(fixture, guarded_predictions, stack_name)
    current_format, page, started_compressed, note = _exp59_compress_underlying_format(stack_name, fixture.sample_bytes)
    return exp29.exp18.StackStartState(
        current_format=current_format,
        page=page,
        started_compressed=started_compressed,
        routed_family_label=fixture.probe_family_label if current_format != "RAW" else "RAW",
        routed_format_name=stack_name if current_format != "RAW" else "RAW",
        note=note or f"{stack_name} routed every page through the fixed-allocation LCP adapter.",
    )


def _exp59_execute_read(current_format: str, page: object, query):
    if current_format == LCP_STACK_NAME:
        if isinstance(query, exp57.EqualityFirstMatchQuery):
            return exp57._execute_lcp_equality_first_match(page, query)
        return exp57._execute_lcp_point_read_word(page, query)
    return _BASE_EXECUTE_READ(current_format, page, query)


def _exp59_execute_actual_update(current_format: str, page: object, query):
    if current_format == LCP_STACK_NAME:
        return exp57._execute_lcp_actual_update(page, query)
    return _BASE_EXECUTE_ACTUAL_UPDATE(current_format, page, query)


@contextmanager
def _patched_lcp_model(model_name: str):
    original_compress = exp29._compress_underlying_format
    original_build = exp29._build_stack_start_state
    original_execute_read = exp29.exp23._execute_read
    original_execute_update = exp29.exp23._execute_actual_update
    original_model_name = exp49.TIER_B_WRITE_COVERAGE_MODEL
    exp29._compress_underlying_format = _exp59_compress_underlying_format
    exp29._build_stack_start_state = _exp59_build_stack_start_state
    exp29.exp23._execute_read = _exp59_execute_read
    exp29.exp23._execute_actual_update = _exp59_execute_actual_update
    exp49.TIER_B_WRITE_COVERAGE_MODEL = model_name
    try:
        yield
    finally:
        exp29._compress_underlying_format = original_compress
        exp29._build_stack_start_state = original_build
        exp29.exp23._execute_read = original_execute_read
        exp29.exp23._execute_actual_update = original_execute_update
        exp49.TIER_B_WRITE_COVERAGE_MODEL = original_model_name


def _run_lcp_resolution_model(
    *,
    stack_name: str,
    model_name: str,
    runs: list[str | Path],
) -> list[exp49.WorkingSetSummaryRow]:
    fixtures, guarded_predictions = exp28._load_validation_inputs(runs)
    pools, schedules, spec_by_name = exp30._build_pool_slots(fixtures)
    summary_rows: list[exp49.WorkingSetSummaryRow] = []
    with _patched_lcp_model(model_name):
        for pool_name, slots in sorted(pools.items()):
            spec = spec_by_name[pool_name]
            pool_slot_rows, summary_row = exp49._simulate_backing_pool(
                pool_name=pool_name,
                stack_name=stack_name,
                slots=slots,
                access_schedule=schedules[pool_name],
                hot_window_budget=exp49._derive_hot_window_budget(spec.compressed_slot_budget),
                compressed_slot_budget_reference=spec.compressed_slot_budget,
                guarded_predictions=guarded_predictions,
            )
            del pool_slot_rows
            summary_row.note = (
                "Runnable LCP adapter with one fidelity correction: keep fixed-slot data plus explicit exceptions, but charge the paper's fixed physical page sizes (512B/1KB/2KB/4KB) instead of exact compressed bytes."
                " Metadata-cache effects and unused exception-slot slack remain unmodeled, so movement cost and write pressure are still conservative on LCP."
            )
            summary_rows.append(summary_row)
    exp53._rank_summary_rows(summary_rows)
    return summary_rows


def _load_exp57_lcp_rows() -> dict[str, exp57.ExactTierPoolRow]:
    rows = read_csv(EXP57_POOL_ROWS_PATH)
    out: dict[str, exp57.ExactTierPoolRow] = {}
    for row in rows:
        if row["system_id"] != LCP_SYSTEM_ID:
            continue
        out[row["pool_name"]] = exp57.ExactTierPoolRow(
            pool_name=row["pool_name"],
            system_id=row["system_id"],
            system_label=row["system_label"],
            comparison_method=row["comparison_method"],
            adapter_kind=row["adapter_kind"],
            exact_correct=row["exact_correct"] == "True",
            effective_capacity_multiplier=float(row["effective_capacity_multiplier"]),
            fraction_accesses_served_while_compressed=float(row["fraction_accesses_served_while_compressed"]),
            bytes_touched_proxy=int(row["bytes_touched_proxy"]),
            hot_materialization_count=int(row["hot_materialization_count"]),
            format_promotion_rate=float(row["format_promotion_rate"]),
            backing_direct_success_rate=float(row["backing_direct_success_rate"]),
            backing_recompress_success_rate=float(row["backing_recompress_success_rate"]),
            full_page_materialization_count=int(row["full_page_materialization_count"]),
            normal_read_requires_full_page_materialization=row["normal_read_requires_full_page_materialization"] == "True",
            normal_update_requires_full_page_materialization=row["normal_update_requires_full_page_materialization"] == "True",
            deterministic_line_lookup_status=row["deterministic_line_lookup_status"],
            direct_update_support_status=row["direct_update_support_status"],
            fused_operator_support_status=row["fused_operator_support_status"],
            note=row["note"],
        )
    return out


def _decision_from_pool_rows(
    baseline_rows: list[exp57.ExactTierPoolRow],
    comparator_rows: list[exp57.ExactTierPoolRow],
) -> dict[str, str]:
    baseline_by_pool = {row.pool_name: row for row in baseline_rows}
    comparator_by_pool = {row.pool_name: row for row in comparator_rows}
    shared_pools = sorted(set(baseline_by_pool) & set(comparator_by_pool))
    capacity_non_worse = all(
        baseline_by_pool[pool].effective_capacity_multiplier
        >= comparator_by_pool[pool].effective_capacity_multiplier
        for pool in shared_pools
    )
    bytes_non_worse = all(
        baseline_by_pool[pool].bytes_touched_proxy
        <= comparator_by_pool[pool].bytes_touched_proxy
        for pool in shared_pools
    )
    hot_non_worse = all(
        baseline_by_pool[pool].hot_materialization_count
        <= comparator_by_pool[pool].hot_materialization_count
        for pool in shared_pools
    )
    promotion_non_worse = all(
        baseline_by_pool[pool].format_promotion_rate
        <= comparator_by_pool[pool].format_promotion_rate
        for pool in shared_pools
    )
    crossover_pools = [
        pool for pool in shared_pools
        if baseline_by_pool[pool].effective_capacity_multiplier
        < comparator_by_pool[pool].effective_capacity_multiplier
    ]

    if capacity_non_worse and bytes_non_worse and hot_non_worse and promotion_non_worse:
        return {
            "comparator_id": LCP_SYSTEM_ID,
            "comparison_method": "runnable_adapter",
            "status": "subsumed_with_evidence",
            "blocking_gap": (
                "Exp59 corrected LCP to use the paper's fixed 512B/1KB/2KB/4KB physical-page allocation sizes, which closes the earlier capacity crossover; Exp55 is now non-worse on the unchanged long pools, and the remaining LCP caveats are bounded conservative details around metadata caching and exception-slot slack."
            ),
        }
    crossover_text = ", ".join(f"`{pool}`" for pool in crossover_pools) if crossover_pools else "at least one unchanged long pool"
    return {
        "comparator_id": LCP_SYSTEM_ID,
        "comparison_method": "runnable_adapter",
        "status": "open_gap",
        "blocking_gap": (
            f"Exp59 corrected LCP to use fixed physical-page allocation sizes, but {crossover_text} still leaves LCP ahead of Exp55 on effective capacity. The remaining LCP gap is now a real exact-tier capacity gap on this benchmark surface, not a vague adapter-quality issue."
        ),
    }


def _build_limitations() -> list[exp57.AdapterLimitationRow]:
    return [
        exp57.AdapterLimitationRow(
            comparator_id=LCP_SYSTEM_ID,
            comparison_method="runnable_adapter",
            limitation_id="lcp_metadata_cache_not_modeled",
            description=(
                "The paper uses a small metadata cache to avoid many metadata accesses, but the Exp59 comparison still charges explicit metadata bytes on every compressed access instead of modeling that cache."
            ),
            likely_impact_on_results="Conservative on LCP movement cost and read latency proxies.",
        ),
        exp57.AdapterLimitationRow(
            comparator_id=LCP_SYSTEM_ID,
            comparison_method="runnable_adapter",
            limitation_id="lcp_exception_slack_not_materialized",
            description=(
                "The bounded Exp59 correction only fixes physical-page allocation rounding. It still does not materialize the extra free exception slots implied by allocation slack, so some writes repack earlier than the paper would allow."
            ),
            likely_impact_on_results="Conservative on LCP write-path materialization pressure.",
        ),
    ]


def _build_report_text(
    pool_rows: list[exp57.ExactTierPoolRow],
    summary_rows: list[exp57.ExactTierSummaryRow],
    decision_row: dict[str, str],
    limitation_rows: list[exp57.AdapterLimitationRow],
) -> str:
    exp57_lcp_rows = _load_exp57_lcp_rows()
    pool_map = {(row.pool_name, row.system_id): row for row in pool_rows}
    baseline = next(row for row in summary_rows if row.system_id == EXP55_SYSTEM_ID)
    lcp = next(row for row in summary_rows if row.system_id == LCP_SYSTEM_ID)
    lines = [
        f"# Experiment 59 Report — {REPORT_DATE}",
        "",
        "## Plain-Language Summary",
        "Exp59 keeps Exp55 frozen and resolves the remaining exact-tier LCP row.",
        "The one bounded fidelity correction is to charge LCP with the paper's fixed physical page sizes (512B, 1KB, 2KB, 4KB) instead of the exact compressed byte count used in Exp57.",
        "",
        "## Hypothesis",
        "If the remaining LCP crossover is caused by one concrete accounting mismatch rather than a real benchmark gap, then fixing the paper's physical-page allocation rule should change the row materially on the unchanged long pools.",
        "",
        "## Crossover Inspection",
        "Exp57's LCP row beat Exp55 on capacity in all three unchanged long pools under exact-byte accounting.",
        "The concrete paper-backed mismatch is that LCP allocates from a fixed physical-page set instead of exact compressed byte counts.",
        "",
        "## Design",
        "- Keep Exp55 frozen and reuse its unchanged spill16 baseline rows.",
        "- Reuse the existing runnable LCP adapter and apply only one bounded correction: fixed 512B/1KB/2KB/4KB physical-page allocation rounding.",
        "- Do not tune Exp55, do not reopen controller-local work, and do not add overlays.",
        "",
        "## Head-To-Head Table",
    ]
    for pool_name in sorted({row.pool_name for row in pool_rows}):
        baseline_row = pool_map[(pool_name, EXP55_SYSTEM_ID)]
        lcp_row = pool_map[(pool_name, LCP_SYSTEM_ID)]
        exp57_row = exp57_lcp_rows[pool_name]
        lines.append(
            f"- `{pool_name}`: Exp55 `{baseline_row.effective_capacity_multiplier:.3f}x` / `{baseline_row.bytes_touched_proxy}` bytes / `{baseline_row.full_page_materialization_count}` full-page-materializations; Exp57 LCP `{exp57_row.effective_capacity_multiplier:.3f}x`; Exp59 LCP `{lcp_row.effective_capacity_multiplier:.3f}x` / `{lcp_row.bytes_touched_proxy}` / `{lcp_row.full_page_materialization_count}`."
        )
    lines.extend(
        [
            "",
            "## Required Metrics",
            f"- `EXP55` / exact `{baseline.exact_correct_all_pools}` / capacity `{baseline.min_effective_capacity_multiplier:.3f}x` to `{baseline.max_effective_capacity_multiplier:.3f}x` / bytes `{baseline.total_bytes_touched_proxy}` / full-page-materializations `{baseline.total_full_page_materialization_count}` / direct-update `{baseline.direct_update_support_status}` / fused-operators `{baseline.fused_operator_support_status}` / deterministic lookup `{baseline.deterministic_line_lookup_status}`.",
            f"- `LCP` / exact `{lcp.exact_correct_all_pools}` / capacity `{lcp.min_effective_capacity_multiplier:.3f}x` to `{lcp.max_effective_capacity_multiplier:.3f}x` / bytes `{lcp.total_bytes_touched_proxy}` / full-page-materializations `{lcp.total_full_page_materialization_count}` / direct-update `{lcp.direct_update_support_status}` / fused-operators `{lcp.fused_operator_support_status}` / deterministic lookup `{lcp.deterministic_line_lookup_status}`.",
            "",
            "## Adapter Limitations",
        ]
    )
    for row in limitation_rows:
        lines.append(f"- `{row.limitation_id}`: {row.description} Impact: {row.likely_impact_on_results}")
    lines.extend(
        [
            "",
            "## Scorecard Movement",
            f"- `LCP`: `{decision_row['status']}` — {decision_row['blocking_gap']}",
            "",
            "## Conservative Conclusion",
        ]
    )
    if decision_row["status"] == "open_gap":
        lines.append(
            "The one justified paper-backed correction was not enough to close LCP. That means the remaining LCP crossover is now a real exact-tier gap on this benchmark surface, not a reason to keep polishing the adapter."
        )
    else:
        lines.append(
            "The earlier LCP crossover was explained by the fixed physical-page allocation mismatch. After that one bounded correction, Exp55 is non-worse on the unchanged long pools and LCP is closed with evidence."
        )
    lines.extend(
        [
            "",
            "**What did we learn that changes the next experiment?**",
            (
                "Stop polishing LCP. The next exact-tier step should move to DMU or DyLeCT, or to a scorecard-linked redesign aimed directly at any still-open exact-tier gap."
                if decision_row["status"] == "open_gap"
                else "With LCP closed after the one justified correction, the next exact-tier step should move to DMU or DyLeCT instead of revisiting this adapter."
            ),
            "",
        ]
    )
    return "\n".join(lines)


def _build_readme_text() -> str:
    return "\n".join(
        [
            "# Exp59 LCP Resolution V1",
            "",
            "## Goal",
            "Resolve the remaining exact-tier LCP row without changing Exp55.",
            "",
            "## Design",
            "- keep Exp55 frozen",
            "- reuse the runnable LCP adapter",
            "- apply at most one bounded fidelity correction",
            "- rerun the unchanged long pools and decide whether the row closes or remains a real gap",
            "",
            "## Metrics",
            "- exact correctness",
            "- effective capacity multiplier",
            "- bytes touched proxy",
            "- full-page materialization count",
            "- format promotion rate",
            "- deterministic lookup status",
            "- direct update support status",
            "- fused operator support status",
            "",
            "## Exit Criteria",
            "- LCP ends as `subsumed_with_evidence` or a narrow real `open_gap`",
            "- no hidden change to Exp55",
            "- the remaining LCP story is no longer vague",
            "",
            "**What did we learn that changes the next experiment?**",
            "",
        ]
    ) + "\n"


def _build_decisions_text(decision_row: dict[str, str]) -> str:
    return "\n".join(
        [
            "# Decisions",
            "",
            f"- {REPORT_DATE}: keep Exp55 frozen and resolve LCP without changing the RAMLab family or controller line.",
            f"- {REPORT_DATE}: apply exactly one bounded LCP fidelity correction by rounding residency to the paper's fixed 512B/1KB/2KB/4KB page sizes.",
            f"- {REPORT_DATE}: treat LCP as `{decision_row['status']}` after the fixed-allocation correction on the unchanged long pools.",
            "",
        ]
    ) + "\n"


def _build_changelog_text(decision_row: dict[str, str]) -> str:
    return "\n".join(
        [
            "# Changelog",
            "",
            f"- {REPORT_DATE}: added `benchmarks/realworld/exp59_lcp_resolution_v1.py`.",
            f"- {REPORT_DATE}: added Exp59 machine-readable rows under `{RESULTS_DIR}`.",
            f"- {REPORT_DATE}: refreshed the `LCP` scorecard row to `{decision_row['status']}` after the fixed-allocation correction.",
            "",
        ]
    ) + "\n"


def run_exp59_lcp_resolution_v1(
    runs: list[str | Path],
) -> tuple[list[exp57.ExactTierPoolRow], list[exp57.ExactTierSummaryRow], dict[str, str], list[exp57.AdapterLimitationRow]]:
    baseline_pool_rows = exp57._build_baseline_pool_rows()
    lcp_summary_rows = _run_lcp_resolution_model(
        stack_name=LCP_STACK_NAME,
        model_name=LCP_SYSTEM_ID,
        runs=runs,
    )
    comparator_pool_rows = exp57._build_comparator_pool_rows(
        LCP_SYSTEM_ID,
        "LCP runnable adapter with fixed page allocation",
        "runnable_adapter",
        "exact_tier_adapter",
        lcp_summary_rows,
        deterministic_line_lookup_status="yes",
        direct_update_support_status="limited",
        fused_operator_support_status="no",
    )
    pool_rows = [*baseline_pool_rows, *comparator_pool_rows]
    summary_rows = exp57._build_summary_rows(pool_rows)
    limitations = _build_limitations()
    decision_row = _decision_from_pool_rows(baseline_pool_rows, comparator_pool_rows)
    return pool_rows, summary_rows, decision_row, limitations


def write_outputs(
    pool_rows: list[exp57.ExactTierPoolRow],
    summary_rows: list[exp57.ExactTierSummaryRow],
    decision_row: dict[str, str],
    limitation_rows: list[exp57.AdapterLimitationRow],
    runs: list[str | Path],
) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    report_text = _build_report_text(pool_rows, summary_rows, decision_row, limitation_rows)
    RESULTS_REPORT_PATH.write_text(report_text, encoding="utf-8")
    EXPERIMENT_REPORT_PATH.write_text(report_text, encoding="utf-8")
    (EXPERIMENT_DIR / "README.md").write_text(_build_readme_text(), encoding="utf-8")
    (EXPERIMENT_DIR / "DECISIONS.md").write_text(_build_decisions_text(decision_row), encoding="utf-8")
    (EXPERIMENT_DIR / "CHANGELOG.md").write_text(_build_changelog_text(decision_row), encoding="utf-8")
    write_csv(POOL_ROWS_PATH, pool_rows, list(exp57.ExactTierPoolRow.__dataclass_fields__))
    write_csv(SUMMARY_ROWS_PATH, summary_rows, list(exp57.ExactTierSummaryRow.__dataclass_fields__))
    write_csv(LIMITATIONS_PATH, limitation_rows, list(exp57.AdapterLimitationRow.__dataclass_fields__))
    write_json(
        CONFIG_PATH,
        {
            "report_date": REPORT_DATE,
            "runs": [str(run) for run in runs],
            "frozen_exp55_commit": exp57.EXP55_FROZEN_BASELINE_COMMIT,
            "frozen_exp55_stack": exp57.EXP55_BASELINE_STACK,
            "comparators": [
                {
                    "comparator_id": LCP_SYSTEM_ID,
                    "comparison_method": "runnable_adapter",
                    "adapter_stack_name": LCP_STACK_NAME,
                    "fixed_physical_page_sizes": list(LCP_PHYSICAL_PAGE_BYTES),
                    "single_fidelity_correction": "fixed_page_allocation_rounding",
                }
            ],
        },
    )
    SCORECARD_UPDATE_PATH.write_text(
        json.dumps(
            {
                "decisions": [
                    {
                        **decision_row,
                        "results_ref": str(RESULTS_REPORT_PATH),
                        "limitations_ref": str(LIMITATIONS_PATH),
                    }
                ]
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Exp59 LCP resolution v1.")
    parser.add_argument(
        "--run",
        dest="runs",
        action="append",
        help="Real-world trace run directory or run id. Can be specified multiple times.",
    )
    args = parser.parse_args(argv)
    runs = args.runs or list(exp55.DEFAULT_BROADER_RUNS)
    pool_rows, summary_rows, decision_row, limitation_rows = run_exp59_lcp_resolution_v1(runs)
    write_outputs(pool_rows, summary_rows, decision_row, limitation_rows, runs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
