# Exp67 ZipCXL Tiered CXL Surface V1

## Hypothesis
If ZipCXL's remaining gap is mainly about tiered remote-memory behavior rather than a missing paper row, then one bounded local-cache plus remote-CXL proxy should be enough to decide whether RAMLab is already non-worse on this surface.

## Design
- keep Exp55 frozen
- keep Exp64 unchanged
- reuse the unchanged long pools and mixed operator surface
- model one bounded ZipCXL proxy with local raw blocks, remote compressed blocks, mapping cache overhead, and explicit remote movement

## Metrics
- exact correctness
- effective capacity multiplier
- bytes touched proxy
- hot-materialization count
- full-page materialization count
- remote-tier movement count
- remote-tier metadata/control overhead
- deterministic lookup status
- direct update support status
- fused operator support status

## Failure Modes
- the ZipCXL proxy stays too vague to support a real row
- the comparison quietly changes Exp55 or Exp64
- the row stays broad and undefined after the first tiered-CXL pass

## Exit Criteria
- produce a bounded evidence-backed ZipCXL row
- either close ZipCXL as `subsumed_with_evidence` or narrow it to a specific remaining operator-aware gap
- keep Exp55 and Exp64 unchanged
