# Experiment 8 Structured Family V1 Report — 2026-03-24

## Prototype bounds
- one bounded local absolute exception: `8` bytes
- one bounded wider local delta slot: `+6` bytes beyond the local compact delta width
- deterministic lookup order: absolute exception first, then wider local delta, then regular delta array
- RAW fallback remains mandatory when the bounded layout no longer fits or stops beating RAW

## Where the prototype improved over BASE_DELTA
- `delta-friendly` / `compare_and_swap_word` / `append_hot_region`: `STRUCTURED_DELTA_V1` extended compressed updates from `39.0` to `47.0`.
- `delta-friendly` / `compare_and_swap_word` / `bursty_local_then_scattered`: `STRUCTURED_DELTA_V1` extended compressed updates from `35.0` to `41.0`.
- `delta-friendly` / `compare_and_swap_word` / `mixed_hot_cold`: `STRUCTURED_DELTA_V1` extended compressed updates from `18.0` to `22.0`.
- `delta-friendly` / `compare_and_swap_word` / `pointer_churn_hotset`: `STRUCTURED_DELTA_V1` extended compressed updates from `19.0` to `128.0`.
- `delta-friendly` / `point_increment_word` / `append_hot_region`: `STRUCTURED_DELTA_V1` extended compressed updates from `39.0` to `47.0`.
- `delta-friendly` / `point_increment_word` / `bursty_local_then_scattered`: `STRUCTURED_DELTA_V1` extended compressed updates from `35.0` to `41.0`.
- `delta-friendly` / `point_increment_word` / `mixed_hot_cold`: `STRUCTURED_DELTA_V1` extended compressed updates from `18.0` to `22.0`.
- `delta-friendly` / `point_increment_word` / `pointer_churn_hotset`: `STRUCTURED_DELTA_V1` extended compressed updates from `19.0` to `128.0`.
- `delta-friendly` / `point_write_word` / `append_hot_region`: `STRUCTURED_DELTA_V1` extended compressed updates from `39.0` to `47.0`.
- `delta-friendly` / `point_write_word` / `bursty_local_then_scattered`: `STRUCTURED_DELTA_V1` extended compressed updates from `35.0` to `41.0`.
- `delta-friendly` / `point_write_word` / `mixed_hot_cold`: `STRUCTURED_DELTA_V1` extended compressed updates from `18.0` to `22.0`.
- `delta-friendly` / `point_write_word` / `pointer_churn_hotset`: `STRUCTURED_DELTA_V1` extended compressed updates from `19.0` to `128.0`.
- `pointer-rich` / `compare_and_swap_word` / `append_hot_region`: `STRUCTURED_DELTA_V1` extended compressed updates from `39.0` to `47.0`.
- `pointer-rich` / `compare_and_swap_word` / `bursty_local_then_scattered`: `STRUCTURED_DELTA_V1` extended compressed updates from `35.0` to `41.0`.
- `pointer-rich` / `compare_and_swap_word` / `mixed_hot_cold`: `STRUCTURED_DELTA_V1` extended compressed updates from `18.0` to `22.0`.
- `pointer-rich` / `compare_and_swap_word` / `pointer_churn_hotset`: `STRUCTURED_DELTA_V1` extended compressed updates from `19.0` to `128.0`.
- `pointer-rich` / `point_increment_word` / `append_hot_region`: `STRUCTURED_DELTA_V1` extended compressed updates from `39.0` to `47.0`.
- `pointer-rich` / `point_increment_word` / `bursty_local_then_scattered`: `STRUCTURED_DELTA_V1` extended compressed updates from `35.0` to `41.0`.
- `pointer-rich` / `point_increment_word` / `mixed_hot_cold`: `STRUCTURED_DELTA_V1` extended compressed updates from `18.0` to `22.0`.
- `pointer-rich` / `point_increment_word` / `pointer_churn_hotset`: `STRUCTURED_DELTA_V1` extended compressed updates from `19.0` to `128.0`.
- `pointer-rich` / `point_write_word` / `append_hot_region`: `STRUCTURED_DELTA_V1` extended compressed updates from `39.0` to `47.0`.
- `pointer-rich` / `point_write_word` / `bursty_local_then_scattered`: `STRUCTURED_DELTA_V1` extended compressed updates from `35.0` to `41.0`.
- `pointer-rich` / `point_write_word` / `mixed_hot_cold`: `STRUCTURED_DELTA_V1` extended compressed updates from `18.0` to `22.0`.
- `pointer-rich` / `point_write_word` / `pointer_churn_hotset`: `STRUCTURED_DELTA_V1` extended compressed updates from `19.0` to `128.0`.
- `delta-friendly` / `append_hot_region` mixed traces: compressed residency improved from `39.0` to `47.0` operations.
- `delta-friendly` / `bursty_local_then_scattered` mixed traces: compressed residency improved from `47.0` to `53.0` operations.
- `delta-friendly` / `mixed_hot_cold` mixed traces: compressed residency improved from `18.0` to `22.0` operations.
- `delta-friendly` / `pointer_churn_hotset` mixed traces: compressed residency improved from `19.0` to `128.0` operations.
- `pointer-rich` / `append_hot_region` mixed traces: compressed residency improved from `39.0` to `47.0` operations.
- `pointer-rich` / `bursty_local_then_scattered` mixed traces: compressed residency improved from `47.0` to `53.0` operations.
- `pointer-rich` / `mixed_hot_cold` mixed traces: compressed residency improved from `18.0` to `22.0` operations.
- `pointer-rich` / `pointer_churn_hotset` mixed traces: compressed residency improved from `19.0` to `128.0` operations.
- `balanced_structured_irregular_pages` pool: effective capacity improved from `1.202x` to `1.229x`.
- `churn_heavy_mix` pool: effective capacity improved from `1.079x` to `1.283x`.
- `mostly_structured_pages` pool: effective capacity improved from `1.338x` to `1.389x`.

## Page-pool summary
| Pool | Format | Exact | Capacity | Avg lifetime | Support |
| --- | --- | --- | --- | --- | --- |
| balanced_structured_irregular_pages | BASE_DELTA | 1 | 1.202x | 28.667 | weakly |
| balanced_structured_irregular_pages | FIXED_SIZE_LINE | 1 | 1.236x | 43.0 | strongly |
| balanced_structured_irregular_pages | RAW | 1 | 1.0x | 0.0 | not_at_all |
| balanced_structured_irregular_pages | STRUCTURED_DELTA_V1 | 1 | 1.229x | 33.333 | strongly |
| churn_heavy_mix | BASE_DELTA | 1 | 1.079x | 12.333 | not_at_all |
| churn_heavy_mix | FIXED_SIZE_LINE | 1 | 1.091x | 18.5 | weakly |
| churn_heavy_mix | RAW | 1 | 1.0x | 0.0 | not_at_all |
| churn_heavy_mix | STRUCTURED_DELTA_V1 | 1 | 1.283x | 50.0 | strongly |
| mostly_structured_pages | BASE_DELTA | 1 | 1.338x | 43.0 | strongly |
| mostly_structured_pages | FIXED_SIZE_LINE | 1 | 1.293x | 43.0 | strongly |
| mostly_structured_pages | RAW | 1 | 1.0x | 0.0 | not_at_all |
| mostly_structured_pages | STRUCTURED_DELTA_V1 | 1 | 1.389x | 50.0 | strongly |

## Remaining failures
- `delta-friendly` / `append_hot_region` still promotes to RAW by step `48`.
- `delta-friendly` / `bursty_local_then_scattered` still promotes to RAW by step `54`.
- `delta-friendly` / `mixed_hot_cold` still promotes to RAW by step `23`.
- `pointer-rich` / `append_hot_region` still promotes to RAW by step `48`.
- `pointer-rich` / `bursty_local_then_scattered` still promotes to RAW by step `54`.
- `pointer-rich` / `mixed_hot_cold` still promotes to RAW by step `23`.

## What did we learn that changes the next experiment?
The structured prototype is now real enough to test directly. If the checked structured gains persist but mixed-irregular pages still start or fall back to RAW, the next step should keep this structured family and build the separate irregular family instead of forcing unification.
