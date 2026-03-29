from __future__ import annotations

import unittest

from benchmarks.realworld.broader_validation_v1 import _build_adversarial_pages
from benchmarks.realworld.irregular_boundary_v1 import _build_stack_start_state
from benchmarks.realworld.operator_probes import build_mixed_trace_cases, build_update_query, build_update_sequence_cases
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


class IrregularBoundaryV1Test(unittest.TestCase):
    def test_spill12_is_smallest_clean_adversarial_winner(self) -> None:
        fixtures, _selector_pages = _build_adversarial_pages()
        spill8_seed1 = next(fixture for fixture in fixtures if fixture.profile_label == "spill8_seed1")

        self.assertGreater(
            _direct_update_failure_step(
                spill8_seed1.sample_bytes,
                max_spill_lines=9,
                pattern_label="mixed_hot_cold",
            ),
            27,
        )
        self.assertEqual(
            _direct_update_failure_step(
                spill8_seed1.sample_bytes,
                max_spill_lines=11,
                pattern_label="bursty_local_then_scattered",
            ),
            72,
        )
        self.assertEqual(
            _direct_update_failure_step(
                spill8_seed1.sample_bytes,
                max_spill_lines=12,
                pattern_label="bursty_local_then_scattered",
            ),
            0,
        )
        self.assertEqual(
            _direct_mixed_failure_step(
                spill8_seed1.sample_bytes,
                max_spill_lines=12,
                pattern_label="bursty_local_then_scattered",
            ),
            0,
        )

    def test_guarded_spill12_stack_routes_adversarial_page_to_v4_candidate(self) -> None:
        fixtures, _selector_pages = _build_adversarial_pages()
        spill8_seed1 = next(fixture for fixture in fixtures if fixture.profile_label == "spill8_seed1")

        start = _build_stack_start_state(
            spill8_seed1,
            {spill8_seed1.page_id: "mixed-irregular"},
            "REFRESHED_GUARDED_SPLIT_EXACT_V5_SPILL12",
        )

        self.assertTrue(start.started_compressed)
        self.assertEqual(start.current_format, "IRREGULAR_LINE_V4_SPILL12")
        self.assertEqual(start.routed_family_label, "mixed-irregular")
        self.assertEqual(start.routed_format_name, "IRREGULAR_LINE_V4_SPILL12")


if __name__ == "__main__":
    unittest.main()
