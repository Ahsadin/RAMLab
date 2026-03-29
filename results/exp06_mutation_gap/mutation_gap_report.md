# Experiment 6 Mutation Gap Report

This experiment measures why the current exact pages leave useful compressed mutation, so the next format requirements come from observed collapse causes rather than guesswork.

## Update-path summary

| Family | Format | Pattern | Exact | First failure | Avg first failure step | Avg collapse step | Min headroom | Policy exhausted |
| --- | --- | --- | --- | --- | ---: | ---: | --- | --- |
| delta-friendly | BASE_DELTA | append_hot_region | 1.000 | delta_width_overflow | 40.0 | 40.0 | 6 bytes | yes |
| delta-friendly | BASE_DELTA | bursty_local_then_scattered | 1.000 | base_shift_invalidation | 25.0 | 36.0 | 8 bytes | yes |
| delta-friendly | BASE_DELTA | mixed_hot_cold | 1.000 | delta_width_overflow | 19.0 | 19.0 | 6 bytes | yes |
| delta-friendly | BASE_DELTA | pointer_churn_hotset | 1.000 | delta_width_overflow | 20.0 | 20.0 | 6 bytes | yes |
| delta-friendly | FIXED_SIZE_LINE | append_hot_region | 1.000 | fixed_line_slot_overflow | 40.0 | 40.0 | 48 bytes | yes |
| delta-friendly | FIXED_SIZE_LINE | bursty_local_then_scattered | 1.000 | fixed_line_slot_overflow | 36.0 | 36.0 | 48 bytes | yes |
| delta-friendly | FIXED_SIZE_LINE | mixed_hot_cold | 1.000 | fixed_line_slot_overflow | 19.0 | 19.0 | 48 bytes | yes |
| delta-friendly | FIXED_SIZE_LINE | pointer_churn_hotset | 1.000 | fixed_line_slot_overflow | 20.0 | 20.0 | 48 bytes | yes |
| mixed-irregular | BASE_DELTA | append_hot_region | 0.000 | already_incompressible_or_raw_only | 1.0 | 1.0 | 0 not_applicable | yes |
| mixed-irregular | BASE_DELTA | bursty_local_then_scattered | 0.000 | already_incompressible_or_raw_only | 1.0 | 1.0 | 0 not_applicable | yes |
| mixed-irregular | BASE_DELTA | mixed_hot_cold | 0.000 | already_incompressible_or_raw_only | 1.0 | 1.0 | 0 not_applicable | yes |
| mixed-irregular | BASE_DELTA | pointer_churn_hotset | 0.000 | already_incompressible_or_raw_only | 1.0 | 1.0 | 0 not_applicable | yes |
| mixed-irregular | FIXED_SIZE_LINE | append_hot_region | 1.000 | fixed_line_slot_overflow | 40.0 | 40.0 | 24 bytes | yes |
| mixed-irregular | FIXED_SIZE_LINE | bursty_local_then_scattered | 1.000 | fixed_line_slot_overflow | 36.0 | 36.0 | 24 bytes | yes |
| mixed-irregular | FIXED_SIZE_LINE | mixed_hot_cold | 1.000 | fixed_line_slot_overflow | 19.0 | 19.0 | 24 bytes | yes |
| mixed-irregular | FIXED_SIZE_LINE | pointer_churn_hotset | 1.000 | fixed_line_slot_overflow | 20.0 | 20.0 | 24 bytes | yes |
| pointer-rich | BASE_DELTA | append_hot_region | 1.000 | delta_width_overflow | 40.0 | 40.0 | 6 bytes | yes |
| pointer-rich | BASE_DELTA | bursty_local_then_scattered | 1.000 | base_shift_invalidation | 25.0 | 36.0 | 8 bytes | yes |
| pointer-rich | BASE_DELTA | mixed_hot_cold | 1.000 | delta_width_overflow | 19.0 | 19.0 | 6 bytes | yes |
| pointer-rich | BASE_DELTA | pointer_churn_hotset | 1.000 | base_shift_invalidation | 1.0 | 20.0 | 8 bytes | yes |
| pointer-rich | FIXED_SIZE_LINE | append_hot_region | 1.000 | fixed_line_slot_overflow | 40.0 | 40.0 | 40 bytes | yes |
| pointer-rich | FIXED_SIZE_LINE | bursty_local_then_scattered | 1.000 | fixed_line_slot_overflow | 36.0 | 36.0 | 40 bytes | yes |
| pointer-rich | FIXED_SIZE_LINE | mixed_hot_cold | 1.000 | fixed_line_slot_overflow | 19.0 | 19.0 | 40 bytes | yes |
| pointer-rich | FIXED_SIZE_LINE | pointer_churn_hotset | 1.000 | fixed_line_slot_overflow | 20.0 | 20.0 | 40 bytes | yes |

## Residency summary

| Pool | Policy | Exact | First failure | Avg first failure step | Avg collapse step | Min headroom | Policy exhausted |
| --- | --- | --- | --- | ---: | ---: | --- | --- |
| balanced_structured_irregular_pages | CURRENT_ADAPTIVE | 1.000 | base_shift_invalidation | 36.3 | 44.0 | 6 bytes | yes |
| balanced_structured_irregular_pages | PRACTICAL_FAMILY_AWARE | 1.000 | base_shift_invalidation | 36.3 | 44.0 | 6 bytes | yes |
| churn_heavy_mix | CURRENT_ADAPTIVE | 1.000 | delta_width_overflow | 17.0 | 19.5 | 6 bytes | yes |
| churn_heavy_mix | PRACTICAL_FAMILY_AWARE | 1.000 | delta_width_overflow | 17.0 | 19.5 | 6 bytes | yes |
| mostly_structured_pages | CURRENT_ADAPTIVE | 1.000 | base_shift_invalidation | 32.5 | 44.0 | 6 bytes | yes |
| mostly_structured_pages | PRACTICAL_FAMILY_AWARE | 1.000 | base_shift_invalidation | 32.5 | 44.0 | 6 bytes | yes |

## Final synthesis

- `delta-friendly`: dominant gap `delta_width_overflow` (format-level); smallest helpful bounded headroom on the checked corpus was `6` `bytes` in `BASE_DELTA:append_hot_region`.
- `delta-friendly`: Need bounded wider local deltas or a second compact width tier.
- `mixed-irregular`: dominant gap `already_incompressible_or_raw_only` (format-level); smallest helpful bounded headroom on the checked corpus was `24` `bytes` in `FIXED_SIZE_LINE:append_hot_region`.
- `mixed-irregular`: Need a different exact family for irregular pages, because BASE_DELTA is unavailable from the start.
- `pointer-rich`: dominant gap `base_shift_invalidation` (format-level); smallest helpful bounded headroom on the checked corpus was `6` `bytes` in `BASE_DELTA:append_hot_region`.
- `pointer-rich`: Need bounded local exception or base-shift tolerance on structured words.
- No checked page-pool mix was dominated by `recompress_budget_exhaustion` or `policy_missed_direct_update`; the collapse signal stayed format-level.

## Conservative conclusion
If the same one or two format-level causes dominate both the per-page update sequences and the workload-level pool mixes, then policy headroom is largely exhausted for the current exact families. If policy-only causes dominate instead, the next step should stay in the policy layer.

**What did we learn that changes the next experiment?**
