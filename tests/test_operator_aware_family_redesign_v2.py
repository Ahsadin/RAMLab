from __future__ import annotations

import unittest

from benchmarks.realworld import controller_deployment_v1 as exp30
from benchmarks.realworld import operator_aware_family_redesign_v2 as exp55
from benchmarks.realworld import operator_aware_tail_cost_reduction_v1 as exp53
from benchmarks.realworld import stack_broader_v3 as exp28
from benchmarks.realworld.operator_probes import _run_mixed_trace_raw_baseline
from benchmarks.realworld.residency_policy import PagePoolSlot
from simulator.page_formats.fixed_size_line import WORDS_PER_LINE
from simulator.page_formats.irregular_line_v3 import WRITE_LOCAL_TAIL_MODE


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
        pool_name="exp55_smoke_pool",
        slot_id=slot_id,
        probe_family_label=fixture.probe_family_label,
        pattern_label=pattern_label,
        fixture=fixture,
        target_operation_count=target_operation_count,
        canonical_steps=canonical_steps,
    )


class OperatorAwareFamilyRedesignV2Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixtures, cls.guarded_predictions = exp28._load_validation_inputs(list(exp28.DEFAULT_BROADER_RUNS))
        cls.spill14_failure_fixture = next(
            fixture for fixture in cls.fixtures if fixture.page_id == "exp28_irregular_spill14_seed13"
        )
        cls.default_irregular_fixture = next(
            fixture for fixture in cls.fixtures if fixture.page_id == "exp28_irregular_spill14_seed1"
        )

    def test_spill14_start_state_stays_unarmed(self) -> None:
        slot = _build_slot(
            self.spill14_failure_fixture,
            slot_id="exp55_start_state_001",
            pattern_label="append_hot_region",
            target_operation_count=61,
        )
        state = exp55._build_initial_state(
            slot,
            guarded_predictions=self.guarded_predictions,
            stack_name=exp55.GUARDED_V6_STACK,
        )

        self.assertEqual(state.backing_format, exp55.OPERATOR_AWARE_PARTIAL_TAIL_FORMAT)
        self.assertNotIn(WRITE_LOCAL_TAIL_MODE, state.backing_page._encoding.line_modes)
        self.assertEqual(state.backing_page._encoding.inline_raw_line_indices, ())
        self.assertEqual(getattr(state.backing_page, "_exp55_reserved_bytes", 0), 0)

    def test_exp55_keeps_rescue_and_lowers_tail_commit_bytes(self) -> None:
        slot = _build_slot(
            self.spill14_failure_fixture,
            slot_id="exp55_partial_commit_001",
            pattern_label="append_hot_region",
            target_operation_count=61,
        )
        case = exp30._build_long_mixed_trace_case(
            self.spill14_failure_fixture.sample_bytes,
            pattern_label="append_hot_region",
            target_operation_count=61,
        )
        exp53_state = exp53._build_initial_state(
            slot,
            guarded_predictions=self.guarded_predictions,
            stack_name=exp53.GUARDED_V6_STACK,
        )
        exp55_state = exp55._build_initial_state(
            slot,
            guarded_predictions=self.guarded_predictions,
            stack_name=exp55.GUARDED_V6_STACK,
        )

        for step_index, ((query, _truth_digest, _truth_bytes_after), mixed_step) in enumerate(
            zip(slot.canonical_steps, case.steps),
            start=1,
        ):
            if exp30._is_read_query(query):
                continue

            exp53_preview, exp53_used_preview = exp53.exp49._execute_write_preview_with_tier_b(
                exp53_state.backing_page,
                query,
            )
            exp55_preview, exp55_used_preview = exp55.exp49._execute_write_preview_with_tier_b(
                exp55_state.backing_page,
                query,
            )

            exp53_outcome = exp53._try_update_compressed_backing(
                exp53_state,
                query=query,
                access_index=step_index,
                preview_outcome=exp53_preview if exp53_used_preview else None,
            )
            exp55_outcome = exp55._try_update_compressed_backing(
                exp55_state,
                query=query,
                access_index=step_index,
                preview_outcome=exp55_preview if exp55_used_preview else None,
            )

            line_index = query.logical_index // WORDS_PER_LINE
            if (
                step_index == 49
                and mixed_step.operator == "point_increment_word"
                and mixed_step.value_case == "small_in_range_update"
                and line_index == 31
            ):
                self.assertTrue(exp53_outcome.success)
                self.assertTrue(exp55_outcome.success)
                self.assertTrue(exp55.exp49._backing_is_compressed(exp55_state))
                self.assertFalse(exp55.exp49._hot_copy_active(exp55_state))
                self.assertEqual(
                    getattr(exp55_state.backing_page, "_exp55_reserved_bytes", 0),
                    exp55.OPERATOR_AWARE_TAIL_ARMED_RESERVE_BYTES,
                )
                self.assertEqual(exp55_state.backing_page._encoding.inline_raw_line_indices, ())
                self.assertGreaterEqual(
                    sum(1 for mode in exp55_state.backing_page._encoding.line_modes if mode == WRITE_LOCAL_TAIL_MODE),
                    1,
                )
                self.assertIsNotNone(exp53_outcome.execution)
                self.assertIsNotNone(exp55_outcome.execution)
                self.assertLess(
                    exp55_outcome.execution.bytes_touched_proxy,
                    exp53_outcome.execution.bytes_touched_proxy,
                )
                break
        else:
            self.fail("Did not reach the expected Exp55 spill14 partial-tail commit step.")

    def test_guarded_spill16_control_path_stays_clean(self) -> None:
        slot = _build_slot(
            self.default_irregular_fixture,
            slot_id="exp55_spill16_smoke_001",
            pattern_label="append_hot_region",
            target_operation_count=48,
        )

        slot_rows, summary = exp55._simulate_backing_pool(
            pool_name="exp55_smoke_pool",
            stack_name=exp55.GUARDED_V7_STACK,
            slots=[slot],
            access_schedule=[slot.slot_id] * slot.target_operation_count,
            hot_window_budget=1,
            compressed_slot_budget_reference=4,
            guarded_predictions=self.guarded_predictions,
        )

        self.assertTrue(summary.exact_correct)
        self.assertEqual(summary.hot_materialization_count, 0)
        self.assertEqual(summary.format_promotion_count, 0)
        self.assertEqual(summary.model_name, exp55.OPERATOR_AWARE_FAMILY_REDESIGN_V2_MODEL)
        self.assertEqual(len(slot_rows), 1)


if __name__ == "__main__":
    unittest.main()
