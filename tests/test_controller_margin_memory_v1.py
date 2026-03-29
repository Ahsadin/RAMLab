from __future__ import annotations

import unittest
from types import SimpleNamespace

from benchmarks.realworld import controller_deployment_v1 as exp30
from benchmarks.realworld import controller_margin_memory_v1 as exp35
from benchmarks.realworld import controller_short_history_v1 as exp34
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


class ControllerMarginMemoryV1Test(unittest.TestCase):
    def test_active_slot_lru_matches_exp34_on_frontier_smoke(self) -> None:
        fixtures, guarded_predictions = exp28._load_validation_inputs(list(exp28.DEFAULT_BROADER_RUNS))
        fixture = next(fixture for fixture in fixtures if fixture.page_id == "exp28_irregular_spill14_seed1")
        case = exp30._build_long_mixed_trace_case(
            fixture.sample_bytes,
            pattern_label="append_hot_region",
            target_operation_count=192,
        )
        _, canonical_steps = _run_mixed_trace_raw_baseline(sample_bytes=fixture.sample_bytes, case=case)
        slot = PagePoolSlot(
            pool_name="exp35_frontier_smoke",
            slot_id="exp35_frontier_smoke_001",
            probe_family_label=fixture.probe_family_label,
            pattern_label="append_hot_region",
            fixture=fixture,
            target_operation_count=192,
            canonical_steps=canonical_steps,
        )
        access_schedule = [slot.slot_id] * 192

        _exp34_rows, _exp34_slots, exp34_summary = exp34._simulate_pool(
            pool_name="exp35_frontier_smoke",
            policy=exp34.POLICY_BY_NAME[exp34.ACTIVE_SLOT_LRU],
            stack_name=exp30.GUARDED_V7_STACK,
            slots=[slot],
            access_schedule=access_schedule,
            compressed_slot_budget=1,
            guarded_predictions=guarded_predictions,
        )
        _exp35_rows, _exp35_slots, exp35_summary = exp35._simulate_pool(
            pool_name="exp35_frontier_smoke",
            policy=exp35.POLICY_BY_NAME[exp35.ACTIVE_SLOT_LRU],
            stack_name=exp30.GUARDED_V7_STACK,
            slots=[slot],
            access_schedule=access_schedule,
            compressed_slot_budget=1,
            guarded_predictions=guarded_predictions,
        )

        self.assertEqual(exp35_summary.effective_capacity_multiplier, exp34_summary.effective_capacity_multiplier)
        self.assertEqual(exp35_summary.controller_eviction_count, exp34_summary.controller_eviction_count)
        self.assertEqual(exp35_summary.admission_rejection_rate, exp34_summary.admission_rejection_rate)
        self.assertEqual(exp35_summary.format_promotion_rate, exp34_summary.format_promotion_rate)

    def test_margin_retry2_waits_for_second_rejected_near_miss(self) -> None:
        page_bytes = bytes(4096)
        states = {
            "candidate": exp35.ControllerPageState(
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
                last_rejected_byte_margin=-48,
                recent_reentry_rejection_count=1,
            ),
            "resident": exp35.ControllerPageState(
                slot_id="resident",
                raw_size_bytes=4096,
                current_format="TEST",
                page=_FakePage(page_bytes, stored_size=2816),
                routed_family_label="mixed-irregular",
                routed_format_name="IRREGULAR_LINE_V5_SPILL14",
                last_access_tick=10,
            ),
        }
        preview = exp35.AdmissionPreview(
            success=True,
            next_format="IRREGULAR_LINE_V6_SPILL16",
            next_page=_FakePage(page_bytes, stored_size=2864),
            current_bytes=page_bytes,
            bytes_saved=1232,
            visible_headroom_kind="spill_lines",
            visible_headroom_used=15,
            visible_headroom_remaining=1,
            visible_headroom_limit=16,
            repack_bytes_touched_proxy=4096,
            repack_metadata_access_bytes_proxy=64,
            repack_decode_work_proxy=512,
            repack_write_amplification_proxy=2864,
        )

        admitted, override_used = exp35._should_admit_preview(
            states,
            current_slot_id="candidate",
            compressed_slot_budget=1,
            preview=preview,
            policy=exp35.POLICY_BY_NAME[exp35.RETAINED_MARGIN_RETRY2_V1],
        )

        self.assertFalse(admitted)
        self.assertFalse(override_used)

    def test_margin_retry1_overrides_for_negative_near_miss(self) -> None:
        page_bytes = bytes(4096)
        states = {
            "candidate": exp35.ControllerPageState(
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
                last_rejected_byte_margin=-48,
                recent_reentry_rejection_count=1,
            ),
            "resident": exp35.ControllerPageState(
                slot_id="resident",
                raw_size_bytes=4096,
                current_format="TEST",
                page=_FakePage(page_bytes, stored_size=2816),
                routed_family_label="mixed-irregular",
                routed_format_name="IRREGULAR_LINE_V5_SPILL14",
                last_access_tick=10,
            ),
        }
        preview = exp35.AdmissionPreview(
            success=True,
            next_format="IRREGULAR_LINE_V6_SPILL16",
            next_page=_FakePage(page_bytes, stored_size=2864),
            current_bytes=page_bytes,
            bytes_saved=1232,
            visible_headroom_kind="spill_lines",
            visible_headroom_used=15,
            visible_headroom_remaining=1,
            visible_headroom_limit=16,
            repack_bytes_touched_proxy=4096,
            repack_metadata_access_bytes_proxy=64,
            repack_decode_work_proxy=512,
            repack_write_amplification_proxy=2864,
        )

        admitted, override_used = exp35._should_admit_preview(
            states,
            current_slot_id="candidate",
            compressed_slot_budget=1,
            preview=preview,
            policy=exp35.POLICY_BY_NAME[exp35.RETAINED_MARGIN_RETRY1_V1],
        )

        self.assertTrue(admitted)
        self.assertTrue(override_used)

    def test_margin_retry1_requires_negative_margin_within_metadata_band(self) -> None:
        page_bytes = bytes(4096)
        preview = exp35.AdmissionPreview(
            success=True,
            next_format="IRREGULAR_LINE_V6_SPILL16",
            next_page=_FakePage(page_bytes, stored_size=2864),
            current_bytes=page_bytes,
            bytes_saved=1232,
            visible_headroom_kind="spill_lines",
            visible_headroom_used=15,
            visible_headroom_remaining=1,
            visible_headroom_limit=16,
            repack_bytes_touched_proxy=4096,
            repack_metadata_access_bytes_proxy=64,
            repack_decode_work_proxy=512,
            repack_write_amplification_proxy=2864,
        )
        for rejected_margin in (0, -96):
            states = {
                "candidate": exp35.ControllerPageState(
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
                    recent_reentry_rejection_count=1,
                ),
                "resident": exp35.ControllerPageState(
                    slot_id="resident",
                    raw_size_bytes=4096,
                    current_format="TEST",
                    page=_FakePage(page_bytes, stored_size=2816),
                    routed_family_label="mixed-irregular",
                    routed_format_name="IRREGULAR_LINE_V5_SPILL14",
                    last_access_tick=10,
                ),
            }
            admitted, override_used = exp35._should_admit_preview(
                states,
                current_slot_id="candidate",
                compressed_slot_budget=1,
                preview=preview,
                policy=exp35.POLICY_BY_NAME[exp35.RETAINED_MARGIN_RETRY1_V1],
            )

            self.assertFalse(admitted)
            self.assertFalse(override_used)

    def test_margin_retry1_requires_current_margin_not_worse_than_retained_snapshot(self) -> None:
        page_bytes = bytes(4096)
        states = {
            "candidate": exp35.ControllerPageState(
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
                last_rejected_byte_margin=-24,
                recent_reentry_rejection_count=1,
            ),
            "resident": exp35.ControllerPageState(
                slot_id="resident",
                raw_size_bytes=4096,
                current_format="TEST",
                page=_FakePage(page_bytes, stored_size=2816),
                routed_family_label="mixed-irregular",
                routed_format_name="IRREGULAR_LINE_V5_SPILL14",
                last_access_tick=10,
            ),
        }
        preview = exp35.AdmissionPreview(
            success=True,
            next_format="IRREGULAR_LINE_V6_SPILL16",
            next_page=_FakePage(page_bytes, stored_size=2912),
            current_bytes=page_bytes,
            bytes_saved=1184,
            visible_headroom_kind="spill_lines",
            visible_headroom_used=15,
            visible_headroom_remaining=1,
            visible_headroom_limit=16,
            repack_bytes_touched_proxy=4096,
            repack_metadata_access_bytes_proxy=64,
            repack_decode_work_proxy=512,
            repack_write_amplification_proxy=2912,
        )

        admitted, override_used = exp35._should_admit_preview(
            states,
            current_slot_id="candidate",
            compressed_slot_budget=1,
            preview=preview,
            policy=exp35.POLICY_BY_NAME[exp35.RETAINED_MARGIN_RETRY1_V1],
        )

        self.assertFalse(admitted)
        self.assertFalse(override_used)


if __name__ == "__main__":
    unittest.main()
