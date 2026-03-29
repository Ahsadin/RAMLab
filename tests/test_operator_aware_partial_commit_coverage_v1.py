from __future__ import annotations

import unittest

from benchmarks.realworld import controller_deployment_v1 as exp30
from benchmarks.realworld import operator_aware_partial_commit_coverage_v1 as exp56
from benchmarks.realworld import operator_aware_family_redesign_v2 as exp55
from benchmarks.realworld import stack_broader_v3 as exp28
from benchmarks.realworld.operator_probes import _run_mixed_trace_raw_baseline
from benchmarks.realworld.residency_policy import PagePoolSlot
from simulator.page_formats.fixed_size_line import WORDS_PER_LINE
from simulator.page_formats.irregular_line_v3 import RAW_LINE_MODE, encode_irregular_lines_v3, try_direct_line_update


def _build_slot(
    fixture: exp28.ValidationFixture,
    *,
    slot_id: str,
    pattern_label: str,
    target_operation_count: int,
) -> PagePoolSlot:
    case = exp30._build_long_mixed_trace_case(
        fixture.sample_bytes,
        pattern_label=pattern_label,
        target_operation_count=target_operation_count,
    )
    _, canonical_steps = _run_mixed_trace_raw_baseline(
        sample_bytes=fixture.sample_bytes,
        case=case,
    )
    return PagePoolSlot(
        pool_name="exp56_smoke_pool",
        slot_id=slot_id,
        probe_family_label=fixture.probe_family_label,
        pattern_label=pattern_label,
        fixture=fixture,
        target_operation_count=target_operation_count,
        canonical_steps=canonical_steps,
    )


def _line(words: list[int]) -> bytes:
    return b"".join(int(word).to_bytes(8, byteorder="little", signed=False) for word in words)


def _encode(page_bytes: bytes, *, format_name: str):
    encoding = encode_irregular_lines_v3(
        page_bytes,
        spill_slack_bytes=exp56.OPERATOR_AWARE_SPILL14_SPILL_SLACK_BYTES,
        max_spill_lines=exp56.OPERATOR_AWARE_SPILL14_MAX_SPILL_LINES,
        max_inline_raw_lines=exp56.OPERATOR_AWARE_SPILL14_MAX_INLINE_RAW_LINES,
        allow_write_local_tail_mode=False,
        allow_write_local_tail_update_mode=True,
        format_name=format_name,
    )
    assert encoding is not None
    return encoding


class OperatorAwarePartialCommitCoverageV1Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixtures, cls.guarded_predictions = exp28._load_validation_inputs(list(exp28.DEFAULT_BROADER_RUNS))
        cls.default_irregular_fixture = next(
            fixture for fixture in cls.fixtures if fixture.page_id == "exp28_irregular_spill14_seed1"
        )

    def test_exp56_reduces_stable_4_byte_delta_update_bytes(self) -> None:
        base = 10_000_000_000
        delta4_line = _line([base + (index * 20_000_000) for index in range(WORDS_PER_LINE)])
        page_bytes = delta4_line * 4

        exp55_encoding = _encode(page_bytes, format_name=exp55.OPERATOR_AWARE_PARTIAL_TAIL_FORMAT)
        exp56_encoding = _encode(page_bytes, format_name=exp56.OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_FORMAT)
        self.assertEqual(exp55_encoding.line_modes[0], 4)
        self.assertEqual(exp56_encoding.line_modes[0], 4)

        updated_words = [base + (index * 20_000_000) for index in range(WORDS_PER_LINE)]
        updated_words[3] += 7
        updated_line = _line(updated_words)

        exp55_direct = try_direct_line_update(
            exp55_encoding,
            original_size=len(page_bytes),
            line_index=0,
            updated_line=updated_line,
        )
        exp56_direct = try_direct_line_update(
            exp56_encoding,
            original_size=len(page_bytes),
            line_index=0,
            updated_line=updated_line,
        )

        self.assertIsNotNone(exp55_direct)
        self.assertIsNotNone(exp56_direct)
        self.assertLess(exp56_direct.bytes_touched, exp55_direct.bytes_touched)
        self.assertLess(exp56_direct.write_amplification, exp55_direct.write_amplification)

    def test_exp56_reduces_stable_non_tail_spill_update_bytes(self) -> None:
        raw_line = _line([0x1111111111111111 + (index * 0x100000000) for index in range(WORDS_PER_LINE)])
        small_line = _line([77] * WORDS_PER_LINE)
        page_bytes = raw_line + small_line + small_line + small_line

        exp55_encoding = _encode(page_bytes, format_name=exp55.OPERATOR_AWARE_PARTIAL_TAIL_FORMAT)
        exp56_encoding = _encode(page_bytes, format_name=exp56.OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_FORMAT)
        self.assertEqual(exp55_encoding.line_modes[0], RAW_LINE_MODE)
        self.assertEqual(exp56_encoding.line_modes[0], RAW_LINE_MODE)
        self.assertIn(0, exp55_encoding.spill_line_indices)
        self.assertIn(0, exp56_encoding.spill_line_indices)

        updated_words = [0x1111111111111111 + (index * 0x100000000) for index in range(WORDS_PER_LINE)]
        updated_words[5] += 1
        updated_line = _line(updated_words)

        exp55_direct = try_direct_line_update(
            exp55_encoding,
            original_size=len(page_bytes),
            line_index=0,
            updated_line=updated_line,
        )
        exp56_direct = try_direct_line_update(
            exp56_encoding,
            original_size=len(page_bytes),
            line_index=0,
            updated_line=updated_line,
        )

        self.assertIsNotNone(exp55_direct)
        self.assertIsNotNone(exp56_direct)
        self.assertLess(exp56_direct.bytes_touched, exp55_direct.bytes_touched)
        self.assertLess(exp56_direct.write_amplification, exp55_direct.write_amplification)

    def test_guarded_spill16_control_path_stays_clean(self) -> None:
        slot = _build_slot(
            self.default_irregular_fixture,
            slot_id="exp56_spill16_smoke_001",
            pattern_label="append_hot_region",
            target_operation_count=48,
        )

        slot_rows, summary = exp56._simulate_backing_pool(
            pool_name="exp56_smoke_pool",
            stack_name=exp56.GUARDED_V7_STACK,
            slots=[slot],
            access_schedule=[slot.slot_id] * slot.target_operation_count,
            hot_window_budget=1,
            compressed_slot_budget_reference=4,
            guarded_predictions=self.guarded_predictions,
        )

        self.assertTrue(summary.exact_correct)
        self.assertEqual(summary.hot_materialization_count, 0)
        self.assertEqual(summary.format_promotion_count, 0)
        self.assertEqual(summary.model_name, exp56.OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_MODEL)
        self.assertEqual(len(slot_rows), 1)


if __name__ == "__main__":
    unittest.main()
