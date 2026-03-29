# Exp70 Baryon System Program V1

## Hypothesis
A larger RAMLab staged exact chunk-archive program can narrow or close Baryon's remaining fast-tier capacity lead without giving up exactness, deterministic lookup, direct updates, fused Tier B support, or zero full-page materialization.

## Design
- keep Exp55 frozen
- keep Exp64 unchanged
- keep Exp69 unchanged as the operator-aware narrowing reference
- store every page in an adaptive 1KiB hot / 4KiB cold exact chunk archive
- keep directories local and hold a bounded local compressed commit cache for touched chunks
- write changed chunks back only on eviction instead of on every update

## Metrics
- exact correctness
- effective capacity multiplier
- bytes touched proxy
- hot-materialization count
- full-page materialization count
- staged movement count
- staged metadata/control overhead
- deterministic lookup status
- direct update support status
- fused operator support status
- remaining Baryon capacity deficit by pool

## Failure Modes
- no material Baryon narrowing
- bytes touched or staged movement drift into staged-memory territory
- any loss of exactness, deterministic lookup, direct updates, or fused Tier B support

## Exit Criteria
- produce a real benchmark-backed staged-memory redesign result
- either close Baryon or narrow it again with evidence
- keep Exp55, Exp64, and Exp69 unchanged
