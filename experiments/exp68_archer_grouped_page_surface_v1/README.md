# Exp68 Archer Grouped Page Surface V1

## Hypothesis
If Archer's remaining scorecard gap is mainly about grouped-page management rather than a missing paper row, then one bounded grouped-page proxy should be enough to tell whether RAMLab is already non-worse on this surface.

## Design
- keep Exp55 frozen
- keep Exp64 unchanged
- reuse the unchanged long pools and mixed operator surface
- model workload-local correlated page groups with adaptive 1/2/4/8-page sizing
- use a fixed 32-page raw swap cache for grouped faults
- charge grouped metadata, lookup indirection, full-group materialization, and dirty group recompression explicitly

## Metrics
- exact correctness
- effective capacity multiplier
- bytes touched proxy
- hot-materialization count
- full-page materialization count
- grouped-page movement count
- grouped metadata overhead
- deterministic lookup status
- direct update support status
- fused operator support status

## Failure Modes
- grouped compression still leads Exp64 on capacity after bounded metadata and movement costs
- grouped faults drive bytes touched or materialization far above RAMLab references
- the proxy is too vague to support a real scorecard row

## Exit Criteria
- close Archer as `subsumed_with_evidence`
- or narrow Archer into an evidence-backed `open_gap` and stop polishing the adapter
