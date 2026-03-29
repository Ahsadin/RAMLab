from __future__ import annotations

import unittest

from benchmarks.realworld import controller_deployment_v1 as exp30
from benchmarks.realworld import stack_broader_v3 as exp28
from benchmarks.realworld.operator_probes import _run_mixed_trace_raw_baseline
from benchmarks.realworld.residency_policy import PagePoolSlot


class ControllerDeploymentV1Test(unittest.TestCase):
    def test_build_long_mixed_trace_case_supports_lengths_above_128(self) -> None:
        fixtures, _guarded_predictions = exp28._load_validation_inputs(list(exp28.DEFAULT_BROADER_RUNS))
        fixture = next(fixture for fixture in fixtures if fixture.page_id == "exp28_irregular_spill14_seed1")

        case = exp30._build_long_mixed_trace_case(
            fixture.sample_bytes,
            pattern_label="append_hot_region",
            target_operation_count=192,
        )

        self.assertEqual(case.pattern_label, "append_hot_region")
        self.assertEqual(case.target_operation_count, 192)
        self.assertEqual(len(case.steps), 192)
        self.assertEqual(case.trace_label, "append_hot_region_192")

    def test_guarded_spill16_clears_controller_reentry_frontier_that_spill14_keeps(self) -> None:
        fixtures, guarded_predictions = exp28._load_validation_inputs(list(exp28.DEFAULT_BROADER_RUNS))
        fixture = next(fixture for fixture in fixtures if fixture.page_id == "exp28_irregular_spill14_seed1")
        case = exp30._build_long_mixed_trace_case(
            fixture.sample_bytes,
            pattern_label="append_hot_region",
            target_operation_count=192,
        )
        _, canonical_steps = _run_mixed_trace_raw_baseline(
            sample_bytes=fixture.sample_bytes,
            case=case,
        )
        slot = PagePoolSlot(
            pool_name="controller_frontier_smoke",
            slot_id="controller_frontier_smoke_001",
            probe_family_label=fixture.probe_family_label,
            pattern_label="append_hot_region",
            fixture=fixture,
            target_operation_count=192,
            canonical_steps=canonical_steps,
        )
        access_schedule = [slot.slot_id] * 192

        _v6_slot_rows, v6_summary = exp30._simulate_pool(
            pool_name="controller_frontier_smoke",
            stack_name=exp30.GUARDED_V6_STACK,
            slots=[slot],
            access_schedule=access_schedule,
            compressed_slot_budget=1,
            guarded_predictions=guarded_predictions,
        )
        _v7_slot_rows, v7_summary = exp30._simulate_pool(
            pool_name="controller_frontier_smoke",
            stack_name=exp30.GUARDED_V7_STACK,
            slots=[slot],
            access_schedule=access_schedule,
            compressed_slot_budget=1,
            guarded_predictions=guarded_predictions,
        )

        self.assertTrue(v6_summary.exact_correct)
        self.assertTrue(v7_summary.exact_correct)
        self.assertGreater(v6_summary.format_promotion_count, 0)
        self.assertEqual(v7_summary.format_promotion_count, 0)
        self.assertGreater(v7_summary.effective_capacity_multiplier, v6_summary.effective_capacity_multiplier)


if __name__ == "__main__":
    unittest.main()
