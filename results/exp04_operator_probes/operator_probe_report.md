# Experiment 4 Operator Probe Report

This report keeps the earlier whole-representation and selective-read probes, keeps the trace-shaped write-only frontier, and adds mixed read/write residency probes over the checked-in `pointer-rich`, `delta-friendly`, and local `mixed-irregular` pages.

## Operator semantics

- `equality_scan`: return zero-based 64-bit word indices exactly equal to the first word of the page.
- `range_compare`: inclusive unsigned 64-bit compare over `[min_word, min_word + floor((max_word - min_word) / 4)]`.
- `sum`: unsigned 64-bit modular sum over all 64-bit words, with wraparound modulo `2^64`.
- `equality_scan_first_match`: search for a 64-bit target word and return the first matching logical index or `null` for no-match.
- `range_compare_count`: count 64-bit words where `word <= threshold` using unsigned comparison.
- `point_read_word`: return the 64-bit word at one logical index.
- `point_write_word`: replace one logical 64-bit word with the supplied unsigned 64-bit value.
- `point_increment_word`: add an unsigned 64-bit delta modulo `2^64` to one logical word.
- `compare_and_swap_word`: if the current logical word equals `expected`, replace it with `new_value`; otherwise leave it unchanged.
- mixed traces interleave `point_read_word`, `equality_scan_first_match`, `point_write_word`, `point_increment_word`, and `compare_and_swap_word` against canonical RAW-derived trace inputs.
- repeated update patterns are deterministic trace-shaped streams derived from the saved pages.
- `append_hot_region`: append-like growth concentrated in one hot region.
- `pointer_churn_hotset`: pointer-like churn across a small hot set of words.
- `mixed_hot_cold`: mixed hot and cold updates across the page.
- `bursty_local_then_scattered`: bursty local edits followed by scattered edits.
- each pattern is probed at `8`, `32`, and `128` updates, or stops early when the compressed state collapses.

## Proxy definitions

- `bytes_touched_proxy`: total bytes inspected from the chosen representation.
- `metadata_access_bytes_proxy`: metadata subset of the touched bytes.
- `decode_work_proxy`: 64-bit words reconstructed in the operator path.
- `read_latency_proxy`: `ceil(bytes_touched_proxy / 64) + ceil(decode_work_proxy / 64)`.
- `write_amplification_proxy`: representation bytes rewritten by the selected update path.

## Probe corpus

| Run | Probe Family | Taxonomy Label | Page | BASE_DELTA bytes | FIXED_SIZE_LINE bytes |
| --- | --- | --- | --- | ---: | ---: |
| pointer_heavy_fixture_run | pointer-rich | pointer-rich | pages/pointer-heavy_pointer_table_bin_0000_d21d3d37fe28.bin | 1040 | 1616 |
| pointer_heavy_fixture_run | pointer-rich | pointer-rich | pages/pointer-heavy_pointer_table_bin_0001_68d3608dec22.bin | 1040 | 1616 |
| delta_heavy_fixture_run | delta-friendly | delta-friendly | pages/delta-heavy_delta_stream_bin_0000_e47dde433c79.bin | 1040 | 1104 |
| delta_heavy_fixture_run | delta-friendly | delta-friendly | pages/delta-heavy_delta_stream_bin_0001_ebad5cede465.bin | 1040 | 1104 |
| mixed_irregular_fixture_run | mixed-irregular | incompressible | pages/mixed-irregular_mixed_lines_bin_0000_82b11e3d7edb.bin | 4096 | 2640 |
| mixed_irregular_fixture_run | mixed-irregular | incompressible | pages/mixed-irregular_mixed_lines_bin_0001_a3a7146655e9.bin | 4096 | 2640 |

## Whole-representation baseline

| Family | Format | Operator | RAW bytes | Tier A bytes | Tier A meta | Tier B bytes | Tier B meta |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| delta-friendly | BASE_DELTA | equality_scan | 4096 | 1040 | 16 | 1040 | 16 |
| delta-friendly | BASE_DELTA | range_compare | 4096 | 1040 | 16 | 1040 | 16 |
| delta-friendly | BASE_DELTA | sum | 4096 | 1040 | 16 | 1040 | 16 |
| delta-friendly | FIXED_SIZE_LINE | equality_scan | 4096 | 1104 | 80 | 1104 | 80 |
| delta-friendly | FIXED_SIZE_LINE | range_compare | 4096 | 1104 | 80 | 1104 | 80 |
| delta-friendly | FIXED_SIZE_LINE | sum | 4096 | 1104 | 80 | 1104 | 80 |
| mixed-irregular | BASE_DELTA | equality_scan | 4096 | 0 | 0 | 0 | 0 |
| mixed-irregular | BASE_DELTA | range_compare | 4096 | 0 | 0 | 0 | 0 |
| mixed-irregular | BASE_DELTA | sum | 4096 | 0 | 0 | 0 | 0 |
| mixed-irregular | FIXED_SIZE_LINE | equality_scan | 4096 | 2640 | 80 | 2640 | 80 |
| mixed-irregular | FIXED_SIZE_LINE | range_compare | 4096 | 2640 | 80 | 2640 | 80 |
| mixed-irregular | FIXED_SIZE_LINE | sum | 4096 | 2640 | 80 | 2640 | 80 |
| pointer-rich | BASE_DELTA | equality_scan | 4096 | 1040 | 16 | 1040 | 16 |
| pointer-rich | BASE_DELTA | range_compare | 4096 | 1040 | 16 | 1040 | 16 |
| pointer-rich | BASE_DELTA | sum | 4096 | 1040 | 16 | 1040 | 16 |
| pointer-rich | FIXED_SIZE_LINE | equality_scan | 4096 | 1616 | 80 | 1616 | 80 |
| pointer-rich | FIXED_SIZE_LINE | range_compare | 4096 | 1616 | 80 | 1616 | 80 |
| pointer-rich | FIXED_SIZE_LINE | sum | 4096 | 1616 | 80 | 1616 | 80 |

## Selective-access summary

| Family | Format | Operator | Mode | Full scan bytes | Best case | Best bytes | Median bytes | Worst bytes |
| --- | --- | --- | --- | ---: | --- | ---: | ---: | ---: |
| delta-friendly | BASE_DELTA | equality_scan_first_match | EARLY_STOP | 1040 | beginning_match | 18 | 1040 | 1040 |
| delta-friendly | BASE_DELTA | point_read_word | POINT_SELECTIVE | 1040 | first_word | 18 | 18 | 18 |
| delta-friendly | BASE_DELTA | range_compare_count | FULL_SCAN | 1040 | middle_word_threshold | 1040 | 1040 | 1040 |
| delta-friendly | FIXED_SIZE_LINE | equality_scan_first_match | EARLY_STOP | 1104 | beginning_match | 33 | 1104 | 1104 |
| delta-friendly | FIXED_SIZE_LINE | point_read_word | POINT_SELECTIVE | 1104 | first_word | 33 | 33 | 33 |
| delta-friendly | FIXED_SIZE_LINE | range_compare_count | FULL_SCAN | 1104 | middle_word_threshold | 1104 | 1104 | 1104 |
| mixed-irregular | BASE_DELTA | equality_scan_first_match | EARLY_STOP | 0 | beginning_match | 0 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_read_word | POINT_SELECTIVE | 0 | first_word | 0 | 0 | 0 |
| mixed-irregular | BASE_DELTA | range_compare_count | FULL_SCAN | 0 | middle_word_threshold | 0 | 0 | 0 |
| mixed-irregular | FIXED_SIZE_LINE | equality_scan_first_match | EARLY_STOP | 2640 | beginning_match | 57 | 2640 | 2640 |
| mixed-irregular | FIXED_SIZE_LINE | point_read_word | POINT_SELECTIVE | 2640 | first_word | 57 | 57 | 57 |
| mixed-irregular | FIXED_SIZE_LINE | range_compare_count | FULL_SCAN | 2640 | middle_word_threshold | 2640 | 2640 | 2640 |
| pointer-rich | BASE_DELTA | equality_scan_first_match | EARLY_STOP | 1040 | beginning_match | 18 | 1040 | 1040 |
| pointer-rich | BASE_DELTA | point_read_word | POINT_SELECTIVE | 1040 | first_word | 18 | 18 | 18 |
| pointer-rich | BASE_DELTA | range_compare_count | FULL_SCAN | 1040 | middle_word_threshold | 1040 | 1040 | 1040 |
| pointer-rich | FIXED_SIZE_LINE | equality_scan_first_match | EARLY_STOP | 1616 | beginning_match | 41 | 1616 | 1616 |
| pointer-rich | FIXED_SIZE_LINE | point_read_word | POINT_SELECTIVE | 1616 | first_word | 41 | 41 | 41 |
| pointer-rich | FIXED_SIZE_LINE | range_compare_count | FULL_SCAN | 1616 | middle_word_threshold | 1616 | 1616 | 1616 |

## Whole-scan comparison

| Family | Operator | Tier A winner | Tier B winner |
| --- | --- | --- | --- |
| delta-friendly | equality_scan | BASE_DELTA | BASE_DELTA |
| delta-friendly | range_compare | BASE_DELTA | BASE_DELTA |
| delta-friendly | sum | BASE_DELTA | BASE_DELTA |
| mixed-irregular | equality_scan | FIXED_SIZE_LINE | FIXED_SIZE_LINE |
| mixed-irregular | range_compare | FIXED_SIZE_LINE | FIXED_SIZE_LINE |
| mixed-irregular | sum | FIXED_SIZE_LINE | FIXED_SIZE_LINE |
| pointer-rich | equality_scan | BASE_DELTA | BASE_DELTA |
| pointer-rich | range_compare | BASE_DELTA | BASE_DELTA |
| pointer-rich | sum | BASE_DELTA | BASE_DELTA |

## Selective-update summary

| Family | Format | Operator | Structural direct | Actual direct | Full recompress | Promote-to-RAW | Stay compressed | Strong | Weak | Best case | Best bytes | Best write amp | Worst case | Worst bytes | Worst write amp |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | --- | ---: | ---: |
| delta-friendly | BASE_DELTA | compare_and_swap_word | 0.438 | 0.438 | 0.312 | 0.250 | 0.750 | 0.438 | 0.312 | first_word:no_op_update | 18 | 0 | pseudorandom_word_137:structure_shift_update | 5136 | 4096 |
| delta-friendly | BASE_DELTA | point_increment_word | 0.438 | 0.438 | 0.312 | 0.250 | 0.750 | 0.438 | 0.312 | first_word:no_op_update | 18 | 0 | pseudorandom_word_137:structure_shift_update | 5136 | 4096 |
| delta-friendly | BASE_DELTA | point_write_word | 0.438 | 0.438 | 0.312 | 0.250 | 0.750 | 0.438 | 0.312 | first_word:no_op_update | 18 | 0 | pseudorandom_word_137:structure_shift_update | 5136 | 4096 |
| delta-friendly | FIXED_SIZE_LINE | compare_and_swap_word | 0.500 | 0.500 | 0.250 | 0.250 | 0.750 | 0.500 | 0.250 | first_word:no_op_update | 33 | 0 | pseudorandom_word_137:structure_shift_update | 5200 | 4096 |
| delta-friendly | FIXED_SIZE_LINE | point_increment_word | 0.500 | 0.500 | 0.250 | 0.250 | 0.750 | 0.500 | 0.250 | first_word:no_op_update | 33 | 0 | pseudorandom_word_137:structure_shift_update | 5200 | 4096 |
| delta-friendly | FIXED_SIZE_LINE | point_write_word | 0.500 | 0.500 | 0.250 | 0.250 | 0.750 | 0.500 | 0.250 | first_word:no_op_update | 33 | 0 | pseudorandom_word_137:structure_shift_update | 5200 | 4096 |
| mixed-irregular | BASE_DELTA | compare_and_swap_word | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | first_word:boundary_crossing_update | 0 | 0 | pseudorandom_word_137:structure_shift_update | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_increment_word | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | first_word:boundary_crossing_update | 0 | 0 | pseudorandom_word_137:structure_shift_update | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_write_word | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | first_word:boundary_crossing_update | 0 | 0 | pseudorandom_word_137:structure_shift_update | 0 | 0 |
| mixed-irregular | FIXED_SIZE_LINE | compare_and_swap_word | 0.625 | 0.625 | 0.000 | 0.375 | 0.625 | 0.625 | 0.000 | first_word:no_op_update | 57 | 0 | pseudorandom_word_137:structure_shift_update | 6736 | 4096 |
| mixed-irregular | FIXED_SIZE_LINE | point_increment_word | 0.625 | 0.625 | 0.000 | 0.375 | 0.625 | 0.625 | 0.000 | first_word:no_op_update | 57 | 0 | pseudorandom_word_137:structure_shift_update | 6736 | 4096 |
| mixed-irregular | FIXED_SIZE_LINE | point_write_word | 0.625 | 0.625 | 0.000 | 0.375 | 0.625 | 0.625 | 0.000 | first_word:no_op_update | 57 | 0 | pseudorandom_word_137:structure_shift_update | 6736 | 4096 |
| pointer-rich | BASE_DELTA | compare_and_swap_word | 0.438 | 0.438 | 0.062 | 0.500 | 0.500 | 0.438 | 0.062 | first_word:no_op_update | 18 | 0 | pseudorandom_word_137:structure_shift_update | 5136 | 4096 |
| pointer-rich | BASE_DELTA | point_increment_word | 0.438 | 0.438 | 0.062 | 0.500 | 0.500 | 0.438 | 0.062 | first_word:no_op_update | 18 | 0 | pseudorandom_word_137:structure_shift_update | 5136 | 4096 |
| pointer-rich | BASE_DELTA | point_write_word | 0.438 | 0.438 | 0.062 | 0.500 | 0.500 | 0.438 | 0.062 | first_word:no_op_update | 18 | 0 | pseudorandom_word_137:structure_shift_update | 5136 | 4096 |
| pointer-rich | FIXED_SIZE_LINE | compare_and_swap_word | 0.500 | 0.500 | 0.000 | 0.500 | 0.500 | 0.500 | 0.000 | first_word:no_op_update | 41 | 0 | pseudorandom_word_137:structure_shift_update | 5712 | 4096 |
| pointer-rich | FIXED_SIZE_LINE | point_increment_word | 0.500 | 0.500 | 0.000 | 0.500 | 0.500 | 0.500 | 0.000 | first_word:no_op_update | 41 | 0 | pseudorandom_word_137:structure_shift_update | 5712 | 4096 |
| pointer-rich | FIXED_SIZE_LINE | point_write_word | 0.500 | 0.500 | 0.000 | 0.500 | 0.500 | 0.500 | 0.000 | first_word:no_op_update | 41 | 0 | pseudorandom_word_137:structure_shift_update | 5712 | 4096 |

## Trace-shaped repeated-update summary

| Family | Format | Operator | Pattern | Target | Avg executed | Actual direct | Full recompress | RAW transition | Final survival | Collapse step | Correct | Strong | Weak | Total bytes | Total write amp |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| delta-friendly | BASE_DELTA | compare_and_swap_word | append_hot_region | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| delta-friendly | BASE_DELTA | compare_and_swap_word | append_hot_region | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 576 | 64 |
| delta-friendly | BASE_DELTA | compare_and_swap_word | append_hot_region | 128 | 40.0 | 0.975 | 0.000 | 0.025 | 0.000 | 40 | 1.000 | 0.000 | 0.000 | 5838 | 4174 |
| delta-friendly | BASE_DELTA | compare_and_swap_word | bursty_local_then_scattered | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| delta-friendly | BASE_DELTA | compare_and_swap_word | bursty_local_then_scattered | 32 | 32.0 | 0.969 | 0.031 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 2638 | 1102 |
| delta-friendly | BASE_DELTA | compare_and_swap_word | bursty_local_then_scattered | 128 | 36.0 | 0.944 | 0.028 | 0.028 | 0.000 | 36 | 1.000 | 0.000 | 0.000 | 7828 | 5204 |
| delta-friendly | BASE_DELTA | compare_and_swap_word | mixed_hot_cold | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| delta-friendly | BASE_DELTA | compare_and_swap_word | mixed_hot_cold | 32 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 5460 | 4132 |
| delta-friendly | BASE_DELTA | compare_and_swap_word | mixed_hot_cold | 128 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 5460 | 4132 |
| delta-friendly | BASE_DELTA | compare_and_swap_word | pointer_churn_hotset | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| delta-friendly | BASE_DELTA | compare_and_swap_word | pointer_churn_hotset | 32 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 5478 | 4134 |
| delta-friendly | BASE_DELTA | compare_and_swap_word | pointer_churn_hotset | 128 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 5478 | 4134 |
| delta-friendly | BASE_DELTA | point_increment_word | append_hot_region | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| delta-friendly | BASE_DELTA | point_increment_word | append_hot_region | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 576 | 64 |
| delta-friendly | BASE_DELTA | point_increment_word | append_hot_region | 128 | 40.0 | 0.975 | 0.000 | 0.025 | 0.000 | 40 | 1.000 | 0.000 | 0.000 | 5838 | 4174 |
| delta-friendly | BASE_DELTA | point_increment_word | bursty_local_then_scattered | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| delta-friendly | BASE_DELTA | point_increment_word | bursty_local_then_scattered | 32 | 32.0 | 0.969 | 0.031 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 2638 | 1102 |
| delta-friendly | BASE_DELTA | point_increment_word | bursty_local_then_scattered | 128 | 36.0 | 0.944 | 0.028 | 0.028 | 0.000 | 36 | 1.000 | 0.000 | 0.000 | 7828 | 5204 |
| delta-friendly | BASE_DELTA | point_increment_word | mixed_hot_cold | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| delta-friendly | BASE_DELTA | point_increment_word | mixed_hot_cold | 32 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 5460 | 4132 |
| delta-friendly | BASE_DELTA | point_increment_word | mixed_hot_cold | 128 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 5460 | 4132 |
| delta-friendly | BASE_DELTA | point_increment_word | pointer_churn_hotset | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| delta-friendly | BASE_DELTA | point_increment_word | pointer_churn_hotset | 32 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 5478 | 4134 |
| delta-friendly | BASE_DELTA | point_increment_word | pointer_churn_hotset | 128 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 5478 | 4134 |
| delta-friendly | BASE_DELTA | point_write_word | append_hot_region | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| delta-friendly | BASE_DELTA | point_write_word | append_hot_region | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 576 | 64 |
| delta-friendly | BASE_DELTA | point_write_word | append_hot_region | 128 | 40.0 | 0.975 | 0.000 | 0.025 | 0.000 | 40 | 1.000 | 0.000 | 0.000 | 5838 | 4174 |
| delta-friendly | BASE_DELTA | point_write_word | bursty_local_then_scattered | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| delta-friendly | BASE_DELTA | point_write_word | bursty_local_then_scattered | 32 | 32.0 | 0.969 | 0.031 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 2638 | 1102 |
| delta-friendly | BASE_DELTA | point_write_word | bursty_local_then_scattered | 128 | 36.0 | 0.944 | 0.028 | 0.028 | 0.000 | 36 | 1.000 | 0.000 | 0.000 | 7828 | 5204 |
| delta-friendly | BASE_DELTA | point_write_word | mixed_hot_cold | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| delta-friendly | BASE_DELTA | point_write_word | mixed_hot_cold | 32 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 5460 | 4132 |
| delta-friendly | BASE_DELTA | point_write_word | mixed_hot_cold | 128 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 5460 | 4132 |
| delta-friendly | BASE_DELTA | point_write_word | pointer_churn_hotset | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| delta-friendly | BASE_DELTA | point_write_word | pointer_churn_hotset | 32 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 5478 | 4134 |
| delta-friendly | BASE_DELTA | point_write_word | pointer_churn_hotset | 128 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 5478 | 4134 |
| delta-friendly | FIXED_SIZE_LINE | compare_and_swap_word | append_hot_region | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 264 | 128 |
| delta-friendly | FIXED_SIZE_LINE | compare_and_swap_word | append_hot_region | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 1056 | 512 |
| delta-friendly | FIXED_SIZE_LINE | compare_and_swap_word | append_hot_region | 128 | 40.0 | 0.975 | 0.000 | 0.025 | 0.000 | 40 | 1.000 | 0.000 | 0.000 | 6487 | 4720 |
| delta-friendly | FIXED_SIZE_LINE | compare_and_swap_word | bursty_local_then_scattered | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 264 | 128 |
| delta-friendly | FIXED_SIZE_LINE | compare_and_swap_word | bursty_local_then_scattered | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 1056 | 512 |
| delta-friendly | FIXED_SIZE_LINE | compare_and_swap_word | bursty_local_then_scattered | 128 | 36.0 | 0.972 | 0.000 | 0.028 | 0.000 | 36 | 1.000 | 0.000 | 0.000 | 6355 | 4656 |
| delta-friendly | FIXED_SIZE_LINE | compare_and_swap_word | mixed_hot_cold | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 264 | 128 |
| delta-friendly | FIXED_SIZE_LINE | compare_and_swap_word | mixed_hot_cold | 32 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 5794 | 4384 |
| delta-friendly | FIXED_SIZE_LINE | compare_and_swap_word | mixed_hot_cold | 128 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 5794 | 4384 |
| delta-friendly | FIXED_SIZE_LINE | compare_and_swap_word | pointer_churn_hotset | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 264 | 128 |
| delta-friendly | FIXED_SIZE_LINE | compare_and_swap_word | pointer_churn_hotset | 32 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 5827 | 4400 |
| delta-friendly | FIXED_SIZE_LINE | compare_and_swap_word | pointer_churn_hotset | 128 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 5827 | 4400 |
| delta-friendly | FIXED_SIZE_LINE | point_increment_word | append_hot_region | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 264 | 128 |
| delta-friendly | FIXED_SIZE_LINE | point_increment_word | append_hot_region | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 1056 | 512 |
| delta-friendly | FIXED_SIZE_LINE | point_increment_word | append_hot_region | 128 | 40.0 | 0.975 | 0.000 | 0.025 | 0.000 | 40 | 1.000 | 0.000 | 0.000 | 6487 | 4720 |
| delta-friendly | FIXED_SIZE_LINE | point_increment_word | bursty_local_then_scattered | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 264 | 128 |
| delta-friendly | FIXED_SIZE_LINE | point_increment_word | bursty_local_then_scattered | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 1056 | 512 |
| delta-friendly | FIXED_SIZE_LINE | point_increment_word | bursty_local_then_scattered | 128 | 36.0 | 0.972 | 0.000 | 0.028 | 0.000 | 36 | 1.000 | 0.000 | 0.000 | 6355 | 4656 |
| delta-friendly | FIXED_SIZE_LINE | point_increment_word | mixed_hot_cold | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 264 | 128 |
| delta-friendly | FIXED_SIZE_LINE | point_increment_word | mixed_hot_cold | 32 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 5794 | 4384 |
| delta-friendly | FIXED_SIZE_LINE | point_increment_word | mixed_hot_cold | 128 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 5794 | 4384 |
| delta-friendly | FIXED_SIZE_LINE | point_increment_word | pointer_churn_hotset | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 264 | 128 |
| delta-friendly | FIXED_SIZE_LINE | point_increment_word | pointer_churn_hotset | 32 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 5827 | 4400 |
| delta-friendly | FIXED_SIZE_LINE | point_increment_word | pointer_churn_hotset | 128 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 5827 | 4400 |
| delta-friendly | FIXED_SIZE_LINE | point_write_word | append_hot_region | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 264 | 128 |
| delta-friendly | FIXED_SIZE_LINE | point_write_word | append_hot_region | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 1056 | 512 |
| delta-friendly | FIXED_SIZE_LINE | point_write_word | append_hot_region | 128 | 40.0 | 0.975 | 0.000 | 0.025 | 0.000 | 40 | 1.000 | 0.000 | 0.000 | 6487 | 4720 |
| delta-friendly | FIXED_SIZE_LINE | point_write_word | bursty_local_then_scattered | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 264 | 128 |
| delta-friendly | FIXED_SIZE_LINE | point_write_word | bursty_local_then_scattered | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 1056 | 512 |
| delta-friendly | FIXED_SIZE_LINE | point_write_word | bursty_local_then_scattered | 128 | 36.0 | 0.972 | 0.000 | 0.028 | 0.000 | 36 | 1.000 | 0.000 | 0.000 | 6355 | 4656 |
| delta-friendly | FIXED_SIZE_LINE | point_write_word | mixed_hot_cold | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 264 | 128 |
| delta-friendly | FIXED_SIZE_LINE | point_write_word | mixed_hot_cold | 32 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 5794 | 4384 |
| delta-friendly | FIXED_SIZE_LINE | point_write_word | mixed_hot_cold | 128 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 5794 | 4384 |
| delta-friendly | FIXED_SIZE_LINE | point_write_word | pointer_churn_hotset | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 264 | 128 |
| delta-friendly | FIXED_SIZE_LINE | point_write_word | pointer_churn_hotset | 32 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 5827 | 4400 |
| delta-friendly | FIXED_SIZE_LINE | point_write_word | pointer_churn_hotset | 128 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 5827 | 4400 |
| mixed-irregular | BASE_DELTA | compare_and_swap_word | append_hot_region | 8 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | compare_and_swap_word | append_hot_region | 32 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | compare_and_swap_word | append_hot_region | 128 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | compare_and_swap_word | bursty_local_then_scattered | 8 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | compare_and_swap_word | bursty_local_then_scattered | 32 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | compare_and_swap_word | bursty_local_then_scattered | 128 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | compare_and_swap_word | mixed_hot_cold | 8 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | compare_and_swap_word | mixed_hot_cold | 32 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | compare_and_swap_word | mixed_hot_cold | 128 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | compare_and_swap_word | pointer_churn_hotset | 8 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | compare_and_swap_word | pointer_churn_hotset | 32 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | compare_and_swap_word | pointer_churn_hotset | 128 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_increment_word | append_hot_region | 8 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_increment_word | append_hot_region | 32 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_increment_word | append_hot_region | 128 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_increment_word | bursty_local_then_scattered | 8 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_increment_word | bursty_local_then_scattered | 32 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_increment_word | bursty_local_then_scattered | 128 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_increment_word | mixed_hot_cold | 8 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_increment_word | mixed_hot_cold | 32 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_increment_word | mixed_hot_cold | 128 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_increment_word | pointer_churn_hotset | 8 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_increment_word | pointer_churn_hotset | 32 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_increment_word | pointer_churn_hotset | 128 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_write_word | append_hot_region | 8 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_write_word | append_hot_region | 32 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_write_word | append_hot_region | 128 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_write_word | bursty_local_then_scattered | 8 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_write_word | bursty_local_then_scattered | 32 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_write_word | bursty_local_then_scattered | 128 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_write_word | mixed_hot_cold | 8 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_write_word | mixed_hot_cold | 32 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_write_word | mixed_hot_cold | 128 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_write_word | pointer_churn_hotset | 8 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_write_word | pointer_churn_hotset | 32 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_write_word | pointer_churn_hotset | 128 | 0.0 | 0.000 | 0.000 | 0.000 | 0.000 | 0 | 0.000 | 0.000 | 0.000 | 0 | 0 |
| mixed-irregular | FIXED_SIZE_LINE | compare_and_swap_word | append_hot_region | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 456 | 320 |
| mixed-irregular | FIXED_SIZE_LINE | compare_and_swap_word | append_hot_region | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 1824 | 1280 |
| mixed-irregular | FIXED_SIZE_LINE | compare_and_swap_word | append_hot_region | 128 | 40.0 | 0.975 | 0.000 | 0.025 | 0.000 | 40 | 1.000 | 0.000 | 0.000 | 8959 | 5656 |
| mixed-irregular | FIXED_SIZE_LINE | compare_and_swap_word | bursty_local_then_scattered | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 456 | 320 |
| mixed-irregular | FIXED_SIZE_LINE | compare_and_swap_word | bursty_local_then_scattered | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 1824 | 1280 |
| mixed-irregular | FIXED_SIZE_LINE | compare_and_swap_word | bursty_local_then_scattered | 128 | 36.0 | 0.972 | 0.000 | 0.028 | 0.000 | 36 | 1.000 | 0.000 | 0.000 | 8731 | 5496 |
| mixed-irregular | FIXED_SIZE_LINE | compare_and_swap_word | mixed_hot_cold | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 456 | 320 |
| mixed-irregular | FIXED_SIZE_LINE | compare_and_swap_word | mixed_hot_cold | 32 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 7762 | 4816 |
| mixed-irregular | FIXED_SIZE_LINE | compare_and_swap_word | mixed_hot_cold | 128 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 7762 | 4816 |
| mixed-irregular | FIXED_SIZE_LINE | compare_and_swap_word | pointer_churn_hotset | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 456 | 320 |
| mixed-irregular | FIXED_SIZE_LINE | compare_and_swap_word | pointer_churn_hotset | 32 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 7819 | 4856 |
| mixed-irregular | FIXED_SIZE_LINE | compare_and_swap_word | pointer_churn_hotset | 128 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 7819 | 4856 |
| mixed-irregular | FIXED_SIZE_LINE | point_increment_word | append_hot_region | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 456 | 320 |
| mixed-irregular | FIXED_SIZE_LINE | point_increment_word | append_hot_region | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 1824 | 1280 |
| mixed-irregular | FIXED_SIZE_LINE | point_increment_word | append_hot_region | 128 | 40.0 | 0.975 | 0.000 | 0.025 | 0.000 | 40 | 1.000 | 0.000 | 0.000 | 8959 | 5656 |
| mixed-irregular | FIXED_SIZE_LINE | point_increment_word | bursty_local_then_scattered | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 456 | 320 |
| mixed-irregular | FIXED_SIZE_LINE | point_increment_word | bursty_local_then_scattered | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 1824 | 1280 |
| mixed-irregular | FIXED_SIZE_LINE | point_increment_word | bursty_local_then_scattered | 128 | 36.0 | 0.972 | 0.000 | 0.028 | 0.000 | 36 | 1.000 | 0.000 | 0.000 | 8731 | 5496 |
| mixed-irregular | FIXED_SIZE_LINE | point_increment_word | mixed_hot_cold | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 456 | 320 |
| mixed-irregular | FIXED_SIZE_LINE | point_increment_word | mixed_hot_cold | 32 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 7762 | 4816 |
| mixed-irregular | FIXED_SIZE_LINE | point_increment_word | mixed_hot_cold | 128 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 7762 | 4816 |
| mixed-irregular | FIXED_SIZE_LINE | point_increment_word | pointer_churn_hotset | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 456 | 320 |
| mixed-irregular | FIXED_SIZE_LINE | point_increment_word | pointer_churn_hotset | 32 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 7819 | 4856 |
| mixed-irregular | FIXED_SIZE_LINE | point_increment_word | pointer_churn_hotset | 128 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 7819 | 4856 |
| mixed-irregular | FIXED_SIZE_LINE | point_write_word | append_hot_region | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 456 | 320 |
| mixed-irregular | FIXED_SIZE_LINE | point_write_word | append_hot_region | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 1824 | 1280 |
| mixed-irregular | FIXED_SIZE_LINE | point_write_word | append_hot_region | 128 | 40.0 | 0.975 | 0.000 | 0.025 | 0.000 | 40 | 1.000 | 0.000 | 0.000 | 8959 | 5656 |
| mixed-irregular | FIXED_SIZE_LINE | point_write_word | bursty_local_then_scattered | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 456 | 320 |
| mixed-irregular | FIXED_SIZE_LINE | point_write_word | bursty_local_then_scattered | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 1824 | 1280 |
| mixed-irregular | FIXED_SIZE_LINE | point_write_word | bursty_local_then_scattered | 128 | 36.0 | 0.972 | 0.000 | 0.028 | 0.000 | 36 | 1.000 | 0.000 | 0.000 | 8731 | 5496 |
| mixed-irregular | FIXED_SIZE_LINE | point_write_word | mixed_hot_cold | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 456 | 320 |
| mixed-irregular | FIXED_SIZE_LINE | point_write_word | mixed_hot_cold | 32 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 7762 | 4816 |
| mixed-irregular | FIXED_SIZE_LINE | point_write_word | mixed_hot_cold | 128 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 7762 | 4816 |
| mixed-irregular | FIXED_SIZE_LINE | point_write_word | pointer_churn_hotset | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 456 | 320 |
| mixed-irregular | FIXED_SIZE_LINE | point_write_word | pointer_churn_hotset | 32 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 7819 | 4856 |
| mixed-irregular | FIXED_SIZE_LINE | point_write_word | pointer_churn_hotset | 128 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 7819 | 4856 |
| pointer-rich | BASE_DELTA | compare_and_swap_word | append_hot_region | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| pointer-rich | BASE_DELTA | compare_and_swap_word | append_hot_region | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 576 | 64 |
| pointer-rich | BASE_DELTA | compare_and_swap_word | append_hot_region | 128 | 40.0 | 0.975 | 0.000 | 0.025 | 0.000 | 40 | 1.000 | 0.000 | 0.000 | 5838 | 4174 |
| pointer-rich | BASE_DELTA | compare_and_swap_word | bursty_local_then_scattered | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| pointer-rich | BASE_DELTA | compare_and_swap_word | bursty_local_then_scattered | 32 | 32.0 | 0.969 | 0.031 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 2638 | 1102 |
| pointer-rich | BASE_DELTA | compare_and_swap_word | bursty_local_then_scattered | 128 | 36.0 | 0.944 | 0.028 | 0.028 | 0.000 | 36 | 1.000 | 0.000 | 0.000 | 7828 | 5204 |
| pointer-rich | BASE_DELTA | compare_and_swap_word | mixed_hot_cold | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| pointer-rich | BASE_DELTA | compare_and_swap_word | mixed_hot_cold | 32 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 5460 | 4132 |
| pointer-rich | BASE_DELTA | compare_and_swap_word | mixed_hot_cold | 128 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 5460 | 4132 |
| pointer-rich | BASE_DELTA | compare_and_swap_word | pointer_churn_hotset | 8 | 8.0 | 0.750 | 0.250 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 4268 | 2092 |
| pointer-rich | BASE_DELTA | compare_and_swap_word | pointer_churn_hotset | 32 | 20.0 | 0.700 | 0.250 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 15788 | 9324 |
| pointer-rich | BASE_DELTA | compare_and_swap_word | pointer_churn_hotset | 128 | 20.0 | 0.700 | 0.250 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 15788 | 9324 |
| pointer-rich | BASE_DELTA | point_increment_word | append_hot_region | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| pointer-rich | BASE_DELTA | point_increment_word | append_hot_region | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 576 | 64 |
| pointer-rich | BASE_DELTA | point_increment_word | append_hot_region | 128 | 40.0 | 0.975 | 0.000 | 0.025 | 0.000 | 40 | 1.000 | 0.000 | 0.000 | 5838 | 4174 |
| pointer-rich | BASE_DELTA | point_increment_word | bursty_local_then_scattered | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| pointer-rich | BASE_DELTA | point_increment_word | bursty_local_then_scattered | 32 | 32.0 | 0.969 | 0.031 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 2638 | 1102 |
| pointer-rich | BASE_DELTA | point_increment_word | bursty_local_then_scattered | 128 | 36.0 | 0.944 | 0.028 | 0.028 | 0.000 | 36 | 1.000 | 0.000 | 0.000 | 7828 | 5204 |
| pointer-rich | BASE_DELTA | point_increment_word | mixed_hot_cold | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| pointer-rich | BASE_DELTA | point_increment_word | mixed_hot_cold | 32 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 5460 | 4132 |
| pointer-rich | BASE_DELTA | point_increment_word | mixed_hot_cold | 128 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 5460 | 4132 |
| pointer-rich | BASE_DELTA | point_increment_word | pointer_churn_hotset | 8 | 8.0 | 0.750 | 0.250 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 4268 | 2092 |
| pointer-rich | BASE_DELTA | point_increment_word | pointer_churn_hotset | 32 | 20.0 | 0.700 | 0.250 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 15788 | 9324 |
| pointer-rich | BASE_DELTA | point_increment_word | pointer_churn_hotset | 128 | 20.0 | 0.700 | 0.250 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 15788 | 9324 |
| pointer-rich | BASE_DELTA | point_write_word | append_hot_region | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| pointer-rich | BASE_DELTA | point_write_word | append_hot_region | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 576 | 64 |
| pointer-rich | BASE_DELTA | point_write_word | append_hot_region | 128 | 40.0 | 0.975 | 0.000 | 0.025 | 0.000 | 40 | 1.000 | 0.000 | 0.000 | 5838 | 4174 |
| pointer-rich | BASE_DELTA | point_write_word | bursty_local_then_scattered | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| pointer-rich | BASE_DELTA | point_write_word | bursty_local_then_scattered | 32 | 32.0 | 0.969 | 0.031 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 2638 | 1102 |
| pointer-rich | BASE_DELTA | point_write_word | bursty_local_then_scattered | 128 | 36.0 | 0.944 | 0.028 | 0.028 | 0.000 | 36 | 1.000 | 0.000 | 0.000 | 7828 | 5204 |
| pointer-rich | BASE_DELTA | point_write_word | mixed_hot_cold | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 144 | 16 |
| pointer-rich | BASE_DELTA | point_write_word | mixed_hot_cold | 32 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 5460 | 4132 |
| pointer-rich | BASE_DELTA | point_write_word | mixed_hot_cold | 128 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 5460 | 4132 |
| pointer-rich | BASE_DELTA | point_write_word | pointer_churn_hotset | 8 | 8.0 | 0.750 | 0.250 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 4268 | 2092 |
| pointer-rich | BASE_DELTA | point_write_word | pointer_churn_hotset | 32 | 20.0 | 0.700 | 0.250 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 15788 | 9324 |
| pointer-rich | BASE_DELTA | point_write_word | pointer_churn_hotset | 128 | 20.0 | 0.700 | 0.250 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 15788 | 9324 |
| pointer-rich | FIXED_SIZE_LINE | compare_and_swap_word | append_hot_region | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 328 | 192 |
| pointer-rich | FIXED_SIZE_LINE | compare_and_swap_word | append_hot_region | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 1312 | 768 |
| pointer-rich | FIXED_SIZE_LINE | compare_and_swap_word | append_hot_region | 128 | 40.0 | 0.975 | 0.000 | 0.025 | 0.000 | 40 | 1.000 | 0.000 | 0.000 | 7311 | 5032 |
| pointer-rich | FIXED_SIZE_LINE | compare_and_swap_word | bursty_local_then_scattered | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 328 | 192 |
| pointer-rich | FIXED_SIZE_LINE | compare_and_swap_word | bursty_local_then_scattered | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 1312 | 768 |
| pointer-rich | FIXED_SIZE_LINE | compare_and_swap_word | bursty_local_then_scattered | 128 | 36.0 | 0.972 | 0.000 | 0.028 | 0.000 | 36 | 1.000 | 0.000 | 0.000 | 7147 | 4936 |
| pointer-rich | FIXED_SIZE_LINE | compare_and_swap_word | mixed_hot_cold | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 328 | 192 |
| pointer-rich | FIXED_SIZE_LINE | compare_and_swap_word | mixed_hot_cold | 32 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 6450 | 4528 |
| pointer-rich | FIXED_SIZE_LINE | compare_and_swap_word | mixed_hot_cold | 128 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 6450 | 4528 |
| pointer-rich | FIXED_SIZE_LINE | compare_and_swap_word | pointer_churn_hotset | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 328 | 192 |
| pointer-rich | FIXED_SIZE_LINE | compare_and_swap_word | pointer_churn_hotset | 32 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 6491 | 4552 |
| pointer-rich | FIXED_SIZE_LINE | compare_and_swap_word | pointer_churn_hotset | 128 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 6491 | 4552 |
| pointer-rich | FIXED_SIZE_LINE | point_increment_word | append_hot_region | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 328 | 192 |
| pointer-rich | FIXED_SIZE_LINE | point_increment_word | append_hot_region | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 1312 | 768 |
| pointer-rich | FIXED_SIZE_LINE | point_increment_word | append_hot_region | 128 | 40.0 | 0.975 | 0.000 | 0.025 | 0.000 | 40 | 1.000 | 0.000 | 0.000 | 7311 | 5032 |
| pointer-rich | FIXED_SIZE_LINE | point_increment_word | bursty_local_then_scattered | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 328 | 192 |
| pointer-rich | FIXED_SIZE_LINE | point_increment_word | bursty_local_then_scattered | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 1312 | 768 |
| pointer-rich | FIXED_SIZE_LINE | point_increment_word | bursty_local_then_scattered | 128 | 36.0 | 0.972 | 0.000 | 0.028 | 0.000 | 36 | 1.000 | 0.000 | 0.000 | 7147 | 4936 |
| pointer-rich | FIXED_SIZE_LINE | point_increment_word | mixed_hot_cold | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 328 | 192 |
| pointer-rich | FIXED_SIZE_LINE | point_increment_word | mixed_hot_cold | 32 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 6450 | 4528 |
| pointer-rich | FIXED_SIZE_LINE | point_increment_word | mixed_hot_cold | 128 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 6450 | 4528 |
| pointer-rich | FIXED_SIZE_LINE | point_increment_word | pointer_churn_hotset | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 328 | 192 |
| pointer-rich | FIXED_SIZE_LINE | point_increment_word | pointer_churn_hotset | 32 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 6491 | 4552 |
| pointer-rich | FIXED_SIZE_LINE | point_increment_word | pointer_churn_hotset | 128 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 6491 | 4552 |
| pointer-rich | FIXED_SIZE_LINE | point_write_word | append_hot_region | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 328 | 192 |
| pointer-rich | FIXED_SIZE_LINE | point_write_word | append_hot_region | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 1312 | 768 |
| pointer-rich | FIXED_SIZE_LINE | point_write_word | append_hot_region | 128 | 40.0 | 0.975 | 0.000 | 0.025 | 0.000 | 40 | 1.000 | 0.000 | 0.000 | 7311 | 5032 |
| pointer-rich | FIXED_SIZE_LINE | point_write_word | bursty_local_then_scattered | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 328 | 192 |
| pointer-rich | FIXED_SIZE_LINE | point_write_word | bursty_local_then_scattered | 32 | 32.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 1312 | 768 |
| pointer-rich | FIXED_SIZE_LINE | point_write_word | bursty_local_then_scattered | 128 | 36.0 | 0.972 | 0.000 | 0.028 | 0.000 | 36 | 1.000 | 0.000 | 0.000 | 7147 | 4936 |
| pointer-rich | FIXED_SIZE_LINE | point_write_word | mixed_hot_cold | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 328 | 192 |
| pointer-rich | FIXED_SIZE_LINE | point_write_word | mixed_hot_cold | 32 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 6450 | 4528 |
| pointer-rich | FIXED_SIZE_LINE | point_write_word | mixed_hot_cold | 128 | 19.0 | 0.947 | 0.000 | 0.053 | 0.000 | 19 | 1.000 | 0.000 | 0.000 | 6450 | 4528 |
| pointer-rich | FIXED_SIZE_LINE | point_write_word | pointer_churn_hotset | 8 | 8.0 | 1.000 | 0.000 | 0.000 | 1.000 | 0 | 1.000 | 1.000 | 0.000 | 328 | 192 |
| pointer-rich | FIXED_SIZE_LINE | point_write_word | pointer_churn_hotset | 32 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 6491 | 4552 |
| pointer-rich | FIXED_SIZE_LINE | point_write_word | pointer_churn_hotset | 128 | 20.0 | 0.950 | 0.000 | 0.050 | 0.000 | 20 | 1.000 | 0.000 | 0.000 | 6491 | 4552 |

## Stability frontier

| Family | Format | Operator | Pattern | Stay compressed | No RAW promotion | No recompress domination |
| --- | --- | --- | --- | ---: | ---: | ---: |
| delta-friendly | BASE_DELTA | compare_and_swap_word | append_hot_region | 32 | 32 | 32 |
| delta-friendly | BASE_DELTA | compare_and_swap_word | bursty_local_then_scattered | 32 | 32 | 32 |
| delta-friendly | BASE_DELTA | compare_and_swap_word | mixed_hot_cold | 8 | 8 | 8 |
| delta-friendly | BASE_DELTA | compare_and_swap_word | pointer_churn_hotset | 8 | 8 | 8 |
| delta-friendly | BASE_DELTA | point_increment_word | append_hot_region | 32 | 32 | 32 |
| delta-friendly | BASE_DELTA | point_increment_word | bursty_local_then_scattered | 32 | 32 | 32 |
| delta-friendly | BASE_DELTA | point_increment_word | mixed_hot_cold | 8 | 8 | 8 |
| delta-friendly | BASE_DELTA | point_increment_word | pointer_churn_hotset | 8 | 8 | 8 |
| delta-friendly | BASE_DELTA | point_write_word | append_hot_region | 32 | 32 | 32 |
| delta-friendly | BASE_DELTA | point_write_word | bursty_local_then_scattered | 32 | 32 | 32 |
| delta-friendly | BASE_DELTA | point_write_word | mixed_hot_cold | 8 | 8 | 8 |
| delta-friendly | BASE_DELTA | point_write_word | pointer_churn_hotset | 8 | 8 | 8 |
| delta-friendly | FIXED_SIZE_LINE | compare_and_swap_word | append_hot_region | 32 | 32 | 32 |
| delta-friendly | FIXED_SIZE_LINE | compare_and_swap_word | bursty_local_then_scattered | 32 | 32 | 32 |
| delta-friendly | FIXED_SIZE_LINE | compare_and_swap_word | mixed_hot_cold | 8 | 8 | 8 |
| delta-friendly | FIXED_SIZE_LINE | compare_and_swap_word | pointer_churn_hotset | 8 | 8 | 8 |
| delta-friendly | FIXED_SIZE_LINE | point_increment_word | append_hot_region | 32 | 32 | 32 |
| delta-friendly | FIXED_SIZE_LINE | point_increment_word | bursty_local_then_scattered | 32 | 32 | 32 |
| delta-friendly | FIXED_SIZE_LINE | point_increment_word | mixed_hot_cold | 8 | 8 | 8 |
| delta-friendly | FIXED_SIZE_LINE | point_increment_word | pointer_churn_hotset | 8 | 8 | 8 |
| delta-friendly | FIXED_SIZE_LINE | point_write_word | append_hot_region | 32 | 32 | 32 |
| delta-friendly | FIXED_SIZE_LINE | point_write_word | bursty_local_then_scattered | 32 | 32 | 32 |
| delta-friendly | FIXED_SIZE_LINE | point_write_word | mixed_hot_cold | 8 | 8 | 8 |
| delta-friendly | FIXED_SIZE_LINE | point_write_word | pointer_churn_hotset | 8 | 8 | 8 |
| mixed-irregular | BASE_DELTA | compare_and_swap_word | append_hot_region | 0 | 0 | 0 |
| mixed-irregular | BASE_DELTA | compare_and_swap_word | bursty_local_then_scattered | 0 | 0 | 0 |
| mixed-irregular | BASE_DELTA | compare_and_swap_word | mixed_hot_cold | 0 | 0 | 0 |
| mixed-irregular | BASE_DELTA | compare_and_swap_word | pointer_churn_hotset | 0 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_increment_word | append_hot_region | 0 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_increment_word | bursty_local_then_scattered | 0 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_increment_word | mixed_hot_cold | 0 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_increment_word | pointer_churn_hotset | 0 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_write_word | append_hot_region | 0 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_write_word | bursty_local_then_scattered | 0 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_write_word | mixed_hot_cold | 0 | 0 | 0 |
| mixed-irregular | BASE_DELTA | point_write_word | pointer_churn_hotset | 0 | 0 | 0 |
| mixed-irregular | FIXED_SIZE_LINE | compare_and_swap_word | append_hot_region | 32 | 32 | 32 |
| mixed-irregular | FIXED_SIZE_LINE | compare_and_swap_word | bursty_local_then_scattered | 32 | 32 | 32 |
| mixed-irregular | FIXED_SIZE_LINE | compare_and_swap_word | mixed_hot_cold | 8 | 8 | 8 |
| mixed-irregular | FIXED_SIZE_LINE | compare_and_swap_word | pointer_churn_hotset | 8 | 8 | 8 |
| mixed-irregular | FIXED_SIZE_LINE | point_increment_word | append_hot_region | 32 | 32 | 32 |
| mixed-irregular | FIXED_SIZE_LINE | point_increment_word | bursty_local_then_scattered | 32 | 32 | 32 |
| mixed-irregular | FIXED_SIZE_LINE | point_increment_word | mixed_hot_cold | 8 | 8 | 8 |
| mixed-irregular | FIXED_SIZE_LINE | point_increment_word | pointer_churn_hotset | 8 | 8 | 8 |
| mixed-irregular | FIXED_SIZE_LINE | point_write_word | append_hot_region | 32 | 32 | 32 |
| mixed-irregular | FIXED_SIZE_LINE | point_write_word | bursty_local_then_scattered | 32 | 32 | 32 |
| mixed-irregular | FIXED_SIZE_LINE | point_write_word | mixed_hot_cold | 8 | 8 | 8 |
| mixed-irregular | FIXED_SIZE_LINE | point_write_word | pointer_churn_hotset | 8 | 8 | 8 |
| pointer-rich | BASE_DELTA | compare_and_swap_word | append_hot_region | 32 | 32 | 32 |
| pointer-rich | BASE_DELTA | compare_and_swap_word | bursty_local_then_scattered | 32 | 32 | 32 |
| pointer-rich | BASE_DELTA | compare_and_swap_word | mixed_hot_cold | 8 | 8 | 8 |
| pointer-rich | BASE_DELTA | compare_and_swap_word | pointer_churn_hotset | 8 | 8 | 8 |
| pointer-rich | BASE_DELTA | point_increment_word | append_hot_region | 32 | 32 | 32 |
| pointer-rich | BASE_DELTA | point_increment_word | bursty_local_then_scattered | 32 | 32 | 32 |
| pointer-rich | BASE_DELTA | point_increment_word | mixed_hot_cold | 8 | 8 | 8 |
| pointer-rich | BASE_DELTA | point_increment_word | pointer_churn_hotset | 8 | 8 | 8 |
| pointer-rich | BASE_DELTA | point_write_word | append_hot_region | 32 | 32 | 32 |
| pointer-rich | BASE_DELTA | point_write_word | bursty_local_then_scattered | 32 | 32 | 32 |
| pointer-rich | BASE_DELTA | point_write_word | mixed_hot_cold | 8 | 8 | 8 |
| pointer-rich | BASE_DELTA | point_write_word | pointer_churn_hotset | 8 | 8 | 8 |
| pointer-rich | FIXED_SIZE_LINE | compare_and_swap_word | append_hot_region | 32 | 32 | 32 |
| pointer-rich | FIXED_SIZE_LINE | compare_and_swap_word | bursty_local_then_scattered | 32 | 32 | 32 |
| pointer-rich | FIXED_SIZE_LINE | compare_and_swap_word | mixed_hot_cold | 8 | 8 | 8 |
| pointer-rich | FIXED_SIZE_LINE | compare_and_swap_word | pointer_churn_hotset | 8 | 8 | 8 |
| pointer-rich | FIXED_SIZE_LINE | point_increment_word | append_hot_region | 32 | 32 | 32 |
| pointer-rich | FIXED_SIZE_LINE | point_increment_word | bursty_local_then_scattered | 32 | 32 | 32 |
| pointer-rich | FIXED_SIZE_LINE | point_increment_word | mixed_hot_cold | 8 | 8 | 8 |
| pointer-rich | FIXED_SIZE_LINE | point_increment_word | pointer_churn_hotset | 8 | 8 | 8 |
| pointer-rich | FIXED_SIZE_LINE | point_write_word | append_hot_region | 32 | 32 | 32 |
| pointer-rich | FIXED_SIZE_LINE | point_write_word | bursty_local_then_scattered | 32 | 32 | 32 |
| pointer-rich | FIXED_SIZE_LINE | point_write_word | mixed_hot_cold | 8 | 8 | 8 |
| pointer-rich | FIXED_SIZE_LINE | point_write_word | pointer_churn_hotset | 8 | 8 | 8 |

## Mixed Read/Write Summary

| Family | Format | Baseline | Pattern | Target ops | Read correct | Write correct | Ops before RAW | Reads before RAW | Writes before RAW | Final survival | Promotion step | Bytes | Write amp | Support |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| delta-friendly | BASE_DELTA | CURRENT_ADAPTIVE | append_hot_region | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1150 | 8 | weakly |
| delta-friendly | BASE_DELTA | CURRENT_ADAPTIVE | append_hot_region | 32 | 1.000 | 1.000 | 32.0 | 14.0 | 18.0 | 1.000 | 0 | 4144 | 36 | strongly |
| delta-friendly | BASE_DELTA | CURRENT_ADAPTIVE | append_hot_region | 128 | 1.000 | 1.000 | 39.0 | 16.0 | 23.0 | 0.000 | 40 | 47470 | 4558 | weakly |
| delta-friendly | BASE_DELTA | CURRENT_ADAPTIVE | bursty_local_then_scattered | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1150 | 8 | weakly |
| delta-friendly | BASE_DELTA | CURRENT_ADAPTIVE | bursty_local_then_scattered | 32 | 1.000 | 1.000 | 32.0 | 14.0 | 18.0 | 1.000 | 0 | 5308 | 1074 | strongly |
| delta-friendly | BASE_DELTA | CURRENT_ADAPTIVE | bursty_local_then_scattered | 128 | 1.000 | 1.000 | 47.0 | 20.0 | 27.0 | 0.000 | 48 | 19396 | 5572 | weakly |
| delta-friendly | BASE_DELTA | CURRENT_ADAPTIVE | mixed_hot_cold | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 738 | 8 | weakly |
| delta-friendly | BASE_DELTA | CURRENT_ADAPTIVE | mixed_hot_cold | 32 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 10440 | 4172 | weakly |
| delta-friendly | BASE_DELTA | CURRENT_ADAPTIVE | mixed_hot_cold | 128 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 36376 | 4636 | not_at_all |
| delta-friendly | BASE_DELTA | CURRENT_ADAPTIVE | pointer_churn_hotset | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1142 | 8 | weakly |
| delta-friendly | BASE_DELTA | CURRENT_ADAPTIVE | pointer_churn_hotset | 32 | 1.000 | 1.000 | 19.0 | 8.0 | 11.0 | 0.000 | 20 | 13570 | 4166 | weakly |
| delta-friendly | BASE_DELTA | CURRENT_ADAPTIVE | pointer_churn_hotset | 128 | 1.000 | 1.000 | 19.0 | 8.0 | 11.0 | 0.000 | 20 | 52250 | 4630 | not_at_all |
| delta-friendly | BASE_DELTA | PROMOTE_ON_INVALIDATE | append_hot_region | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1150 | 8 | weakly |
| delta-friendly | BASE_DELTA | PROMOTE_ON_INVALIDATE | append_hot_region | 32 | 1.000 | 1.000 | 32.0 | 14.0 | 18.0 | 1.000 | 0 | 4144 | 36 | strongly |
| delta-friendly | BASE_DELTA | PROMOTE_ON_INVALIDATE | append_hot_region | 128 | 1.000 | 1.000 | 39.0 | 16.0 | 23.0 | 0.000 | 40 | 43382 | 4558 | weakly |
| delta-friendly | BASE_DELTA | PROMOTE_ON_INVALIDATE | bursty_local_then_scattered | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1150 | 8 | weakly |
| delta-friendly | BASE_DELTA | PROMOTE_ON_INVALIDATE | bursty_local_then_scattered | 32 | 1.000 | 1.000 | 24.0 | 10.0 | 14.0 | 0.000 | 25 | 4638 | 4148 | weakly |
| delta-friendly | BASE_DELTA | PROMOTE_ON_INVALIDATE | bursty_local_then_scattered | 128 | 1.000 | 1.000 | 24.0 | 10.0 | 14.0 | 0.000 | 25 | 14366 | 4612 | not_at_all |
| delta-friendly | BASE_DELTA | PROMOTE_ON_INVALIDATE | mixed_hot_cold | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 738 | 8 | weakly |
| delta-friendly | BASE_DELTA | PROMOTE_ON_INVALIDATE | mixed_hot_cold | 32 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 6352 | 4172 | weakly |
| delta-friendly | BASE_DELTA | PROMOTE_ON_INVALIDATE | mixed_hot_cold | 128 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 32288 | 4636 | not_at_all |
| delta-friendly | BASE_DELTA | PROMOTE_ON_INVALIDATE | pointer_churn_hotset | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1142 | 8 | weakly |
| delta-friendly | BASE_DELTA | PROMOTE_ON_INVALIDATE | pointer_churn_hotset | 32 | 1.000 | 1.000 | 19.0 | 8.0 | 11.0 | 0.000 | 20 | 9482 | 4166 | weakly |
| delta-friendly | BASE_DELTA | PROMOTE_ON_INVALIDATE | pointer_churn_hotset | 128 | 1.000 | 1.000 | 19.0 | 8.0 | 11.0 | 0.000 | 20 | 48162 | 4630 | not_at_all |
| delta-friendly | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | append_hot_region | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1318 | 64 | weakly |
| delta-friendly | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | append_hot_region | 32 | 1.000 | 1.000 | 32.0 | 14.0 | 18.0 | 1.000 | 0 | 4796 | 288 | strongly |
| delta-friendly | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | append_hot_region | 128 | 1.000 | 1.000 | 39.0 | 16.0 | 23.0 | 0.000 | 40 | 48314 | 4880 | weakly |
| delta-friendly | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | bursty_local_then_scattered | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1318 | 64 | weakly |
| delta-friendly | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | bursty_local_then_scattered | 32 | 1.000 | 1.000 | 32.0 | 14.0 | 18.0 | 1.000 | 0 | 3861 | 288 | strongly |
| delta-friendly | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | bursty_local_then_scattered | 128 | 1.000 | 1.000 | 47.0 | 20.0 | 27.0 | 0.000 | 48 | 18255 | 4912 | weakly |
| delta-friendly | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | mixed_hot_cold | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 893 | 64 | weakly |
| delta-friendly | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | mixed_hot_cold | 32 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 10849 | 4312 | weakly |
| delta-friendly | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | mixed_hot_cold | 128 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 36785 | 4776 | not_at_all |
| delta-friendly | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | pointer_churn_hotset | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1318 | 64 | weakly |
| delta-friendly | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | pointer_churn_hotset | 32 | 1.000 | 1.000 | 19.0 | 8.0 | 11.0 | 0.000 | 20 | 14031 | 4320 | weakly |
| delta-friendly | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | pointer_churn_hotset | 128 | 1.000 | 1.000 | 19.0 | 8.0 | 11.0 | 0.000 | 20 | 52711 | 4784 | not_at_all |
| delta-friendly | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | append_hot_region | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1318 | 64 | weakly |
| delta-friendly | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | append_hot_region | 32 | 1.000 | 1.000 | 32.0 | 14.0 | 18.0 | 1.000 | 0 | 4796 | 288 | strongly |
| delta-friendly | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | append_hot_region | 128 | 1.000 | 1.000 | 39.0 | 16.0 | 23.0 | 0.000 | 40 | 44226 | 4880 | weakly |
| delta-friendly | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | bursty_local_then_scattered | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1318 | 64 | weakly |
| delta-friendly | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | bursty_local_then_scattered | 32 | 1.000 | 1.000 | 32.0 | 14.0 | 18.0 | 1.000 | 0 | 3861 | 288 | strongly |
| delta-friendly | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | bursty_local_then_scattered | 128 | 1.000 | 1.000 | 47.0 | 20.0 | 27.0 | 0.000 | 48 | 14167 | 4912 | weakly |
| delta-friendly | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | mixed_hot_cold | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 893 | 64 | weakly |
| delta-friendly | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | mixed_hot_cold | 32 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 6761 | 4312 | weakly |
| delta-friendly | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | mixed_hot_cold | 128 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 32697 | 4776 | not_at_all |
| delta-friendly | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | pointer_churn_hotset | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1318 | 64 | weakly |
| delta-friendly | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | pointer_churn_hotset | 32 | 1.000 | 1.000 | 19.0 | 8.0 | 11.0 | 0.000 | 20 | 9943 | 4320 | weakly |
| delta-friendly | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | pointer_churn_hotset | 128 | 1.000 | 1.000 | 19.0 | 8.0 | 11.0 | 0.000 | 20 | 48623 | 4784 | not_at_all |
| delta-friendly | RAW | ALWAYS_RAW | append_hot_region | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 4088 | 32 | not_at_all |
| delta-friendly | RAW | ALWAYS_RAW | append_hot_region | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 14528 | 144 | not_at_all |
| delta-friendly | RAW | ALWAYS_RAW | append_hot_region | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 54168 | 608 | not_at_all |
| delta-friendly | RAW | ALWAYS_RAW | bursty_local_then_scattered | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 4088 | 32 | not_at_all |
| delta-friendly | RAW | ALWAYS_RAW | bursty_local_then_scattered | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 10936 | 144 | not_at_all |
| delta-friendly | RAW | ALWAYS_RAW | bursty_local_then_scattered | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 20664 | 608 | not_at_all |
| delta-friendly | RAW | ALWAYS_RAW | mixed_hot_cold | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 2440 | 32 | not_at_all |
| delta-friendly | RAW | ALWAYS_RAW | mixed_hot_cold | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 8936 | 144 | not_at_all |
| delta-friendly | RAW | ALWAYS_RAW | mixed_hot_cold | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 34872 | 608 | not_at_all |
| delta-friendly | RAW | ALWAYS_RAW | pointer_churn_hotset | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 4056 | 32 | not_at_all |
| delta-friendly | RAW | ALWAYS_RAW | pointer_churn_hotset | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 14240 | 144 | not_at_all |
| delta-friendly | RAW | ALWAYS_RAW | pointer_churn_hotset | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 52920 | 608 | not_at_all |
| mixed-irregular | BASE_DELTA | CURRENT_ADAPTIVE | append_hot_region | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 4088 | 32 | not_at_all |
| mixed-irregular | BASE_DELTA | CURRENT_ADAPTIVE | append_hot_region | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 14528 | 144 | not_at_all |
| mixed-irregular | BASE_DELTA | CURRENT_ADAPTIVE | append_hot_region | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 54168 | 608 | not_at_all |
| mixed-irregular | BASE_DELTA | CURRENT_ADAPTIVE | bursty_local_then_scattered | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 4088 | 32 | not_at_all |
| mixed-irregular | BASE_DELTA | CURRENT_ADAPTIVE | bursty_local_then_scattered | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 10936 | 144 | not_at_all |
| mixed-irregular | BASE_DELTA | CURRENT_ADAPTIVE | bursty_local_then_scattered | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 20664 | 608 | not_at_all |
| mixed-irregular | BASE_DELTA | CURRENT_ADAPTIVE | mixed_hot_cold | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 2440 | 32 | not_at_all |
| mixed-irregular | BASE_DELTA | CURRENT_ADAPTIVE | mixed_hot_cold | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 8936 | 144 | not_at_all |
| mixed-irregular | BASE_DELTA | CURRENT_ADAPTIVE | mixed_hot_cold | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 34872 | 608 | not_at_all |
| mixed-irregular | BASE_DELTA | CURRENT_ADAPTIVE | pointer_churn_hotset | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 2328 | 32 | not_at_all |
| mixed-irregular | BASE_DELTA | CURRENT_ADAPTIVE | pointer_churn_hotset | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 8192 | 144 | not_at_all |
| mixed-irregular | BASE_DELTA | CURRENT_ADAPTIVE | pointer_churn_hotset | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 30456 | 608 | not_at_all |
| mixed-irregular | BASE_DELTA | PROMOTE_ON_INVALIDATE | append_hot_region | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 4088 | 32 | not_at_all |
| mixed-irregular | BASE_DELTA | PROMOTE_ON_INVALIDATE | append_hot_region | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 14528 | 144 | not_at_all |
| mixed-irregular | BASE_DELTA | PROMOTE_ON_INVALIDATE | append_hot_region | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 54168 | 608 | not_at_all |
| mixed-irregular | BASE_DELTA | PROMOTE_ON_INVALIDATE | bursty_local_then_scattered | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 4088 | 32 | not_at_all |
| mixed-irregular | BASE_DELTA | PROMOTE_ON_INVALIDATE | bursty_local_then_scattered | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 10936 | 144 | not_at_all |
| mixed-irregular | BASE_DELTA | PROMOTE_ON_INVALIDATE | bursty_local_then_scattered | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 20664 | 608 | not_at_all |
| mixed-irregular | BASE_DELTA | PROMOTE_ON_INVALIDATE | mixed_hot_cold | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 2440 | 32 | not_at_all |
| mixed-irregular | BASE_DELTA | PROMOTE_ON_INVALIDATE | mixed_hot_cold | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 8936 | 144 | not_at_all |
| mixed-irregular | BASE_DELTA | PROMOTE_ON_INVALIDATE | mixed_hot_cold | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 34872 | 608 | not_at_all |
| mixed-irregular | BASE_DELTA | PROMOTE_ON_INVALIDATE | pointer_churn_hotset | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 2328 | 32 | not_at_all |
| mixed-irregular | BASE_DELTA | PROMOTE_ON_INVALIDATE | pointer_churn_hotset | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 8192 | 144 | not_at_all |
| mixed-irregular | BASE_DELTA | PROMOTE_ON_INVALIDATE | pointer_churn_hotset | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 30456 | 608 | not_at_all |
| mixed-irregular | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | append_hot_region | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 2998 | 160 | weakly |
| mixed-irregular | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | append_hot_region | 32 | 1.000 | 1.000 | 32.0 | 14.0 | 18.0 | 1.000 | 0 | 10844 | 720 | strongly |
| mixed-irregular | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | append_hot_region | 128 | 1.000 | 1.000 | 39.0 | 16.0 | 23.0 | 0.000 | 40 | 56810 | 5432 | weakly |
| mixed-irregular | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | bursty_local_then_scattered | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 2998 | 160 | weakly |
| mixed-irregular | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | bursty_local_then_scattered | 32 | 1.000 | 1.000 | 32.0 | 14.0 | 18.0 | 1.000 | 0 | 8589 | 720 | strongly |
| mixed-irregular | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | bursty_local_then_scattered | 128 | 1.000 | 1.000 | 47.0 | 20.0 | 27.0 | 0.000 | 48 | 25335 | 5560 | weakly |
| mixed-irregular | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | mixed_hot_cold | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1973 | 160 | weakly |
| mixed-irregular | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | mixed_hot_cold | 32 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 14713 | 4552 | weakly |
| mixed-irregular | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | mixed_hot_cold | 128 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 40649 | 5016 | not_at_all |
| mixed-irregular | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | pointer_churn_hotset | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1891 | 160 | weakly |
| mixed-irregular | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | pointer_churn_hotset | 32 | 1.000 | 1.000 | 19.0 | 8.0 | 11.0 | 0.000 | 20 | 14193 | 4584 | weakly |
| mixed-irregular | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | pointer_churn_hotset | 128 | 1.000 | 1.000 | 19.0 | 8.0 | 11.0 | 0.000 | 20 | 36457 | 5048 | not_at_all |
| mixed-irregular | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | append_hot_region | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 2998 | 160 | weakly |
| mixed-irregular | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | append_hot_region | 32 | 1.000 | 1.000 | 32.0 | 14.0 | 18.0 | 1.000 | 0 | 10844 | 720 | strongly |
| mixed-irregular | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | append_hot_region | 128 | 1.000 | 1.000 | 39.0 | 16.0 | 23.0 | 0.000 | 40 | 52722 | 5432 | weakly |
| mixed-irregular | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | bursty_local_then_scattered | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 2998 | 160 | weakly |
| mixed-irregular | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | bursty_local_then_scattered | 32 | 1.000 | 1.000 | 32.0 | 14.0 | 18.0 | 1.000 | 0 | 8589 | 720 | strongly |
| mixed-irregular | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | bursty_local_then_scattered | 128 | 1.000 | 1.000 | 47.0 | 20.0 | 27.0 | 0.000 | 48 | 21247 | 5560 | weakly |
| mixed-irregular | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | mixed_hot_cold | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1973 | 160 | weakly |
| mixed-irregular | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | mixed_hot_cold | 32 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 10625 | 4552 | weakly |
| mixed-irregular | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | mixed_hot_cold | 128 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 36561 | 5016 | not_at_all |
| mixed-irregular | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | pointer_churn_hotset | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1891 | 160 | weakly |
| mixed-irregular | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | pointer_churn_hotset | 32 | 1.000 | 1.000 | 19.0 | 8.0 | 11.0 | 0.000 | 20 | 10105 | 4584 | weakly |
| mixed-irregular | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | pointer_churn_hotset | 128 | 1.000 | 1.000 | 19.0 | 8.0 | 11.0 | 0.000 | 20 | 32369 | 5048 | not_at_all |
| mixed-irregular | RAW | ALWAYS_RAW | append_hot_region | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 4088 | 32 | not_at_all |
| mixed-irregular | RAW | ALWAYS_RAW | append_hot_region | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 14528 | 144 | not_at_all |
| mixed-irregular | RAW | ALWAYS_RAW | append_hot_region | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 54168 | 608 | not_at_all |
| mixed-irregular | RAW | ALWAYS_RAW | bursty_local_then_scattered | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 4088 | 32 | not_at_all |
| mixed-irregular | RAW | ALWAYS_RAW | bursty_local_then_scattered | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 10936 | 144 | not_at_all |
| mixed-irregular | RAW | ALWAYS_RAW | bursty_local_then_scattered | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 20664 | 608 | not_at_all |
| mixed-irregular | RAW | ALWAYS_RAW | mixed_hot_cold | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 2440 | 32 | not_at_all |
| mixed-irregular | RAW | ALWAYS_RAW | mixed_hot_cold | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 8936 | 144 | not_at_all |
| mixed-irregular | RAW | ALWAYS_RAW | mixed_hot_cold | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 34872 | 608 | not_at_all |
| mixed-irregular | RAW | ALWAYS_RAW | pointer_churn_hotset | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 2328 | 32 | not_at_all |
| mixed-irregular | RAW | ALWAYS_RAW | pointer_churn_hotset | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 8192 | 144 | not_at_all |
| mixed-irregular | RAW | ALWAYS_RAW | pointer_churn_hotset | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 30456 | 608 | not_at_all |
| pointer-rich | BASE_DELTA | CURRENT_ADAPTIVE | append_hot_region | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1150 | 8 | weakly |
| pointer-rich | BASE_DELTA | CURRENT_ADAPTIVE | append_hot_region | 32 | 1.000 | 1.000 | 32.0 | 14.0 | 18.0 | 1.000 | 0 | 4144 | 36 | strongly |
| pointer-rich | BASE_DELTA | CURRENT_ADAPTIVE | append_hot_region | 128 | 1.000 | 1.000 | 39.0 | 16.0 | 23.0 | 0.000 | 40 | 47470 | 4558 | weakly |
| pointer-rich | BASE_DELTA | CURRENT_ADAPTIVE | bursty_local_then_scattered | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1150 | 8 | weakly |
| pointer-rich | BASE_DELTA | CURRENT_ADAPTIVE | bursty_local_then_scattered | 32 | 1.000 | 1.000 | 32.0 | 14.0 | 18.0 | 1.000 | 0 | 5308 | 1074 | strongly |
| pointer-rich | BASE_DELTA | CURRENT_ADAPTIVE | bursty_local_then_scattered | 128 | 1.000 | 1.000 | 47.0 | 20.0 | 27.0 | 0.000 | 48 | 19396 | 5572 | weakly |
| pointer-rich | BASE_DELTA | CURRENT_ADAPTIVE | mixed_hot_cold | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 738 | 8 | weakly |
| pointer-rich | BASE_DELTA | CURRENT_ADAPTIVE | mixed_hot_cold | 32 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 10440 | 4172 | weakly |
| pointer-rich | BASE_DELTA | CURRENT_ADAPTIVE | mixed_hot_cold | 128 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 36376 | 4636 | not_at_all |
| pointer-rich | BASE_DELTA | CURRENT_ADAPTIVE | pointer_churn_hotset | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 2212 | 1046 | weakly |
| pointer-rich | BASE_DELTA | CURRENT_ADAPTIVE | pointer_churn_hotset | 32 | 1.000 | 1.000 | 19.0 | 8.0 | 11.0 | 0.000 | 20 | 11820 | 7280 | weakly |
| pointer-rich | BASE_DELTA | CURRENT_ADAPTIVE | pointer_churn_hotset | 128 | 1.000 | 1.000 | 19.0 | 8.0 | 11.0 | 0.000 | 20 | 12804 | 7744 | not_at_all |
| pointer-rich | BASE_DELTA | PROMOTE_ON_INVALIDATE | append_hot_region | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1150 | 8 | weakly |
| pointer-rich | BASE_DELTA | PROMOTE_ON_INVALIDATE | append_hot_region | 32 | 1.000 | 1.000 | 32.0 | 14.0 | 18.0 | 1.000 | 0 | 4144 | 36 | strongly |
| pointer-rich | BASE_DELTA | PROMOTE_ON_INVALIDATE | append_hot_region | 128 | 1.000 | 1.000 | 39.0 | 16.0 | 23.0 | 0.000 | 40 | 43382 | 4558 | weakly |
| pointer-rich | BASE_DELTA | PROMOTE_ON_INVALIDATE | bursty_local_then_scattered | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1150 | 8 | weakly |
| pointer-rich | BASE_DELTA | PROMOTE_ON_INVALIDATE | bursty_local_then_scattered | 32 | 1.000 | 1.000 | 24.0 | 10.0 | 14.0 | 0.000 | 25 | 4638 | 4148 | weakly |
| pointer-rich | BASE_DELTA | PROMOTE_ON_INVALIDATE | bursty_local_then_scattered | 128 | 1.000 | 1.000 | 24.0 | 10.0 | 14.0 | 0.000 | 25 | 14366 | 4612 | not_at_all |
| pointer-rich | BASE_DELTA | PROMOTE_ON_INVALIDATE | mixed_hot_cold | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 738 | 8 | weakly |
| pointer-rich | BASE_DELTA | PROMOTE_ON_INVALIDATE | mixed_hot_cold | 32 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 6352 | 4172 | weakly |
| pointer-rich | BASE_DELTA | PROMOTE_ON_INVALIDATE | mixed_hot_cold | 128 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 32288 | 4636 | not_at_all |
| pointer-rich | BASE_DELTA | PROMOTE_ON_INVALIDATE | pointer_churn_hotset | 8 | 1.000 | 1.000 | 4.0 | 2.0 | 2.0 | 0.000 | 5 | 1162 | 4108 | weakly |
| pointer-rich | BASE_DELTA | PROMOTE_ON_INVALIDATE | pointer_churn_hotset | 32 | 1.000 | 1.000 | 4.0 | 2.0 | 2.0 | 0.000 | 5 | 1426 | 4220 | not_at_all |
| pointer-rich | BASE_DELTA | PROMOTE_ON_INVALIDATE | pointer_churn_hotset | 128 | 1.000 | 1.000 | 4.0 | 2.0 | 2.0 | 0.000 | 5 | 2410 | 4684 | not_at_all |
| pointer-rich | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | append_hot_region | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1878 | 96 | weakly |
| pointer-rich | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | append_hot_region | 32 | 1.000 | 1.000 | 32.0 | 14.0 | 18.0 | 1.000 | 0 | 6812 | 432 | strongly |
| pointer-rich | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | append_hot_region | 128 | 1.000 | 1.000 | 39.0 | 16.0 | 23.0 | 0.000 | 40 | 51146 | 5064 | weakly |
| pointer-rich | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | bursty_local_then_scattered | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1878 | 96 | weakly |
| pointer-rich | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | bursty_local_then_scattered | 32 | 1.000 | 1.000 | 32.0 | 14.0 | 18.0 | 1.000 | 0 | 5437 | 432 | strongly |
| pointer-rich | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | bursty_local_then_scattered | 128 | 1.000 | 1.000 | 47.0 | 20.0 | 27.0 | 0.000 | 48 | 20615 | 5128 | weakly |
| pointer-rich | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | mixed_hot_cold | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1253 | 96 | weakly |
| pointer-rich | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | mixed_hot_cold | 32 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 12137 | 4392 | weakly |
| pointer-rich | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | mixed_hot_cold | 128 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 38073 | 4856 | not_at_all |
| pointer-rich | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | pointer_churn_hotset | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 328 | 96 | weakly |
| pointer-rich | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | pointer_churn_hotset | 32 | 1.000 | 1.000 | 19.0 | 8.0 | 11.0 | 0.000 | 20 | 6635 | 4408 | weakly |
| pointer-rich | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | pointer_churn_hotset | 128 | 1.000 | 1.000 | 19.0 | 8.0 | 11.0 | 0.000 | 20 | 7619 | 4872 | not_at_all |
| pointer-rich | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | append_hot_region | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1878 | 96 | weakly |
| pointer-rich | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | append_hot_region | 32 | 1.000 | 1.000 | 32.0 | 14.0 | 18.0 | 1.000 | 0 | 6812 | 432 | strongly |
| pointer-rich | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | append_hot_region | 128 | 1.000 | 1.000 | 39.0 | 16.0 | 23.0 | 0.000 | 40 | 47058 | 5064 | weakly |
| pointer-rich | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | bursty_local_then_scattered | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1878 | 96 | weakly |
| pointer-rich | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | bursty_local_then_scattered | 32 | 1.000 | 1.000 | 32.0 | 14.0 | 18.0 | 1.000 | 0 | 5437 | 432 | strongly |
| pointer-rich | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | bursty_local_then_scattered | 128 | 1.000 | 1.000 | 47.0 | 20.0 | 27.0 | 0.000 | 48 | 16527 | 5128 | weakly |
| pointer-rich | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | mixed_hot_cold | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 1253 | 96 | weakly |
| pointer-rich | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | mixed_hot_cold | 32 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 8049 | 4392 | weakly |
| pointer-rich | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | mixed_hot_cold | 128 | 1.000 | 1.000 | 18.0 | 8.0 | 10.0 | 0.000 | 19 | 33985 | 4856 | not_at_all |
| pointer-rich | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | pointer_churn_hotset | 8 | 1.000 | 1.000 | 8.0 | 4.0 | 4.0 | 1.000 | 0 | 328 | 96 | weakly |
| pointer-rich | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | pointer_churn_hotset | 32 | 1.000 | 1.000 | 19.0 | 8.0 | 11.0 | 0.000 | 20 | 2547 | 4408 | weakly |
| pointer-rich | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | pointer_churn_hotset | 128 | 1.000 | 1.000 | 19.0 | 8.0 | 11.0 | 0.000 | 20 | 3531 | 4872 | not_at_all |
| pointer-rich | RAW | ALWAYS_RAW | append_hot_region | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 4088 | 32 | not_at_all |
| pointer-rich | RAW | ALWAYS_RAW | append_hot_region | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 14528 | 144 | not_at_all |
| pointer-rich | RAW | ALWAYS_RAW | append_hot_region | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 54168 | 608 | not_at_all |
| pointer-rich | RAW | ALWAYS_RAW | bursty_local_then_scattered | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 4088 | 32 | not_at_all |
| pointer-rich | RAW | ALWAYS_RAW | bursty_local_then_scattered | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 10936 | 144 | not_at_all |
| pointer-rich | RAW | ALWAYS_RAW | bursty_local_then_scattered | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 20664 | 608 | not_at_all |
| pointer-rich | RAW | ALWAYS_RAW | mixed_hot_cold | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 2440 | 32 | not_at_all |
| pointer-rich | RAW | ALWAYS_RAW | mixed_hot_cold | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 8936 | 144 | not_at_all |
| pointer-rich | RAW | ALWAYS_RAW | mixed_hot_cold | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 34872 | 608 | not_at_all |
| pointer-rich | RAW | ALWAYS_RAW | pointer_churn_hotset | 8 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 88 | 32 | not_at_all |
| pointer-rich | RAW | ALWAYS_RAW | pointer_churn_hotset | 32 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 352 | 144 | not_at_all |
| pointer-rich | RAW | ALWAYS_RAW | pointer_churn_hotset | 128 | 1.000 | 1.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0 | 1336 | 608 | not_at_all |

## Practical Compressed Residency

| Rank | Family | Format | Baseline | Op fraction before RAW | Compressed lifetime ops | Compressed reads | Compressed writes | Final survival | Long enough to matter |
| ---: | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | delta-friendly | BASE_DELTA | CURRENT_ADAPTIVE | 0.676 | 21.3 | 9.3 | 12.0 | 0.500 | 0.167 |
| 2 | delta-friendly | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | 0.676 | 21.3 | 9.3 | 12.0 | 0.500 | 0.167 |
| 3 | delta-friendly | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | 0.676 | 21.3 | 9.3 | 12.0 | 0.500 | 0.167 |
| 4 | mixed-irregular | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | 0.676 | 21.3 | 9.3 | 12.0 | 0.500 | 0.167 |
| 5 | mixed-irregular | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | 0.676 | 21.3 | 9.3 | 12.0 | 0.500 | 0.167 |
| 6 | pointer-rich | BASE_DELTA | CURRENT_ADAPTIVE | 0.676 | 21.3 | 9.3 | 12.0 | 0.500 | 0.167 |
| 7 | pointer-rich | FIXED_SIZE_LINE | CURRENT_ADAPTIVE | 0.676 | 21.3 | 9.3 | 12.0 | 0.500 | 0.167 |
| 8 | pointer-rich | FIXED_SIZE_LINE | PROMOTE_ON_INVALIDATE | 0.676 | 21.3 | 9.3 | 12.0 | 0.500 | 0.167 |
| 9 | delta-friendly | BASE_DELTA | PROMOTE_ON_INVALIDATE | 0.641 | 18.8 | 8.2 | 10.6 | 0.417 | 0.083 |
| 10 | pointer-rich | BASE_DELTA | PROMOTE_ON_INVALIDATE | 0.550 | 15.9 | 7.0 | 8.9 | 0.333 | 0.083 |
| 11 | delta-friendly | RAW | ALWAYS_RAW | 0.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0.000 |
| 12 | mixed-irregular | BASE_DELTA | CURRENT_ADAPTIVE | 0.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0.000 |
| 13 | mixed-irregular | BASE_DELTA | PROMOTE_ON_INVALIDATE | 0.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0.000 |
| 14 | mixed-irregular | RAW | ALWAYS_RAW | 0.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0.000 |
| 15 | pointer-rich | RAW | ALWAYS_RAW | 0.000 | 0.0 | 0.0 | 0.0 | 0.000 | 0.000 |

## Outcome Against The RAM Idea

At least one exact compressed selective read path is correct against RAW and touches fewer bytes than the same format's full compressed scan.
At least one exact compressed family/format combination keeps pages compressed through a meaningful fraction of mixed reads and writes with exact correctness. That is stronger evidence that compressed residency may provide limited RAM relief.

## Selective wins

- `delta-friendly` / `BASE_DELTA` / `equality_scan_first_match`: best `beginning_match` touches `18` bytes versus full compressed `1040`.
- `delta-friendly` / `BASE_DELTA` / `point_read_word`: best `first_word` touches `18` bytes versus full compressed `1040`.
- `delta-friendly` / `FIXED_SIZE_LINE` / `equality_scan_first_match`: best `beginning_match` touches `33` bytes versus full compressed `1104`.
- `delta-friendly` / `FIXED_SIZE_LINE` / `point_read_word`: best `first_word` touches `33` bytes versus full compressed `1104`.
- `mixed-irregular` / `FIXED_SIZE_LINE` / `equality_scan_first_match`: best `beginning_match` touches `57` bytes versus full compressed `2640`.
- `mixed-irregular` / `FIXED_SIZE_LINE` / `point_read_word`: best `first_word` touches `57` bytes versus full compressed `2640`.
- `pointer-rich` / `BASE_DELTA` / `equality_scan_first_match`: best `beginning_match` touches `18` bytes versus full compressed `1040`.
- `pointer-rich` / `BASE_DELTA` / `point_read_word`: best `first_word` touches `18` bytes versus full compressed `1040`.
- `pointer-rich` / `FIXED_SIZE_LINE` / `equality_scan_first_match`: best `beginning_match` touches `41` bytes versus full compressed `1616`.
- `pointer-rich` / `FIXED_SIZE_LINE` / `point_read_word`: best `first_word` touches `41` bytes versus full compressed `1616`.

## Selective-update wins

- `delta-friendly` / `BASE_DELTA` / `compare_and_swap_word`: some checked isolated updates stay compressed with bounded local cost. Best `first_word:no_op_update` touches `18` bytes and rewrites `0` bytes.
- `delta-friendly` / `BASE_DELTA` / `point_increment_word`: some checked isolated updates stay compressed with bounded local cost. Best `first_word:no_op_update` touches `18` bytes and rewrites `0` bytes.
- `delta-friendly` / `BASE_DELTA` / `point_write_word`: some checked isolated updates stay compressed with bounded local cost. Best `first_word:no_op_update` touches `18` bytes and rewrites `0` bytes.
- `delta-friendly` / `FIXED_SIZE_LINE` / `compare_and_swap_word`: some checked isolated updates stay compressed with bounded local cost. Best `first_word:no_op_update` touches `33` bytes and rewrites `0` bytes.
- `delta-friendly` / `FIXED_SIZE_LINE` / `point_increment_word`: some checked isolated updates stay compressed with bounded local cost. Best `first_word:no_op_update` touches `33` bytes and rewrites `0` bytes.
- `delta-friendly` / `FIXED_SIZE_LINE` / `point_write_word`: some checked isolated updates stay compressed with bounded local cost. Best `first_word:no_op_update` touches `33` bytes and rewrites `0` bytes.
- `mixed-irregular` / `FIXED_SIZE_LINE` / `compare_and_swap_word`: some checked isolated updates stay compressed with bounded local cost. Best `first_word:no_op_update` touches `57` bytes and rewrites `0` bytes.
- `mixed-irregular` / `FIXED_SIZE_LINE` / `point_increment_word`: some checked isolated updates stay compressed with bounded local cost. Best `first_word:no_op_update` touches `57` bytes and rewrites `0` bytes.
- `mixed-irregular` / `FIXED_SIZE_LINE` / `point_write_word`: some checked isolated updates stay compressed with bounded local cost. Best `first_word:no_op_update` touches `57` bytes and rewrites `0` bytes.
- `pointer-rich` / `BASE_DELTA` / `compare_and_swap_word`: some checked isolated updates stay compressed with bounded local cost. Best `first_word:no_op_update` touches `18` bytes and rewrites `0` bytes.
- `pointer-rich` / `BASE_DELTA` / `point_increment_word`: some checked isolated updates stay compressed with bounded local cost. Best `first_word:no_op_update` touches `18` bytes and rewrites `0` bytes.
- `pointer-rich` / `BASE_DELTA` / `point_write_word`: some checked isolated updates stay compressed with bounded local cost. Best `first_word:no_op_update` touches `18` bytes and rewrites `0` bytes.
- `pointer-rich` / `FIXED_SIZE_LINE` / `compare_and_swap_word`: some checked isolated updates stay compressed with bounded local cost. Best `first_word:no_op_update` touches `41` bytes and rewrites `0` bytes.
- `pointer-rich` / `FIXED_SIZE_LINE` / `point_increment_word`: some checked isolated updates stay compressed with bounded local cost. Best `first_word:no_op_update` touches `41` bytes and rewrites `0` bytes.
- `pointer-rich` / `FIXED_SIZE_LINE` / `point_write_word`: some checked isolated updates stay compressed with bounded local cost. Best `first_word:no_op_update` touches `41` bytes and rewrites `0` bytes.

## Non-no-op bounded update examples

- `pointer-rich` / `BASE_DELTA` / `point_write_word` / `middle_word` / `small_in_range_update`: direct compressed update feasible, `18` bytes touched, `2` bytes rewritten.
- `pointer-rich` / `BASE_DELTA` / `compare_and_swap_word` / `middle_word` / `small_in_range_update`: direct compressed update feasible, `18` bytes touched, `2` bytes rewritten.
- `pointer-rich` / `BASE_DELTA` / `point_increment_word` / `middle_word` / `small_in_range_update`: direct compressed update feasible, `18` bytes touched, `2` bytes rewritten.
- `pointer-rich` / `BASE_DELTA` / `point_write_word` / `last_word` / `small_in_range_update`: direct compressed update feasible, `18` bytes touched, `2` bytes rewritten.
- `pointer-rich` / `BASE_DELTA` / `compare_and_swap_word` / `last_word` / `small_in_range_update`: direct compressed update feasible, `18` bytes touched, `2` bytes rewritten.
- `pointer-rich` / `BASE_DELTA` / `point_increment_word` / `last_word` / `small_in_range_update`: direct compressed update feasible, `18` bytes touched, `2` bytes rewritten.
- `pointer-rich` / `BASE_DELTA` / `point_write_word` / `pseudorandom_word_137` / `small_in_range_update`: direct compressed update feasible, `18` bytes touched, `2` bytes rewritten.
- `pointer-rich` / `BASE_DELTA` / `compare_and_swap_word` / `pseudorandom_word_137` / `small_in_range_update`: direct compressed update feasible, `18` bytes touched, `2` bytes rewritten.
- `pointer-rich` / `BASE_DELTA` / `point_increment_word` / `pseudorandom_word_137` / `small_in_range_update`: direct compressed update feasible, `18` bytes touched, `2` bytes rewritten.

## Trace-shaped survivors

- `pointer-rich` / `BASE_DELTA` / `point_write_word` / `append_hot_region` / `8` updates: stayed compressed through all executed updates with direct fraction `1.000`.
- `pointer-rich` / `BASE_DELTA` / `point_write_word` / `append_hot_region` / `32` updates: stayed compressed through all executed updates with direct fraction `1.000`.
- `pointer-rich` / `BASE_DELTA` / `point_write_word` / `pointer_churn_hotset` / `8` updates: stayed compressed through all executed updates with direct fraction `0.750`.
- `pointer-rich` / `BASE_DELTA` / `point_write_word` / `mixed_hot_cold` / `8` updates: stayed compressed through all executed updates with direct fraction `1.000`.
- `pointer-rich` / `BASE_DELTA` / `point_write_word` / `bursty_local_then_scattered` / `8` updates: stayed compressed through all executed updates with direct fraction `1.000`.
- `pointer-rich` / `BASE_DELTA` / `point_write_word` / `bursty_local_then_scattered` / `32` updates: stayed compressed through all executed updates with direct fraction `0.969`.
- `pointer-rich` / `BASE_DELTA` / `point_increment_word` / `append_hot_region` / `8` updates: stayed compressed through all executed updates with direct fraction `1.000`.
- `pointer-rich` / `BASE_DELTA` / `point_increment_word` / `append_hot_region` / `32` updates: stayed compressed through all executed updates with direct fraction `1.000`.
- `pointer-rich` / `BASE_DELTA` / `point_increment_word` / `pointer_churn_hotset` / `8` updates: stayed compressed through all executed updates with direct fraction `0.750`.
- `pointer-rich` / `BASE_DELTA` / `point_increment_word` / `mixed_hot_cold` / `8` updates: stayed compressed through all executed updates with direct fraction `1.000`.
- `pointer-rich` / `BASE_DELTA` / `point_increment_word` / `bursty_local_then_scattered` / `8` updates: stayed compressed through all executed updates with direct fraction `1.000`.
- `pointer-rich` / `BASE_DELTA` / `point_increment_word` / `bursty_local_then_scattered` / `32` updates: stayed compressed through all executed updates with direct fraction `0.969`.
- `pointer-rich` / `BASE_DELTA` / `compare_and_swap_word` / `append_hot_region` / `8` updates: stayed compressed through all executed updates with direct fraction `1.000`.
- `pointer-rich` / `BASE_DELTA` / `compare_and_swap_word` / `append_hot_region` / `32` updates: stayed compressed through all executed updates with direct fraction `1.000`.
- `pointer-rich` / `BASE_DELTA` / `compare_and_swap_word` / `pointer_churn_hotset` / `8` updates: stayed compressed through all executed updates with direct fraction `0.750`.
- `pointer-rich` / `BASE_DELTA` / `compare_and_swap_word` / `mixed_hot_cold` / `8` updates: stayed compressed through all executed updates with direct fraction `1.000`.
- `pointer-rich` / `BASE_DELTA` / `compare_and_swap_word` / `bursty_local_then_scattered` / `8` updates: stayed compressed through all executed updates with direct fraction `1.000`.
- `pointer-rich` / `BASE_DELTA` / `compare_and_swap_word` / `bursty_local_then_scattered` / `32` updates: stayed compressed through all executed updates with direct fraction `0.969`.

## Trace-shaped collapses

- `pointer-rich` / `BASE_DELTA` / `point_write_word` / `append_hot_region` / `128` updates: collapsed at step `40` after `40` executed updates.
- `pointer-rich` / `BASE_DELTA` / `point_write_word` / `pointer_churn_hotset` / `32` updates: collapsed at step `20` after `20` executed updates.
- `pointer-rich` / `BASE_DELTA` / `point_write_word` / `pointer_churn_hotset` / `128` updates: collapsed at step `20` after `20` executed updates.
- `pointer-rich` / `BASE_DELTA` / `point_write_word` / `mixed_hot_cold` / `32` updates: collapsed at step `19` after `19` executed updates.
- `pointer-rich` / `BASE_DELTA` / `point_write_word` / `mixed_hot_cold` / `128` updates: collapsed at step `19` after `19` executed updates.
- `pointer-rich` / `BASE_DELTA` / `point_write_word` / `bursty_local_then_scattered` / `128` updates: collapsed at step `36` after `36` executed updates.
- `pointer-rich` / `BASE_DELTA` / `point_increment_word` / `append_hot_region` / `128` updates: collapsed at step `40` after `40` executed updates.
- `pointer-rich` / `BASE_DELTA` / `point_increment_word` / `pointer_churn_hotset` / `32` updates: collapsed at step `20` after `20` executed updates.
- `pointer-rich` / `BASE_DELTA` / `point_increment_word` / `pointer_churn_hotset` / `128` updates: collapsed at step `20` after `20` executed updates.
- `pointer-rich` / `BASE_DELTA` / `point_increment_word` / `mixed_hot_cold` / `32` updates: collapsed at step `19` after `19` executed updates.
- `pointer-rich` / `BASE_DELTA` / `point_increment_word` / `mixed_hot_cold` / `128` updates: collapsed at step `19` after `19` executed updates.
- `pointer-rich` / `BASE_DELTA` / `point_increment_word` / `bursty_local_then_scattered` / `128` updates: collapsed at step `36` after `36` executed updates.

## Negative results and limits

- `range_compare_count` still requires effective full compressed scans on the current formats because no safe global early-stop metadata is encoded.
- `equality_scan_first_match` improves only when the first hit lands early enough. Worst-case no-match or late-match behavior remains close to full compressed scans.
- This experiment now executes true end-to-end fast paths for selected 64-bit updates, but only for the two existing exact baselines and only where their current layouts can absorb the change.
- `BASE_DELTA` local updates are fragile because changing the base word or crossing delta-width boundaries can invalidate the fixed delta layout.
- `FIXED_SIZE_LINE` is more update-tolerant because it isolates work to one line, but stressed updates can still fall back to full-page recompress or RAW.
- `mixed-irregular` is still a local operator-probe family. Taxonomy is unchanged and its taxonomy label remains `incompressible`.
- `BASE_DELTA` remains impossible on `mixed-irregular` because the page promotes to RAW before the operator probe begins.
- A pattern that only survives a few early edits and then collapses at `32` or `128` updates does not yet support the original RAM idea strongly.
- These results do not justify any claim about arbitrary software execution from compressed RAM.

## Impossible selective cases

- `mixed-irregular` / `BASE_DELTA` / `equality_scan_first_match`: all checked selective cases remained impossible.
- `mixed-irregular` / `BASE_DELTA` / `point_read_word`: all checked selective cases remained impossible.
- `mixed-irregular` / `BASE_DELTA` / `range_compare_count`: all checked selective cases remained impossible.

## Operators that still act like full scans

- `delta-friendly` / `BASE_DELTA` / `range_compare_count`: best `1040` vs full `1040`.
- `delta-friendly` / `FIXED_SIZE_LINE` / `range_compare_count`: best `1104` vs full `1104`.
- `mixed-irregular` / `FIXED_SIZE_LINE` / `range_compare_count`: best `2640` vs full `2640`.
- `pointer-rich` / `BASE_DELTA` / `range_compare_count`: best `1040` vs full `1040`.
- `pointer-rich` / `FIXED_SIZE_LINE` / `range_compare_count`: best `1616` vs full `1616`.

## Update cases that promote to RAW

- `delta-friendly` / `BASE_DELTA` / `compare_and_swap_word`: RAW promotion fraction `0.250`.
- `delta-friendly` / `BASE_DELTA` / `point_increment_word`: RAW promotion fraction `0.250`.
- `delta-friendly` / `BASE_DELTA` / `point_write_word`: RAW promotion fraction `0.250`.
- `delta-friendly` / `FIXED_SIZE_LINE` / `compare_and_swap_word`: RAW promotion fraction `0.250`.
- `delta-friendly` / `FIXED_SIZE_LINE` / `point_increment_word`: RAW promotion fraction `0.250`.
- `delta-friendly` / `FIXED_SIZE_LINE` / `point_write_word`: RAW promotion fraction `0.250`.
- `mixed-irregular` / `FIXED_SIZE_LINE` / `compare_and_swap_word`: RAW promotion fraction `0.375`.
- `mixed-irregular` / `FIXED_SIZE_LINE` / `point_increment_word`: RAW promotion fraction `0.375`.
- `mixed-irregular` / `FIXED_SIZE_LINE` / `point_write_word`: RAW promotion fraction `0.375`.
- `pointer-rich` / `BASE_DELTA` / `compare_and_swap_word`: RAW promotion fraction `0.500`.
- `pointer-rich` / `BASE_DELTA` / `point_increment_word`: RAW promotion fraction `0.500`.
- `pointer-rich` / `BASE_DELTA` / `point_write_word`: RAW promotion fraction `0.500`.
- `pointer-rich` / `FIXED_SIZE_LINE` / `compare_and_swap_word`: RAW promotion fraction `0.500`.
- `pointer-rich` / `FIXED_SIZE_LINE` / `point_increment_word`: RAW promotion fraction `0.500`.
- `pointer-rich` / `FIXED_SIZE_LINE` / `point_write_word`: RAW promotion fraction `0.500`.
