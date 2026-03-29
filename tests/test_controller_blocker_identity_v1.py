from __future__ import annotations

import unittest
from types import SimpleNamespace

from benchmarks.realworld import controller_blocker_identity_v1 as exp40
from benchmarks.realworld import controller_deployment_v1 as exp30
from benchmarks.realworld import controller_blocker_signature_v1 as exp38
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


def _near_miss_preview(
    page_bytes: bytes,
    *,
    bytes_saved: int = 1120,
    headroom_remaining: int = 2,
) -> exp40.AdmissionPreview:
    return exp40.AdmissionPreview(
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
    blocker_tier: str,
    blocker_signature: str,
    blocker_slot_id: str = "resident",
    continuity_count: int = 0,
    rejected_margin: int = -24,
    rejection_count: int = 1,
) -> exp40.ControllerPageState:
    return exp40.ControllerPageState(
        slot_id="candidate",
        raw_size_bytes=4096,
        current_format="RAW",
        page=_FakePage(page_bytes, stored_size=4096),
        routed_family_label="mixed-irregular",
        routed_format_name="IRREGULAR_LINE_V6_SPILL16",
        ever_compressed=True,
        last_eviction_reason="controller_eviction",
        last_visible_headroom_kind="spill_lines",
        last_visible_headroom_used=14,
        last_visible_headroom_remaining=2,
        last_visible_headroom_limit=16,
        last_rejected_byte_margin=rejected_margin,
        last_rejected_preview_class=preview_class,
        last_rejected_blocker_tier=blocker_tier,
        last_rejected_blocker_signature=blocker_signature,
        last_rejected_blocker_slot_id=blocker_slot_id,
        recent_reentry_rejection_count=rejection_count,
        recent_blocker_continuity_count=continuity_count,
    )


def _resident_state(
    page_bytes: bytes,
    *,
    stored_size: int,
    slot_id: str = "resident",
    routed_format_name: str = "IRREGULAR_LINE_V6_SPILL16",
) -> exp40.ControllerPageState:
    return exp40.ControllerPageState(
        slot_id=slot_id,
        raw_size_bytes=4096,
        current_format="TEST",
        page=_FakePage(page_bytes, stored_size=stored_size),
        routed_family_label="mixed-irregular",
        routed_format_name=routed_format_name,
        last_access_tick=10,
    )


class ControllerBlockerIdentityV1Test(unittest.TestCase):
    def test_active_slot_lru_matches_exp38_on_frontier_smoke(self) -> None:
        fixtures, guarded_predictions = exp28._load_validation_inputs(list(exp28.DEFAULT_BROADER_RUNS))
        fixture = next(fixture for fixture in fixtures if fixture.page_id == "exp28_irregular_spill14_seed1")
        case = exp30._build_long_mixed_trace_case(
            fixture.sample_bytes,
            pattern_label="append_hot_region",
            target_operation_count=192,
        )
        _, canonical_steps = _run_mixed_trace_raw_baseline(sample_bytes=fixture.sample_bytes, case=case)
        slot = PagePoolSlot(
            pool_name="exp40_frontier_smoke",
            slot_id="exp40_frontier_smoke_001",
            probe_family_label=fixture.probe_family_label,
            pattern_label="append_hot_region",
            fixture=fixture,
            target_operation_count=192,
            canonical_steps=canonical_steps,
        )
        access_schedule = [slot.slot_id] * 192

        _exp38_rows, _exp38_slots, exp38_summary = exp38._simulate_pool(
            pool_name="exp40_frontier_smoke",
            policy=exp38.POLICY_BY_NAME[exp38.ACTIVE_SLOT_LRU],
            stack_name=exp30.GUARDED_V7_STACK,
            slots=[slot],
            access_schedule=access_schedule,
            compressed_slot_budget=1,
            guarded_predictions=guarded_predictions,
        )
        _exp39_rows, _exp39_slots, exp40_summary = exp40._simulate_pool(
            pool_name="exp40_frontier_smoke",
            policy=exp40.POLICY_BY_NAME[exp40.ACTIVE_SLOT_LRU],
            stack_name=exp30.GUARDED_V7_STACK,
            slots=[slot],
            access_schedule=access_schedule,
            compressed_slot_budget=1,
            guarded_predictions=guarded_predictions,
        )

        self.assertEqual(exp40_summary.effective_capacity_multiplier, exp38_summary.effective_capacity_multiplier)
        self.assertEqual(exp40_summary.controller_eviction_count, exp38_summary.controller_eviction_count)
        self.assertEqual(exp40_summary.admission_rejection_rate, exp38_summary.admission_rejection_rate)
        self.assertEqual(exp40_summary.format_promotion_rate, exp38_summary.format_promotion_rate)

    def test_blocker_identity_helper_detects_same_slot(self) -> None:
        state = _candidate_state(
            bytes(4096),
            preview_class=exp40.PREVIEW_CLASS_SPILL16_ONLY,
            blocker_tier=exp40.BLOCKER_TIER_SMALL_BYTES,
            blocker_signature="irregular:1144",
            blocker_slot_id="resident_a",
        )
        self.assertTrue(exp40._blocker_continuity_match(state, "IRREGULAR_LINE_V6_SPILL16", 1144))
        self.assertFalse(exp40._blocker_continuity_match(state, "IRREGULAR_LINE_V6_SPILL16", 1120))
        self.assertTrue(exp40._blocker_identity_match(state, "resident_a"))
        self.assertFalse(exp40._blocker_identity_match(state, "resident_b"))
        self.assertEqual(
            exp40._blocker_signature_from_resident("IRREGULAR_LINE_V6_SPILL16", 1144),
            "irregular:1144",
        )

    def test_blocker_identity_retry2_waits_for_second_continuity_step(self) -> None:
        page_bytes = bytes(4096)
        states = {
            "candidate": _candidate_state(
                page_bytes,
                preview_class=exp40.PREVIEW_CLASS_SPILL16_ONLY,
                blocker_tier=exp40.BLOCKER_TIER_SMALL_BYTES,
                blocker_signature="irregular:1144",
                blocker_slot_id="resident",
                continuity_count=1,
                rejection_count=1,
            ),
            "resident": _resident_state(page_bytes, stored_size=4096 - 1144),
        }

        admitted, override_used = exp40._should_admit_preview(
            states,
            current_slot_id="candidate",
            compressed_slot_budget=1,
            preview=_near_miss_preview(page_bytes),
            policy=exp40.POLICY_BY_NAME[exp40.RETAINED_BLOCKER_IDENTITY_RETRY2_V1],
        )

        self.assertFalse(admitted)
        self.assertFalse(override_used)

    def test_blocker_identity_retry1_overrides_after_one_continuity_step(self) -> None:
        page_bytes = bytes(4096)
        states = {
            "candidate": _candidate_state(
                page_bytes,
                preview_class=exp40.PREVIEW_CLASS_SPILL16_ONLY,
                blocker_tier=exp40.BLOCKER_TIER_SMALL_BYTES,
                blocker_signature="irregular:1144",
                blocker_slot_id="resident",
                continuity_count=1,
                rejection_count=1,
            ),
            "resident": _resident_state(page_bytes, stored_size=4096 - 1144),
        }

        admitted, override_used = exp40._should_admit_preview(
            states,
            current_slot_id="candidate",
            compressed_slot_budget=1,
            preview=_near_miss_preview(page_bytes),
            policy=exp40.POLICY_BY_NAME[exp40.RETAINED_BLOCKER_IDENTITY_RETRY1_V1],
        )

        self.assertTrue(admitted)
        self.assertTrue(override_used)

    def test_blocker_identity_retry1_rejects_without_continuity_count(self) -> None:
        page_bytes = bytes(4096)
        states = {
            "candidate": _candidate_state(
                page_bytes,
                preview_class=exp40.PREVIEW_CLASS_SPILL16_ONLY,
                blocker_tier=exp40.BLOCKER_TIER_SMALL_BYTES,
                blocker_signature="irregular:1144",
                blocker_slot_id="resident",
                continuity_count=0,
                rejection_count=1,
            ),
            "resident": _resident_state(page_bytes, stored_size=4096 - 1144),
        }

        admitted, override_used = exp40._should_admit_preview(
            states,
            current_slot_id="candidate",
            compressed_slot_budget=1,
            preview=_near_miss_preview(page_bytes),
            policy=exp40.POLICY_BY_NAME[exp40.RETAINED_BLOCKER_IDENTITY_RETRY1_V1],
        )

        self.assertFalse(admitted)
        self.assertFalse(override_used)

    def test_blocker_identity_retry1_rejects_if_current_blocker_slot_changes(self) -> None:
        page_bytes = bytes(4096)
        states = {
            "candidate": _candidate_state(
                page_bytes,
                preview_class=exp40.PREVIEW_CLASS_SPILL16_ONLY,
                blocker_tier=exp40.BLOCKER_TIER_SMALL_BYTES,
                blocker_signature="irregular:1144",
                blocker_slot_id="resident_a",
                continuity_count=1,
                rejection_count=1,
            ),
            "resident": _resident_state(
                page_bytes,
                stored_size=4096 - 1144,
                slot_id="resident_b",
            ),
        }

        admitted, override_used = exp40._should_admit_preview(
            states,
            current_slot_id="candidate",
            compressed_slot_budget=1,
            preview=_near_miss_preview(page_bytes),
            policy=exp40.POLICY_BY_NAME[exp40.RETAINED_BLOCKER_IDENTITY_RETRY1_V1],
        )

        self.assertFalse(admitted)
        self.assertFalse(override_used)

    def test_blocker_identity_retry1_still_requires_preview_class_and_margin_gate(self) -> None:
        page_bytes = bytes(4096)
        states = {
            "candidate": _candidate_state(
                page_bytes,
                preview_class=exp40.PREVIEW_CLASS_GENERIC_MARGIN_MISS,
                blocker_tier=exp40.BLOCKER_TIER_SMALL_BYTES,
                blocker_signature="irregular:1144",
                blocker_slot_id="resident",
                continuity_count=1,
                rejected_margin=-24,
                rejection_count=1,
            ),
            "resident": _resident_state(page_bytes, stored_size=4096 - 1144),
        }

        admitted, override_used = exp40._should_admit_preview(
            states,
            current_slot_id="candidate",
            compressed_slot_budget=1,
            preview=_near_miss_preview(page_bytes, bytes_saved=1096),
            policy=exp40.POLICY_BY_NAME[exp40.RETAINED_BLOCKER_IDENTITY_RETRY1_V1],
        )

        self.assertFalse(admitted)
        self.assertFalse(override_used)


if __name__ == "__main__":
    unittest.main()
