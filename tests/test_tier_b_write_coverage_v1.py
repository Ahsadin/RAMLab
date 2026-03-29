from __future__ import annotations

import unittest

from benchmarks.realworld import controller_deployment_v1 as exp30
from benchmarks.realworld import stack_broader_v3 as exp28
from benchmarks.realworld import tier_b_write_coverage_v1 as exp49
from benchmarks.realworld.operator_probes import _run_mixed_trace_raw_baseline, words_from_page
from benchmarks.realworld.residency_policy import PagePoolSlot
from simulator.operators.word64 import CompareAndSwapWordQuery, PointIncrementWordQuery, PointWriteWordQuery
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
        pool_name="exp49_smoke_pool",
        slot_id=slot_id,
        probe_family_label=fixture.probe_family_label,
        pattern_label=pattern_label,
        fixture=fixture,
        target_operation_count=target_operation_count,
        canonical_steps=canonical_steps,
    )


class TierBWriteCoverageV1Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixtures, cls.guarded_predictions = exp28._load_validation_inputs(list(exp28.DEFAULT_BROADER_RUNS))
        cls.irregular_fixture = next(
            fixture for fixture in cls.fixtures if fixture.page_id == "exp28_irregular_spill14_seed1"
        )

    def _build_irregular_state(self, stack_name: str) -> exp49.WorkingSetPageState:
        slot = _build_slot(
            self.irregular_fixture,
            slot_id=f"{stack_name}_smoke_slot",
            pattern_label="append_hot_region",
            target_operation_count=24,
        )
        state = exp49._build_initial_state(
            slot,
            guarded_predictions=self.guarded_predictions,
            stack_name=stack_name,
        )
        self.assertTrue(exp49._backing_is_compressed(state))
        self.assertNotEqual(state.backing_format, "RAW")
        return state

    def _clone_backing_page(self, state: exp49.WorkingSetPageState) -> object:
        cloned_format, cloned_page, started_compressed, _note = exp49.exp29._compress_underlying_format(
            state.backing_format,
            state.backing_page.decompress(),
        )
        self.assertTrue(started_compressed)
        self.assertEqual(cloned_format, state.backing_format)
        return cloned_page

    def _choose_logical_index(self, page: object) -> int:
        line_index = next(
            (
                index
                for index, mode in enumerate(page._encoding.line_modes)
                if mode != 0
            ),
            0,
        )
        return (line_index * WORDS_PER_LINE) + min(3, WORDS_PER_LINE - 1)

    def test_hot_window_budget_derivation_is_small_and_bounded(self) -> None:
        self.assertEqual(exp49._derive_hot_window_budget(28), 7)
        self.assertEqual(exp49._derive_hot_window_budget(32), 8)
        self.assertEqual(exp49._derive_hot_window_budget(40), 10)

    def test_changed_point_write_fused_commit_stays_exact_and_touches_fewer_bytes(self) -> None:
        state = self._build_irregular_state(exp49.GUARDED_V6_STACK)
        logical_index = self._choose_logical_index(state.backing_page)
        current = words_from_page(state.backing_page.decompress())[logical_index]
        query = PointWriteWordQuery(logical_index=logical_index, value=(current ^ 0x55AA55AA55AA55AA) & ((1 << 64) - 1))

        preview_outcome, used_preview = exp49._execute_write_preview_with_tier_b(state.backing_page, query)
        fused_execution, next_page, used_fused = exp49._execute_write_fused_commit_with_tier_b(
            state.backing_page,
            query,
            preview_outcome,
        )
        baseline_page = self._clone_backing_page(state)
        baseline_preview, baseline_execution, _path = exp49.exp29.exp23._execute_actual_update(
            state.backing_format,
            baseline_page,
            query,
        )

        self.assertTrue(used_preview)
        self.assertTrue(preview_outcome.preview.changed)
        self.assertTrue(used_fused)
        self.assertIsNotNone(next_page)
        self.assertEqual(preview_outcome.preview.updated_page_bytes, baseline_preview.updated_page_bytes)
        self.assertEqual(next_page.decompress(), baseline_preview.updated_page_bytes)
        self.assertEqual(fused_execution.result_digest, baseline_execution.result_digest)
        self.assertLess(fused_execution.bytes_touched_proxy, baseline_execution.bytes_touched_proxy)

    def test_changed_point_increment_fused_commit_stays_exact_and_touches_fewer_bytes(self) -> None:
        state = self._build_irregular_state(exp49.GUARDED_V6_STACK)
        logical_index = self._choose_logical_index(state.backing_page)
        query = PointIncrementWordQuery(logical_index=logical_index, delta=1)

        preview_outcome, used_preview = exp49._execute_write_preview_with_tier_b(state.backing_page, query)
        fused_execution, next_page, used_fused = exp49._execute_write_fused_commit_with_tier_b(
            state.backing_page,
            query,
            preview_outcome,
        )
        baseline_page = self._clone_backing_page(state)
        baseline_preview, baseline_execution, _path = exp49.exp29.exp23._execute_actual_update(
            state.backing_format,
            baseline_page,
            query,
        )

        self.assertTrue(used_preview)
        self.assertTrue(preview_outcome.preview.changed)
        self.assertTrue(used_fused)
        self.assertIsNotNone(next_page)
        self.assertEqual(preview_outcome.preview.updated_page_bytes, baseline_preview.updated_page_bytes)
        self.assertEqual(next_page.decompress(), baseline_preview.updated_page_bytes)
        self.assertEqual(fused_execution.result_digest, baseline_execution.result_digest)
        self.assertLess(fused_execution.bytes_touched_proxy, baseline_execution.bytes_touched_proxy)

    def test_changed_compare_and_swap_fused_commit_stays_exact_and_touches_fewer_bytes(self) -> None:
        state = self._build_irregular_state(exp49.GUARDED_V6_STACK)
        logical_index = self._choose_logical_index(state.backing_page)
        current = words_from_page(state.backing_page.decompress())[logical_index]
        query = CompareAndSwapWordQuery(
            logical_index=logical_index,
            expected=current,
            new_value=(current + 7) & ((1 << 64) - 1),
        )

        preview_outcome, used_preview = exp49._execute_write_preview_with_tier_b(state.backing_page, query)
        fused_execution, next_page, used_fused = exp49._execute_write_fused_commit_with_tier_b(
            state.backing_page,
            query,
            preview_outcome,
        )
        baseline_page = self._clone_backing_page(state)
        baseline_preview, baseline_execution, _path = exp49.exp29.exp23._execute_actual_update(
            state.backing_format,
            baseline_page,
            query,
        )

        self.assertTrue(used_preview)
        self.assertTrue(preview_outcome.preview.changed)
        self.assertTrue(preview_outcome.preview.compare_and_swap_success)
        self.assertTrue(used_fused)
        self.assertIsNotNone(next_page)
        self.assertEqual(preview_outcome.preview.updated_page_bytes, baseline_preview.updated_page_bytes)
        self.assertEqual(next_page.decompress(), baseline_preview.updated_page_bytes)
        self.assertEqual(fused_execution.result_digest, baseline_execution.result_digest)
        self.assertLess(fused_execution.bytes_touched_proxy, baseline_execution.bytes_touched_proxy)

    def test_guarded_spill16_pool_uses_write_fused_commit_without_hurting_fast_path(self) -> None:
        slot = _build_slot(
            self.irregular_fixture,
            slot_id="exp49_spill16_smoke_001",
            pattern_label="append_hot_region",
            target_operation_count=48,
        )

        slot_rows, summary = exp49._simulate_backing_pool(
            pool_name="exp49_smoke_pool",
            stack_name=exp49.GUARDED_V7_STACK,
            slots=[slot],
            access_schedule=[slot.slot_id] * slot.target_operation_count,
            hot_window_budget=1,
            compressed_slot_budget_reference=4,
            guarded_predictions=self.guarded_predictions,
        )

        self.assertTrue(summary.exact_correct)
        self.assertGreater(summary.tier_b_write_fused_hit_count, 0)
        self.assertGreaterEqual(summary.tier_b_hit_count, summary.tier_b_write_fused_hit_count)
        self.assertEqual(summary.hot_materialization_count, 0)
        self.assertEqual(summary.format_promotion_count, 0)
        self.assertEqual(len(slot_rows), 1)
        self.assertGreater(slot_rows[0].tier_b_write_fused_hit_rate, 0.0)


if __name__ == "__main__":
    unittest.main()
