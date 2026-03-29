# Experiment 25 Report — 2026-03-25

## Plain-Language Summary
1. Did this boundary study produce a real result? Yes. The Exp24 spill-budget cliff was a bounded irregular-format problem, and the first clean bounded fix was `IRREGULAR_LINE_V4_SPILL12`.
2. Progress level: strong narrow progress.
3. What worked in simple words? One more spill line was not enough, and even three more was still not enough for every seed. The first clean bounded release was `IRREGULAR_LINE_V4_SPILL12`, which removed the adversarial spill4/spill8 RAW promotions without breaking the checked corpus or the broader existing 34-page corpus.
4. What did not work? Smaller bounded releases still left the spill8 bursty boundary exposed, so they do not count as acceptable fixes.
5. What is the honest conclusion? The current bounded irregular path was not exhausted. A small boundary-only spill-budget increase was enough, but it took more than one extra spill line.

## Hypothesis
If the new Exp24 failure is really a bounded spill-budget cliff, then the smallest acceptable `IRREGULAR_LINE_V4` release should remove the adversarial spill4/spill8 RAW promotions while leaving the checked corpus and broader existing pages clean.

## Design
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V3_SPILL8` as the irregular baseline.
- Search only bounded irregular `IRREGULAR_LINE_V4` spill-budget candidates.
- Re-run the Exp23 checked corpus and the Exp24 broader validation set after each candidate.

## Candidate Search

- `IRREGULAR_LINE_V4_SPILL9` (`9` spill lines, slack `24` bytes, verdict `partial`): checked update `mixed_hot_cold` earliest collapse `0`, checked update `bursty_local_then_scattered` earliest collapse `0`, checked mixed `mixed_hot_cold` earliest promotion `0`, checked mixed `bursty_local_then_scattered` earliest promotion `0`, broader-existing update RAW fallback `0.000`, broader-existing mixed RAW fallback `0.000`, adversarial update earliest collapse `31`, adversarial mixed earliest promotion `48`, adversarial spill-pool guarded delta `+0.014x`.
- `IRREGULAR_LINE_V4_SPILL11` (`11` spill lines, slack `24` bytes, verdict `partial`): checked update `mixed_hot_cold` earliest collapse `0`, checked update `bursty_local_then_scattered` earliest collapse `0`, checked mixed `mixed_hot_cold` earliest promotion `0`, checked mixed `bursty_local_then_scattered` earliest promotion `0`, broader-existing update RAW fallback `0.000`, broader-existing mixed RAW fallback `0.000`, adversarial update earliest collapse `72`, adversarial mixed earliest promotion `120`, adversarial spill-pool guarded delta `+0.049x`.
- `IRREGULAR_LINE_V4_SPILL12` (`12` spill lines, slack `24` bytes, verdict `winner`): checked update `mixed_hot_cold` earliest collapse `0`, checked update `bursty_local_then_scattered` earliest collapse `0`, checked mixed `mixed_hot_cold` earliest promotion `0`, checked mixed `bursty_local_then_scattered` earliest promotion `0`, broader-existing update RAW fallback `0.000`, broader-existing mixed RAW fallback `0.000`, adversarial update earliest collapse `0`, adversarial mixed earliest promotion `0`, adversarial spill-pool guarded delta `+0.049x`.

## Broader Pool Results

- `IRREGULAR_LINE_V4_SPILL9` guarded pool capacities: existing-target `1.212x`, background-heavy `1.215x`, adversarial-spill `1.357x`.
- `IRREGULAR_LINE_V4_SPILL11` guarded pool capacities: existing-target `1.212x`, background-heavy `1.215x`, adversarial-spill `1.392x`.
- `IRREGULAR_LINE_V4_SPILL12` guarded pool capacities: existing-target `1.212x`, background-heavy `1.215x`, adversarial-spill `1.392x`.

## Regressions

- None of the tested candidates regressed the Exp23 checked corpus or the Exp24 broader existing 34-page corpus.

## Conservative Conclusion
`IRREGULAR_LINE_V4_SPILL12` is meaningfully better than `IRREGULAR_LINE_V3_SPILL8` on the spill boundary: it removes the adversarial spill-budget failures and preserves the already-cleared checked and broader-existing corpora.
Partial bounded candidates: `IRREGULAR_LINE_V4_SPILL9, IRREGULAR_LINE_V4_SPILL11`.

**What did we learn that changes the next experiment?**
