# Decisions

- 2026-03-26: keep the Exp30 long pools and traces unchanged so the policy effect is directly comparable.
- 2026-03-26: reproduce both the Exp30 active-slot LRU baseline and the Exp31 byte-gain baseline inside Exp32 and fail closed if the numbers drift.
- 2026-03-26: test a smaller spill-risk tie-break rule before a stronger risk-priority rule.
- 2026-03-26: judge success on same-policy guarded spill16 minus guarded spill14, not only on recovery versus Exp30.
