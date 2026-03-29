from __future__ import annotations

import unittest
from unittest.mock import patch

from benchmarks.realworld import bounded_exact_patch_overlay_v1 as exp45
from benchmarks.realworld import controller_deployment_v1 as exp30
from benchmarks.realworld import stack_broader_v3 as exp28
from benchmarks.realworld.operator_probes import _run_mixed_trace_raw_baseline
from benchmarks.realworld.residency_policy import PagePoolSlot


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
        pool_name="exp45_smoke_pool",
        slot_id=slot_id,
        probe_family_label=fixture.probe_family_label,
        pattern_label=pattern_label,
        fixture=fixture,
        target_operation_count=target_operation_count,
        canonical_steps=canonical_steps,
    )


class BoundedExactPatchOverlayV1Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixtures, cls.guarded_predictions = exp28._load_validation_inputs(list(exp28.DEFAULT_BROADER_RUNS))
        cls.irregular_fixture = next(
            fixture for fixture in cls.fixtures if fixture.page_id == "exp28_irregular_spill14_seed1"
        )

    def test_hot_window_budget_derivation_is_small_and_bounded(self) -> None:
        self.assertEqual(exp45._derive_hot_window_budget(28), 7)
        self.assertEqual(exp45._derive_hot_window_budget(32), 8)
        self.assertEqual(exp45._derive_hot_window_budget(40), 10)

    def test_guarded_spill16_keeps_direct_fast_path_without_overlay(self) -> None:
        slot = _build_slot(
            self.irregular_fixture,
            slot_id="exp45_smoke_001",
            pattern_label="append_hot_region",
            target_operation_count=24,
        )
        state = exp45._build_initial_state(
            slot,
            guarded_predictions=self.guarded_predictions,
            stack_name=exp45.GUARDED_V7_STACK,
        )

        write_step_index = next(
            index
            for index, (query, _digest, _bytes_after) in enumerate(slot.canonical_steps)
            if not exp30._is_read_query(query)
        )
        query, truth_digest, truth_page_bytes_after_step = slot.canonical_steps[write_step_index]

        update_outcome = exp45._try_update_compressed_backing(
            state,
            query=query,
            access_index=write_step_index + 1,
        )

        self.assertTrue(update_outcome.success)
        self.assertFalse(exp45._hot_copy_active(state))
        self.assertFalse(exp45._overlay_active(state))
        self.assertEqual(update_outcome.execution.result_digest, truth_digest)
        self.assertEqual(update_outcome.preview.updated_page_bytes, truth_page_bytes_after_step)
        self.assertEqual(state.backing_page.decompress(), truth_page_bytes_after_step)

    def test_guarded_spill14_allocates_overlay_before_hot_copy(self) -> None:
        slot = _build_slot(
            self.irregular_fixture,
            slot_id="exp45_smoke_101",
            pattern_label="append_hot_region",
            target_operation_count=48,
        )

        slot_rows, summary = exp45._simulate_backing_pool(
            pool_name="exp45_smoke_pool",
            stack_name=exp45.GUARDED_V6_STACK,
            slots=[slot],
            access_schedule=[slot.slot_id] * slot.target_operation_count,
            hot_window_budget=1,
            compressed_slot_budget_reference=4,
            guarded_predictions=self.guarded_predictions,
        )

        self.assertTrue(summary.exact_correct)
        self.assertGreater(summary.backing_update_fallback_count, 0)
        self.assertGreater(summary.overlay_allocation_count, 0)
        self.assertGreater(summary.overlay_hit_rate, 0.0)
        self.assertEqual(summary.hot_materialization_after_backing_fail_count, 0)
        self.assertEqual(summary.hot_materialization_count, 0)
        self.assertEqual(summary.overlay_overflow_count, 0)
        self.assertEqual(len(slot_rows), 1)

    def test_overlay_overflow_falls_back_to_existing_hot_copy_path(self) -> None:
        slot = _build_slot(
            self.irregular_fixture,
            slot_id="exp45_smoke_201",
            pattern_label="append_hot_region",
            target_operation_count=48,
        )

        with patch.object(exp45, "OVERLAY_MAX_LINES", 0):
            slot_rows, summary = exp45._simulate_backing_pool(
                pool_name="exp45_smoke_pool",
                stack_name=exp45.GUARDED_V6_STACK,
                slots=[slot],
                access_schedule=[slot.slot_id] * slot.target_operation_count,
                hot_window_budget=1,
                compressed_slot_budget_reference=4,
                guarded_predictions=self.guarded_predictions,
            )

        self.assertTrue(summary.exact_correct)
        self.assertGreater(summary.overlay_overflow_count, 0)
        self.assertGreater(summary.hot_materialization_after_backing_fail_count, 0)
        self.assertGreater(summary.hot_materialization_count, 0)
        self.assertGreater(summary.fraction_accesses_served_from_hot_window, 0.0)
        self.assertEqual(len(slot_rows), 1)


if __name__ == "__main__":
    unittest.main()
