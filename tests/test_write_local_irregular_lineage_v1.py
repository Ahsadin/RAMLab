from __future__ import annotations

import unittest

from benchmarks.realworld import controller_deployment_v1 as exp30
from benchmarks.realworld import stack_broader_v3 as exp28
from benchmarks.realworld import write_aware_page_family_redesign_v1 as exp50
from benchmarks.realworld import write_local_irregular_lineage_v1 as exp51
from benchmarks.realworld.operator_probes import _run_mixed_trace_raw_baseline
from benchmarks.realworld.residency_policy import PagePoolSlot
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
        pool_name="exp51_smoke_pool",
        slot_id=slot_id,
        probe_family_label=fixture.probe_family_label,
        pattern_label=pattern_label,
        fixture=fixture,
        target_operation_count=target_operation_count,
        canonical_steps=canonical_steps,
    )


class WriteLocalIrregularLineageV1Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixtures, cls.guarded_predictions = exp28._load_validation_inputs(list(exp28.DEFAULT_BROADER_RUNS))
        cls.spill14_failure_fixture = next(
            fixture for fixture in cls.fixtures if fixture.page_id == "exp28_irregular_spill14_seed13"
        )
        cls.default_irregular_fixture = next(
            fixture for fixture in cls.fixtures if fixture.page_id == "exp28_irregular_spill14_seed1"
        )

    def test_exp49_failure_signature_replay_still_points_to_structure_shift_tail_cliff(self) -> None:
        slot = _build_slot(
            self.spill14_failure_fixture,
            slot_id="exp51_signature_smoke_001",
            pattern_label="append_hot_region",
            target_operation_count=48,
        )
        signature = exp50._replay_exp49_failure_signature(
            slot,
            guarded_predictions=self.guarded_predictions,
            failure_kinds=[
                {
                    "failure_kind": "backing_demotion_promotion",
                    "first_failure_access": "3737",
                },
                {
                    "failure_kind": "dirty_demotion_never_recovers",
                    "first_failure_access": "3737",
                },
            ],
        )

        self.assertEqual(signature.operator, "compare_and_swap_word")
        self.assertEqual(signature.value_case, "structure_shift_update")
        self.assertEqual(signature.logical_index, 255)
        self.assertEqual(signature.line_index, 31)
        self.assertEqual(signature.required_spill_lines_after_preview, 15)
        self.assertEqual(signature.backing_path, "PROMOTE_RAW")

    def test_write_local_spill14_replays_failure_step_without_hot_copy(self) -> None:
        slot = _build_slot(
            self.spill14_failure_fixture,
            slot_id="exp51_rescue_smoke_001",
            pattern_label="append_hot_region",
            target_operation_count=48,
        )
        case = exp30._build_long_mixed_trace_case(
            self.spill14_failure_fixture.sample_bytes,
            pattern_label="append_hot_region",
            target_operation_count=48,
        )
        state = exp51._build_initial_state(
            slot,
            guarded_predictions=self.guarded_predictions,
            stack_name=exp51.GUARDED_V6_STACK,
        )

        checked_target_step = False
        for step_index, ((query, _truth_digest, _truth_bytes_after), mixed_step) in enumerate(
            zip(slot.canonical_steps, case.steps),
            start=1,
        ):
            if exp30._is_read_query(query):
                continue
            preview_outcome, used_preview = exp51.exp49._execute_write_preview_with_tier_b(
                state.backing_page,
                query,
            )
            outcome = exp51._try_update_compressed_backing(
                state,
                query=query,
                access_index=step_index,
                preview_outcome=preview_outcome if used_preview else None,
            )
            self.assertTrue(outcome.success, msg=f"step {step_index} should stay on compressed backing")
            if mixed_step.operator == "compare_and_swap_word" and mixed_step.value_case == "structure_shift_update":
                checked_target_step = True
                self.assertTrue(exp51.exp49._backing_is_compressed(state))
                self.assertFalse(exp51.exp49._hot_copy_active(state))
                self.assertEqual(state.backing_format, exp51.WRITE_LOCAL_SPILL14_FORMAT)
                self.assertEqual(state.backing_page._encoding.line_modes[31], WRITE_LOCAL_TAIL_MODE)
                self.assertEqual(len(state.backing_page._encoding.inline_raw_line_indices), 0)
                self.assertTrue(state.backing_page._encoding.allow_write_local_tail_mode)
                break

        self.assertTrue(checked_target_step)

    def test_guarded_spill16_control_path_stays_clean(self) -> None:
        slot = _build_slot(
            self.default_irregular_fixture,
            slot_id="exp51_spill16_smoke_001",
            pattern_label="append_hot_region",
            target_operation_count=48,
        )

        slot_rows, summary = exp51._simulate_backing_pool(
            pool_name="exp51_smoke_pool",
            stack_name=exp51.GUARDED_V7_STACK,
            slots=[slot],
            access_schedule=[slot.slot_id] * slot.target_operation_count,
            hot_window_budget=1,
            compressed_slot_budget_reference=4,
            guarded_predictions=self.guarded_predictions,
        )

        self.assertTrue(summary.exact_correct)
        self.assertEqual(summary.hot_materialization_count, 0)
        self.assertEqual(summary.format_promotion_count, 0)
        self.assertEqual(summary.model_name, exp51.WRITE_LOCAL_IRREGULAR_LINEAGE_MODEL)
        self.assertEqual(len(slot_rows), 1)


if __name__ == "__main__":
    unittest.main()
