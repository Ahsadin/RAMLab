from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from benchmarks.realworld.collect import collect_trace_run
from benchmarks.realworld.operator_probes import probe_trace_runs


FIXTURE_ROOT = Path(__file__).resolve().parent.parent / "benchmarks" / "realworld" / "fixtures"


class OperatorProbesTest(unittest.TestCase):
    def test_operator_probes_compare_base_delta_and_fixed_size_line(self) -> None:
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
            mixed_run = collect_trace_run(
                workload="mixed-irregular",
                source_path=FIXTURE_ROOT / "mixed_irregular_export",
                run_id="mixed_test_run",
                trace_root=trace_root,
            )

            (
                corpus_rows,
                probe_rows,
                summary_rows,
                comparison_rows,
                selective_rows,
                selective_summary_rows,
                update_rows,
                update_summary_rows,
                update_sequence_rows,
                update_sequence_summary_rows,
                stability_frontier_rows,
                mixed_trace_rows,
                mixed_trace_summary_rows,
                residency_summary_rows,
            ) = probe_trace_runs([pointer_run, delta_run, mixed_run])

            self.assertTrue(corpus_rows)
            self.assertTrue(any(row.probe_family_label == "pointer-rich" for row in corpus_rows))
            self.assertTrue(any(row.probe_family_label == "delta-friendly" for row in corpus_rows))
            self.assertTrue(any(row.probe_family_label == "mixed-irregular" for row in corpus_rows))

            structured_rows = [
                row for row in corpus_rows if row.probe_family_label in {"pointer-rich", "delta-friendly"}
            ]
            self.assertTrue(all(row.base_delta_possible for row in structured_rows))
            self.assertTrue(all(row.fixed_size_line_possible for row in structured_rows))

            mixed_row = next(row for row in corpus_rows if row.probe_family_label == "mixed-irregular")
            self.assertFalse(mixed_row.base_delta_possible)
            self.assertTrue(mixed_row.fixed_size_line_possible)
            self.assertEqual(mixed_row.taxonomy_label, "incompressible")

            base_delta_rows = [row for row in probe_rows if row.format_name == "BASE_DELTA" and row.possible]
            fixed_size_line_rows = [row for row in probe_rows if row.format_name == "FIXED_SIZE_LINE" and row.possible]
            self.assertTrue(base_delta_rows)
            self.assertTrue(fixed_size_line_rows)
            self.assertTrue(all(row.correct_vs_raw for row in base_delta_rows))
            self.assertTrue(all(row.correct_vs_raw for row in fixed_size_line_rows))
            self.assertTrue(all(row.bytes_touched_proxy < 4096 for row in fixed_size_line_rows))

            self.assertTrue(summary_rows)
            pointer_base_delta = next(
                row
                for row in summary_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "BASE_DELTA"
                and row.operator == "sum"
            )
            pointer_fixed_size_line = next(
                row
                for row in summary_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "FIXED_SIZE_LINE"
                and row.operator == "sum"
            )
            mixed_base_delta = next(
                row
                for row in summary_rows
                if row.probe_family_label == "mixed-irregular"
                and row.format_name == "BASE_DELTA"
                and row.operator == "sum"
            )
            mixed_fixed_size_line = next(
                row
                for row in summary_rows
                if row.probe_family_label == "mixed-irregular"
                and row.format_name == "FIXED_SIZE_LINE"
                and row.operator == "sum"
            )

            self.assertTrue(pointer_base_delta.tier_a_possible)
            self.assertTrue(pointer_fixed_size_line.tier_a_possible)
            self.assertEqual(pointer_base_delta.tier_a_correct_fraction, 1.0)
            self.assertEqual(pointer_fixed_size_line.tier_a_correct_fraction, 1.0)
            self.assertLess(
                pointer_base_delta.tier_a_avg_bytes_touched_proxy,
                pointer_fixed_size_line.tier_a_avg_bytes_touched_proxy,
            )
            self.assertEqual(pointer_base_delta.tier_a_avg_metadata_access_bytes_proxy, 16.0)
            self.assertGreater(pointer_fixed_size_line.tier_a_avg_metadata_access_bytes_proxy, 16.0)

            self.assertFalse(mixed_base_delta.tier_a_possible)
            self.assertFalse(mixed_base_delta.tier_b_possible)
            self.assertTrue(mixed_fixed_size_line.tier_a_possible)
            self.assertTrue(mixed_fixed_size_line.tier_b_possible)
            self.assertEqual(mixed_fixed_size_line.tier_a_correct_fraction, 1.0)
            self.assertGreater(mixed_fixed_size_line.tier_a_avg_bytes_touched_proxy, 1040.0)
            self.assertLess(mixed_fixed_size_line.tier_a_avg_bytes_touched_proxy, 4096.0)

            self.assertTrue(comparison_rows)
            mixed_comparison = next(
                row
                for row in comparison_rows
                if row.probe_family_label == "mixed-irregular" and row.operator == "sum"
            )
            self.assertEqual(mixed_comparison.tier_a_winner, "FIXED_SIZE_LINE")
            self.assertEqual(mixed_comparison.tier_b_winner, "FIXED_SIZE_LINE")

            self.assertTrue(selective_rows)
            pointer_point_rows = [
                row
                for row in selective_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "BASE_DELTA"
                and row.operator == "point_read_word"
            ]
            self.assertTrue(pointer_point_rows)
            self.assertTrue(all(row.correct_vs_raw for row in pointer_point_rows))
            self.assertTrue(all(row.bytes_touched_proxy < row.full_scan_bytes_touched_proxy for row in pointer_point_rows))
            self.assertTrue(all(row.metadata_access_bytes_proxy == 16 for row in pointer_point_rows))

            pointer_equality_cases = {
                row.case_label: row
                for row in selective_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "BASE_DELTA"
                and row.operator == "equality_scan_first_match"
            }
            self.assertLess(
                pointer_equality_cases["beginning_match"].bytes_touched_proxy,
                pointer_equality_cases["middle_match"].bytes_touched_proxy,
            )
            self.assertLess(
                pointer_equality_cases["middle_match"].bytes_touched_proxy,
                pointer_equality_cases["end_match"].bytes_touched_proxy,
            )
            self.assertEqual(
                pointer_equality_cases["no_match"].bytes_touched_proxy,
                pointer_equality_cases["end_match"].full_scan_bytes_touched_proxy,
            )

            range_count_rows = [
                row
                for row in selective_rows
                if row.operator == "range_compare_count" and row.format_name == "FIXED_SIZE_LINE"
            ]
            self.assertTrue(range_count_rows)
            self.assertTrue(all(row.correct_vs_raw for row in range_count_rows))
            self.assertTrue(all(row.bytes_touched_proxy == row.full_scan_bytes_touched_proxy for row in range_count_rows))

            mixed_base_delta_selective = [
                row
                for row in selective_rows
                if row.probe_family_label == "mixed-irregular" and row.format_name == "BASE_DELTA"
            ]
            self.assertTrue(mixed_base_delta_selective)
            self.assertTrue(all(not row.possible for row in mixed_base_delta_selective))

            mixed_fixed_point = next(
                row
                for row in selective_rows
                if row.probe_family_label == "mixed-irregular"
                and row.format_name == "FIXED_SIZE_LINE"
                and row.operator == "point_read_word"
                and row.case_label == "first_word"
            )
            self.assertTrue(mixed_fixed_point.correct_vs_raw)
            self.assertLess(mixed_fixed_point.bytes_touched_proxy, mixed_fixed_point.full_scan_bytes_touched_proxy)

            self.assertTrue(selective_summary_rows)
            pointer_point_summary = next(
                row
                for row in selective_summary_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "BASE_DELTA"
                and row.operator == "point_read_word"
            )
            pointer_range_summary = next(
                row
                for row in selective_summary_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "BASE_DELTA"
                and row.operator == "range_compare_count"
            )
            mixed_base_delta_summary = next(
                row
                for row in selective_summary_rows
                if row.probe_family_label == "mixed-irregular"
                and row.format_name == "BASE_DELTA"
                and row.operator == "point_read_word"
            )

            self.assertEqual(pointer_point_summary.correct_fraction, 1.0)
            self.assertGreater(pointer_point_summary.best_bytes_reduction_vs_full_scan, 0.9)
            self.assertEqual(pointer_range_summary.best_bytes_reduction_vs_full_scan, 0.0)
            self.assertEqual(mixed_base_delta_summary.possible_fraction, 0.0)

            self.assertTrue(update_rows)
            strong_non_noop_updates = [
                row
                for row in update_rows
                if row.supports_original_ram_idea == "strongly"
                and row.value_case != "no_op_update"
            ]
            self.assertTrue(strong_non_noop_updates)
            self.assertTrue(all(row.read_back_correct_vs_raw for row in strong_non_noop_updates))

            pointer_base_delta_direct = next(
                row
                for row in update_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "BASE_DELTA"
                and row.operator == "point_write_word"
                and row.index_case == "middle_word"
                and row.value_case == "small_in_range_update"
            )
            self.assertTrue(pointer_base_delta_direct.structural_direct_estimate)
            self.assertEqual(pointer_base_delta_direct.actual_path, "DIRECT_COMPRESSED")
            self.assertTrue(pointer_base_delta_direct.true_bounded_compressed_write)
            self.assertFalse(pointer_base_delta_direct.required_full_recompress)
            self.assertFalse(pointer_base_delta_direct.promotes_to_raw)
            self.assertTrue(pointer_base_delta_direct.stayed_compressed_after_update)
            self.assertTrue(pointer_base_delta_direct.structural_matches_actual)
            self.assertEqual(pointer_base_delta_direct.bytes_touched_proxy, 18)
            self.assertEqual(pointer_base_delta_direct.write_amplification_proxy, 2)
            self.assertEqual(pointer_base_delta_direct.supports_original_ram_idea, "strongly")

            pointer_base_delta_promote = next(
                row
                for row in update_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "BASE_DELTA"
                and row.operator == "point_write_word"
                and row.index_case == "first_word"
                and row.value_case == "boundary_crossing_update"
            )
            self.assertEqual(pointer_base_delta_promote.actual_path, "PROMOTE_RAW")
            self.assertTrue(pointer_base_delta_promote.promotes_to_raw)
            self.assertFalse(pointer_base_delta_promote.stayed_compressed_after_update)
            self.assertEqual(pointer_base_delta_promote.supports_original_ram_idea, "not_at_all")

            mixed_fixed_direct = next(
                row
                for row in update_rows
                if row.probe_family_label == "mixed-irregular"
                and row.format_name == "FIXED_SIZE_LINE"
                and row.operator == "point_write_word"
                and row.index_case == "middle_word"
                and row.value_case == "small_in_range_update"
            )
            self.assertEqual(mixed_fixed_direct.actual_path, "DIRECT_COMPRESSED")
            self.assertTrue(mixed_fixed_direct.true_bounded_compressed_write)
            self.assertEqual(mixed_fixed_direct.bytes_touched_proxy, 57)
            self.assertEqual(mixed_fixed_direct.write_amplification_proxy, 40)
            self.assertEqual(mixed_fixed_direct.supports_original_ram_idea, "strongly")

            mixed_base_delta_update = next(
                row
                for row in update_rows
                if row.probe_family_label == "mixed-irregular"
                and row.format_name == "BASE_DELTA"
                and row.operator == "point_write_word"
            )
            self.assertEqual(mixed_base_delta_update.actual_path, "UNAVAILABLE")
            self.assertFalse(mixed_base_delta_update.read_back_correct_vs_raw)
            self.assertEqual(mixed_base_delta_update.supports_original_ram_idea, "not_at_all")

            self.assertTrue(update_summary_rows)
            pointer_base_delta_update_summary = next(
                row
                for row in update_summary_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "BASE_DELTA"
                and row.operator == "point_write_word"
            )
            mixed_base_delta_update_summary = next(
                row
                for row in update_summary_rows
                if row.probe_family_label == "mixed-irregular"
                and row.format_name == "BASE_DELTA"
                and row.operator == "point_write_word"
            )
            mixed_fixed_update_summary = next(
                row
                for row in update_summary_rows
                if row.probe_family_label == "mixed-irregular"
                and row.format_name == "FIXED_SIZE_LINE"
                and row.operator == "point_write_word"
            )

            self.assertGreater(pointer_base_delta_update_summary.strong_fraction, 0.0)
            self.assertGreater(pointer_base_delta_update_summary.structural_direct_estimate_fraction, 0.0)
            self.assertGreater(pointer_base_delta_update_summary.true_bounded_compressed_write_fraction, 0.0)
            self.assertGreater(pointer_base_delta_update_summary.promotes_to_raw_fraction, 0.0)
            self.assertEqual(mixed_base_delta_update_summary.not_at_all_fraction, 1.0)
            self.assertEqual(mixed_base_delta_update_summary.read_back_correct_fraction, 0.0)
            self.assertGreater(mixed_fixed_update_summary.strong_fraction, 0.0)
            self.assertGreater(mixed_fixed_update_summary.promotes_to_raw_fraction, 0.0)

            self.assertTrue(update_sequence_rows)
            pointer_base_delta_append_32 = next(
                row
                for row in update_sequence_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "BASE_DELTA"
                and row.operator == "point_write_word"
                and row.pattern_label == "append_hot_region"
                and row.target_update_count == 32
            )
            pointer_base_delta_append_128 = next(
                row
                for row in update_sequence_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "BASE_DELTA"
                and row.operator == "point_write_word"
                and row.pattern_label == "append_hot_region"
                and row.target_update_count == 128
            )
            mixed_fixed_append_32 = next(
                row
                for row in update_sequence_rows
                if row.probe_family_label == "mixed-irregular"
                and row.format_name == "FIXED_SIZE_LINE"
                and row.operator == "point_write_word"
                and row.pattern_label == "append_hot_region"
                and row.target_update_count == 32
            )
            mixed_base_delta_sequence = next(
                row
                for row in update_sequence_rows
                if row.probe_family_label == "mixed-irregular"
                and row.format_name == "BASE_DELTA"
                and row.operator == "point_write_word"
                and row.pattern_label == "append_hot_region"
                and row.target_update_count == 8
            )

            self.assertEqual(pointer_base_delta_append_32.correct_fraction, 1.0)
            self.assertEqual(pointer_base_delta_append_32.executed_update_count, 32)
            self.assertTrue(pointer_base_delta_append_32.final_stayed_compressed)
            self.assertEqual(pointer_base_delta_append_32.true_bounded_compressed_write_fraction, 1.0)
            self.assertEqual(pointer_base_delta_append_32.supports_original_ram_idea, "strongly")

            self.assertEqual(pointer_base_delta_append_128.correct_fraction, 1.0)
            self.assertFalse(pointer_base_delta_append_128.final_stayed_compressed)
            self.assertEqual(pointer_base_delta_append_128.first_non_compressed_step, 40)
            self.assertEqual(pointer_base_delta_append_128.executed_update_count, 40)
            self.assertEqual(pointer_base_delta_append_128.supports_original_ram_idea, "not_at_all")

            self.assertEqual(mixed_fixed_append_32.correct_fraction, 1.0)
            self.assertEqual(mixed_fixed_append_32.executed_update_count, 32)
            self.assertTrue(mixed_fixed_append_32.final_stayed_compressed)
            self.assertEqual(mixed_fixed_append_32.true_bounded_compressed_write_fraction, 1.0)
            self.assertEqual(mixed_fixed_append_32.supports_original_ram_idea, "strongly")

            self.assertEqual(mixed_base_delta_sequence.correct_fraction, 0.0)
            self.assertFalse(mixed_base_delta_sequence.final_stayed_compressed)
            self.assertEqual(mixed_base_delta_sequence.supports_original_ram_idea, "not_at_all")

            self.assertTrue(update_sequence_summary_rows)
            pointer_fixed_sequence_summary = next(
                row
                for row in update_sequence_summary_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "FIXED_SIZE_LINE"
                and row.operator == "point_write_word"
                and row.pattern_label == "append_hot_region"
                and row.target_update_count == 32
            )
            pointer_base_sequence_summary = next(
                row
                for row in update_sequence_summary_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "BASE_DELTA"
                and row.operator == "point_write_word"
                and row.pattern_label == "append_hot_region"
                and row.target_update_count == 128
            )
            self.assertEqual(pointer_fixed_sequence_summary.true_bounded_compressed_write_fraction, 1.0)
            self.assertEqual(pointer_fixed_sequence_summary.final_survival_fraction, 1.0)
            self.assertEqual(pointer_base_sequence_summary.final_survival_fraction, 0.0)
            self.assertEqual(pointer_base_sequence_summary.earliest_collapse_step, 40)

            self.assertTrue(stability_frontier_rows)
            pointer_base_append_frontier = next(
                row
                for row in stability_frontier_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "BASE_DELTA"
                and row.operator == "point_write_word"
                and row.pattern_label == "append_hot_region"
            )
            pointer_base_mixed_frontier = next(
                row
                for row in stability_frontier_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "BASE_DELTA"
                and row.operator == "point_write_word"
                and row.pattern_label == "mixed_hot_cold"
            )
            mixed_base_delta_frontier = next(
                row
                for row in stability_frontier_rows
                if row.probe_family_label == "mixed-irregular"
                and row.format_name == "BASE_DELTA"
                and row.operator == "point_write_word"
                and row.pattern_label == "append_hot_region"
            )
            self.assertEqual(pointer_base_append_frontier.max_updates_stayed_compressed, 32)
            self.assertEqual(pointer_base_append_frontier.max_updates_without_raw_promotion, 32)
            self.assertEqual(pointer_base_append_frontier.max_updates_without_full_recompress_dominating, 32)
            self.assertEqual(pointer_base_mixed_frontier.max_updates_stayed_compressed, 8)
            self.assertEqual(mixed_base_delta_frontier.max_updates_stayed_compressed, 0)

            self.assertTrue(mixed_trace_rows)
            self.assertTrue(
                any(
                    row.format_name == "RAW" and row.baseline_name == "ALWAYS_RAW"
                    for row in mixed_trace_rows
                )
            )
            self.assertTrue(
                any(
                    row.format_name == "BASE_DELTA" and row.baseline_name == "PROMOTE_ON_INVALIDATE"
                    for row in mixed_trace_rows
                )
            )
            self.assertTrue(
                any(
                    row.format_name == "FIXED_SIZE_LINE" and row.baseline_name == "CURRENT_ADAPTIVE"
                    for row in mixed_trace_rows
                )
            )

            pointer_mixed_append_32 = next(
                row
                for row in mixed_trace_summary_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "BASE_DELTA"
                and row.baseline_name == "CURRENT_ADAPTIVE"
                and row.pattern_label == "append_hot_region"
                and row.target_operation_count == 32
            )
            pointer_mixed_hot_cold_32 = next(
                row
                for row in mixed_trace_summary_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "BASE_DELTA"
                and row.baseline_name == "CURRENT_ADAPTIVE"
                and row.pattern_label == "mixed_hot_cold"
                and row.target_operation_count == 32
            )
            mixed_irregular_base_delta_mixed = next(
                row
                for row in mixed_trace_summary_rows
                if row.probe_family_label == "mixed-irregular"
                and row.format_name == "BASE_DELTA"
                and row.baseline_name == "CURRENT_ADAPTIVE"
                and row.pattern_label == "append_hot_region"
                and row.target_operation_count == 8
            )
            raw_mixed_append_32 = next(
                row
                for row in mixed_trace_summary_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "RAW"
                and row.baseline_name == "ALWAYS_RAW"
                and row.pattern_label == "append_hot_region"
                and row.target_operation_count == 32
            )

            self.assertEqual(pointer_mixed_append_32.read_correct_fraction, 1.0)
            self.assertEqual(pointer_mixed_append_32.write_correct_fraction, 1.0)
            self.assertEqual(pointer_mixed_append_32.average_operations_before_raw_promotion, 32.0)
            self.assertEqual(pointer_mixed_append_32.average_reads_before_raw_promotion, 14.0)
            self.assertEqual(pointer_mixed_append_32.average_writes_before_raw_promotion, 18.0)
            self.assertEqual(pointer_mixed_append_32.final_survival_fraction, 1.0)
            self.assertEqual(pointer_mixed_append_32.long_enough_for_capacity_relief_fraction, 1.0)

            self.assertEqual(pointer_mixed_hot_cold_32.read_correct_fraction, 1.0)
            self.assertEqual(pointer_mixed_hot_cold_32.write_correct_fraction, 1.0)
            self.assertEqual(pointer_mixed_hot_cold_32.earliest_promotion_step, 19)
            self.assertEqual(pointer_mixed_hot_cold_32.final_survival_fraction, 0.0)
            self.assertLess(pointer_mixed_hot_cold_32.fraction_operations_before_raw_promotion, 1.0)

            self.assertEqual(mixed_irregular_base_delta_mixed.average_operations_before_raw_promotion, 0.0)
            self.assertEqual(mixed_irregular_base_delta_mixed.average_reads_before_raw_promotion, 0.0)
            self.assertEqual(mixed_irregular_base_delta_mixed.average_writes_before_raw_promotion, 0.0)
            self.assertEqual(mixed_irregular_base_delta_mixed.final_survival_fraction, 0.0)
            self.assertEqual(mixed_irregular_base_delta_mixed.long_enough_for_capacity_relief_fraction, 0.0)

            self.assertEqual(raw_mixed_append_32.average_operations_before_raw_promotion, 0.0)
            self.assertEqual(raw_mixed_append_32.final_survival_fraction, 0.0)
            self.assertEqual(raw_mixed_append_32.long_enough_for_capacity_relief_fraction, 0.0)

            self.assertTrue(residency_summary_rows)
            pointer_current_residency = next(
                row
                for row in residency_summary_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "BASE_DELTA"
                and row.baseline_name == "CURRENT_ADAPTIVE"
            )
            mixed_irregular_base_delta_residency = next(
                row
                for row in residency_summary_rows
                if row.probe_family_label == "mixed-irregular"
                and row.format_name == "BASE_DELTA"
                and row.baseline_name == "CURRENT_ADAPTIVE"
            )
            raw_residency = next(
                row
                for row in residency_summary_rows
                if row.probe_family_label == "pointer-rich"
                and row.format_name == "RAW"
                and row.baseline_name == "ALWAYS_RAW"
            )

            self.assertGreater(pointer_current_residency.average_fraction_operations_before_raw_promotion, 0.5)
            self.assertGreater(pointer_current_residency.average_effective_compressed_lifetime_ops, 20.0)
            self.assertGreater(pointer_current_residency.average_compressed_writes_before_raw_promotion, 8.0)
            self.assertGreater(pointer_current_residency.long_enough_for_capacity_relief_fraction, 0.0)
            self.assertEqual(mixed_irregular_base_delta_residency.average_effective_compressed_lifetime_ops, 0.0)
            self.assertEqual(mixed_irregular_base_delta_residency.long_enough_for_capacity_relief_fraction, 0.0)
            self.assertEqual(raw_residency.average_effective_compressed_lifetime_ops, 0.0)
            self.assertEqual(raw_residency.long_enough_for_capacity_relief_fraction, 0.0)


if __name__ == "__main__":
    unittest.main()
