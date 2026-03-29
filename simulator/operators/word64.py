from __future__ import annotations

import json
from dataclasses import dataclass
from hashlib import sha256
from math import ceil

from simulator.page_formats.base_delta import (
    HEADER_BYTES as BASE_DELTA_HEADER_BYTES,
    BaseDeltaEncoding,
    BaseDeltaFormat,
    BaseDeltaPage,
)
from simulator.page_formats.fixed_size_line import (
    HEADER_BYTES as FIXED_SIZE_LINE_HEADER_BYTES,
    LINE_MODE_BYTES,
    LINE_SIZE,
    LINE_WORD_SIZE,
    WORDS_PER_LINE,
    FixedSizeLineEncoding,
    FixedSizeLineFormat,
    FixedSizeLinePage,
    _encode_line,
)
from simulator.page_formats.irregular_line_v1 import (
    HEADER_BYTES as IRREGULAR_LINE_HEADER_BYTES,
    IrregularLineFormat,
    IrregularLinePage,
    RAW_LINE_MODE as IRREGULAR_RAW_LINE_MODE,
    try_direct_line_update,
)
from simulator.page_formats.irregular_line_v2 import (
    HEADER_BYTES as IRREGULAR_LINE_V2_HEADER_BYTES,
    IrregularLineV2Format,
    IrregularLineV2Page,
    RAW_LINE_MODE as IRREGULAR_V2_RAW_LINE_MODE,
    try_direct_line_update as try_direct_line_v2_update,
)
from simulator.page_formats.irregular_line_v3 import (
    HEADER_BYTES as IRREGULAR_LINE_V3_HEADER_BYTES,
    IrregularLineV3Format,
    IrregularLineV3Page,
    RAW_LINE_MODE as IRREGULAR_V3_RAW_LINE_MODE,
    WRITE_LOCAL_TAIL_DELTA_SIZE as IRREGULAR_V3_WRITE_LOCAL_TAIL_DELTA_SIZE,
    WRITE_LOCAL_TAIL_MODE as IRREGULAR_V3_WRITE_LOCAL_TAIL_MODE,
    try_direct_line_update as try_direct_line_v3_update,
)
from simulator.page_formats.split_exact_v1 import SplitExactFormat, SplitExactPage
from simulator.page_formats.structured_delta_v1 import (
    BASE_EXCEPTION_BYTES as STRUCTURED_DELTA_BASE_EXCEPTION_BYTES,
    HEADER_BYTES as STRUCTURED_DELTA_HEADER_BYTES,
    StructuredDeltaFormat,
    StructuredDeltaPage,
    WIDE_DELTA_EXTRA_BYTES as STRUCTURED_DELTA_WIDE_DELTA_EXTRA_BYTES,
    try_direct_update as try_direct_structured_delta_update,
)
from simulator.page_formats.structured_delta_v2 import (
    BASE_EXCEPTION_BYTES as STRUCTURED_DELTA_V2_BASE_EXCEPTION_BYTES,
    HEADER_BYTES as STRUCTURED_DELTA_V2_HEADER_BYTES,
    StructuredDeltaV2Format,
    StructuredDeltaV2Page,
    WIDE_DELTA_EXTRA_BYTES as STRUCTURED_DELTA_V2_WIDE_DELTA_EXTRA_BYTES,
    try_direct_update as try_direct_structured_delta_v2_update,
)
from simulator.page_formats.structured_delta_v3 import (
    BASE_EXCEPTION_BYTES as STRUCTURED_DELTA_V3_BASE_EXCEPTION_BYTES,
    HEADER_BYTES as STRUCTURED_DELTA_V3_HEADER_BYTES,
    StructuredDeltaV3Format,
    StructuredDeltaV3Page,
    WIDE_DELTA_EXTRA_BYTES as STRUCTURED_DELTA_V3_WIDE_DELTA_EXTRA_BYTES,
    try_direct_update as try_direct_structured_delta_v3_update,
)


WORD_SIZE = 8
UINT64_MASK = (1 << 64) - 1
CACHE_LINE_BYTES = 64
DECODE_LATENCY_UNIT_WORDS = 64


@dataclass(frozen=True)
class EqualityScanQuery:
    target: int


@dataclass(frozen=True)
class RangeCompareQuery:
    lower: int
    upper: int


@dataclass(frozen=True)
class SumQuery:
    pass


@dataclass(frozen=True)
class EqualityFirstMatchQuery:
    target: int


@dataclass(frozen=True)
class RangeCompareCountQuery:
    threshold: int


@dataclass(frozen=True)
class PointReadWordQuery:
    logical_index: int


@dataclass(frozen=True)
class PointWriteWordQuery:
    logical_index: int
    value: int


@dataclass(frozen=True)
class PointIncrementWordQuery:
    logical_index: int
    delta: int


@dataclass(frozen=True)
class CompareAndSwapWordQuery:
    logical_index: int
    expected: int
    new_value: int


FullScanQuery = EqualityScanQuery | RangeCompareQuery | SumQuery
SelectiveQuery = EqualityFirstMatchQuery | RangeCompareCountQuery | PointReadWordQuery
UpdateQuery = PointWriteWordQuery | PointIncrementWordQuery | CompareAndSwapWordQuery
OperatorQuery = FullScanQuery | SelectiveQuery | UpdateQuery


@dataclass(frozen=True)
class OperatorExecution:
    operator: str
    query_spec: str
    result_value: str
    result_digest: str
    result_cardinality: int
    bytes_touched_proxy: int
    metadata_access_bytes_proxy: int
    decode_work_proxy: int
    read_latency_proxy: int


@dataclass(frozen=True)
class UpdatePreview:
    operator: str
    logical_index: int
    changed: bool
    compare_and_swap_success: bool | None
    read_back_word: int
    updated_page_bytes: bytes


@dataclass(frozen=True)
class UpdateExecution:
    operator: str
    query_spec: str
    result_value: str
    result_digest: str
    bytes_touched_proxy: int
    metadata_access_bytes_proxy: int
    decode_work_proxy: int
    write_amplification_proxy: int


@dataclass(frozen=True)
class TierBRmwPreview:
    preview: UpdatePreview
    bytes_touched_proxy: int
    metadata_access_bytes_proxy: int
    decode_work_proxy: int


def _build_tier_b_fused_write_execution(
    preview_outcome: TierBRmwPreview,
    direct_execution: UpdateExecution,
) -> UpdateExecution:
    return UpdateExecution(
        operator=direct_execution.operator,
        query_spec=direct_execution.query_spec,
        result_value=direct_execution.result_value,
        result_digest=direct_execution.result_digest,
        bytes_touched_proxy=max(
            direct_execution.write_amplification_proxy,
            max(0, direct_execution.bytes_touched_proxy - preview_outcome.bytes_touched_proxy),
        ),
        metadata_access_bytes_proxy=max(
            0,
            direct_execution.metadata_access_bytes_proxy - preview_outcome.metadata_access_bytes_proxy,
        ),
        decode_work_proxy=max(
            0,
            direct_execution.decode_work_proxy - preview_outcome.decode_work_proxy,
        ),
        write_amplification_proxy=direct_execution.write_amplification_proxy,
    )


def words_from_page(page_bytes: bytes) -> list[int]:
    if len(page_bytes) % WORD_SIZE != 0:
        raise ValueError("page length must be divisible by 8 for 64-bit operator probes")
    return [
        int.from_bytes(page_bytes[idx: idx + WORD_SIZE], byteorder="little", signed=False)
        for idx in range(0, len(page_bytes), WORD_SIZE)
    ]


def build_default_queries(page_bytes: bytes) -> list[FullScanQuery]:
    words = words_from_page(page_bytes)
    if not words:
        raise ValueError("operator probes require at least one 64-bit word")
    minimum = min(words)
    maximum = max(words)
    upper = minimum + ((maximum - minimum) // 4)
    return [
        EqualityScanQuery(target=words[0]),
        RangeCompareQuery(lower=minimum, upper=upper),
        SumQuery(),
    ]


def choose_no_match_target(words: list[int]) -> int:
    seen = set(words)
    candidate = 0x9E3779B185EBCA87 & UINT64_MASK
    while candidate in seen:
        candidate = (candidate + 1) & UINT64_MASK
    return candidate


def read_latency_proxy(bytes_touched_proxy: int, decode_work_proxy: int) -> int:
    return ceil(bytes_touched_proxy / CACHE_LINE_BYTES) + ceil(decode_work_proxy / DECODE_LATENCY_UNIT_WORDS)


def build_base_delta_probe_page(page_bytes: bytes) -> tuple[BaseDeltaPage | None, str]:
    page = BaseDeltaFormat().compress(page_bytes)
    if page.is_promoted or page._encoding is None:
        return None, "BASE_DELTA promoted to RAW on this page"
    if page._encoding.word_size != WORD_SIZE:
        return None, f"BASE_DELTA word size {page._encoding.word_size} is outside the 64-bit probe scope"
    if page._encoding.tail:
        return None, "BASE_DELTA probe requires an exact 64-bit word page with no tail bytes"
    return page, ""


def build_fixed_size_line_probe_page(page_bytes: bytes) -> tuple[FixedSizeLinePage | None, str]:
    page = FixedSizeLineFormat().compress(page_bytes)
    if page.is_promoted or page._encoding is None:
        return None, "FIXED_SIZE_LINE promoted to RAW on this page"
    if page._encoding.tail:
        return None, "FIXED_SIZE_LINE probe requires an exact 64-bit word page with no tail bytes"
    return page, ""


def build_structured_delta_probe_page(page_bytes: bytes) -> tuple[StructuredDeltaPage | None, str]:
    page = StructuredDeltaFormat().compress(page_bytes)
    if page.is_promoted or page._encoding is None:
        return None, "STRUCTURED_DELTA_V1 promoted to RAW on this page"
    if page._encoding.word_size != WORD_SIZE:
        return None, f"STRUCTURED_DELTA_V1 word size {page._encoding.word_size} is outside the 64-bit probe scope"
    if page._encoding.tail:
        return None, "STRUCTURED_DELTA_V1 probe requires an exact 64-bit word page with no tail bytes"
    return page, ""


def build_structured_delta_v2_probe_page(page_bytes: bytes) -> tuple[StructuredDeltaV2Page | None, str]:
    page = StructuredDeltaV2Format().compress(page_bytes)
    if page.is_promoted or page._encoding is None:
        return None, "STRUCTURED_DELTA_V2 promoted to RAW on this page"
    if page._encoding.word_size != WORD_SIZE:
        return None, f"STRUCTURED_DELTA_V2 word size {page._encoding.word_size} is outside the 64-bit probe scope"
    if page._encoding.tail:
        return None, "STRUCTURED_DELTA_V2 probe requires an exact 64-bit word page with no tail bytes"
    return page, ""


def build_structured_delta_v3_probe_page(
    page_bytes: bytes,
    *,
    max_wide_delta_slots: int,
    format_name: str,
) -> tuple[StructuredDeltaV3Page | None, str]:
    page = StructuredDeltaV3Format(
        max_wide_delta_slots=max_wide_delta_slots,
        format_name=format_name,
    ).compress(page_bytes)
    if page.is_promoted or page._encoding is None:
        return None, f"{format_name} promoted to RAW on this page"
    if page._encoding.word_size != WORD_SIZE:
        return None, f"{format_name} word size {page._encoding.word_size} is outside the 64-bit probe scope"
    if page._encoding.tail:
        return None, f"{format_name} probe requires an exact 64-bit word page with no tail bytes"
    return page, ""


def build_irregular_line_probe_page(page_bytes: bytes) -> tuple[IrregularLinePage | None, str]:
    page = IrregularLineFormat().compress(page_bytes)
    if page.is_promoted or page._encoding is None:
        return None, "IRREGULAR_LINE_V1 promoted to RAW on this page"
    if page._encoding.tail:
        return None, "IRREGULAR_LINE_V1 probe requires an exact 64-bit word page with no tail bytes"
    return page, ""


def build_irregular_line_v2_probe_page(page_bytes: bytes) -> tuple[IrregularLineV2Page | None, str]:
    page = IrregularLineV2Format().compress(page_bytes)
    if page.is_promoted or page._encoding is None:
        return None, "IRREGULAR_LINE_V2 promoted to RAW on this page"
    if page._encoding.tail:
        return None, "IRREGULAR_LINE_V2 probe requires an exact 64-bit word page with no tail bytes"
    return page, ""


def build_irregular_line_v3_probe_page(
    page_bytes: bytes,
    *,
    spill_slack_bytes: int,
    max_spill_lines: int,
    max_inline_raw_lines: int = 0,
    allow_write_local_tail_mode: bool = False,
    allow_write_local_tail_update_mode: bool = False,
    format_name: str,
) -> tuple[IrregularLineV3Page | None, str]:
    page = IrregularLineV3Format(
        spill_slack_bytes=spill_slack_bytes,
        max_spill_lines=max_spill_lines,
        max_inline_raw_lines=max_inline_raw_lines,
        allow_write_local_tail_mode=allow_write_local_tail_mode,
        allow_write_local_tail_update_mode=allow_write_local_tail_update_mode,
        format_name=format_name,
    ).compress(page_bytes)
    if page.is_promoted or page._encoding is None:
        return None, f"{format_name} promoted to RAW on this page"
    if page._encoding.tail:
        return None, f"{format_name} probe requires an exact 64-bit word page with no tail bytes"
    return page, ""


def build_split_exact_probe_page(page_bytes: bytes, family_label: str) -> tuple[SplitExactPage, str]:
    page = SplitExactFormat(family_label).compress(page_bytes)
    note = f"SPLIT_EXACT_V1 routed this page to {page.routed_format_name}."
    if page.is_promoted:
        note = f"{note} The selected family started in RAW fallback."
    return page, note


def _query_payload(query: OperatorQuery) -> dict[str, object]:
    if isinstance(query, EqualityScanQuery):
        return {"operator": "equality_scan", "target": f"0x{query.target:016x}"}
    if isinstance(query, RangeCompareQuery):
        return {
            "operator": "range_compare",
            "lower": f"0x{query.lower:016x}",
            "upper": f"0x{query.upper:016x}",
        }
    if isinstance(query, SumQuery):
        return {"operator": "sum", "overflow": "u64-wrap"}
    if isinstance(query, EqualityFirstMatchQuery):
        return {"operator": "equality_scan_first_match", "target": f"0x{query.target:016x}"}
    if isinstance(query, RangeCompareCountQuery):
        return {
            "operator": "range_compare_count",
            "predicate": "u64-lte-threshold",
            "threshold": f"0x{query.threshold:016x}",
        }
    if isinstance(query, PointWriteWordQuery):
        return {
            "operator": "point_write_word",
            "logical_index": query.logical_index,
            "value": f"0x{query.value & UINT64_MASK:016x}",
        }
    if isinstance(query, PointIncrementWordQuery):
        return {
            "operator": "point_increment_word",
            "logical_index": query.logical_index,
            "delta_mod_u64": f"0x{query.delta & UINT64_MASK:016x}",
        }
    if isinstance(query, CompareAndSwapWordQuery):
        return {
            "operator": "compare_and_swap_word",
            "logical_index": query.logical_index,
            "expected": f"0x{query.expected & UINT64_MASK:016x}",
            "new_value": f"0x{query.new_value & UINT64_MASK:016x}",
        }
    return {"operator": "point_read_word", "logical_index": query.logical_index}


def _result_payload(result: object, operator_name: str) -> tuple[str, str, int]:
    if operator_name == "sum":
        payload = {"sum_mod_u64": f"0x{int(result) & UINT64_MASK:016x}"}
        cardinality = 1
    elif operator_name in {"equality_scan", "range_compare"}:
        payload = {"match_indices": list(result)}
        cardinality = len(payload["match_indices"])
    elif operator_name == "equality_scan_first_match":
        payload = {"first_match_index": result}
        cardinality = 0 if result is None else 1
    elif operator_name == "range_compare_count":
        payload = {"predicate": "u64-lte-threshold", "count": int(result)}
        cardinality = 1
    elif operator_name == "point_read_word":
        payload = {"word": f"0x{int(result) & UINT64_MASK:016x}"}
        cardinality = 1
    else:
        raise ValueError(f"unsupported operator result payload: {operator_name}")
    encoded = json.dumps(payload, sort_keys=True)
    return encoded, sha256(encoded.encode("utf-8")).hexdigest(), cardinality


def _build_execution(
    *,
    query: OperatorQuery,
    operator_name: str,
    result: object,
    bytes_touched_proxy: int,
    metadata_access_bytes_proxy: int,
    decode_work_proxy: int,
) -> OperatorExecution:
    query_spec = json.dumps(_query_payload(query), sort_keys=True)
    result_value, result_digest, result_cardinality = _result_payload(result, operator_name)
    return OperatorExecution(
        operator=operator_name,
        query_spec=query_spec,
        result_value=result_value,
        result_digest=result_digest,
        result_cardinality=result_cardinality,
        bytes_touched_proxy=bytes_touched_proxy,
        metadata_access_bytes_proxy=metadata_access_bytes_proxy,
        decode_work_proxy=decode_work_proxy,
        read_latency_proxy=read_latency_proxy(bytes_touched_proxy, decode_work_proxy),
    )


def _update_result_payload(preview: UpdatePreview) -> tuple[str, str]:
    payload: dict[str, object] = {
        "read_back_word": f"0x{preview.read_back_word & UINT64_MASK:016x}",
        "changed": preview.changed,
        "page_sha256": sha256(preview.updated_page_bytes).hexdigest(),
    }
    if preview.compare_and_swap_success is not None:
        payload["swapped"] = preview.compare_and_swap_success
    encoded = json.dumps(payload, sort_keys=True)
    return encoded, sha256(preview.updated_page_bytes).hexdigest()


def _build_update_execution(
    *,
    query: UpdateQuery,
    preview: UpdatePreview,
    bytes_touched_proxy: int,
    metadata_access_bytes_proxy: int,
    decode_work_proxy: int,
    write_amplification_proxy: int,
) -> UpdateExecution:
    query_spec = json.dumps(_query_payload(query), sort_keys=True)
    result_value, result_digest = _update_result_payload(preview)
    return UpdateExecution(
        operator=preview.operator,
        query_spec=query_spec,
        result_value=result_value,
        result_digest=result_digest,
        bytes_touched_proxy=bytes_touched_proxy,
        metadata_access_bytes_proxy=metadata_access_bytes_proxy,
        decode_work_proxy=decode_work_proxy,
        write_amplification_proxy=write_amplification_proxy,
    )


def build_update_execution(
    *,
    query: UpdateQuery,
    preview: UpdatePreview,
    bytes_touched_proxy: int,
    metadata_access_bytes_proxy: int,
    decode_work_proxy: int,
    write_amplification_proxy: int,
) -> UpdateExecution:
    return _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=bytes_touched_proxy,
        metadata_access_bytes_proxy=metadata_access_bytes_proxy,
        decode_work_proxy=decode_work_proxy,
        write_amplification_proxy=write_amplification_proxy,
    )


def _execute_materialized_words(
    words: list[int],
    query: FullScanQuery,
    *,
    bytes_touched_proxy: int,
    metadata_access_bytes_proxy: int,
    decode_work_proxy: int,
) -> OperatorExecution:
    if isinstance(query, EqualityScanQuery):
        result = [index for index, word in enumerate(words) if word == query.target]
        return _build_execution(
            query=query,
            operator_name="equality_scan",
            result=result,
            bytes_touched_proxy=bytes_touched_proxy,
            metadata_access_bytes_proxy=metadata_access_bytes_proxy,
            decode_work_proxy=decode_work_proxy,
        )
    if isinstance(query, RangeCompareQuery):
        result = [
            index
            for index, word in enumerate(words)
            if query.lower <= word <= query.upper
        ]
        return _build_execution(
            query=query,
            operator_name="range_compare",
            result=result,
            bytes_touched_proxy=bytes_touched_proxy,
            metadata_access_bytes_proxy=metadata_access_bytes_proxy,
            decode_work_proxy=decode_work_proxy,
        )
    total = 0
    for word in words:
        total = (total + word) & UINT64_MASK
    return _build_execution(
        query=query,
        operator_name="sum",
        result=total,
        bytes_touched_proxy=bytes_touched_proxy,
        metadata_access_bytes_proxy=metadata_access_bytes_proxy,
        decode_work_proxy=decode_work_proxy,
    )


def _validate_point_index(words: list[int], logical_index: int) -> None:
    if logical_index < 0 or logical_index >= len(words):
        raise IndexError(f"logical word index {logical_index} is out of range for {len(words)} words")


def _signed_bounds(byte_width: int) -> tuple[int, int]:
    bits = byte_width * 8
    return -(1 << (bits - 1)), (1 << (bits - 1)) - 1


def _word_to_bytes(value: int) -> bytes:
    return int(value & UINT64_MASK).to_bytes(WORD_SIZE, byteorder="little", signed=False)


def _words_to_bytes(words: list[int]) -> bytes:
    return b"".join(_word_to_bytes(word) for word in words)


def preview_update(page_bytes: bytes, query: UpdateQuery) -> UpdatePreview:
    words = words_from_page(page_bytes)
    logical_index = query.logical_index
    _validate_point_index(words, logical_index)
    current = words[logical_index]
    compare_and_swap_success: bool | None = None

    if isinstance(query, PointWriteWordQuery):
        operator = "point_write_word"
        new_value = query.value & UINT64_MASK
    elif isinstance(query, PointIncrementWordQuery):
        operator = "point_increment_word"
        new_value = (current + (query.delta & UINT64_MASK)) & UINT64_MASK
    else:
        operator = "compare_and_swap_word"
        compare_and_swap_success = current == (query.expected & UINT64_MASK)
        new_value = query.new_value & UINT64_MASK if compare_and_swap_success else current

    changed = new_value != current
    updated_words = list(words)
    updated_words[logical_index] = new_value
    return UpdatePreview(
        operator=operator,
        logical_index=logical_index,
        changed=changed,
        compare_and_swap_success=compare_and_swap_success,
        read_back_word=new_value,
        updated_page_bytes=_words_to_bytes(updated_words),
    )


def _build_tier_b_rmw_preview(preview: UpdatePreview, read_execution: OperatorExecution) -> TierBRmwPreview:
    return TierBRmwPreview(
        preview=preview,
        bytes_touched_proxy=read_execution.bytes_touched_proxy,
        metadata_access_bytes_proxy=read_execution.metadata_access_bytes_proxy,
        decode_work_proxy=read_execution.decode_work_proxy,
    )


def execute_raw_full(page_bytes: bytes, query: FullScanQuery) -> OperatorExecution:
    return _execute_materialized_words(
        words_from_page(page_bytes),
        query,
        bytes_touched_proxy=len(page_bytes),
        metadata_access_bytes_proxy=0,
        decode_work_proxy=0,
    )


def execute_raw_equality_first_match(page_bytes: bytes, query: EqualityFirstMatchQuery) -> OperatorExecution:
    words = words_from_page(page_bytes)
    result: int | None = None
    words_touched = len(words)
    for index, word in enumerate(words):
        if word == query.target:
            result = index
            words_touched = index + 1
            break
    return _build_execution(
        query=query,
        operator_name="equality_scan_first_match",
        result=result,
        bytes_touched_proxy=words_touched * WORD_SIZE,
        metadata_access_bytes_proxy=0,
        decode_work_proxy=0,
    )


def execute_raw_range_compare_count(page_bytes: bytes, query: RangeCompareCountQuery) -> OperatorExecution:
    words = words_from_page(page_bytes)
    count = sum(1 for word in words if word <= query.threshold)
    return _build_execution(
        query=query,
        operator_name="range_compare_count",
        result=count,
        bytes_touched_proxy=len(page_bytes),
        metadata_access_bytes_proxy=0,
        decode_work_proxy=0,
    )


def execute_raw_point_read_word(page_bytes: bytes, query: PointReadWordQuery) -> OperatorExecution:
    words = words_from_page(page_bytes)
    _validate_point_index(words, query.logical_index)
    return _build_execution(
        query=query,
        operator_name="point_read_word",
        result=words[query.logical_index],
        bytes_touched_proxy=WORD_SIZE,
        metadata_access_bytes_proxy=0,
        decode_work_proxy=1,
    )


def execute_raw_update(page_bytes: bytes, query: UpdateQuery) -> UpdateExecution:
    preview = preview_update(page_bytes, query)
    return _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=WORD_SIZE,
        metadata_access_bytes_proxy=0,
        decode_work_proxy=1,
        write_amplification_proxy=0 if not preview.changed else WORD_SIZE,
    )


def execute_raw_actual_update(page, query: UpdateQuery) -> tuple[UpdatePreview, UpdateExecution, str]:
    before_bytes = page.decompress()
    preview = preview_update(before_bytes, query)
    if isinstance(query, PointWriteWordQuery):
        outcome = page.point_write_word(query.logical_index, query.value)
    elif isinstance(query, PointIncrementWordQuery):
        outcome = page.point_increment_word(query.logical_index, query.delta)
    else:
        outcome = page.compare_and_swap_word(query.logical_index, query.expected, query.new_value)
    execution = _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=outcome.bytes_touched,
        metadata_access_bytes_proxy=outcome.metadata_bytes,
        decode_work_proxy=outcome.decode_work,
        write_amplification_proxy=outcome.write_amplification,
    )
    return preview, execution, outcome.path


def execute_base_delta_tier_a(page: BaseDeltaPage, query: FullScanQuery) -> OperatorExecution:
    encoding = page._encoding
    if isinstance(query, EqualityScanQuery):
        target_delta = query.target - encoding.base
        result = [index for index, delta in enumerate(encoding.deltas) if delta == target_delta]
        return _build_execution(
            query=query,
            operator_name="equality_scan",
            result=result,
            bytes_touched_proxy=encoding.stored_size,
            metadata_access_bytes_proxy=BASE_DELTA_HEADER_BYTES,
            decode_work_proxy=0,
        )
    if isinstance(query, RangeCompareQuery):
        lower_delta = query.lower - encoding.base
        upper_delta = query.upper - encoding.base
        result = [
            index
            for index, delta in enumerate(encoding.deltas)
            if lower_delta <= delta <= upper_delta
        ]
        return _build_execution(
            query=query,
            operator_name="range_compare",
            result=result,
            bytes_touched_proxy=encoding.stored_size,
            metadata_access_bytes_proxy=BASE_DELTA_HEADER_BYTES,
            decode_work_proxy=0,
        )
    total = ((len(encoding.deltas) * encoding.base) + sum(encoding.deltas)) & UINT64_MASK
    return _build_execution(
        query=query,
        operator_name="sum",
        result=total,
        bytes_touched_proxy=encoding.stored_size,
        metadata_access_bytes_proxy=BASE_DELTA_HEADER_BYTES,
        decode_work_proxy=0,
    )


def execute_base_delta_tier_b(page: BaseDeltaPage, query: FullScanQuery) -> OperatorExecution:
    encoding = page._encoding
    words = [(encoding.base + delta) & UINT64_MASK for delta in encoding.deltas]
    return _execute_materialized_words(
        words,
        query,
        bytes_touched_proxy=encoding.stored_size,
        metadata_access_bytes_proxy=BASE_DELTA_HEADER_BYTES,
        decode_work_proxy=len(words),
    )


def execute_base_delta_equality_first_match(page: BaseDeltaPage, query: EqualityFirstMatchQuery) -> OperatorExecution:
    encoding = page._encoding
    target_delta = query.target - encoding.base
    result: int | None = None
    deltas_touched = len(encoding.deltas)
    for index, delta in enumerate(encoding.deltas):
        if delta == target_delta:
            result = index
            deltas_touched = index + 1
            break
    return _build_execution(
        query=query,
        operator_name="equality_scan_first_match",
        result=result,
        bytes_touched_proxy=BASE_DELTA_HEADER_BYTES + (deltas_touched * encoding.delta_size),
        metadata_access_bytes_proxy=BASE_DELTA_HEADER_BYTES,
        decode_work_proxy=0,
    )


def execute_base_delta_range_compare_count(page: BaseDeltaPage, query: RangeCompareCountQuery) -> OperatorExecution:
    encoding = page._encoding
    threshold_delta = query.threshold - encoding.base
    count = sum(1 for delta in encoding.deltas if delta <= threshold_delta)
    return _build_execution(
        query=query,
        operator_name="range_compare_count",
        result=count,
        bytes_touched_proxy=encoding.stored_size,
        metadata_access_bytes_proxy=BASE_DELTA_HEADER_BYTES,
        decode_work_proxy=0,
    )


def execute_base_delta_point_read_word(page: BaseDeltaPage, query: PointReadWordQuery) -> OperatorExecution:
    encoding = page._encoding
    words = encoding.deltas
    _validate_point_index(words, query.logical_index)
    value = (encoding.base + encoding.deltas[query.logical_index]) & UINT64_MASK
    return _build_execution(
        query=query,
        operator_name="point_read_word",
        result=value,
        bytes_touched_proxy=BASE_DELTA_HEADER_BYTES + encoding.delta_size,
        metadata_access_bytes_proxy=BASE_DELTA_HEADER_BYTES,
        decode_work_proxy=1,
    )


def execute_base_delta_direct_update(
    page: BaseDeltaPage,
    query: UpdateQuery,
    preview: UpdatePreview,
) -> UpdateExecution | None:
    encoding = page._encoding
    logical_index = query.logical_index
    deltas = list(encoding.deltas)
    current_delta = deltas[logical_index]

    if not preview.changed:
        updated_encoding = BaseDeltaEncoding(
            word_size=encoding.word_size,
            base=encoding.base,
            delta_size=encoding.delta_size,
            deltas=deltas,
            tail=encoding.tail,
            stored_size=encoding.stored_size,
        )
    else:
        if current_delta == 0:
            return None
        if preview.read_back_word < encoding.base:
            return None
        new_delta = preview.read_back_word - encoding.base
        lo, hi = _signed_bounds(encoding.delta_size)
        if not lo <= new_delta <= hi:
            return None
        deltas[logical_index] = new_delta
        updated_encoding = BaseDeltaEncoding(
            word_size=encoding.word_size,
            base=encoding.base,
            delta_size=encoding.delta_size,
            deltas=deltas,
            tail=encoding.tail,
            stored_size=encoding.stored_size,
        )

    direct_page = BaseDeltaPage(preview.updated_page_bytes, updated_encoding)
    if direct_page.decompress() != preview.updated_page_bytes:
        raise ValueError("BASE_DELTA direct update probe did not reconstruct the expected bytes")
    return _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=BASE_DELTA_HEADER_BYTES + encoding.delta_size,
        metadata_access_bytes_proxy=BASE_DELTA_HEADER_BYTES,
        decode_work_proxy=1,
        write_amplification_proxy=0 if not preview.changed else encoding.delta_size,
    )


def execute_base_delta_actual_update(
    page: BaseDeltaPage,
    query: UpdateQuery,
) -> tuple[UpdatePreview, UpdateExecution, str]:
    before_bytes = page.decompress()
    preview = preview_update(before_bytes, query)
    if isinstance(query, PointWriteWordQuery):
        outcome = page.point_write_word(query.logical_index, query.value)
    elif isinstance(query, PointIncrementWordQuery):
        outcome = page.point_increment_word(query.logical_index, query.delta)
    else:
        outcome = page.compare_and_swap_word(query.logical_index, query.expected, query.new_value)
    execution = _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=outcome.bytes_touched,
        metadata_access_bytes_proxy=outcome.metadata_bytes,
        decode_work_proxy=outcome.decode_work,
        write_amplification_proxy=outcome.write_amplification,
    )
    return preview, execution, outcome.path


def execute_structured_delta_equality_first_match(
    page: StructuredDeltaPage,
    query: EqualityFirstMatchQuery,
) -> OperatorExecution:
    encoding = page._encoding
    result: int | None = None
    visited_words = 0
    touched_extra = 0
    for index in range(len(encoding.deltas)):
        visited_words += 1
        if encoding.base_exception_index == index:
            touched_extra += STRUCTURED_DELTA_BASE_EXCEPTION_BYTES
        if encoding.wide_delta_index == index:
            touched_extra += STRUCTURED_DELTA_WIDE_DELTA_EXTRA_BYTES
        if page._decode_word_value(index) == query.target:
            result = index
            break
    return _build_execution(
        query=query,
        operator_name="equality_scan_first_match",
        result=result,
        bytes_touched_proxy=STRUCTURED_DELTA_HEADER_BYTES + (visited_words * encoding.delta_size) + touched_extra,
        metadata_access_bytes_proxy=STRUCTURED_DELTA_HEADER_BYTES,
        decode_work_proxy=visited_words,
    )


def execute_structured_delta_point_read_word(
    page: StructuredDeltaPage,
    query: PointReadWordQuery,
) -> OperatorExecution:
    encoding = page._encoding
    _validate_point_index(encoding.deltas, query.logical_index)
    extra_bytes = 0
    if encoding.base_exception_index == query.logical_index:
        extra_bytes += STRUCTURED_DELTA_BASE_EXCEPTION_BYTES
    if encoding.wide_delta_index == query.logical_index:
        extra_bytes += STRUCTURED_DELTA_WIDE_DELTA_EXTRA_BYTES
    return _build_execution(
        query=query,
        operator_name="point_read_word",
        result=page._decode_word_value(query.logical_index),
        bytes_touched_proxy=STRUCTURED_DELTA_HEADER_BYTES + encoding.delta_size + extra_bytes,
        metadata_access_bytes_proxy=STRUCTURED_DELTA_HEADER_BYTES,
        decode_work_proxy=1,
    )


def execute_structured_delta_direct_update(
    page: StructuredDeltaPage,
    query: UpdateQuery,
    preview: UpdatePreview,
) -> UpdateExecution | None:
    direct = try_direct_structured_delta_update(
        page._encoding,
        original_size=page._original_size,
        logical_index=query.logical_index,
        value=preview.read_back_word,
    )
    if direct is None:
        return None
    direct_page = StructuredDeltaPage(preview.updated_page_bytes, direct.encoding)
    if direct_page.decompress() != preview.updated_page_bytes:
        raise ValueError("STRUCTURED_DELTA_V1 direct update probe did not reconstruct the expected bytes")
    return _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=direct.bytes_touched,
        metadata_access_bytes_proxy=STRUCTURED_DELTA_HEADER_BYTES,
        decode_work_proxy=1,
        write_amplification_proxy=direct.write_amplification,
    )


def execute_structured_delta_actual_update(
    page: StructuredDeltaPage,
    query: UpdateQuery,
) -> tuple[UpdatePreview, UpdateExecution, str]:
    before_bytes = page.decompress()
    preview = preview_update(before_bytes, query)
    if isinstance(query, PointWriteWordQuery):
        outcome = page.point_write_word(query.logical_index, query.value)
    elif isinstance(query, PointIncrementWordQuery):
        outcome = page.point_increment_word(query.logical_index, query.delta)
    else:
        outcome = page.compare_and_swap_word(query.logical_index, query.expected, query.new_value)
    execution = _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=outcome.bytes_touched,
        metadata_access_bytes_proxy=outcome.metadata_bytes,
        decode_work_proxy=outcome.decode_work,
        write_amplification_proxy=outcome.write_amplification,
    )
    return preview, execution, outcome.path


def execute_structured_delta_v2_equality_first_match(
    page: StructuredDeltaV2Page,
    query: EqualityFirstMatchQuery,
) -> OperatorExecution:
    encoding = page._encoding
    result: int | None = None
    visited_words = 0
    touched_extra = 0
    wide_index_set = set(encoding.wide_delta_indices)
    for index in range(len(encoding.deltas)):
        visited_words += 1
        if encoding.base_exception_index == index:
            touched_extra += STRUCTURED_DELTA_V2_BASE_EXCEPTION_BYTES
        if index in wide_index_set:
            touched_extra += STRUCTURED_DELTA_V2_WIDE_DELTA_EXTRA_BYTES
        if page._decode_word_value(index) == query.target:
            result = index
            break
    return _build_execution(
        query=query,
        operator_name="equality_scan_first_match",
        result=result,
        bytes_touched_proxy=STRUCTURED_DELTA_V2_HEADER_BYTES + (visited_words * encoding.delta_size) + touched_extra,
        metadata_access_bytes_proxy=STRUCTURED_DELTA_V2_HEADER_BYTES,
        decode_work_proxy=visited_words,
    )


def execute_structured_delta_v2_point_read_word(
    page: StructuredDeltaV2Page,
    query: PointReadWordQuery,
) -> OperatorExecution:
    encoding = page._encoding
    _validate_point_index(encoding.deltas, query.logical_index)
    extra_bytes = 0
    if encoding.base_exception_index == query.logical_index:
        extra_bytes += STRUCTURED_DELTA_V2_BASE_EXCEPTION_BYTES
    if query.logical_index in set(encoding.wide_delta_indices):
        extra_bytes += STRUCTURED_DELTA_V2_WIDE_DELTA_EXTRA_BYTES
    return _build_execution(
        query=query,
        operator_name="point_read_word",
        result=page._decode_word_value(query.logical_index),
        bytes_touched_proxy=STRUCTURED_DELTA_V2_HEADER_BYTES + encoding.delta_size + extra_bytes,
        metadata_access_bytes_proxy=STRUCTURED_DELTA_V2_HEADER_BYTES,
        decode_work_proxy=1,
    )


def execute_structured_delta_v2_direct_update(
    page: StructuredDeltaV2Page,
    query: UpdateQuery,
    preview: UpdatePreview,
) -> UpdateExecution | None:
    direct = try_direct_structured_delta_v2_update(
        page._encoding,
        original_size=page._original_size,
        logical_index=query.logical_index,
        value=preview.read_back_word,
    )
    if direct is None:
        return None
    direct_page = StructuredDeltaV2Page(preview.updated_page_bytes, direct.encoding)
    if direct_page.decompress() != preview.updated_page_bytes:
        raise ValueError("STRUCTURED_DELTA_V2 direct update probe did not reconstruct the expected bytes")
    return _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=direct.bytes_touched,
        metadata_access_bytes_proxy=STRUCTURED_DELTA_V2_HEADER_BYTES,
        decode_work_proxy=1,
        write_amplification_proxy=direct.write_amplification,
    )


def execute_structured_delta_v2_actual_update(
    page: StructuredDeltaV2Page,
    query: UpdateQuery,
) -> tuple[UpdatePreview, UpdateExecution, str]:
    before_bytes = page.decompress()
    preview = preview_update(before_bytes, query)
    if isinstance(query, PointWriteWordQuery):
        outcome = page.point_write_word(query.logical_index, query.value)
    elif isinstance(query, PointIncrementWordQuery):
        outcome = page.point_increment_word(query.logical_index, query.delta)
    else:
        outcome = page.compare_and_swap_word(query.logical_index, query.expected, query.new_value)
    execution = _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=outcome.bytes_touched,
        metadata_access_bytes_proxy=outcome.metadata_bytes,
        decode_work_proxy=outcome.decode_work,
        write_amplification_proxy=outcome.write_amplification,
    )
    return preview, execution, outcome.path


def execute_structured_delta_v3_equality_first_match(
    page: StructuredDeltaV3Page,
    query: EqualityFirstMatchQuery,
) -> OperatorExecution:
    encoding = page._encoding
    result: int | None = None
    visited_words = 0
    touched_extra = 0
    wide_index_set = set(encoding.wide_delta_indices)
    for index in range(len(encoding.deltas)):
        visited_words += 1
        if encoding.base_exception_index == index:
            touched_extra += STRUCTURED_DELTA_V3_BASE_EXCEPTION_BYTES
        if index in wide_index_set:
            touched_extra += STRUCTURED_DELTA_V3_WIDE_DELTA_EXTRA_BYTES
        if page._decode_word_value(index) == query.target:
            result = index
            break
    return _build_execution(
        query=query,
        operator_name="equality_scan_first_match",
        result=result,
        bytes_touched_proxy=STRUCTURED_DELTA_V3_HEADER_BYTES + (visited_words * encoding.delta_size) + touched_extra,
        metadata_access_bytes_proxy=STRUCTURED_DELTA_V3_HEADER_BYTES,
        decode_work_proxy=visited_words,
    )


def execute_structured_delta_v3_point_read_word(
    page: StructuredDeltaV3Page,
    query: PointReadWordQuery,
) -> OperatorExecution:
    encoding = page._encoding
    _validate_point_index(encoding.deltas, query.logical_index)
    extra_bytes = 0
    if encoding.base_exception_index == query.logical_index:
        extra_bytes += STRUCTURED_DELTA_V3_BASE_EXCEPTION_BYTES
    if query.logical_index in set(encoding.wide_delta_indices):
        extra_bytes += STRUCTURED_DELTA_V3_WIDE_DELTA_EXTRA_BYTES
    return _build_execution(
        query=query,
        operator_name="point_read_word",
        result=page._decode_word_value(query.logical_index),
        bytes_touched_proxy=STRUCTURED_DELTA_V3_HEADER_BYTES + encoding.delta_size + extra_bytes,
        metadata_access_bytes_proxy=STRUCTURED_DELTA_V3_HEADER_BYTES,
        decode_work_proxy=1,
    )


def execute_structured_delta_v3_tier_b_equality_first_match(
    page: StructuredDeltaV3Page,
    query: EqualityFirstMatchQuery,
) -> OperatorExecution:
    return execute_structured_delta_v3_equality_first_match(page, query)


def execute_structured_delta_v3_tier_b_point_read_word(
    page: StructuredDeltaV3Page,
    query: PointReadWordQuery,
) -> OperatorExecution:
    return execute_structured_delta_v3_point_read_word(page, query)


def execute_structured_delta_v3_tier_b_write_preview(
    page: StructuredDeltaV3Page,
    query: PointWriteWordQuery | PointIncrementWordQuery | CompareAndSwapWordQuery,
) -> TierBRmwPreview:
    preview = preview_update(page.decompress(), query)
    read_execution = execute_structured_delta_v3_tier_b_point_read_word(
        page,
        PointReadWordQuery(query.logical_index),
    )
    return _build_tier_b_rmw_preview(preview, read_execution)


def execute_structured_delta_v3_tier_b_rmw_preview(
    page: StructuredDeltaV3Page,
    query: PointIncrementWordQuery | CompareAndSwapWordQuery,
) -> TierBRmwPreview:
    return execute_structured_delta_v3_tier_b_write_preview(page, query)


def execute_structured_delta_v3_tier_b_fused_write_commit(
    page: StructuredDeltaV3Page,
    query: PointWriteWordQuery | PointIncrementWordQuery | CompareAndSwapWordQuery,
    preview_outcome: TierBRmwPreview,
) -> tuple[UpdateExecution | None, StructuredDeltaV3Page | None]:
    direct = try_direct_structured_delta_v3_update(
        page._encoding,
        original_size=page._original_size,
        logical_index=query.logical_index,
        value=preview_outcome.preview.read_back_word,
    )
    if direct is None:
        return None, None
    next_page = StructuredDeltaV3Page(
        preview_outcome.preview.updated_page_bytes,
        direct.encoding,
        max_wide_delta_slots=page._max_wide_delta_slots,
        format_name=page._format_name,
    )
    if next_page.decompress() != preview_outcome.preview.updated_page_bytes:
        raise ValueError(f"{page._format_name} fused Tier B direct update did not reconstruct the expected bytes")
    direct_execution = _build_update_execution(
        query=query,
        preview=preview_outcome.preview,
        bytes_touched_proxy=direct.bytes_touched,
        metadata_access_bytes_proxy=STRUCTURED_DELTA_V3_HEADER_BYTES,
        decode_work_proxy=1,
        write_amplification_proxy=direct.write_amplification,
    )
    return _build_tier_b_fused_write_execution(preview_outcome, direct_execution), next_page


def execute_structured_delta_v3_tier_b_fused_rmw_commit(
    page: StructuredDeltaV3Page,
    query: PointIncrementWordQuery | CompareAndSwapWordQuery,
    preview_outcome: TierBRmwPreview,
) -> tuple[UpdateExecution | None, StructuredDeltaV3Page | None]:
    return execute_structured_delta_v3_tier_b_fused_write_commit(page, query, preview_outcome)


def execute_structured_delta_v3_direct_update(
    page: StructuredDeltaV3Page,
    query: UpdateQuery,
    preview: UpdatePreview,
) -> UpdateExecution | None:
    direct = try_direct_structured_delta_v3_update(
        page._encoding,
        original_size=page._original_size,
        logical_index=query.logical_index,
        value=preview.read_back_word,
    )
    if direct is None:
        return None
    direct_page = StructuredDeltaV3Page(
        preview.updated_page_bytes,
        direct.encoding,
        max_wide_delta_slots=page._max_wide_delta_slots,
        format_name=page._format_name,
    )
    if direct_page.decompress() != preview.updated_page_bytes:
        raise ValueError(f"{page._format_name} direct update probe did not reconstruct the expected bytes")
    return _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=direct.bytes_touched,
        metadata_access_bytes_proxy=STRUCTURED_DELTA_V3_HEADER_BYTES,
        decode_work_proxy=1,
        write_amplification_proxy=direct.write_amplification,
    )


def execute_structured_delta_v3_actual_update(
    page: StructuredDeltaV3Page,
    query: UpdateQuery,
) -> tuple[UpdatePreview, UpdateExecution, str]:
    before_bytes = page.decompress()
    preview = preview_update(before_bytes, query)
    if isinstance(query, PointWriteWordQuery):
        outcome = page.point_write_word(query.logical_index, query.value)
    elif isinstance(query, PointIncrementWordQuery):
        outcome = page.point_increment_word(query.logical_index, query.delta)
    else:
        outcome = page.compare_and_swap_word(query.logical_index, query.expected, query.new_value)
    execution = _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=outcome.bytes_touched,
        metadata_access_bytes_proxy=outcome.metadata_bytes,
        decode_work_proxy=outcome.decode_work,
        write_amplification_proxy=outcome.write_amplification,
    )
    return preview, execution, outcome.path


def execute_irregular_line_equality_first_match(
    page: IrregularLinePage,
    query: EqualityFirstMatchQuery,
) -> OperatorExecution:
    encoding = page._encoding
    visited_lines = 0
    result: int | None = None
    bytes_touched = IRREGULAR_LINE_HEADER_BYTES
    metadata_bytes = IRREGULAR_LINE_HEADER_BYTES
    for line_index, mode in enumerate(encoding.line_modes):
        visited_lines += 1
        metadata_bytes += LINE_MODE_BYTES
        payload = encoding.line_payloads[line_index]
        bytes_touched += len(payload) if encoding.spill_line_index == line_index else encoding.slot_size
        line_start = line_index * WORDS_PER_LINE
        if mode == IRREGULAR_RAW_LINE_MODE:
            for word_index in range(WORDS_PER_LINE):
                start = word_index * LINE_WORD_SIZE
                value = int.from_bytes(payload[start: start + LINE_WORD_SIZE], byteorder="little", signed=False)
                if value == query.target:
                    result = line_start + word_index
                    break
            if result is not None:
                break
            continue
        base = int.from_bytes(payload[:LINE_WORD_SIZE], byteorder="little", signed=False)
        if mode == 0:
            if base == query.target:
                result = line_start
                break
            continue
        target_delta = query.target - base
        delta_data = payload[LINE_WORD_SIZE: LINE_WORD_SIZE + mode * WORDS_PER_LINE]
        for word_index in range(WORDS_PER_LINE):
            start = word_index * mode
            delta = int.from_bytes(delta_data[start: start + mode], byteorder="little", signed=True)
            if delta == target_delta:
                result = line_start + word_index
                break
        if result is not None:
            break
    return _build_execution(
        query=query,
        operator_name="equality_scan_first_match",
        result=result,
        bytes_touched_proxy=bytes_touched,
        metadata_access_bytes_proxy=metadata_bytes,
        decode_work_proxy=0,
    )


def execute_irregular_line_point_read_word(
    page: IrregularLinePage,
    query: PointReadWordQuery,
) -> OperatorExecution:
    encoding = page._encoding
    word_count = len(encoding.line_payloads) * WORDS_PER_LINE
    _validate_point_index([0] * word_count, query.logical_index)
    line_index = query.logical_index // WORDS_PER_LINE
    word_index = query.logical_index % WORDS_PER_LINE
    mode = encoding.line_modes[line_index]
    payload = encoding.line_payloads[line_index]
    if mode == IRREGULAR_RAW_LINE_MODE:
        start = word_index * LINE_WORD_SIZE
        value = int.from_bytes(payload[start: start + LINE_WORD_SIZE], byteorder="little", signed=False)
    elif mode == 0:
        value = int.from_bytes(payload[:LINE_WORD_SIZE], byteorder="little", signed=False)
    else:
        base = int.from_bytes(payload[:LINE_WORD_SIZE], byteorder="little", signed=False)
        start = LINE_WORD_SIZE + (word_index * mode)
        delta = int.from_bytes(payload[start: start + mode], byteorder="little", signed=True)
        value = (base + delta) & UINT64_MASK
    metadata_bytes = IRREGULAR_LINE_HEADER_BYTES + LINE_MODE_BYTES
    slot_bytes = len(payload) if encoding.spill_line_index == line_index else encoding.slot_size
    return _build_execution(
        query=query,
        operator_name="point_read_word",
        result=value,
        bytes_touched_proxy=metadata_bytes + slot_bytes,
        metadata_access_bytes_proxy=metadata_bytes,
        decode_work_proxy=1,
    )


def execute_irregular_line_direct_update(
    page: IrregularLinePage,
    query: UpdateQuery,
    preview: UpdatePreview,
) -> UpdateExecution | None:
    line_index = query.logical_index // WORDS_PER_LINE
    start = line_index * LINE_SIZE
    updated_line = preview.updated_page_bytes[start: start + LINE_SIZE]
    direct = try_direct_line_update(
        page._encoding,
        original_size=page._original_size,
        line_index=line_index,
        updated_line=updated_line,
    )
    if direct is None:
        return None
    direct_page = IrregularLinePage(preview.updated_page_bytes, direct.encoding)
    if direct_page.decompress() != preview.updated_page_bytes:
        raise ValueError("IRREGULAR_LINE_V1 direct update probe did not reconstruct the expected bytes")
    return _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=direct.bytes_touched,
        metadata_access_bytes_proxy=IRREGULAR_LINE_HEADER_BYTES + LINE_MODE_BYTES,
        decode_work_proxy=WORDS_PER_LINE,
        write_amplification_proxy=direct.write_amplification,
    )


def execute_irregular_line_actual_update(
    page: IrregularLinePage,
    query: UpdateQuery,
) -> tuple[UpdatePreview, UpdateExecution, str]:
    before_bytes = page.decompress()
    preview = preview_update(before_bytes, query)
    if isinstance(query, PointWriteWordQuery):
        outcome = page.point_write_word(query.logical_index, query.value)
    elif isinstance(query, PointIncrementWordQuery):
        outcome = page.point_increment_word(query.logical_index, query.delta)
    else:
        outcome = page.compare_and_swap_word(query.logical_index, query.expected, query.new_value)
    execution = _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=outcome.bytes_touched,
        metadata_access_bytes_proxy=outcome.metadata_bytes,
        decode_work_proxy=outcome.decode_work,
        write_amplification_proxy=outcome.write_amplification,
    )
    return preview, execution, outcome.path


def execute_irregular_line_v2_equality_first_match(
    page: IrregularLineV2Page,
    query: EqualityFirstMatchQuery,
) -> OperatorExecution:
    encoding = page._encoding
    visited_lines = 0
    result: int | None = None
    bytes_touched = IRREGULAR_LINE_V2_HEADER_BYTES
    metadata_bytes = IRREGULAR_LINE_V2_HEADER_BYTES
    spill_set = set(encoding.spill_line_indices)
    for line_index, mode in enumerate(encoding.line_modes):
        visited_lines += 1
        metadata_bytes += LINE_MODE_BYTES
        payload = encoding.line_payloads[line_index]
        bytes_touched += len(payload) if line_index in spill_set else encoding.slot_size
        line_start = line_index * WORDS_PER_LINE
        if mode == IRREGULAR_V2_RAW_LINE_MODE:
            for word_index in range(WORDS_PER_LINE):
                start = word_index * LINE_WORD_SIZE
                value = int.from_bytes(payload[start: start + LINE_WORD_SIZE], byteorder="little", signed=False)
                if value == query.target:
                    result = line_start + word_index
                    break
            if result is not None:
                break
            continue
        base = int.from_bytes(payload[:LINE_WORD_SIZE], byteorder="little", signed=False)
        if mode == 0:
            if base == query.target:
                result = line_start
                break
            continue
        target_delta = query.target - base
        delta_data = payload[LINE_WORD_SIZE: LINE_WORD_SIZE + mode * WORDS_PER_LINE]
        for word_index in range(WORDS_PER_LINE):
            start = word_index * mode
            delta = int.from_bytes(delta_data[start: start + mode], byteorder="little", signed=True)
            if delta == target_delta:
                result = line_start + word_index
                break
        if result is not None:
            break
    return _build_execution(
        query=query,
        operator_name="equality_scan_first_match",
        result=result,
        bytes_touched_proxy=bytes_touched,
        metadata_access_bytes_proxy=metadata_bytes,
        decode_work_proxy=0,
    )


def execute_irregular_line_v2_point_read_word(
    page: IrregularLineV2Page,
    query: PointReadWordQuery,
) -> OperatorExecution:
    encoding = page._encoding
    word_count = len(encoding.line_payloads) * WORDS_PER_LINE
    _validate_point_index([0] * word_count, query.logical_index)
    line_index = query.logical_index // WORDS_PER_LINE
    word_index = query.logical_index % WORDS_PER_LINE
    mode = encoding.line_modes[line_index]
    payload = encoding.line_payloads[line_index]
    if mode == IRREGULAR_V2_RAW_LINE_MODE:
        start = word_index * LINE_WORD_SIZE
        value = int.from_bytes(payload[start: start + LINE_WORD_SIZE], byteorder="little", signed=False)
    elif mode == 0:
        value = int.from_bytes(payload[:LINE_WORD_SIZE], byteorder="little", signed=False)
    else:
        base = int.from_bytes(payload[:LINE_WORD_SIZE], byteorder="little", signed=False)
        start = LINE_WORD_SIZE + (word_index * mode)
        delta = int.from_bytes(payload[start: start + mode], byteorder="little", signed=True)
        value = (base + delta) & UINT64_MASK
    metadata_bytes = IRREGULAR_LINE_V2_HEADER_BYTES + LINE_MODE_BYTES
    slot_bytes = len(payload) if line_index in set(encoding.spill_line_indices) else encoding.slot_size
    return _build_execution(
        query=query,
        operator_name="point_read_word",
        result=value,
        bytes_touched_proxy=metadata_bytes + slot_bytes,
        metadata_access_bytes_proxy=metadata_bytes,
        decode_work_proxy=1,
    )


def execute_irregular_line_v2_direct_update(
    page: IrregularLineV2Page,
    query: UpdateQuery,
    preview: UpdatePreview,
) -> UpdateExecution | None:
    line_index = query.logical_index // WORDS_PER_LINE
    start = line_index * LINE_SIZE
    updated_line = preview.updated_page_bytes[start: start + LINE_SIZE]
    direct = try_direct_line_v2_update(
        page._encoding,
        original_size=page._original_size,
        line_index=line_index,
        updated_line=updated_line,
    )
    if direct is None:
        return None
    direct_page = IrregularLineV2Page(preview.updated_page_bytes, direct.encoding)
    if direct_page.decompress() != preview.updated_page_bytes:
        raise ValueError("IRREGULAR_LINE_V2 direct update probe did not reconstruct the expected bytes")
    return _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=direct.bytes_touched,
        metadata_access_bytes_proxy=IRREGULAR_LINE_V2_HEADER_BYTES + LINE_MODE_BYTES,
        decode_work_proxy=WORDS_PER_LINE,
        write_amplification_proxy=direct.write_amplification,
    )


def execute_irregular_line_v2_actual_update(
    page: IrregularLineV2Page,
    query: UpdateQuery,
) -> tuple[UpdatePreview, UpdateExecution, str]:
    before_bytes = page.decompress()
    preview = preview_update(before_bytes, query)
    if isinstance(query, PointWriteWordQuery):
        outcome = page.point_write_word(query.logical_index, query.value)
    elif isinstance(query, PointIncrementWordQuery):
        outcome = page.point_increment_word(query.logical_index, query.delta)
    else:
        outcome = page.compare_and_swap_word(query.logical_index, query.expected, query.new_value)
    execution = _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=outcome.bytes_touched,
        metadata_access_bytes_proxy=outcome.metadata_bytes,
        decode_work_proxy=outcome.decode_work,
        write_amplification_proxy=outcome.write_amplification,
    )
    return preview, execution, outcome.path


def execute_irregular_line_v3_equality_first_match(
    page: IrregularLineV3Page,
    query: EqualityFirstMatchQuery,
) -> OperatorExecution:
    encoding = page._encoding
    visited_lines = 0
    result: int | None = None
    bytes_touched = IRREGULAR_LINE_V3_HEADER_BYTES
    metadata_bytes = IRREGULAR_LINE_V3_HEADER_BYTES + len(encoding.inline_raw_line_indices)
    spill_set = set(encoding.spill_line_indices)
    inline_raw_set = set(encoding.inline_raw_line_indices)
    for line_index, mode in enumerate(encoding.line_modes):
        visited_lines += 1
        metadata_bytes += LINE_MODE_BYTES
        payload = encoding.line_payloads[line_index]
        bytes_touched += (
            len(payload)
            if line_index in spill_set
            else (LINE_SIZE if line_index in inline_raw_set else encoding.slot_size)
        )
        line_start = line_index * WORDS_PER_LINE
        if mode == IRREGULAR_V3_RAW_LINE_MODE:
            for word_index in range(WORDS_PER_LINE):
                start = word_index * LINE_WORD_SIZE
                value = int.from_bytes(payload[start: start + LINE_WORD_SIZE], byteorder="little", signed=False)
                if value == query.target:
                    result = line_start + word_index
                    break
            if result is not None:
                break
            continue
        if mode == IRREGULAR_V3_WRITE_LOCAL_TAIL_MODE:
            base = int.from_bytes(payload[:LINE_WORD_SIZE], byteorder="little", signed=False)
            if base == query.target:
                result = line_start
                break
            delta_offset = LINE_WORD_SIZE
            for word_index in range(1, WORDS_PER_LINE - 1):
                delta = int.from_bytes(
                    payload[delta_offset: delta_offset + IRREGULAR_V3_WRITE_LOCAL_TAIL_DELTA_SIZE],
                    byteorder="little",
                    signed=True,
                )
                if ((base + delta) & UINT64_MASK) == query.target:
                    result = line_start + word_index
                    break
                delta_offset += IRREGULAR_V3_WRITE_LOCAL_TAIL_DELTA_SIZE
            if result is not None:
                break
            tail_value = int.from_bytes(payload[delta_offset: delta_offset + LINE_WORD_SIZE], byteorder="little", signed=False)
            if tail_value == query.target:
                result = line_start + (WORDS_PER_LINE - 1)
                break
            continue
        base = int.from_bytes(payload[:LINE_WORD_SIZE], byteorder="little", signed=False)
        if mode == 0:
            if base == query.target:
                result = line_start
                break
            continue
        target_delta = query.target - base
        delta_data = payload[LINE_WORD_SIZE: LINE_WORD_SIZE + mode * WORDS_PER_LINE]
        for word_index in range(WORDS_PER_LINE):
            start = word_index * mode
            delta = int.from_bytes(delta_data[start: start + mode], byteorder="little", signed=True)
            if delta == target_delta:
                result = line_start + word_index
                break
        if result is not None:
            break
    return _build_execution(
        query=query,
        operator_name="equality_scan_first_match",
        result=result,
        bytes_touched_proxy=bytes_touched,
        metadata_access_bytes_proxy=metadata_bytes,
        decode_work_proxy=0,
    )


def execute_irregular_line_v3_point_read_word(
    page: IrregularLineV3Page,
    query: PointReadWordQuery,
) -> OperatorExecution:
    encoding = page._encoding
    word_count = len(encoding.line_payloads) * WORDS_PER_LINE
    _validate_point_index([0] * word_count, query.logical_index)
    line_index = query.logical_index // WORDS_PER_LINE
    word_index = query.logical_index % WORDS_PER_LINE
    mode = encoding.line_modes[line_index]
    payload = encoding.line_payloads[line_index]
    if mode == IRREGULAR_V3_RAW_LINE_MODE:
        start = word_index * LINE_WORD_SIZE
        value = int.from_bytes(payload[start: start + LINE_WORD_SIZE], byteorder="little", signed=False)
    elif mode == IRREGULAR_V3_WRITE_LOCAL_TAIL_MODE:
        base = int.from_bytes(payload[:LINE_WORD_SIZE], byteorder="little", signed=False)
        if word_index == 0:
            value = base
        elif word_index == WORDS_PER_LINE - 1:
            value = int.from_bytes(payload[-LINE_WORD_SIZE:], byteorder="little", signed=False)
        else:
            start = LINE_WORD_SIZE + ((word_index - 1) * IRREGULAR_V3_WRITE_LOCAL_TAIL_DELTA_SIZE)
            delta = int.from_bytes(
                payload[start: start + IRREGULAR_V3_WRITE_LOCAL_TAIL_DELTA_SIZE],
                byteorder="little",
                signed=True,
            )
            value = (base + delta) & UINT64_MASK
    elif mode == 0:
        value = int.from_bytes(payload[:LINE_WORD_SIZE], byteorder="little", signed=False)
    else:
        base = int.from_bytes(payload[:LINE_WORD_SIZE], byteorder="little", signed=False)
        start = LINE_WORD_SIZE + (word_index * mode)
        delta = int.from_bytes(payload[start: start + mode], byteorder="little", signed=True)
        value = (base + delta) & UINT64_MASK
    metadata_bytes = IRREGULAR_LINE_V3_HEADER_BYTES + LINE_MODE_BYTES + len(encoding.inline_raw_line_indices)
    slot_bytes = (
        len(payload)
        if line_index in set(encoding.spill_line_indices)
        else (LINE_SIZE if line_index in set(encoding.inline_raw_line_indices) else encoding.slot_size)
    )
    return _build_execution(
        query=query,
        operator_name="point_read_word",
        result=value,
        bytes_touched_proxy=metadata_bytes + slot_bytes,
        metadata_access_bytes_proxy=metadata_bytes,
        decode_work_proxy=1,
    )


def execute_irregular_line_v3_tier_b_equality_first_match(
    page: IrregularLineV3Page,
    query: EqualityFirstMatchQuery,
) -> OperatorExecution:
    encoding = page._encoding
    result: int | None = None
    visited_lines = 0
    visited_words = 0
    bytes_touched = IRREGULAR_LINE_V3_HEADER_BYTES
    metadata_bytes = IRREGULAR_LINE_V3_HEADER_BYTES + len(encoding.inline_raw_line_indices)
    for line_index, mode in enumerate(encoding.line_modes):
        visited_lines += 1
        metadata_bytes += LINE_MODE_BYTES
        line_start = line_index * WORDS_PER_LINE
        payload = encoding.line_payloads[line_index]
        if mode == IRREGULAR_V3_RAW_LINE_MODE:
            for word_index in range(WORDS_PER_LINE):
                visited_words += 1
                start = word_index * LINE_WORD_SIZE
                value = int.from_bytes(payload[start: start + LINE_WORD_SIZE], byteorder="little", signed=False)
                bytes_touched += LINE_WORD_SIZE
                if value == query.target:
                    result = line_start + word_index
                    break
            if result is not None:
                break
            continue
        if mode == IRREGULAR_V3_WRITE_LOCAL_TAIL_MODE:
            base = int.from_bytes(payload[:LINE_WORD_SIZE], byteorder="little", signed=False)
            bytes_touched += LINE_WORD_SIZE
            visited_words += 1
            if base == query.target:
                result = line_start
                break
            delta_offset = LINE_WORD_SIZE
            for word_index in range(1, WORDS_PER_LINE - 1):
                visited_words += 1
                delta = int.from_bytes(
                    payload[delta_offset: delta_offset + IRREGULAR_V3_WRITE_LOCAL_TAIL_DELTA_SIZE],
                    byteorder="little",
                    signed=True,
                )
                bytes_touched += IRREGULAR_V3_WRITE_LOCAL_TAIL_DELTA_SIZE
                if ((base + delta) & UINT64_MASK) == query.target:
                    result = line_start + word_index
                    break
                delta_offset += IRREGULAR_V3_WRITE_LOCAL_TAIL_DELTA_SIZE
            if result is not None:
                break
            visited_words += 1
            tail_value = int.from_bytes(payload[delta_offset: delta_offset + LINE_WORD_SIZE], byteorder="little", signed=False)
            bytes_touched += LINE_WORD_SIZE
            if tail_value == query.target:
                result = line_start + (WORDS_PER_LINE - 1)
                break
            continue
        base = int.from_bytes(payload[:LINE_WORD_SIZE], byteorder="little", signed=False)
        bytes_touched += LINE_WORD_SIZE
        visited_words += 1
        if mode == 0:
            if base == query.target:
                result = line_start
                break
            continue
        target_delta = query.target - base
        delta_data = payload[LINE_WORD_SIZE: LINE_WORD_SIZE + mode * WORDS_PER_LINE]
        for word_index in range(WORDS_PER_LINE):
            visited_words += 1
            start = word_index * mode
            delta = int.from_bytes(delta_data[start: start + mode], byteorder="little", signed=True)
            bytes_touched += mode
            if delta == target_delta:
                result = line_start + word_index
                break
        if result is not None:
            break
    return _build_execution(
        query=query,
        operator_name="equality_scan_first_match",
        result=result,
        bytes_touched_proxy=bytes_touched,
        metadata_access_bytes_proxy=metadata_bytes,
        decode_work_proxy=visited_words,
    )


def execute_irregular_line_v3_tier_b_point_read_word(
    page: IrregularLineV3Page,
    query: PointReadWordQuery,
) -> OperatorExecution:
    encoding = page._encoding
    word_count = len(encoding.line_payloads) * WORDS_PER_LINE
    _validate_point_index([0] * word_count, query.logical_index)
    line_index = query.logical_index // WORDS_PER_LINE
    word_index = query.logical_index % WORDS_PER_LINE
    mode = encoding.line_modes[line_index]
    payload = encoding.line_payloads[line_index]
    bytes_touched = IRREGULAR_LINE_V3_HEADER_BYTES + LINE_MODE_BYTES + len(encoding.inline_raw_line_indices)
    if mode == IRREGULAR_V3_RAW_LINE_MODE:
        start = word_index * LINE_WORD_SIZE
        value = int.from_bytes(payload[start: start + LINE_WORD_SIZE], byteorder="little", signed=False)
        bytes_touched += LINE_WORD_SIZE
    elif mode == IRREGULAR_V3_WRITE_LOCAL_TAIL_MODE:
        base = int.from_bytes(payload[:LINE_WORD_SIZE], byteorder="little", signed=False)
        if word_index == 0:
            value = base
            bytes_touched += LINE_WORD_SIZE
        elif word_index == WORDS_PER_LINE - 1:
            value = int.from_bytes(payload[-LINE_WORD_SIZE:], byteorder="little", signed=False)
            bytes_touched += LINE_WORD_SIZE
        else:
            start = LINE_WORD_SIZE + ((word_index - 1) * IRREGULAR_V3_WRITE_LOCAL_TAIL_DELTA_SIZE)
            delta = int.from_bytes(
                payload[start: start + IRREGULAR_V3_WRITE_LOCAL_TAIL_DELTA_SIZE],
                byteorder="little",
                signed=True,
            )
            value = (base + delta) & UINT64_MASK
            bytes_touched += LINE_WORD_SIZE + IRREGULAR_V3_WRITE_LOCAL_TAIL_DELTA_SIZE
    elif mode == 0:
        value = int.from_bytes(payload[:LINE_WORD_SIZE], byteorder="little", signed=False)
        bytes_touched += LINE_WORD_SIZE
    else:
        base = int.from_bytes(payload[:LINE_WORD_SIZE], byteorder="little", signed=False)
        start = LINE_WORD_SIZE + (word_index * mode)
        delta = int.from_bytes(payload[start: start + mode], byteorder="little", signed=True)
        value = (base + delta) & UINT64_MASK
        bytes_touched += LINE_WORD_SIZE + mode
    metadata_bytes = IRREGULAR_LINE_V3_HEADER_BYTES + LINE_MODE_BYTES + len(encoding.inline_raw_line_indices)
    return _build_execution(
        query=query,
        operator_name="point_read_word",
        result=value,
        bytes_touched_proxy=bytes_touched,
        metadata_access_bytes_proxy=metadata_bytes,
        decode_work_proxy=1,
    )


def execute_irregular_line_v3_tier_b_write_preview(
    page: IrregularLineV3Page,
    query: PointWriteWordQuery | PointIncrementWordQuery | CompareAndSwapWordQuery,
) -> TierBRmwPreview:
    preview = preview_update(page.decompress(), query)
    read_execution = execute_irregular_line_v3_tier_b_point_read_word(
        page,
        PointReadWordQuery(query.logical_index),
    )
    return _build_tier_b_rmw_preview(preview, read_execution)


def execute_irregular_line_v3_tier_b_rmw_preview(
    page: IrregularLineV3Page,
    query: PointIncrementWordQuery | CompareAndSwapWordQuery,
) -> TierBRmwPreview:
    return execute_irregular_line_v3_tier_b_write_preview(page, query)


def execute_irregular_line_v3_tier_b_fused_write_commit(
    page: IrregularLineV3Page,
    query: PointWriteWordQuery | PointIncrementWordQuery | CompareAndSwapWordQuery,
    preview_outcome: TierBRmwPreview,
) -> tuple[UpdateExecution | None, IrregularLineV3Page | None]:
    line_index = query.logical_index // WORDS_PER_LINE
    start = line_index * LINE_SIZE
    updated_line = preview_outcome.preview.updated_page_bytes[start: start + LINE_SIZE]
    direct = try_direct_line_v3_update(
        page._encoding,
        original_size=page._original_size,
        line_index=line_index,
        updated_line=updated_line,
    )
    if direct is None:
        return None, None
    next_page = IrregularLineV3Page(
        preview_outcome.preview.updated_page_bytes,
        direct.encoding,
        spill_slack_bytes=page._spill_slack_bytes,
        max_spill_lines=page._max_spill_lines,
        max_inline_raw_lines=page._max_inline_raw_lines,
        allow_write_local_tail_mode=page._allow_write_local_tail_mode,
        allow_write_local_tail_update_mode=page._allow_write_local_tail_update_mode,
        format_name=page._format_name,
    )
    if next_page.decompress() != preview_outcome.preview.updated_page_bytes:
        raise ValueError(f"{page._format_name} fused Tier B direct update did not reconstruct the expected bytes")
    direct_execution = _build_update_execution(
        query=query,
        preview=preview_outcome.preview,
        bytes_touched_proxy=direct.bytes_touched,
        metadata_access_bytes_proxy=IRREGULAR_LINE_V3_HEADER_BYTES + LINE_MODE_BYTES + len(next_page._encoding.inline_raw_line_indices),
        decode_work_proxy=WORDS_PER_LINE,
        write_amplification_proxy=direct.write_amplification,
    )
    return _build_tier_b_fused_write_execution(preview_outcome, direct_execution), next_page


def execute_irregular_line_v3_tier_b_fused_rmw_commit(
    page: IrregularLineV3Page,
    query: PointIncrementWordQuery | CompareAndSwapWordQuery,
    preview_outcome: TierBRmwPreview,
) -> tuple[UpdateExecution | None, IrregularLineV3Page | None]:
    return execute_irregular_line_v3_tier_b_fused_write_commit(page, query, preview_outcome)


def execute_irregular_line_v3_direct_update(
    page: IrregularLineV3Page,
    query: UpdateQuery,
    preview: UpdatePreview,
) -> UpdateExecution | None:
    line_index = query.logical_index // WORDS_PER_LINE
    start = line_index * LINE_SIZE
    updated_line = preview.updated_page_bytes[start: start + LINE_SIZE]
    direct = try_direct_line_v3_update(
        page._encoding,
        original_size=page._original_size,
        line_index=line_index,
        updated_line=updated_line,
    )
    if direct is None:
        return None
    direct_page = IrregularLineV3Page(
        preview.updated_page_bytes,
        direct.encoding,
        spill_slack_bytes=page._spill_slack_bytes,
        max_spill_lines=page._max_spill_lines,
        max_inline_raw_lines=page._max_inline_raw_lines,
        allow_write_local_tail_mode=page._allow_write_local_tail_mode,
        allow_write_local_tail_update_mode=page._allow_write_local_tail_update_mode,
        format_name=page._format_name,
    )
    if direct_page.decompress() != preview.updated_page_bytes:
        raise ValueError(f"{page._format_name} direct update probe did not reconstruct the expected bytes")
    return _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=direct.bytes_touched,
        metadata_access_bytes_proxy=IRREGULAR_LINE_V3_HEADER_BYTES + LINE_MODE_BYTES + len(direct_page._encoding.inline_raw_line_indices),
        decode_work_proxy=WORDS_PER_LINE,
        write_amplification_proxy=direct.write_amplification,
    )


def execute_irregular_line_v3_actual_update(
    page: IrregularLineV3Page,
    query: UpdateQuery,
) -> tuple[UpdatePreview, UpdateExecution, str]:
    before_bytes = page.decompress()
    preview = preview_update(before_bytes, query)
    if isinstance(query, PointWriteWordQuery):
        outcome = page.point_write_word(query.logical_index, query.value)
    elif isinstance(query, PointIncrementWordQuery):
        outcome = page.point_increment_word(query.logical_index, query.delta)
    else:
        outcome = page.compare_and_swap_word(query.logical_index, query.expected, query.new_value)
    execution = _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=outcome.bytes_touched,
        metadata_access_bytes_proxy=outcome.metadata_bytes,
        decode_work_proxy=outcome.decode_work,
        write_amplification_proxy=outcome.write_amplification,
    )
    return preview, execution, outcome.path


def execute_split_exact_equality_first_match(
    page: SplitExactPage,
    query: EqualityFirstMatchQuery,
) -> OperatorExecution:
    if page.is_promoted:
        return execute_raw_equality_first_match(page.decompress(), query)
    if page.routed_format_name == "STRUCTURED_DELTA_V1":
        return execute_structured_delta_equality_first_match(page._page, query)
    return execute_irregular_line_equality_first_match(page._page, query)


def execute_split_exact_point_read_word(
    page: SplitExactPage,
    query: PointReadWordQuery,
) -> OperatorExecution:
    if page.is_promoted:
        return execute_raw_point_read_word(page.decompress(), query)
    if page.routed_format_name == "STRUCTURED_DELTA_V1":
        return execute_structured_delta_point_read_word(page._page, query)
    return execute_irregular_line_point_read_word(page._page, query)


def execute_split_exact_actual_update(
    page: SplitExactPage,
    query: UpdateQuery,
) -> tuple[UpdatePreview, UpdateExecution, str]:
    before_bytes = page.decompress()
    preview = preview_update(before_bytes, query)
    if isinstance(query, PointWriteWordQuery):
        outcome = page.point_write_word(query.logical_index, query.value)
    elif isinstance(query, PointIncrementWordQuery):
        outcome = page.point_increment_word(query.logical_index, query.delta)
    else:
        outcome = page.compare_and_swap_word(query.logical_index, query.expected, query.new_value)
    execution = _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=outcome.bytes_touched,
        metadata_access_bytes_proxy=outcome.metadata_bytes,
        decode_work_proxy=outcome.decode_work,
        write_amplification_proxy=outcome.write_amplification,
    )
    return preview, execution, outcome.path


def _fixed_size_line_line_words(page: FixedSizeLinePage, line_index: int) -> list[int]:
    line_bytes = page._decode_line(line_index)
    return [
        int.from_bytes(line_bytes[idx: idx + LINE_WORD_SIZE], byteorder="little", signed=False)
        for idx in range(0, len(line_bytes), LINE_WORD_SIZE)
    ]


def execute_fixed_size_line_tier_a(page: FixedSizeLinePage, query: FullScanQuery) -> OperatorExecution:
    encoding = page._encoding
    if isinstance(query, EqualityScanQuery):
        result: list[int] = []
        for line_index, mode in enumerate(encoding.line_modes):
            slot = encoding.slots[line_index]
            base = int.from_bytes(slot[:LINE_WORD_SIZE], byteorder="little", signed=False)
            line_start = line_index * WORDS_PER_LINE
            if mode == 0:
                if base == query.target:
                    result.extend(range(line_start, line_start + WORDS_PER_LINE))
                continue
            target_delta = query.target - base
            delta_data = slot[LINE_WORD_SIZE: LINE_WORD_SIZE + mode * WORDS_PER_LINE]
            for word_index in range(WORDS_PER_LINE):
                start = word_index * mode
                delta = int.from_bytes(delta_data[start: start + mode], byteorder="little", signed=True)
                if delta == target_delta:
                    result.append(line_start + word_index)
        return _build_execution(
            query=query,
            operator_name="equality_scan",
            result=result,
            bytes_touched_proxy=encoding.stored_size,
            metadata_access_bytes_proxy=encoding.metadata_bytes,
            decode_work_proxy=0,
        )
    if isinstance(query, RangeCompareQuery):
        result = []
        for line_index, mode in enumerate(encoding.line_modes):
            slot = encoding.slots[line_index]
            base = int.from_bytes(slot[:LINE_WORD_SIZE], byteorder="little", signed=False)
            line_start = line_index * WORDS_PER_LINE
            if mode == 0:
                if query.lower <= base <= query.upper:
                    result.extend(range(line_start, line_start + WORDS_PER_LINE))
                continue
            lower_delta = query.lower - base
            upper_delta = query.upper - base
            delta_data = slot[LINE_WORD_SIZE: LINE_WORD_SIZE + mode * WORDS_PER_LINE]
            for word_index in range(WORDS_PER_LINE):
                start = word_index * mode
                delta = int.from_bytes(delta_data[start: start + mode], byteorder="little", signed=True)
                if lower_delta <= delta <= upper_delta:
                    result.append(line_start + word_index)
        return _build_execution(
            query=query,
            operator_name="range_compare",
            result=result,
            bytes_touched_proxy=encoding.stored_size,
            metadata_access_bytes_proxy=encoding.metadata_bytes,
            decode_work_proxy=0,
        )

    total = 0
    for line_index, mode in enumerate(encoding.line_modes):
        slot = encoding.slots[line_index]
        base = int.from_bytes(slot[:LINE_WORD_SIZE], byteorder="little", signed=False)
        if mode == 0:
            total = (total + (base * WORDS_PER_LINE)) & UINT64_MASK
            continue
        delta_data = slot[LINE_WORD_SIZE: LINE_WORD_SIZE + mode * WORDS_PER_LINE]
        line_total = base * WORDS_PER_LINE
        for word_index in range(WORDS_PER_LINE):
            start = word_index * mode
            delta = int.from_bytes(delta_data[start: start + mode], byteorder="little", signed=True)
            line_total += delta
        total = (total + line_total) & UINT64_MASK
    return _build_execution(
        query=query,
        operator_name="sum",
        result=total,
        bytes_touched_proxy=encoding.stored_size,
        metadata_access_bytes_proxy=encoding.metadata_bytes,
        decode_work_proxy=0,
    )


def execute_fixed_size_line_tier_b(page: FixedSizeLinePage, query: FullScanQuery) -> OperatorExecution:
    encoding = page._encoding
    words: list[int] = []
    for line_index in range(len(encoding.slots)):
        words.extend(_fixed_size_line_line_words(page, line_index))
    return _execute_materialized_words(
        words,
        query,
        bytes_touched_proxy=encoding.stored_size,
        metadata_access_bytes_proxy=encoding.metadata_bytes,
        decode_work_proxy=len(words),
    )


def execute_fixed_size_line_equality_first_match(
    page: FixedSizeLinePage,
    query: EqualityFirstMatchQuery,
) -> OperatorExecution:
    encoding = page._encoding
    visited_lines = 0
    result: int | None = None
    for line_index, mode in enumerate(encoding.line_modes):
        visited_lines += 1
        slot = encoding.slots[line_index]
        base = int.from_bytes(slot[:LINE_WORD_SIZE], byteorder="little", signed=False)
        line_start = line_index * WORDS_PER_LINE
        if mode == 0:
            if base == query.target:
                result = line_start
                break
            continue
        target_delta = query.target - base
        delta_data = slot[LINE_WORD_SIZE: LINE_WORD_SIZE + mode * WORDS_PER_LINE]
        for word_index in range(WORDS_PER_LINE):
            start = word_index * mode
            delta = int.from_bytes(delta_data[start: start + mode], byteorder="little", signed=True)
            if delta == target_delta:
                result = line_start + word_index
                break
        if result is not None:
            break
    metadata_bytes = FIXED_SIZE_LINE_HEADER_BYTES + (visited_lines * LINE_MODE_BYTES)
    bytes_touched = metadata_bytes + (visited_lines * encoding.slot_size)
    return _build_execution(
        query=query,
        operator_name="equality_scan_first_match",
        result=result,
        bytes_touched_proxy=bytes_touched,
        metadata_access_bytes_proxy=metadata_bytes,
        decode_work_proxy=0,
    )


def execute_fixed_size_line_range_compare_count(
    page: FixedSizeLinePage,
    query: RangeCompareCountQuery,
) -> OperatorExecution:
    encoding = page._encoding
    count = 0
    for line_index, mode in enumerate(encoding.line_modes):
        slot = encoding.slots[line_index]
        base = int.from_bytes(slot[:LINE_WORD_SIZE], byteorder="little", signed=False)
        if mode == 0:
            if base <= query.threshold:
                count += WORDS_PER_LINE
            continue
        delta_data = slot[LINE_WORD_SIZE: LINE_WORD_SIZE + mode * WORDS_PER_LINE]
        for word_index in range(WORDS_PER_LINE):
            start = word_index * mode
            delta = int.from_bytes(delta_data[start: start + mode], byteorder="little", signed=True)
            if (base + delta) <= query.threshold:
                count += 1
    return _build_execution(
        query=query,
        operator_name="range_compare_count",
        result=count,
        bytes_touched_proxy=encoding.stored_size,
        metadata_access_bytes_proxy=encoding.metadata_bytes,
        decode_work_proxy=0,
    )


def execute_fixed_size_line_point_read_word(page: FixedSizeLinePage, query: PointReadWordQuery) -> OperatorExecution:
    encoding = page._encoding
    word_count = len(encoding.slots) * WORDS_PER_LINE
    _validate_point_index([0] * word_count, query.logical_index)
    line_index = query.logical_index // WORDS_PER_LINE
    word_index = query.logical_index % WORDS_PER_LINE
    mode = encoding.line_modes[line_index]
    slot = encoding.slots[line_index]
    base = int.from_bytes(slot[:LINE_WORD_SIZE], byteorder="little", signed=False)
    if mode == 0:
        value = base
    else:
        start = LINE_WORD_SIZE + (word_index * mode)
        delta = int.from_bytes(slot[start: start + mode], byteorder="little", signed=True)
        value = (base + delta) & UINT64_MASK
    metadata_bytes = FIXED_SIZE_LINE_HEADER_BYTES + LINE_MODE_BYTES
    return _build_execution(
        query=query,
        operator_name="point_read_word",
        result=value,
        bytes_touched_proxy=metadata_bytes + encoding.slot_size,
        metadata_access_bytes_proxy=metadata_bytes,
        decode_work_proxy=1,
    )


def execute_fixed_size_line_direct_update(
    page: FixedSizeLinePage,
    query: UpdateQuery,
    preview: UpdatePreview,
) -> UpdateExecution | None:
    encoding = page._encoding
    word_count = len(encoding.slots) * WORDS_PER_LINE
    _validate_point_index([0] * word_count, query.logical_index)

    line_index = query.logical_index // WORDS_PER_LINE
    word_index = query.logical_index % WORDS_PER_LINE
    line_words = _fixed_size_line_line_words(page, line_index)
    line_words[word_index] = preview.read_back_word
    updated_line_bytes = _words_to_bytes(line_words)
    line_encoding = _encode_line(updated_line_bytes)
    if line_encoding is None:
        return None
    new_mode, payload = line_encoding
    if len(payload) > encoding.slot_size:
        return None

    updated_slots = list(encoding.slots)
    updated_slots[line_index] = payload.ljust(encoding.slot_size, b"\x00")
    updated_modes = list(encoding.line_modes)
    previous_mode = updated_modes[line_index]
    updated_modes[line_index] = new_mode
    updated_encoding = FixedSizeLineEncoding(
        slot_size=encoding.slot_size,
        line_modes=updated_modes,
        slots=updated_slots,
        tail=encoding.tail,
        stored_size=encoding.stored_size,
        metadata_bytes=encoding.metadata_bytes,
    )
    direct_page = FixedSizeLinePage(preview.updated_page_bytes, updated_encoding)
    if direct_page.decompress() != preview.updated_page_bytes:
        raise ValueError("FIXED_SIZE_LINE direct update probe did not reconstruct the expected bytes")

    metadata_bytes = FIXED_SIZE_LINE_HEADER_BYTES + LINE_MODE_BYTES
    return _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=metadata_bytes + encoding.slot_size,
        metadata_access_bytes_proxy=metadata_bytes,
        decode_work_proxy=WORDS_PER_LINE,
        write_amplification_proxy=0
        if not preview.changed
        else encoding.slot_size + (1 if previous_mode != new_mode else 0),
    )


def execute_fixed_size_line_actual_update(
    page: FixedSizeLinePage,
    query: UpdateQuery,
) -> tuple[UpdatePreview, UpdateExecution, str]:
    before_bytes = page.decompress()
    preview = preview_update(before_bytes, query)
    if isinstance(query, PointWriteWordQuery):
        outcome = page.point_write_word(query.logical_index, query.value)
    elif isinstance(query, PointIncrementWordQuery):
        outcome = page.point_increment_word(query.logical_index, query.delta)
    else:
        outcome = page.compare_and_swap_word(query.logical_index, query.expected, query.new_value)
    execution = _build_update_execution(
        query=query,
        preview=preview,
        bytes_touched_proxy=outcome.bytes_touched,
        metadata_access_bytes_proxy=outcome.metadata_bytes,
        decode_work_proxy=outcome.decode_work,
        write_amplification_proxy=outcome.write_amplification,
    )
    return preview, execution, outcome.path
