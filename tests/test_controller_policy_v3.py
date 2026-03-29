from __future__ import annotations

import unittest
from types import SimpleNamespace

from benchmarks.realworld import controller_deployment_v1 as exp30
from benchmarks.realworld import controller_policy_v3 as exp32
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
        return SimpleNamespace(stored_size=self._stored_size, metadata_bytes=self._metadata_bytes)


class ControllerPolicyV3Test(unittest.TestCase):
    def test_active_slot_lru_matches_exp30_on_frontier_smoke(self) -> None:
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
            pool_name="exp32_frontier_smoke",
            slot_id="exp32_frontier_smoke_001",
            probe_family_label=fixture.probe_family_label,
            pattern_label="append_hot_region",
            fixture=fixture,
            target_operation_count=192,
            canonical_steps=canonical_steps,
        )
        access_schedule = [slot.slot_id] * 192

        _exp30_rows, exp30_summary = exp30._simulate_pool(
            pool_name="exp32_frontier_smoke",
            stack_name=exp30.GUARDED_V7_STACK,
            slots=[slot],
            access_schedule=access_schedule,
            compressed_slot_budget=1,
            guarded_predictions=guarded_predictions,
        )
        _exp32_rows, exp32_summary = exp32._simulate_pool(
            pool_name="exp32_frontier_smoke",
            policy=exp32.POLICY_BY_NAME[exp32.ACTIVE_SLOT_LRU],
            stack_name=exp30.GUARDED_V7_STACK,
            slots=[slot],
            access_schedule=access_schedule,
            compressed_slot_budget=1,
            guarded_predictions=guarded_predictions,
        )

        self.assertEqual(exp32_summary.effective_capacity_multiplier, exp30_summary.effective_capacity_multiplier)
        self.assertEqual(exp32_summary.controller_eviction_count, exp30_summary.controller_eviction_count)
        self.assertEqual(exp32_summary.format_promotion_count, exp30_summary.format_promotion_count)
        self.assertEqual(exp32_summary.recompress_success_rate, exp30_summary.recompress_success_rate)

    def test_byte_gain_policy_rejects_weaker_candidate_when_budget_is_full(self) -> None:
        page_bytes = bytes(4096)
        states = {
            "candidate": exp32.ControllerPageState(
                slot_id="candidate",
                raw_size_bytes=4096,
                current_format="RAW",
                page=_FakePage(page_bytes, stored_size=4096),
                routed_family_label="mixed-irregular",
                routed_format_name="IRREGULAR_LINE_V5_SPILL14",
            ),
            "resident_strong": exp32.ControllerPageState(
                slot_id="resident_strong",
                raw_size_bytes=4096,
                current_format="TEST",
                page=_FakePage(page_bytes, stored_size=1800),
                routed_family_label="mixed-irregular",
                routed_format_name="TEST",
                last_access_tick=20,
            ),
            "resident_weak": exp32.ControllerPageState(
                slot_id="resident_weak",
                raw_size_bytes=4096,
                current_format="TEST",
                page=_FakePage(page_bytes, stored_size=2600),
                routed_family_label="mixed-irregular",
                routed_format_name="TEST",
                last_access_tick=10,
            ),
        }
        preview = exp32.AdmissionPreview(
            success=True,
            next_format="TEST",
            next_page=_FakePage(page_bytes, stored_size=2900),
            current_bytes=page_bytes,
            bytes_saved=1196,
            repack_bytes_touched_proxy=4096,
            repack_metadata_access_bytes_proxy=64,
            repack_decode_work_proxy=512,
            repack_write_amplification_proxy=2900,
        )

        admitted = exp32._should_admit_preview(
            states,
            current_slot_id="candidate",
            compressed_slot_budget=2,
            preview=preview,
            policy=exp32.POLICY_BY_NAME[exp32.BYTE_GAIN_ADMISSION_V1],
        )

        self.assertFalse(admitted)
        self.assertEqual(
            exp32._select_eviction_slot_id(
                states,
                current_slot_id="candidate",
                policy=exp32.POLICY_BY_NAME[exp32.BYTE_GAIN_ADMISSION_V1],
            ),
            "resident_weak",
        )

    def test_risk_priority_policy_prefers_spill16_over_higher_savings_structured_page(self) -> None:
        page_bytes = bytes(4096)
        states = {
            "candidate": exp32.ControllerPageState(
                slot_id="candidate",
                raw_size_bytes=4096,
                current_format="RAW",
                page=_FakePage(page_bytes, stored_size=4096),
                routed_family_label="mixed-irregular",
                routed_format_name="IRREGULAR_LINE_V6_SPILL16",
            ),
            "resident": exp32.ControllerPageState(
                slot_id="resident",
                raw_size_bytes=4096,
                current_format="STRUCTURED_DELTA_V3_SLOT8",
                page=_FakePage(page_bytes, stored_size=2688),
                routed_family_label="pointer-rich",
                routed_format_name="STRUCTURED_DELTA_V3_SLOT8",
                last_access_tick=10,
            ),
        }
        preview = exp32.AdmissionPreview(
            success=True,
            next_format="IRREGULAR_LINE_V6_SPILL16",
            next_page=_FakePage(page_bytes, stored_size=2816),
            current_bytes=page_bytes,
            bytes_saved=1280,
            repack_bytes_touched_proxy=4096,
            repack_metadata_access_bytes_proxy=64,
            repack_decode_work_proxy=512,
            repack_write_amplification_proxy=2816,
        )

        self.assertTrue(
            exp32._should_admit_preview(
                states,
                current_slot_id="candidate",
                compressed_slot_budget=1,
                preview=preview,
                policy=exp32.POLICY_BY_NAME[exp32.RISK_TIER_PRIORITY_V1],
            )
        )
        self.assertFalse(
            exp32._should_admit_preview(
                states,
                current_slot_id="candidate",
                compressed_slot_budget=1,
                preview=preview,
                policy=exp32.POLICY_BY_NAME[exp32.RISK_TIER_TIEBREAK_V1],
            )
        )


if __name__ == "__main__":
    unittest.main()
