# Decisions

- 2026-03-26: keep the Exp30 long pools and traces unchanged so the policy effect is directly comparable.
- 2026-03-26: reproduce the Exp30 active-slot LRU baseline inside Exp31 and fail closed if the numbers drift.
- 2026-03-26: test a byte-aware admission rule before any more complex controller logic.
- 2026-03-26: if the first byte-aware rule is not enough, test one more small deterministic re-entry rule in the same branch.
