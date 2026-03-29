# Exp66 Baryon Hybrid Staging Surface V1

## Hypothesis
If Baryon's remaining scorecard gap is mainly about staged placement and movement cost rather than codec details, then one bounded two-level proxy should be enough to decide whether RAMLab is already non-worse on this surface.

## Design
- keep Exp55 frozen
- keep Exp64 unchanged
- reuse the unchanged long pools and mixed operator surface
- model one bounded Baryon proxy with stage and commit areas, compression-aware 256B slots, selective commit, and slow bypasses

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

## Failure Modes
- the Baryon proxy stays too vague to support a real row
- the comparison quietly changes Exp55 or Exp64
- the row stays broad and undefined after the first staged-memory pass

## Exit Criteria
- produce a bounded evidence-backed Baryon row
- either close Baryon as `subsumed_with_evidence` or narrow it to a specific remaining operator-aware gap
- keep Exp55 and Exp64 unchanged
