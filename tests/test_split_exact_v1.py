from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from benchmarks.realworld.collect import collect_trace_run
from benchmarks.realworld.split_architecture_v1 import run_split_architecture_v1
from simulator.page_formats.split_exact_v1 import SplitExactFormat


FIXTURE_ROOT = Path(__file__).resolve().parent.parent / "benchmarks" / "realworld" / "fixtures"


def _words_to_bytes(words: list[int]) -> bytes:
    return b"".join(int(word & ((1 << 64) - 1)).to_bytes(8, byteorder="little", signed=False) for word in words)


class SplitExactV1Test(unittest.TestCase):
    def test_split_exact_routes_structured_and_irregular_families(self) -> None:
        page_bytes = _words_to_bytes([100 + index for index in range(64)])

        structured_page = SplitExactFormat("pointer-rich").compress(page_bytes)
        irregular_page = SplitExactFormat("mixed-irregular").compress(page_bytes)

        self.assertEqual(structured_page.routed_format_name, "STRUCTURED_DELTA_V1")
        self.assertEqual(irregular_page.routed_format_name, "IRREGULAR_LINE_V1")
        self.assertEqual(structured_page.decompress(), page_bytes)
        self.assertEqual(irregular_page.decompress(), page_bytes)

    def test_split_architecture_benchmark_runs_on_checked_fixtures(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_root = Path(temp_dir)
            pointer_run = collect_trace_run(
                workload="pointer-heavy",
                source_path=FIXTURE_ROOT / "pointer_heavy_export",
                run_id="pointer_exp10_test_run",
                trace_root=trace_root,
            )
            delta_run = collect_trace_run(
                workload="delta-heavy",
                source_path=FIXTURE_ROOT / "delta_heavy_export",
                run_id="delta_exp10_test_run",
                trace_root=trace_root,
            )
            mixed_run = collect_trace_run(
                workload="mixed-irregular",
                source_path=FIXTURE_ROOT / "mixed_irregular_export",
                run_id="mixed_exp10_test_run",
                trace_root=trace_root,
            )

            mixed_rows, mixed_summary_rows, pool_slot_rows, pool_summary_rows, policy_comparison_rows = run_split_architecture_v1(
                [pointer_run, delta_run, mixed_run]
            )

            self.assertTrue(mixed_rows)
            self.assertTrue(pool_slot_rows)
            self.assertTrue(policy_comparison_rows)
            self.assertTrue(all(row.exact_correct for row in mixed_rows))
            self.assertTrue(all(row.exact_correct for row in pool_slot_rows))

            mixed_by_key = {
                (row.probe_family_label, row.format_name, row.pattern_label): row
                for row in mixed_summary_rows
            }
            self.assertEqual(
                mixed_by_key[("pointer-rich", "SPLIT_EXACT_V1", "pointer_churn_hotset")].average_operations_before_raw_promotion,
                mixed_by_key[("pointer-rich", "STRUCTURED_DELTA_V1", "pointer_churn_hotset")].average_operations_before_raw_promotion,
            )
            self.assertEqual(
                mixed_by_key[("mixed-irregular", "SPLIT_EXACT_V1", "pointer_churn_hotset")].average_operations_before_raw_promotion,
                mixed_by_key[("mixed-irregular", "IRREGULAR_LINE_V1", "pointer_churn_hotset")].average_operations_before_raw_promotion,
            )

            pool_by_key = {(row.pool_name, row.format_name): row for row in pool_summary_rows}
            self.assertGreater(
                pool_by_key[("balanced_structured_irregular_pages", "SPLIT_EXACT_V1")].effective_capacity_multiplier,
                pool_by_key[("balanced_structured_irregular_pages", "IRREGULAR_LINE_V1")].effective_capacity_multiplier,
            )
            self.assertGreater(
                pool_by_key[("churn_heavy_mix", "SPLIT_EXACT_V1")].effective_capacity_multiplier,
                pool_by_key[("churn_heavy_mix", "IRREGULAR_LINE_V1")].effective_capacity_multiplier,
            )
            self.assertEqual(
                pool_by_key[("mostly_structured_pages", "SPLIT_EXACT_V1")].effective_capacity_multiplier,
                pool_by_key[("mostly_structured_pages", "STRUCTURED_DELTA_V1")].effective_capacity_multiplier,
            )

            policy_by_pool = {row.pool_name: row for row in policy_comparison_rows}
            self.assertGreater(policy_by_pool["balanced_structured_irregular_pages"].split_minus_current_capacity_multiplier, 0.0)
            self.assertGreater(policy_by_pool["churn_heavy_mix"].split_minus_best_single_capacity_multiplier, 0.0)


if __name__ == "__main__":
    unittest.main()
