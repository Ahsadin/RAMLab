# Exp65 ZipServ Operator Surface V1

## Hypothesis
If ZipServ's remaining scorecard gap is mainly about fused operator execution on compressed state rather than codec ratio, then one bounded operator-surface proxy should be enough to decide whether RAMLab is already non-worse on bytes touched, materialization avoidance, and fused operator behavior.

## Design
- keep Exp55 frozen
- keep Exp64 unchanged as the current best exact-tier reference
- reuse the unchanged long pools and Exp49 operator schedule
- build one bounded ZipServ proxy with fused reads, bounded preview, and fail-closed changed writes

## Metrics
- exact correctness
- bytes touched proxy
- hot-materialization count
- full-page materialization count
- fused operator hit rate
- operator coverage
- deterministic lookup status
- direct update support status
- fused operator support status
- effective capacity multiplier

## Failure Modes
- ZipServ stays too vague to support a real row
- the proxy quietly changes Exp55 or Exp64
- the resulting row still stays broad and undefined

## Exit Criteria
- produce a bounded ZipServ row with traceable evidence
- either close ZipServ as `subsumed_with_evidence` or narrow it to a specific remaining operator-aware gap
- keep Exp55 and Exp64 unchanged
