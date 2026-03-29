from __future__ import annotations

import unittest
from types import SimpleNamespace

from benchmarks.realworld import controller_frontier_depth_v1 as exp41
from benchmarks.realworld import controller_deployment_v1 as exp30
from benchmarks.realworld import stack_frontier_interface_v1 as exp42
from benchmarks.realworld import stack_broader_v3 as exp28
from benchmarks.realworld.operator_probes import _run_mixed_trace_raw_baseline
from benchmarks.realworld.residency_policy import PagePoolSlot


class _FakePage:
    def __init__(self, page_bytes: bytes, stored_size: int, metadata_bytes: int = 64) -> None:
        self._page_bytes = page_bytes
        self._stored_size = stored_size
        self._metadata_bytes = metadata_bytes
        self.is_promoted = False

    def decompress(self) -> bytes:
        return self._page_bytes

    def stats(self):
        return SimpleNamespace(stored_size=self._stored_size, metadata_bytes=self._metadata_bytes, notes={})


def _preview(page_bytes: bytes, *, bytes_saved: int = 1120, headroom_remaining: int = 2) -> exp42.AdmissionPreview:
    return exp42.AdmissionPreview(
        success=True,
        next_format="IRREGULAR_LINE_V6_SPILL16",
        next_page=_FakePage(page_bytes, stored_size=4096 - bytes_saved),
        current_bytes=page_bytes,
        bytes_saved=bytes_saved,
        visible_headroom_kind="spill_lines",
        visible_headroom_used=16 - headroom_remaining,
        visible_headroom_remaining=headroom_remaining,
        visible_headroom_limit=16,
        repack_bytes_touched_proxy=4096,
        repack_metadata_access_bytes_proxy=64,
        repack_decode_work_proxy=512,
        repack_write_amplification_proxy=4096 - bytes_saved,
    )


def _candidate_state(page_bytes: bytes, *, reuse_bucket: int = 0) -> exp42.ControllerPageState:
    return exp42.ControllerPageState(
        slot_id="candidate",
        raw_size_bytes=4096,
        current_format="RAW",
        page=_FakePage(page_bytes, stored_size=4096),
        routed_family_label="mixed-irregular",
        routed_format_name="IRREGULAR_LINE_V6_SPILL16",
        ever_compressed=True,
        last_eviction_reason="controller_eviction",
        reuse_bucket=reuse_bucket,
    )


def _resident_state(
    page_bytes: bytes,
    *,
    stored_size: int,
    slot_id: str,
    reuse_bucket: int = 0,
    routed_format_name: str = "IRREGULAR_LINE_V6_SPILL16",
) -> exp42.ControllerPageState:
    return exp42.ControllerPageState(
        slot_id=slot_id,
        raw_size_bytes=4096,
        current_format="TEST",
        page=_FakePage(page_bytes, stored_size=stored_size),
        routed_family_label="mixed-irregular",
        routed_format_name=routed_format_name,
        last_access_tick=10,
        reuse_bucket=reuse_bucket,
    )


class StackFrontierInterfaceV1Test(unittest.TestCase):
    def test_active_slot_lru_matches_exp41_on_frontier_smoke(self) -> None:
        fixtures, guarded_predictions = exp28._load_validation_inputs(list(exp28.DEFAULT_BROADER_RUNS))
        fixture = next(fixture for fixture in fixtures if fixture.page_id == "exp28_irregular_spill14_seed1")
        case = exp30._build_long_mixed_trace_case(
            fixture.sample_bytes,
            pattern_label="append_hot_region",
            target_operation_count=192,
        )
        _, canonical_steps = _run_mixed_trace_raw_baseline(sample_bytes=fixture.sample_bytes, case=case)
        slot = PagePoolSlot(
            pool_name="exp42_frontier_smoke",
            slot_id="exp42_frontier_smoke_001",
            probe_family_label=fixture.probe_family_label,
            pattern_label="append_hot_region",
            fixture=fixture,
            target_operation_count=192,
            canonical_steps=canonical_steps,
        )
        access_schedule = [slot.slot_id] * 192

        _exp41_rows, _exp41_slots, exp41_summary = exp41._simulate_pool(
            pool_name="exp42_frontier_smoke",
            policy=exp41.POLICY_BY_NAME[exp41.ACTIVE_SLOT_LRU],
            stack_name=exp30.GUARDED_V7_STACK,
            slots=[slot],
            access_schedule=access_schedule,
            compressed_slot_budget=1,
            guarded_predictions=guarded_predictions,
        )
        _exp42_rows, _exp42_slots, exp42_summary = exp42._simulate_pool(
            pool_name="exp42_frontier_smoke",
            policy=exp42.POLICY_BY_NAME[exp42.ACTIVE_SLOT_LRU],
            stack_name=exp30.GUARDED_V7_STACK,
            slots=[slot],
            access_schedule=access_schedule,
            compressed_slot_budget=1,
            guarded_predictions=guarded_predictions,
        )

        self.assertEqual(exp42_summary.effective_capacity_multiplier, exp41_summary.effective_capacity_multiplier)
        self.assertEqual(exp42_summary.controller_eviction_count, exp41_summary.controller_eviction_count)
        self.assertEqual(exp42_summary.admission_rejection_rate, exp41_summary.admission_rejection_rate)
        self.assertEqual(exp42_summary.format_promotion_rate, exp41_summary.format_promotion_rate)

    def test_top2_frontier_rejects_when_preview_only_beats_weakest(self) -> None:
        page_bytes = bytes(4096)
        states = {
            "candidate": _candidate_state(page_bytes),
            "resident_a": _resident_state(page_bytes, stored_size=4096 - 1000, slot_id="resident_a"),
            "resident_b": _resident_state(page_bytes, stored_size=4096 - 1144, slot_id="resident_b"),
        }

        admitted, override_used = exp42._should_admit_preview(
            states,
            current_slot_id="candidate",
            compressed_slot_budget=2,
            preview=_preview(page_bytes, bytes_saved=1120),
            policy=exp42.POLICY_BY_NAME[exp42.TOP2_FRONTIER_GAIN_V1],
        )

        self.assertFalse(admitted)
        self.assertFalse(override_used)

    def test_top2_frontier_admits_when_preview_beats_second_weakest(self) -> None:
        page_bytes = bytes(4096)
        states = {
            "candidate": _candidate_state(page_bytes),
            "resident_a": _resident_state(page_bytes, stored_size=4096 - 1000, slot_id="resident_a"),
            "resident_b": _resident_state(page_bytes, stored_size=4096 - 1144, slot_id="resident_b"),
        }

        admitted, override_used = exp42._should_admit_preview(
            states,
            current_slot_id="candidate",
            compressed_slot_budget=2,
            preview=_preview(page_bytes, bytes_saved=1200),
            policy=exp42.POLICY_BY_NAME[exp42.TOP2_FRONTIER_GAIN_V1],
        )

        self.assertTrue(admitted)
        self.assertFalse(override_used)

    def test_frontier_value_density_uses_reuse_bucket(self) -> None:
        page_bytes = bytes(4096)
        states = {
            "candidate": _candidate_state(page_bytes, reuse_bucket=3),
            "resident_a": _resident_state(page_bytes, stored_size=4096 - 1000, slot_id="resident_a", reuse_bucket=0),
            "resident_b": _resident_state(page_bytes, stored_size=4096 - 1200, slot_id="resident_b", reuse_bucket=0),
        }

        admitted, override_used = exp42._should_admit_preview(
            states,
            current_slot_id="candidate",
            compressed_slot_budget=2,
            preview=_preview(page_bytes, bytes_saved=1100),
            policy=exp42.POLICY_BY_NAME[exp42.FRONTIER_VALUE_DENSITY_V1],
        )

        self.assertTrue(admitted)
        self.assertFalse(override_used)


if __name__ == "__main__":
    unittest.main()
