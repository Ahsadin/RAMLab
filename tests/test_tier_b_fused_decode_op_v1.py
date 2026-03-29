from __future__ import annotations

import unittest

from benchmarks.realworld import controller_deployment_v1 as exp30
from benchmarks.realworld import stack_broader_v3 as exp28
from benchmarks.realworld import tier_b_fused_decode_op_v1 as exp46
from benchmarks.realworld.operator_probes import _run_mixed_trace_raw_baseline, words_from_page
from benchmarks.realworld.residency_policy import PagePoolSlot
from simulator.operators.word64 import EqualityFirstMatchQuery, PointReadWordQuery
from simulator.page_formats.fixed_size_line import WORDS_PER_LINE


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
        pool_name="exp46_smoke_pool",
        slot_id=slot_id,
        probe_family_label=fixture.probe_family_label,
        pattern_label=pattern_label,
        fixture=fixture,
        target_operation_count=target_operation_count,
        canonical_steps=canonical_steps,
    )


class TierBFusedDecodeOpV1Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixtures, cls.guarded_predictions = exp28._load_validation_inputs(list(exp28.DEFAULT_BROADER_RUNS))
        cls.irregular_fixture = next(
            fixture for fixture in cls.fixtures if fixture.page_id == "exp28_irregular_spill14_seed1"
        )

    def _build_irregular_state(self, stack_name: str) -> exp46.WorkingSetPageState:
        slot = _build_slot(
            self.irregular_fixture,
            slot_id=f"{stack_name}_smoke_slot",
            pattern_label="append_hot_region",
            target_operation_count=24,
        )
        state = exp46._build_initial_state(
            slot,
            guarded_predictions=self.guarded_predictions,
            stack_name=stack_name,
        )
        self.assertTrue(exp46._backing_is_compressed(state))
        self.assertNotEqual(state.backing_format, "RAW")
        return state

    def _choose_nontrivial_line_index(self, page: object) -> int:
        return next(
            (
                line_index
                for line_index, mode in enumerate(page._encoding.line_modes)
                if mode != 0
            ),
            0,
        )

    def test_hot_window_budget_derivation_is_small_and_bounded(self) -> None:
        self.assertEqual(exp46._derive_hot_window_budget(28), 7)
        self.assertEqual(exp46._derive_hot_window_budget(32), 8)
        self.assertEqual(exp46._derive_hot_window_budget(40), 10)

    def test_irregular_tier_b_point_read_stays_exact_and_touches_fewer_bytes(self) -> None:
        state = self._build_irregular_state(exp46.GUARDED_V6_STACK)
        page = state.backing_page
        line_index = self._choose_nontrivial_line_index(page)
        query = PointReadWordQuery(logical_index=(line_index * WORDS_PER_LINE) + min(3, WORDS_PER_LINE - 1))

        baseline = exp46.exp29.exp23._execute_read(state.backing_format, page, query)
        tier_b_execution, used_tier_b = exp46._execute_read_with_tier_b(state.backing_format, page, query)

        self.assertTrue(used_tier_b)
        self.assertEqual(tier_b_execution.result_digest, baseline.result_digest)
        self.assertLess(tier_b_execution.bytes_touched_proxy, baseline.bytes_touched_proxy)

    def test_irregular_tier_b_equality_first_match_stays_exact_and_touches_fewer_bytes(self) -> None:
        state = self._build_irregular_state(exp46.GUARDED_V6_STACK)
        page = state.backing_page
        line_index = self._choose_nontrivial_line_index(page)
        logical_index = (line_index * WORDS_PER_LINE) + min(4, WORDS_PER_LINE - 1)
        query = EqualityFirstMatchQuery(target=words_from_page(page.decompress())[logical_index])

        baseline = exp46.exp29.exp23._execute_read(state.backing_format, page, query)
        tier_b_execution, used_tier_b = exp46._execute_read_with_tier_b(state.backing_format, page, query)

        self.assertTrue(used_tier_b)
        self.assertEqual(tier_b_execution.result_digest, baseline.result_digest)
        self.assertLess(tier_b_execution.bytes_touched_proxy, baseline.bytes_touched_proxy)

    def test_guarded_spill16_pool_uses_tier_b_without_hurting_write_path(self) -> None:
        slot = _build_slot(
            self.irregular_fixture,
            slot_id="exp46_spill16_smoke_001",
            pattern_label="append_hot_region",
            target_operation_count=48,
        )

        slot_rows, summary = exp46._simulate_backing_pool(
            pool_name="exp46_smoke_pool",
            stack_name=exp46.GUARDED_V7_STACK,
            slots=[slot],
            access_schedule=[slot.slot_id] * slot.target_operation_count,
            hot_window_budget=1,
            compressed_slot_budget_reference=4,
            guarded_predictions=self.guarded_predictions,
        )

        self.assertTrue(summary.exact_correct)
        self.assertGreater(summary.tier_b_hit_count, 0)
        self.assertGreater(summary.backing_update_success_count, 0)
        self.assertEqual(summary.hot_materialization_count, 0)
        self.assertEqual(summary.format_promotion_count, 0)
        self.assertEqual(len(slot_rows), 1)
        self.assertGreater(slot_rows[0].tier_b_hit_rate, 0.0)


if __name__ == "__main__":
    unittest.main()
