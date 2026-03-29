# Experiment 7 Requirements Ablation Report

This experiment asks whether small bounded exact aids, sized directly from Exp6, materially reduce collapse and improve compressed residency before we implement any new format.

## Requirement extraction
- `delta-friendly`: `Need one bounded wider local delta slot sized from Exp6 so late local deltas do not fall off the compact tier.` (reference `BASE_DELTA-like`, measured `6` bytes, `essential`).
- `delta-friendly`: `Base-shift tolerance looks secondary but still useful on bursty structured traces that overwrite the unique minimum word.` (reference `BASE_DELTA-like`, measured `8` bytes, `optional_but_supported`).
- `mixed-irregular`: `Need a separate exact family for irregular pages, plus one bounded spill/slack line of +24 bytes if we keep using a fixed-line proxy.` (reference `separate_exact_family_or_fixed-line`, measured `24` bytes, `essential`).
- `pointer-rich`: `Need one bounded local absolute exception so unique minimum-pointer updates do not break the local base immediately.` (reference `BASE_DELTA-like`, measured `8` bytes, `essential_for_bounded_mutation`).
- `pointer-rich`: `Need one bounded wider local delta slot so later pointer updates do not force immediate RAW promotion.` (reference `BASE_DELTA-like`, measured `6` bytes, `essential_for_compressed_lifetime`).

## Update-path what-if summary

| Scenario | Family | Reference | Pattern | Avg compressed updates | Avg collapse step | Dominant collapse cause | Final survival |
| --- | --- | --- | --- | ---: | ---: | --- | ---: |
| SPLIT_FULL_REQUIREMENTS | delta-friendly | BASE_DELTA | append_hot_region | 47.0 | 48.0 | already_incompressible_or_raw_only | 0.000 |
| SPLIT_FULL_REQUIREMENTS | delta-friendly | BASE_DELTA | bursty_local_then_scattered | 41.0 | 42.0 | already_incompressible_or_raw_only | 0.000 |
| SPLIT_FULL_REQUIREMENTS | delta-friendly | BASE_DELTA | mixed_hot_cold | 22.0 | 23.0 | already_incompressible_or_raw_only | 0.000 |
| SPLIT_FULL_REQUIREMENTS | delta-friendly | BASE_DELTA | pointer_churn_hotset | 128.0 | 0.0 | none | 1.000 |
| SPLIT_FULL_REQUIREMENTS | mixed-irregular | FIXED_SIZE_LINE | append_hot_region | 47.0 | 48.0 | fixed_line_slot_overflow | 0.000 |
| SPLIT_FULL_REQUIREMENTS | mixed-irregular | FIXED_SIZE_LINE | bursty_local_then_scattered | 41.0 | 42.0 | fixed_line_slot_overflow | 0.000 |
| SPLIT_FULL_REQUIREMENTS | mixed-irregular | FIXED_SIZE_LINE | mixed_hot_cold | 22.0 | 23.0 | fixed_line_slot_overflow | 0.000 |
| SPLIT_FULL_REQUIREMENTS | mixed-irregular | FIXED_SIZE_LINE | pointer_churn_hotset | 128.0 | 0.0 | none | 1.000 |
| SPLIT_FULL_REQUIREMENTS | pointer-rich | BASE_DELTA | append_hot_region | 47.0 | 48.0 | already_incompressible_or_raw_only | 0.000 |
| SPLIT_FULL_REQUIREMENTS | pointer-rich | BASE_DELTA | bursty_local_then_scattered | 41.0 | 42.0 | already_incompressible_or_raw_only | 0.000 |
| SPLIT_FULL_REQUIREMENTS | pointer-rich | BASE_DELTA | mixed_hot_cold | 22.0 | 23.0 | already_incompressible_or_raw_only | 0.000 |
| SPLIT_FULL_REQUIREMENTS | pointer-rich | BASE_DELTA | pointer_churn_hotset | 128.0 | 0.0 | none | 1.000 |
| SPLIT_REFERENCE | delta-friendly | BASE_DELTA | append_hot_region | 39.0 | 40.0 | delta_width_overflow | 0.000 |
| SPLIT_REFERENCE | delta-friendly | BASE_DELTA | bursty_local_then_scattered | 35.0 | 36.0 | delta_width_overflow | 0.000 |
| SPLIT_REFERENCE | delta-friendly | BASE_DELTA | mixed_hot_cold | 18.0 | 19.0 | delta_width_overflow | 0.000 |
| SPLIT_REFERENCE | delta-friendly | BASE_DELTA | pointer_churn_hotset | 19.0 | 20.0 | delta_width_overflow | 0.000 |
| SPLIT_REFERENCE | mixed-irregular | FIXED_SIZE_LINE | append_hot_region | 39.0 | 40.0 | fixed_line_slot_overflow | 0.000 |
| SPLIT_REFERENCE | mixed-irregular | FIXED_SIZE_LINE | bursty_local_then_scattered | 35.0 | 36.0 | fixed_line_slot_overflow | 0.000 |
| SPLIT_REFERENCE | mixed-irregular | FIXED_SIZE_LINE | mixed_hot_cold | 18.0 | 19.0 | fixed_line_slot_overflow | 0.000 |
| SPLIT_REFERENCE | mixed-irregular | FIXED_SIZE_LINE | pointer_churn_hotset | 19.0 | 20.0 | fixed_line_slot_overflow | 0.000 |
| SPLIT_REFERENCE | pointer-rich | BASE_DELTA | append_hot_region | 39.0 | 40.0 | delta_width_overflow | 0.000 |
| SPLIT_REFERENCE | pointer-rich | BASE_DELTA | bursty_local_then_scattered | 35.0 | 36.0 | delta_width_overflow | 0.000 |
| SPLIT_REFERENCE | pointer-rich | BASE_DELTA | mixed_hot_cold | 18.0 | 19.0 | delta_width_overflow | 0.000 |
| SPLIT_REFERENCE | pointer-rich | BASE_DELTA | pointer_churn_hotset | 19.0 | 20.0 | delta_width_overflow | 0.000 |
| SPLIT_WITH_LINE_SLACK | delta-friendly | BASE_DELTA | append_hot_region | 39.0 | 40.0 | delta_width_overflow | 0.000 |
| SPLIT_WITH_LINE_SLACK | delta-friendly | BASE_DELTA | bursty_local_then_scattered | 35.0 | 36.0 | delta_width_overflow | 0.000 |
| SPLIT_WITH_LINE_SLACK | delta-friendly | BASE_DELTA | mixed_hot_cold | 18.0 | 19.0 | delta_width_overflow | 0.000 |
| SPLIT_WITH_LINE_SLACK | delta-friendly | BASE_DELTA | pointer_churn_hotset | 19.0 | 20.0 | delta_width_overflow | 0.000 |
| SPLIT_WITH_LINE_SLACK | mixed-irregular | FIXED_SIZE_LINE | append_hot_region | 47.0 | 48.0 | fixed_line_slot_overflow | 0.000 |
| SPLIT_WITH_LINE_SLACK | mixed-irregular | FIXED_SIZE_LINE | bursty_local_then_scattered | 41.0 | 42.0 | fixed_line_slot_overflow | 0.000 |
| SPLIT_WITH_LINE_SLACK | mixed-irregular | FIXED_SIZE_LINE | mixed_hot_cold | 22.0 | 23.0 | fixed_line_slot_overflow | 0.000 |
| SPLIT_WITH_LINE_SLACK | mixed-irregular | FIXED_SIZE_LINE | pointer_churn_hotset | 128.0 | 0.0 | none | 1.000 |
| SPLIT_WITH_LINE_SLACK | pointer-rich | BASE_DELTA | append_hot_region | 39.0 | 40.0 | delta_width_overflow | 0.000 |
| SPLIT_WITH_LINE_SLACK | pointer-rich | BASE_DELTA | bursty_local_then_scattered | 35.0 | 36.0 | delta_width_overflow | 0.000 |
| SPLIT_WITH_LINE_SLACK | pointer-rich | BASE_DELTA | mixed_hot_cold | 18.0 | 19.0 | delta_width_overflow | 0.000 |
| SPLIT_WITH_LINE_SLACK | pointer-rich | BASE_DELTA | pointer_churn_hotset | 19.0 | 20.0 | delta_width_overflow | 0.000 |
| UNIFIED_BASE_EXCEPTION | delta-friendly | BASE_DELTA | append_hot_region | 39.0 | 40.0 | delta_width_overflow | 0.000 |
| UNIFIED_BASE_EXCEPTION | delta-friendly | BASE_DELTA | bursty_local_then_scattered | 35.0 | 36.0 | delta_width_overflow | 0.000 |
| UNIFIED_BASE_EXCEPTION | delta-friendly | BASE_DELTA | mixed_hot_cold | 18.0 | 19.0 | delta_width_overflow | 0.000 |
| UNIFIED_BASE_EXCEPTION | delta-friendly | BASE_DELTA | pointer_churn_hotset | 19.0 | 20.0 | delta_width_overflow | 0.000 |
| UNIFIED_BASE_EXCEPTION | mixed-irregular | BASE_DELTA | append_hot_region | 0.0 | 1.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_BASE_EXCEPTION | mixed-irregular | BASE_DELTA | bursty_local_then_scattered | 0.0 | 1.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_BASE_EXCEPTION | mixed-irregular | BASE_DELTA | mixed_hot_cold | 0.0 | 1.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_BASE_EXCEPTION | mixed-irregular | BASE_DELTA | pointer_churn_hotset | 0.0 | 1.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_BASE_EXCEPTION | pointer-rich | BASE_DELTA | append_hot_region | 39.0 | 40.0 | delta_width_overflow | 0.000 |
| UNIFIED_BASE_EXCEPTION | pointer-rich | BASE_DELTA | bursty_local_then_scattered | 35.0 | 36.0 | delta_width_overflow | 0.000 |
| UNIFIED_BASE_EXCEPTION | pointer-rich | BASE_DELTA | mixed_hot_cold | 18.0 | 19.0 | delta_width_overflow | 0.000 |
| UNIFIED_BASE_EXCEPTION | pointer-rich | BASE_DELTA | pointer_churn_hotset | 19.0 | 20.0 | delta_width_overflow | 0.000 |
| UNIFIED_REFERENCE | delta-friendly | BASE_DELTA | append_hot_region | 39.0 | 40.0 | delta_width_overflow | 0.000 |
| UNIFIED_REFERENCE | delta-friendly | BASE_DELTA | bursty_local_then_scattered | 35.0 | 36.0 | delta_width_overflow | 0.000 |
| UNIFIED_REFERENCE | delta-friendly | BASE_DELTA | mixed_hot_cold | 18.0 | 19.0 | delta_width_overflow | 0.000 |
| UNIFIED_REFERENCE | delta-friendly | BASE_DELTA | pointer_churn_hotset | 19.0 | 20.0 | delta_width_overflow | 0.000 |
| UNIFIED_REFERENCE | mixed-irregular | BASE_DELTA | append_hot_region | 0.0 | 1.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_REFERENCE | mixed-irregular | BASE_DELTA | bursty_local_then_scattered | 0.0 | 1.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_REFERENCE | mixed-irregular | BASE_DELTA | mixed_hot_cold | 0.0 | 1.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_REFERENCE | mixed-irregular | BASE_DELTA | pointer_churn_hotset | 0.0 | 1.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_REFERENCE | pointer-rich | BASE_DELTA | append_hot_region | 39.0 | 40.0 | delta_width_overflow | 0.000 |
| UNIFIED_REFERENCE | pointer-rich | BASE_DELTA | bursty_local_then_scattered | 35.0 | 36.0 | delta_width_overflow | 0.000 |
| UNIFIED_REFERENCE | pointer-rich | BASE_DELTA | mixed_hot_cold | 18.0 | 19.0 | delta_width_overflow | 0.000 |
| UNIFIED_REFERENCE | pointer-rich | BASE_DELTA | pointer_churn_hotset | 19.0 | 20.0 | delta_width_overflow | 0.000 |
| UNIFIED_STRUCTURED_REQUIREMENTS | delta-friendly | BASE_DELTA | append_hot_region | 47.0 | 48.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_STRUCTURED_REQUIREMENTS | delta-friendly | BASE_DELTA | bursty_local_then_scattered | 41.0 | 42.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_STRUCTURED_REQUIREMENTS | delta-friendly | BASE_DELTA | mixed_hot_cold | 22.0 | 23.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_STRUCTURED_REQUIREMENTS | delta-friendly | BASE_DELTA | pointer_churn_hotset | 128.0 | 0.0 | none | 1.000 |
| UNIFIED_STRUCTURED_REQUIREMENTS | mixed-irregular | BASE_DELTA | append_hot_region | 0.0 | 1.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_STRUCTURED_REQUIREMENTS | mixed-irregular | BASE_DELTA | bursty_local_then_scattered | 0.0 | 1.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_STRUCTURED_REQUIREMENTS | mixed-irregular | BASE_DELTA | mixed_hot_cold | 0.0 | 1.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_STRUCTURED_REQUIREMENTS | mixed-irregular | BASE_DELTA | pointer_churn_hotset | 0.0 | 1.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_STRUCTURED_REQUIREMENTS | pointer-rich | BASE_DELTA | append_hot_region | 47.0 | 48.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_STRUCTURED_REQUIREMENTS | pointer-rich | BASE_DELTA | bursty_local_then_scattered | 41.0 | 42.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_STRUCTURED_REQUIREMENTS | pointer-rich | BASE_DELTA | mixed_hot_cold | 22.0 | 23.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_STRUCTURED_REQUIREMENTS | pointer-rich | BASE_DELTA | pointer_churn_hotset | 128.0 | 0.0 | none | 1.000 |
| UNIFIED_WIDER_LOCAL_DELTA | delta-friendly | BASE_DELTA | append_hot_region | 47.0 | 48.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_WIDER_LOCAL_DELTA | delta-friendly | BASE_DELTA | bursty_local_then_scattered | 41.0 | 42.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_WIDER_LOCAL_DELTA | delta-friendly | BASE_DELTA | mixed_hot_cold | 22.0 | 23.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_WIDER_LOCAL_DELTA | delta-friendly | BASE_DELTA | pointer_churn_hotset | 128.0 | 0.0 | none | 1.000 |
| UNIFIED_WIDER_LOCAL_DELTA | mixed-irregular | BASE_DELTA | append_hot_region | 0.0 | 1.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_WIDER_LOCAL_DELTA | mixed-irregular | BASE_DELTA | bursty_local_then_scattered | 0.0 | 1.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_WIDER_LOCAL_DELTA | mixed-irregular | BASE_DELTA | mixed_hot_cold | 0.0 | 1.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_WIDER_LOCAL_DELTA | mixed-irregular | BASE_DELTA | pointer_churn_hotset | 0.0 | 1.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_WIDER_LOCAL_DELTA | pointer-rich | BASE_DELTA | append_hot_region | 47.0 | 48.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_WIDER_LOCAL_DELTA | pointer-rich | BASE_DELTA | bursty_local_then_scattered | 41.0 | 42.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_WIDER_LOCAL_DELTA | pointer-rich | BASE_DELTA | mixed_hot_cold | 22.0 | 23.0 | already_incompressible_or_raw_only | 0.000 |
| UNIFIED_WIDER_LOCAL_DELTA | pointer-rich | BASE_DELTA | pointer_churn_hotset | 119.0 | 120.0 | base_shift_invalidation | 0.000 |

## Page-pool what-if summary

| Scenario | Pool | Capacity multiplier | Avg useful lifetime | Op fraction before RAW | Collapse cause | Support |
| --- | --- | ---: | ---: | ---: | --- | --- |
| UNIFIED_REFERENCE | mostly_structured_pages | 1.338 | 43.0 | 0.336 | delta_width_overflow | strongly |
| UNIFIED_REFERENCE | balanced_structured_irregular_pages | 1.202 | 28.7 | 0.224 | delta_width_overflow | weakly |
| UNIFIED_REFERENCE | churn_heavy_mix | 1.079 | 12.3 | 0.096 | delta_width_overflow | not_at_all |
| UNIFIED_BASE_EXCEPTION | mostly_structured_pages | 1.338 | 43.0 | 0.336 | delta_width_overflow | strongly |
| UNIFIED_BASE_EXCEPTION | balanced_structured_irregular_pages | 1.202 | 28.7 | 0.224 | delta_width_overflow | weakly |
| UNIFIED_BASE_EXCEPTION | churn_heavy_mix | 1.079 | 12.3 | 0.096 | delta_width_overflow | not_at_all |
| UNIFIED_WIDER_LOCAL_DELTA | mostly_structured_pages | 1.416 | 50.0 | 0.391 | already_incompressible_or_raw_only | strongly |
| UNIFIED_WIDER_LOCAL_DELTA | balanced_structured_irregular_pages | 1.243 | 33.3 | 0.260 | already_incompressible_or_raw_only | strongly |
| UNIFIED_WIDER_LOCAL_DELTA | churn_heavy_mix | 1.392 | 48.5 | 0.379 | already_incompressible_or_raw_only | strongly |
| UNIFIED_STRUCTURED_REQUIREMENTS | mostly_structured_pages | 1.416 | 50.0 | 0.391 | already_incompressible_or_raw_only | strongly |
| UNIFIED_STRUCTURED_REQUIREMENTS | balanced_structured_irregular_pages | 1.243 | 33.3 | 0.260 | already_incompressible_or_raw_only | strongly |
| UNIFIED_STRUCTURED_REQUIREMENTS | churn_heavy_mix | 1.412 | 50.0 | 0.391 | already_incompressible_or_raw_only | strongly |
| SPLIT_REFERENCE | mostly_structured_pages | 1.338 | 43.0 | 0.336 | delta_width_overflow | strongly |
| SPLIT_REFERENCE | balanced_structured_irregular_pages | 1.264 | 43.0 | 0.336 | delta_width_overflow | strongly |
| SPLIT_REFERENCE | churn_heavy_mix | 1.100 | 18.5 | 0.145 | delta_width_overflow | weakly |
| SPLIT_WITH_LINE_SLACK | mostly_structured_pages | 1.338 | 43.0 | 0.336 | delta_width_overflow | strongly |
| SPLIT_WITH_LINE_SLACK | balanced_structured_irregular_pages | 1.274 | 45.3 | 0.354 | delta_width_overflow | strongly |
| SPLIT_WITH_LINE_SLACK | churn_heavy_mix | 1.165 | 37.3 | 0.292 | delta_width_overflow | strongly |
| SPLIT_FULL_REQUIREMENTS | mostly_structured_pages | 1.416 | 50.0 | 0.391 | already_incompressible_or_raw_only | strongly |
| SPLIT_FULL_REQUIREMENTS | balanced_structured_irregular_pages | 1.319 | 50.0 | 0.391 | already_incompressible_or_raw_only | strongly |
| SPLIT_FULL_REQUIREMENTS | churn_heavy_mix | 1.564 | 75.0 | 0.586 | already_incompressible_or_raw_only | strongly |

## Comparison against actual Exp5 deployable baselines

| Pool | Scenario | Delta vs current capacity | Delta vs practical capacity | Delta vs current lifetime | Delta vs practical lifetime |
| --- | --- | ---: | ---: | ---: | ---: |
| balanced_structured_irregular_pages | SPLIT_FULL_REQUIREMENTS | 0.055 | 0.062 | 7.0 | 7.0 |
| balanced_structured_irregular_pages | SPLIT_REFERENCE | 0.000 | 0.007 | 0.0 | 0.0 |
| balanced_structured_irregular_pages | SPLIT_WITH_LINE_SLACK | 0.010 | 0.017 | 2.3 | 2.3 |
| balanced_structured_irregular_pages | UNIFIED_BASE_EXCEPTION | -0.062 | -0.055 | -14.3 | -14.3 |
| balanced_structured_irregular_pages | UNIFIED_REFERENCE | -0.062 | -0.055 | -14.3 | -14.3 |
| balanced_structured_irregular_pages | UNIFIED_STRUCTURED_REQUIREMENTS | -0.021 | -0.014 | -9.7 | -9.7 |
| balanced_structured_irregular_pages | UNIFIED_WIDER_LOCAL_DELTA | -0.021 | -0.014 | -9.7 | -9.7 |
| churn_heavy_mix | SPLIT_FULL_REQUIREMENTS | 0.464 | 0.468 | 56.5 | 56.5 |
| churn_heavy_mix | SPLIT_REFERENCE | 0.000 | 0.004 | 0.0 | 0.0 |
| churn_heavy_mix | SPLIT_WITH_LINE_SLACK | 0.065 | 0.069 | 18.8 | 18.8 |
| churn_heavy_mix | UNIFIED_BASE_EXCEPTION | -0.021 | -0.017 | -6.2 | -6.2 |
| churn_heavy_mix | UNIFIED_REFERENCE | -0.021 | -0.017 | -6.2 | -6.2 |
| churn_heavy_mix | UNIFIED_STRUCTURED_REQUIREMENTS | 0.312 | 0.316 | 31.5 | 31.5 |
| churn_heavy_mix | UNIFIED_WIDER_LOCAL_DELTA | 0.292 | 0.296 | 30.0 | 30.0 |
| mostly_structured_pages | SPLIT_FULL_REQUIREMENTS | 0.078 | 0.089 | 7.0 | 7.0 |
| mostly_structured_pages | SPLIT_REFERENCE | 0.000 | 0.011 | 0.0 | 0.0 |
| mostly_structured_pages | SPLIT_WITH_LINE_SLACK | 0.000 | 0.011 | 0.0 | 0.0 |
| mostly_structured_pages | UNIFIED_BASE_EXCEPTION | 0.000 | 0.011 | 0.0 | 0.0 |
| mostly_structured_pages | UNIFIED_REFERENCE | 0.000 | 0.011 | 0.0 | 0.0 |
| mostly_structured_pages | UNIFIED_STRUCTURED_REQUIREMENTS | 0.078 | 0.089 | 7.0 | 7.0 |
| mostly_structured_pages | UNIFIED_WIDER_LOCAL_DELTA | 0.078 | 0.089 | 7.0 | 7.0 |

## Key findings
- `UNIFIED_BASE_EXCEPTION` does not materially raise compressed lifetime on its own. Its value is removing early bounded-mutation breaks, not solving later collapse alone.
- `UNIFIED_WIDER_LOCAL_DELTA` is the largest single structured-family gain on the checked traces; it removes many later structured collapses and sharply improves the churn-heavy mix.
- `SPLIT_REFERENCE` removes the mixed-irregular RAW-only start, which is the strongest direct evidence that a separate exact irregular family is justified.
- `SPLIT_WITH_LINE_SLACK` further extends the irregular path; one spill/slack line is enough on the checked irregular traces because only one line breaks at the collapse point.
- `UNIFIED_STRUCTURED_REQUIREMENTS` still leaves `mixed-irregular` at zero compressed lifetime, so one unified family still looks unrealistic on the checked corpus.
- `SPLIT_FULL_REQUIREMENTS` gives the strongest combined result and is the clearest evidence-backed next target for actual format design.

## Conservative conclusion
Small bounded exact requirement ablations do materially improve the checked structured-family collapse behavior, so the next format can be designed from evidence rather than guesswork. The irregular pages still point toward a separate exact family instead of a forced unification.

**What did we learn that changes the next experiment?**
