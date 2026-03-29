from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from benchmarks.realworld.collect import collect_trace_run
from benchmarks.realworld.structured_family_v1 import run_structured_family_v1
from simulator.page_formats.structured_delta_v1 import StructuredDeltaFormat


FIXTURE_ROOT = Path(__file__).resolve().parent.parent / "benchmarks" / "realworld" / "fixtures"


def _words_to_bytes(words: list[int]) -> bytes:
    return b"".join(int(word & ((1 << 64) - 1)).to_bytes(8, byteorder="little", signed=False) for word in words)


class StructuredDeltaV1Test(unittest.TestCase):
    def test_structured_delta_encodes_exception_and_wide_delta_exactly(self) -> None:
        words = [1] + [10_000 + (index % 8) for index in range(1, 63)] + [10_000_000]
        page_bytes = _words_to_bytes(words)
        page = StructuredDeltaFormat().compress(page_bytes)

        self.assertFalse(page.is_promoted)
        self.assertEqual(page.decompress(), page_bytes)
        self.assertEqual(page._encoding.base_exception_index, 0)
        self.assertEqual(page._encoding.base_exception_value, 1)
        self.assertEqual(page._encoding.wide_delta_index, len(words) - 1)

    def test_structured_delta_direct_write_uses_base_exception(self) -> None:
        words = [100 + index for index in range(64)]
        page = StructuredDeltaFormat().compress(_words_to_bytes(words))

        outcome = page.point_write_word(0, 50)

        self.assertEqual(outcome.path, "DIRECT_COMPRESSED")
        self.assertTrue(outcome.changed)
        self.assertFalse(page.is_promoted)
        self.assertEqual(page._encoding.base_exception_index, 0)
        self.assertEqual(page._encoding.base_exception_value, 50)
        self.assertEqual(
            int.from_bytes(page.read(0, 8), byteorder="little", signed=False),
            50,
        )

    def test_structured_delta_direct_write_uses_wide_delta_slot(self) -> None:
        words = [100 + index for index in range(64)]
        page = StructuredDeltaFormat().compress(_words_to_bytes(words))

        outcome = page.point_write_word(63, 100_000)

        self.assertEqual(outcome.path, "DIRECT_COMPRESSED")
        self.assertTrue(outcome.changed)
        self.assertFalse(page.is_promoted)
        self.assertEqual(page._encoding.wide_delta_index, 63)
        self.assertEqual(
            int.from_bytes(page.read(63 * 8, 8), byteorder="little", signed=False),
            100_000,
        )

    def test_structured_family_benchmark_runs_on_checked_fixtures(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_root = Path(temp_dir)
            pointer_run = collect_trace_run(
                workload="pointer-heavy",
                source_path=FIXTURE_ROOT / "pointer_heavy_export",
                run_id="pointer_exp08_test_run",
                trace_root=trace_root,
            )
            delta_run = collect_trace_run(
                workload="delta-heavy",
                source_path=FIXTURE_ROOT / "delta_heavy_export",
                run_id="delta_exp08_test_run",
                trace_root=trace_root,
            )
            mixed_run = collect_trace_run(
                workload="mixed-irregular",
                source_path=FIXTURE_ROOT / "mixed_irregular_export",
                run_id="mixed_exp08_test_run",
                trace_root=trace_root,
            )

            (
                update_rows,
                update_summary_rows,
                mixed_rows,
                mixed_summary_rows,
                pool_slot_rows,
                pool_summary_rows,
            ) = run_structured_family_v1([pointer_run, delta_run, mixed_run])

            self.assertTrue(update_rows)
            self.assertTrue(mixed_rows)
            self.assertTrue(pool_slot_rows)
            self.assertTrue(all(row.exact_correct for row in update_rows))
            self.assertTrue(all(row.exact_correct for row in mixed_rows))
            self.assertTrue(all(row.exact_correct for row in pool_slot_rows))

            pool_by_key = {(row.pool_name, row.format_name): row for row in pool_summary_rows}
            self.assertGreaterEqual(
                pool_by_key[("mostly_structured_pages", "STRUCTURED_DELTA_V1")].effective_capacity_multiplier,
                pool_by_key[("mostly_structured_pages", "BASE_DELTA")].effective_capacity_multiplier,
            )
            self.assertEqual(
                pool_by_key[("balanced_structured_irregular_pages", "STRUCTURED_DELTA_V1")].exact_correct,
                True,
            )

            summary_by_key = {
                (row.probe_family_label, row.format_name, row.pattern_label): row
                for row in mixed_summary_rows
            }
            self.assertEqual(
                summary_by_key[("mixed-irregular", "STRUCTURED_DELTA_V1", "append_hot_region")].fraction_operations_before_raw_promotion,
                0.0,
            )
            structured_pointer = summary_by_key[("pointer-rich", "STRUCTURED_DELTA_V1", "pointer_churn_hotset")]
            base_pointer = summary_by_key[("pointer-rich", "BASE_DELTA", "pointer_churn_hotset")]
            self.assertGreaterEqual(
                structured_pointer.average_operations_before_raw_promotion,
                base_pointer.average_operations_before_raw_promotion,
            )


if __name__ == "__main__":
    unittest.main()
