from __future__ import annotations

import unittest
from types import SimpleNamespace

from benchmarks.realworld import controller_deployment_v1 as exp30
from benchmarks.realworld import controller_margin_memory_v1 as exp35
from benchmarks.realworld import controller_preview_class_v1 as exp36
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


def _near_miss_preview(page_bytes: bytes, *, bytes_saved: int = 1232, headroom_remaining: int = 1) -> exp36.AdmissionPreview:
    return exp36.AdmissionPreview(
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


def _candidate_state(
    page_bytes: bytes,
    *,
    preview_class: str,
    rejected_margin: int = -48,
    rejection_count: int = 1,
) -> exp36.ControllerPageState:
    return exp36.ControllerPageState(
        slot_id="candidate",
        raw_size_bytes=4096,
        current_format="RAW",
        page=_FakePage(page_bytes, stored_size=4096),
        routed_family_label="mixed-irregular",
        routed_format_name="IRREGULAR_LINE_V6_SPILL16",
        ever_compressed=True,
        last_eviction_reason="controller_eviction",
        last_visible_headroom_kind="spill_lines",
        last_visible_headroom_used=15,
        last_visible_headroom_remaining=1,
        last_visible_headroom_limit=16,
        last_rejected_byte_margin=rejected_margin,
        last_rejected_preview_class=preview_class,
        recent_reentry_rejection_count=rejection_count,
    )


def _resident_state(page_bytes: bytes, *, stored_size: int = 2816) -> exp36.ControllerPageState:
    return exp36.ControllerPageState(
        slot_id="resident",
        raw_size_bytes=4096,
        current_format="TEST",
        page=_FakePage(page_bytes, stored_size=stored_size),
        routed_family_label="mixed-irregular",
        routed_format_name="IRREGULAR_LINE_V5_SPILL14",
        last_access_tick=10,
    )


class ControllerPreviewClassV1Test(unittest.TestCase):
    def test_active_slot_lru_matches_exp35_on_frontier_smoke(self) -> None:
        fixtures, guarded_predictions = exp28._load_validation_inputs(list(exp28.DEFAULT_BROADER_RUNS))
        fixture = next(fixture for fixture in fixtures if fixture.page_id == "exp28_irregular_spill14_seed1")
        case = exp30._build_long_mixed_trace_case(
            fixture.sample_bytes,
            pattern_label="append_hot_region",
            target_operation_count=192,
        )
        _, canonical_steps = _run_mixed_trace_raw_baseline(sample_bytes=fixture.sample_bytes, case=case)
        slot = PagePoolSlot(
            pool_name="exp36_frontier_smoke",
            slot_id="exp36_frontier_smoke_001",
            probe_family_label=fixture.probe_family_label,
            pattern_label="append_hot_region",
            fixture=fixture,
            target_operation_count=192,
            canonical_steps=canonical_steps,
        )
        access_schedule = [slot.slot_id] * 192

        _exp35_rows, _exp35_slots, exp35_summary = exp35._simulate_pool(
            pool_name="exp36_frontier_smoke",
            policy=exp35.POLICY_BY_NAME[exp35.ACTIVE_SLOT_LRU],
            stack_name=exp30.GUARDED_V7_STACK,
            slots=[slot],
            access_schedule=access_schedule,
            compressed_slot_budget=1,
            guarded_predictions=guarded_predictions,
        )
        _exp36_rows, _exp36_slots, exp36_summary = exp36._simulate_pool(
            pool_name="exp36_frontier_smoke",
            policy=exp36.POLICY_BY_NAME[exp36.ACTIVE_SLOT_LRU],
            stack_name=exp30.GUARDED_V7_STACK,
            slots=[slot],
            access_schedule=access_schedule,
            compressed_slot_budget=1,
            guarded_predictions=guarded_predictions,
        )

        self.assertEqual(exp36_summary.effective_capacity_multiplier, exp35_summary.effective_capacity_multiplier)
        self.assertEqual(exp36_summary.controller_eviction_count, exp35_summary.controller_eviction_count)
        self.assertEqual(exp36_summary.admission_rejection_rate, exp35_summary.admission_rejection_rate)
        self.assertEqual(exp36_summary.format_promotion_rate, exp35_summary.format_promotion_rate)

    def test_preview_class_helper_marks_spill16_only_near_miss(self) -> None:
        page_bytes = bytes(4096)
        state = _candidate_state(page_bytes, preview_class=exp36.PREVIEW_CLASS_NONE)
        self.assertEqual(
            exp36._rejected_preview_class(state, _near_miss_preview(page_bytes), -48),
            exp36.PREVIEW_CLASS_SPILL16_ONLY,
        )
        self.assertEqual(
            exp36._rejected_preview_class(state, _near_miss_preview(page_bytes, headroom_remaining=0), -48),
            exp36.PREVIEW_CLASS_GENERIC_MARGIN_MISS,
        )

    def test_preview_class_retry2_waits_for_second_rejected_spill16_near_miss(self) -> None:
        page_bytes = bytes(4096)
        states = {
            "candidate": _candidate_state(
                page_bytes,
                preview_class=exp36.PREVIEW_CLASS_SPILL16_ONLY,
                rejection_count=1,
            ),
            "resident": _resident_state(page_bytes),
        }

        admitted, override_used = exp36._should_admit_preview(
            states,
            current_slot_id="candidate",
            compressed_slot_budget=1,
            preview=_near_miss_preview(page_bytes),
            policy=exp36.POLICY_BY_NAME[exp36.RETAINED_PREVIEW_CLASS_RETRY2_V1],
        )

        self.assertFalse(admitted)
        self.assertFalse(override_used)

    def test_preview_class_retry1_overrides_for_retained_spill16_class(self) -> None:
        page_bytes = bytes(4096)
        states = {
            "candidate": _candidate_state(
                page_bytes,
                preview_class=exp36.PREVIEW_CLASS_SPILL16_ONLY,
                rejection_count=1,
            ),
            "resident": _resident_state(page_bytes),
        }

        admitted, override_used = exp36._should_admit_preview(
            states,
            current_slot_id="candidate",
            compressed_slot_budget=1,
            preview=_near_miss_preview(page_bytes),
            policy=exp36.POLICY_BY_NAME[exp36.RETAINED_PREVIEW_CLASS_RETRY1_V1],
        )

        self.assertTrue(admitted)
        self.assertTrue(override_used)

    def test_preview_class_retry1_rejects_generic_margin_miss(self) -> None:
        page_bytes = bytes(4096)
        states = {
            "candidate": _candidate_state(
                page_bytes,
                preview_class=exp36.PREVIEW_CLASS_GENERIC_MARGIN_MISS,
                rejection_count=1,
            ),
            "resident": _resident_state(page_bytes),
        }

        admitted, override_used = exp36._should_admit_preview(
            states,
            current_slot_id="candidate",
            compressed_slot_budget=1,
            preview=_near_miss_preview(page_bytes),
            policy=exp36.POLICY_BY_NAME[exp36.RETAINED_PREVIEW_CLASS_RETRY1_V1],
        )

        self.assertFalse(admitted)
        self.assertFalse(override_used)

    def test_preview_class_retry1_requires_current_margin_not_worse_than_retained_snapshot(self) -> None:
        page_bytes = bytes(4096)
        states = {
            "candidate": _candidate_state(
                page_bytes,
                preview_class=exp36.PREVIEW_CLASS_SPILL16_ONLY,
                rejected_margin=-24,
                rejection_count=1,
            ),
            "resident": _resident_state(page_bytes),
        }

        admitted, override_used = exp36._should_admit_preview(
            states,
            current_slot_id="candidate",
            compressed_slot_budget=1,
            preview=_near_miss_preview(page_bytes, bytes_saved=1208),
            policy=exp36.POLICY_BY_NAME[exp36.RETAINED_PREVIEW_CLASS_RETRY1_V1],
        )

        self.assertFalse(admitted)
        self.assertFalse(override_used)


if __name__ == "__main__":
    unittest.main()
