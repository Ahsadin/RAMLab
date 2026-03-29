# Experiment 5 Residency Policy Report

This experiment asks whether workload-level compressed residency can matter even when individual pages are still fragile.

## Policy summary

| Pool | Policy | Rank | Correct | Avg compressed pages | Op fraction before RAW | Write fraction before RAW | Capacity multiplier | Avg useful lifetime | Recompress | RAW promotions | Long enough |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| balanced_structured_irregular_pages | CURRENT_ADAPTIVE | 1 | yes | 2.035 | 0.336 | 0.329 | 1.264 | 43.000 | 2 | 6 | strongly |
| balanced_structured_irregular_pages | ORACLE_UPPER_BOUND | 2 | yes | 2.035 | 0.336 | 0.329 | 1.264 | 43.000 | 150 | 6 | strongly |
| balanced_structured_irregular_pages | PRACTICAL_FAMILY_AWARE | 3 | yes | 2.035 | 0.336 | 0.329 | 1.257 | 43.000 | 2 | 6 | strongly |
| balanced_structured_irregular_pages | PROMOTE_ON_INVALIDATE | 4 | yes | 1.676 | 0.276 | 0.272 | 1.196 | 35.333 | 0 | 6 | strongly |
| balanced_structured_irregular_pages | ALWAYS_RAW | 5 | yes | 0.000 | 0.000 | 0.000 | 1.000 | 0.000 | 0 | 0 | not_at_all |
| churn_heavy_mix | ORACLE_UPPER_BOUND | 1 | yes | 0.918 | 0.148 | 0.140 | 1.103 | 19.000 | 65 | 7 | weakly |
| churn_heavy_mix | CURRENT_ADAPTIVE | 2 | yes | 0.887 | 0.145 | 0.138 | 1.100 | 18.500 | 3 | 6 | weakly |
| churn_heavy_mix | PRACTICAL_FAMILY_AWARE | 3 | yes | 0.887 | 0.145 | 0.138 | 1.096 | 18.500 | 1 | 6 | weakly |
| churn_heavy_mix | PROMOTE_ON_INVALIDATE | 4 | yes | 0.770 | 0.125 | 0.118 | 1.082 | 16.000 | 0 | 6 | weakly |
| churn_heavy_mix | ALWAYS_RAW | 5 | yes | 0.000 | 0.000 | 0.000 | 1.000 | 0.000 | 0 | 0 | not_at_all |
| mostly_structured_pages | CURRENT_ADAPTIVE | 1 | yes | 1.355 | 0.336 | 0.329 | 1.338 | 43.000 | 2 | 4 | strongly |
| mostly_structured_pages | ORACLE_UPPER_BOUND | 2 | yes | 1.355 | 0.336 | 0.329 | 1.338 | 43.000 | 100 | 4 | strongly |
| mostly_structured_pages | PRACTICAL_FAMILY_AWARE | 3 | yes | 1.355 | 0.336 | 0.329 | 1.327 | 43.000 | 2 | 4 | strongly |
| mostly_structured_pages | PROMOTE_ON_INVALIDATE | 4 | yes | 0.996 | 0.246 | 0.243 | 1.228 | 31.500 | 0 | 4 | weakly |
| mostly_structured_pages | ALWAYS_RAW | 5 | yes | 0.000 | 0.000 | 0.000 | 1.000 | 0.000 | 0 | 0 | not_at_all |

## Key findings

- `mostly_structured_pages` / `CURRENT_ADAPTIVE`: exact correctness held, capacity multiplier reached `1.338x`, and average useful compressed lifetime was `43.0` operations per page.
- `mostly_structured_pages` / `PRACTICAL_FAMILY_AWARE`: exact correctness held, capacity multiplier reached `1.327x`, and average useful compressed lifetime was `43.0` operations per page.
- `mostly_structured_pages` / `ORACLE_UPPER_BOUND`: exact correctness held, capacity multiplier reached `1.338x`, and average useful compressed lifetime was `43.0` operations per page.
- `balanced_structured_irregular_pages` / `PROMOTE_ON_INVALIDATE`: exact correctness held, capacity multiplier reached `1.196x`, and average useful compressed lifetime was `35.3` operations per page.
- `balanced_structured_irregular_pages` / `CURRENT_ADAPTIVE`: exact correctness held, capacity multiplier reached `1.264x`, and average useful compressed lifetime was `43.0` operations per page.
- `balanced_structured_irregular_pages` / `PRACTICAL_FAMILY_AWARE`: exact correctness held, capacity multiplier reached `1.257x`, and average useful compressed lifetime was `43.0` operations per page.
- `balanced_structured_irregular_pages` / `ORACLE_UPPER_BOUND`: exact correctness held, capacity multiplier reached `1.264x`, and average useful compressed lifetime was `43.0` operations per page.

## Practical policy outcome

- `balanced_structured_irregular_pages`: best deployable policy was `CURRENT_ADAPTIVE`. Practical family-aware capacity was `1.257x` versus current adaptive `1.264x` and oracle `1.264x`.
- `balanced_structured_irregular_pages`: practical policy reduced bytes touched by `29164` and write amplification by `23672` versus current adaptive, but that did not translate into higher compressed residency.
- `churn_heavy_mix`: best deployable policy was `CURRENT_ADAPTIVE`. Practical family-aware capacity was `1.096x` versus current adaptive `1.100x` and oracle `1.103x`.
- `churn_heavy_mix`: practical policy reduced bytes touched by `35756` and write amplification by `25844` versus current adaptive, but that did not translate into higher compressed residency.
- `mostly_structured_pages`: best deployable policy was `CURRENT_ADAPTIVE`. Practical family-aware capacity was `1.327x` versus current adaptive `1.338x` and oracle `1.338x`.
- `mostly_structured_pages`: practical policy reduced bytes touched by `15708` and write amplification by `15496` versus current adaptive, but that did not translate into higher compressed residency.

## Practical policy vs oracle

- `balanced_structured_irregular_pages`: practical `1.257x` vs current `1.264x` vs oracle `1.264x`; practical RAW promotions `6` vs oracle `6`.
- `churn_heavy_mix`: practical `1.096x` vs current `1.100x` vs oracle `1.103x`; practical RAW promotions `6` vs oracle `7`.
- `mostly_structured_pages`: practical `1.327x` vs current `1.338x` vs oracle `1.338x`; practical RAW promotions `4` vs oracle `4`.

## Conservative conclusion
A policy layer can improve workload-level compressed residency somewhat, but only within the narrow stability envelope of the current exact page formats. If the practical policy still trails the oracle badly or fails to cross the meaningful-relief threshold, that is evidence that format-level mutation tolerance remains the main bottleneck.

**What did we learn that changes the next experiment?**
