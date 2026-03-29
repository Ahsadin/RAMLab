# Exp69 Operator-Aware Gap Targeted Redesign V1

## Hypothesis
One bounded operator-aware chunk-routing rule can close the remaining ZipCXL crossover and materially narrow Baryon without introducing staged or remote movement.

## Design
- Keep Exp55 frozen as the baseline reference.
- Keep Exp64 unchanged as the exact-tier redesign reference.
- Reuse Exp63/Exp64's exact chunk-local family and direct operator paths.
- Route lower-pressure slots to 4KiB chunks and higher-pressure slots to 1KiB chunks when that candidate stores fewer bytes than the bounded prior route.

## Metrics
- exact correctness
- effective capacity multiplier
- bytes touched proxy
- hot-materialization count
- full-page materialization count
- staged or remote movement count
- metadata/control overhead
- deterministic lookup, direct update support, fused operator support

## Failure Modes
- capacity does not clear the remaining ZipCXL crossover
- bytes touched rises into staged or remote-system territory
- chunk routing causes RAW fallback or materialization regressions

## Exit Criteria
- close ZipCXL or prove it remains open with direct benchmark evidence
- materially narrow Baryon or prove the gap remains system-level
- keep exactness, deterministic lookup, direct updates, and fused Tier B support