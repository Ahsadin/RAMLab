from __future__ import annotations

import random
import tempfile
import unittest
from pathlib import Path

from benchmarks.realworld.baseline_rerun import benchmark_trace_runs
from benchmarks.realworld.collect import collect_trace_run
from benchmarks.realworld.common import DEFAULT_PAGE_SIZE, EVENT_FIELDS, PAGE_SUMMARY_FIELDS, deterministic_page_id, split_pages
from benchmarks.realworld.taxonomy import classify_trace_runs


FIXTURE_ROOT = Path(__file__).resolve().parent.parent / "benchmarks" / "realworld" / "fixtures"


class RealworldPipelineTest(unittest.TestCase):
    def test_split_pages_pads_final_chunk(self) -> None:
        pages = split_pages(b"abc", page_size=8)
        self.assertEqual(len(pages), 1)
        self.assertEqual(pages[0], b"abc" + bytes(5))

    def test_deterministic_page_id_is_stable(self) -> None:
        page_id_a = deterministic_page_id("browser", "Cache/index.txt", 0)
        page_id_b = deterministic_page_id("browser", "Cache/index.txt", 0)
        self.assertEqual(page_id_a, page_id_b)

    def test_browser_collection_writes_expected_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_root = Path(temp_dir)
            run_path = collect_trace_run(
                workload="browser",
                source_path=FIXTURE_ROOT / "browser_profile_export",
                run_id="browser_test_run",
                trace_root=trace_root,
            )
            self.assertTrue((run_path / "manifest.json").exists())
            self.assertTrue((run_path / "events.csv").exists())
            self.assertTrue((run_path / "page_summaries.csv").exists())

            events_header = (run_path / "events.csv").read_text(encoding="utf-8").splitlines()[0].split(",")
            summaries_header = (run_path / "page_summaries.csv").read_text(encoding="utf-8").splitlines()[0].split(",")
            self.assertEqual(events_header, EVENT_FIELDS)
            self.assertEqual(summaries_header, PAGE_SUMMARY_FIELDS)

    def test_fixture_runs_classify_and_benchmark(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_root = Path(temp_dir)
            browser_run = collect_trace_run(
                workload="browser",
                source_path=FIXTURE_ROOT / "browser_profile_export",
                run_id="browser_test_run",
                trace_root=trace_root,
            )
            ide_run = collect_trace_run(
                workload="ide",
                source_path=FIXTURE_ROOT / "ide_workspace_export",
                run_id="ide_test_run",
                trace_root=trace_root,
            )

            labeled_rows, distribution_rows = classify_trace_runs([browser_run, ide_run])
            self.assertTrue(labeled_rows)
            self.assertTrue(distribution_rows)
            self.assertTrue(any(row["family_label"] == "delta-friendly" for row in labeled_rows))
            self.assertTrue(any(row["family_label"] == "repeated-structure" for row in labeled_rows))

            benchmark_rows = benchmark_trace_runs([browser_run, ide_run])
            self.assertTrue(benchmark_rows)
            self.assertTrue(all(row.verified for row in benchmark_rows))

    def test_pointer_and_delta_fixtures_land_in_different_families(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_root = Path(temp_dir)
            pointer_run = collect_trace_run(
                workload="pointer-heavy",
                source_path=FIXTURE_ROOT / "pointer_heavy_export",
                run_id="pointer_test_run",
                trace_root=trace_root,
            )
            delta_run = collect_trace_run(
                workload="delta-heavy",
                source_path=FIXTURE_ROOT / "delta_heavy_export",
                run_id="delta_test_run",
                trace_root=trace_root,
            )

            labeled_rows, distribution_rows = classify_trace_runs([pointer_run, delta_run])
            self.assertTrue(distribution_rows)

            pointer_labels = {
                row["family_label"]
                for row in labeled_rows
                if row["run_id"] == "pointer_test_run"
            }
            delta_labels = {
                row["family_label"]
                for row in labeled_rows
                if row["run_id"] == "delta_test_run"
            }

            self.assertIn("pointer-rich", pointer_labels)
            self.assertIn("delta-friendly", delta_labels)
            self.assertNotEqual(pointer_labels, delta_labels)

    def test_empty_source_directory_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            source_root = Path(temp_dir) / "empty_source"
            source_root.mkdir()
            with self.assertRaises(ValueError):
                collect_trace_run(
                    workload="browser",
                    source_path=source_root,
                    run_id="empty_run",
                    trace_root=Path(temp_dir),
                )

    def test_missing_sample_file_fails_classification(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_root = Path(temp_dir)
            run_path = collect_trace_run(
                workload="browser",
                source_path=FIXTURE_ROOT / "browser_profile_export",
                run_id="broken_run",
                trace_root=trace_root,
            )
            first_sample = next((run_path / "pages").glob("*.bin"))
            first_sample.unlink()
            with self.assertRaises(FileNotFoundError):
                classify_trace_runs([run_path])

    def test_binary_heavy_input_can_be_incompressible(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            source_root = Path(temp_dir) / "binary_source"
            source_root.mkdir()
            rng = random.Random(7)
            payload = bytes(rng.getrandbits(8) for _ in range(DEFAULT_PAGE_SIZE))
            (source_root / "blob.bin").write_bytes(payload)
            run_path = collect_trace_run(
                workload="browser",
                source_path=source_root,
                run_id="binary_run",
                trace_root=Path(temp_dir),
            )
            labeled_rows, _ = classify_trace_runs([run_path])
            self.assertEqual(labeled_rows[0]["family_label"], "incompressible")


if __name__ == "__main__":
    unittest.main()
