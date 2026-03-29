from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from benchmarks.realworld.collect import collect_trace_run
from benchmarks.realworld.structured_family_v3 import run_structured_family_v3
from simulator.page_formats.structured_delta_v3 import StructuredDeltaV3Format


FIXTURE_ROOT = Path(__file__).resolve().parent.parent / "benchmarks" / "realworld" / "fixtures"


def _words_to_bytes(words: list[int]) -> bytes:
    return b"".join(int(word & ((1 << 64) - 1)).to_bytes(8, byteorder="little", signed=False) for word in words)


class StructuredDeltaV3Test(unittest.TestCase):
    def test_structured_delta_v3_encodes_three_wide_deltas_exactly(self) -> None:
        words = [100 + index for index in range(512)]
        words[508] = 100_000
        words[509] = 200_000
        words[510] = 300_000
        page = StructuredDeltaV3Format(max_wide_delta_slots=3).compress(_words_to_bytes(words))

        self.assertFalse(page.is_promoted)
        self.assertEqual(page.decompress(), _words_to_bytes(words))
        self.assertEqual(page._encoding.wide_delta_indices, (508, 509, 510))
        self.assertEqual(page._encoding.max_wide_delta_slots, 3)

    def test_structured_delta_v3_direct_writes_use_configured_slot_budget(self) -> None:
        words = [100 + index for index in range(512)]
        page = StructuredDeltaV3Format(max_wide_delta_slots=4).compress(_words_to_bytes(words))

        outcomes = [
            page.point_write_word(508, 100_000),
            page.point_write_word(509, 200_000),
            page.point_write_word(510, 300_000),
            page.point_write_word(511, 400_000),
        ]

        self.assertTrue(all(outcome.path == "DIRECT_COMPRESSED" for outcome in outcomes))
        self.assertFalse(page.is_promoted)
        self.assertEqual(page._encoding.wide_delta_indices, (508, 509, 510, 511))

    def test_structured_delta_v3_benchmark_search_finds_slot8_winner(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_root = Path(temp_dir)
            pointer_run = collect_trace_run(
                workload="pointer-heavy",
                source_path=FIXTURE_ROOT / "pointer_heavy_export",
                run_id="pointer_exp22_test_run",
                trace_root=trace_root,
            )
            delta_run = collect_trace_run(
                workload="delta-heavy",
                source_path=FIXTURE_ROOT / "delta_heavy_export",
                run_id="delta_exp22_test_run",
                trace_root=trace_root,
            )
            mixed_run = collect_trace_run(
                workload="mixed-irregular",
                source_path=FIXTURE_ROOT / "mixed_irregular_export",
                run_id="mixed_exp22_test_run",
                trace_root=trace_root,
            )

            (
                update_rows,
                update_summary_rows,
                mixed_rows,
                mixed_summary_rows,
                pool_slot_rows,
                pool_summary_rows,
                candidate_summary_rows,
            ) = run_structured_family_v3([pointer_run, delta_run, mixed_run])

            self.assertTrue(update_rows)
            self.assertTrue(mixed_rows)
            self.assertTrue(pool_slot_rows)
            self.assertTrue(pool_summary_rows)
            self.assertEqual(len(candidate_summary_rows), 3)
            self.assertTrue(all(row.exact_correct for row in candidate_summary_rows))

            by_name = {row.candidate_name: row for row in candidate_summary_rows}
            slot3 = by_name["STRUCTURED_DELTA_V3_SLOT3"]
            slot4 = by_name["STRUCTURED_DELTA_V3_SLOT4"]
            slot8 = by_name["STRUCTURED_DELTA_V3_SLOT8"]

            self.assertGreater(slot3.update_mixed_hot_cold_earliest_collapse_step, 27)
            self.assertGreater(slot3.mixed_bursty_earliest_promotion_step, 60)

            self.assertEqual(slot4.update_mixed_hot_cold_earliest_collapse_step, 0)
            self.assertEqual(slot4.mixed_mixed_hot_cold_earliest_promotion_step, 0)
            self.assertGreater(slot4.update_bursty_earliest_collapse_step, 48)

            self.assertEqual(slot8.update_mixed_hot_cold_earliest_collapse_step, 0)
            self.assertEqual(slot8.update_bursty_earliest_collapse_step, 0)
            self.assertEqual(slot8.mixed_mixed_hot_cold_earliest_promotion_step, 0)
            self.assertEqual(slot8.mixed_bursty_earliest_promotion_step, 0)
            self.assertGreater(slot8.mostly_structured_guarded_minus_baseline, 0.0)
            self.assertEqual(slot8.verdict, "winner")


if __name__ == "__main__":
    unittest.main()
