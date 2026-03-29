# Experiment 42 — Stack Frontier Interface V1

## Hypothesis
A bounded non-local frontier summary may recover RAM relief that local controller retry signals could not.

## Design
- keep the page families and selector fixed
- reproduce the Exp41 active-slot and byte-gain baselines exactly
- expose weakest resident, second-weakest resident, residual frontier slack, and top-2 family mix at admission time
- test `TOP2_FRONTIER_GAIN_V1` and `FRONTIER_VALUE_DENSITY_V1` only

## Metrics
- exact correctness
- effective capacity multiplier
- same-policy guarded spill16 minus guarded spill14
- time-weighted compressed bytes resident
- frontier-summary distributions

## Exit criteria
- success: one candidate delivers a real RAM-relief gain over byte-gain or a positive same-policy spill16 lead in the required pools
- failure: both candidates stay tie-only, inert, or cost more without improving RAM relief
