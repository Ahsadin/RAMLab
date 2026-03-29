from __future__ import annotations

import unittest

from benchmarks.realworld import backing_compressed_working_set_v1 as exp43
from benchmarks.realworld import controller_deployment_v1 as exp30
from benchmarks.realworld import irregular_boundary_v3 as exp29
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
        pool_name="exp43_smoke_pool",
        slot_id=slot_id,
        probe_family_label=fixture.probe_family_label,
        pattern_label=pattern_label,
        fixture=fixture,
        target_operation_count=target_operation_count,
        canonical_steps=canonical_steps,
    )


class BackingCompressedWorkingSetV1Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixtures, cls.guarded_predictions = exp28._load_validation_inputs(list(exp28.DEFAULT_BROADER_RUNS))
        cls.irregular_fixture = next(
            fixture for fixture in cls.fixtures if fixture.page_id == "exp28_irregular_spill14_seed1"
        )

    def test_hot_window_budget_derivation_is_small_and_bounded(self) -> None:
        self.assertEqual(exp43._derive_hot_window_budget(28), 7)
        self.assertEqual(exp43._derive_hot_window_budget(32), 8)
        self.assertEqual(exp43._derive_hot_window_budget(40), 10)

    def test_dirty_hot_demotion_recompresses_back_into_guarded_spill16_backing(self) -> None:
        slot = _build_slot(
            self.irregular_fixture,
            slot_id="exp43_smoke_001",
            pattern_label="append_hot_region",
            target_operation_count=24,
        )
        state = exp43._build_initial_state(
            slot,
            guarded_predictions=self.guarded_predictions,
            stack_name=exp43.GUARDED_V7_STACK,
        )
        self.assertTrue(exp43._backing_is_compressed(state))

        write_step_index = next(
            index for index, (query, _digest, _bytes_after) in enumerate(slot.canonical_steps) if not exp30._is_read_query(query)
        )
        query, _truth_digest, truth_page_bytes_after_step = slot.canonical_steps[write_step_index]
        materialize_outcome = exp43._materialize_hot_copy(state)
        self.assertTrue(materialize_outcome.success)
        self.assertTrue(exp43._hot_copy_active(state))

        preview, _execution, _path = exp29.exp23._execute_actual_update("RAW", state.hot_page, query)
        state.hot_dirty = True
        demotion_outcome = exp43._demote_hot_copy(
            state,
            reason="hot_window_eviction",
            access_index=write_step_index + 1,
        )

        self.assertTrue(demotion_outcome.success)
        self.assertTrue(exp43._backing_is_compressed(state))
        self.assertEqual(state.successful_demotion_recompress_count, 1)
        self.assertEqual(state.backing_page.decompress(), truth_page_bytes_after_step)
        self.assertEqual(preview.updated_page_bytes, truth_page_bytes_after_step)

    def test_backing_pool_keeps_exactness_while_evicting_hot_copies(self) -> None:
        first_slot = _build_slot(
            self.irregular_fixture,
            slot_id="exp43_smoke_101",
            pattern_label="append_hot_region",
            target_operation_count=48,
        )
        second_slot = _build_slot(
            self.irregular_fixture,
            slot_id="exp43_smoke_102",
            pattern_label="pointer_churn_hotset",
            target_operation_count=48,
        )
        access_schedule = [slot_id for _ in range(48) for slot_id in (first_slot.slot_id, second_slot.slot_id)]

        slot_rows, summary = exp43._simulate_backing_pool(
            pool_name="exp43_smoke_pool",
            stack_name=exp43.GUARDED_V7_STACK,
            slots=[first_slot, second_slot],
            access_schedule=access_schedule,
            hot_window_budget=1,
            compressed_slot_budget_reference=4,
            guarded_predictions=self.guarded_predictions,
        )

        self.assertTrue(summary.exact_correct)
        self.assertGreater(summary.controller_eviction_count, 0)
        self.assertGreater(summary.successful_demotion_recompress_count, 0)
        self.assertGreater(summary.fraction_accesses_served_from_hot_window, 0.0)
        self.assertEqual(len(slot_rows), 2)


if __name__ == "__main__":
    unittest.main()
