from __future__ import annotations

import unittest

from benchmarks.realworld import broader_validation_v1 as exp24
from benchmarks.realworld import irregular_boundary_v2 as exp27
from benchmarks.realworld.operator_probes import build_mixed_trace_cases, build_update_query, build_update_sequence_cases
from benchmarks.realworld.stack_broader_v2 import _load_validation_inputs
from simulator.operators.word64 import execute_irregular_line_v3_actual_update, words_from_page
from simulator.page_formats.irregular_line_v3 import IrregularLineV3Format


def _direct_update_failure_step(page_bytes: bytes, *, max_spill_lines: int, pattern_label: str) -> int:
    page = IrregularLineV3Format(
        spill_slack_bytes=24,
        max_spill_lines=max_spill_lines,
        format_name=f"TEST_SPILL{max_spill_lines}",
    ).compress(page_bytes)
    case = next(
        row
        for row in build_update_sequence_cases(page_bytes)
        if row.target_update_count == 128 and row.pattern_label == pattern_label
    )
    for step_number, step in enumerate(case.steps, start=1):
        words = words_from_page(page.decompress())
        query = build_update_query(
            words,
            operator="point_write_word",
            logical_index=step.logical_index,
            value_case=step.value_case,
        )
        _preview, _execution, path = execute_irregular_line_v3_actual_update(page, query)
        if path in {"PROMOTE_RAW", "RAW_FALLBACK"} or page.is_promoted:
            return step_number
    return 0


def _direct_mixed_failure_step(page_bytes: bytes, *, max_spill_lines: int, pattern_label: str) -> int:
    page = IrregularLineV3Format(
        spill_slack_bytes=24,
        max_spill_lines=max_spill_lines,
        format_name=f"TEST_SPILL{max_spill_lines}",
    ).compress(page_bytes)
    case = next(
        row
        for row in build_mixed_trace_cases(page_bytes)
        if row.target_operation_count == 128 and row.pattern_label == pattern_label
    )
    for step_number, step in enumerate(case.steps, start=1):
        if step.operator not in {"point_write_word", "point_increment_word", "compare_and_swap_word"}:
            continue
        words = words_from_page(page.decompress())
        query = build_update_query(
            words,
            operator=step.operator,
            logical_index=step.logical_index,
            value_case=step.value_case,
        )
        _preview, _execution, path = execute_irregular_line_v3_actual_update(page, query)
        if path in {"PROMOTE_RAW", "RAW_FALLBACK"} or page.is_promoted:
            return step_number
    return 0


class IrregularBoundaryV2Test(unittest.TestCase):
    def test_spill14_is_smallest_clean_spill12_winner(self) -> None:
        page_bytes = exp24._make_adversarial_spill_page(12, seed=1)

        self.assertEqual(
            _direct_update_failure_step(
                page_bytes,
                max_spill_lines=13,
                pattern_label="append_hot_region",
            ),
            48,
        )
        self.assertEqual(
            _direct_mixed_failure_step(
                page_bytes,
                max_spill_lines=13,
                pattern_label="append_hot_region",
            ),
            48,
        )
        self.assertEqual(
            _direct_update_failure_step(
                page_bytes,
                max_spill_lines=14,
                pattern_label="append_hot_region",
            ),
            0,
        )
        self.assertEqual(
            _direct_mixed_failure_step(
                page_bytes,
                max_spill_lines=14,
                pattern_label="append_hot_region",
            ),
            0,
        )

    def test_guarded_spill14_stack_routes_spill12_boundary_page_to_v5_candidate(self) -> None:
        fixtures, guarded_predictions = _load_validation_inputs(list(exp27.exp26.DEFAULT_BROADER_RUNS))
        fixture = next(fixture for fixture in fixtures if fixture.page_id == "exp26_irregular_spill12_seed1")

        start = exp27._build_stack_start_state(
            fixture,
            guarded_predictions,
            "REFRESHED_GUARDED_SPLIT_EXACT_V6_SPILL14",
        )

        self.assertTrue(start.started_compressed)
        self.assertEqual(start.current_format, "IRREGULAR_LINE_V5_SPILL14")
        self.assertEqual(start.routed_family_label, "mixed-irregular")
        self.assertEqual(start.routed_format_name, "IRREGULAR_LINE_V5_SPILL14")


if __name__ == "__main__":
    unittest.main()
