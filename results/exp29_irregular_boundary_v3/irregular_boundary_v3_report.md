# Experiment 29 Report — 2026-03-26

## Plain-Language Summary
1. Did this third irregular boundary study produce a real result? Yes. The new Exp28 spill13/spill14 frontier was still a bounded irregular-format problem, and one more small bounded release cleared it.
2. Progress level: strong narrow progress.
3. What worked in simple words? One more spill line above `spill14` was still not enough, but two more spill lines were. `IRREGULAR_LINE_V6_SPILL16` is the first bounded release that clears the Exp28 spill13/spill14 frontier while keeping the checked corpus, the broader existing corpus, the older spill-heavy adversarial set, the Exp26 boundary set, and the broadened Exp28 structured set clean.
4. What did not work? The smallest bounded follow-up still left the spill14 append-heavy case exposed, so it does not count as an acceptable finish.
5. What is the honest conclusion? The irregular path was not exhausted at spill14. Another small bounded irregular-only step was enough, so this remained a format boundary problem rather than a selector or structured-family problem.

## Hypothesis
If the Exp28 spill13/spill14 frontier is still just a bounded irregular spill-budget cliff, then the smallest acceptable `IRREGULAR_LINE_V6` release should remove those RAW promotions without harming the checked corpus, the broader existing pages, or the structured-boundary pages.

## Design
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V5_SPILL14` as the irregular baseline.
- Search only bounded irregular `IRREGULAR_LINE_V6` spill-budget candidates.
- Re-run the Exp23 checked corpus, the Exp24 broader spill-heavy set, the Exp26 boundary set, and the Exp28 frontier plus larger pools after each candidate.

## Candidate Search

- `IRREGULAR_LINE_V6_SPILL15` (`15` spill lines, slack `24` bytes, verdict `partial`): checked update `mixed_hot_cold` earliest collapse `0`, checked mixed `mixed_hot_cold` earliest promotion `0`, Exp24 broader-existing update RAW fallback `0.000`, Exp24 spill-heavy earliest update collapse `0`, Exp26 structured update RAW fallback `0.000`, Exp26 spill12 update RAW fallback `0.000`, Exp28 structured update RAW fallback `0.000`, Exp28 frontier update RAW fallback `0.125`, Exp28 frontier mixed RAW fallback `0.125`, Exp28 frontier earliest update collapse `48`, Exp28 frontier earliest mixed promotion `48`, Exp28 boundary-pressure guarded delta `+0.036x`.
- `IRREGULAR_LINE_V6_SPILL16` (`16` spill lines, slack `24` bytes, verdict `winner`): checked update `mixed_hot_cold` earliest collapse `0`, checked mixed `mixed_hot_cold` earliest promotion `0`, Exp24 broader-existing update RAW fallback `0.000`, Exp24 spill-heavy earliest update collapse `0`, Exp26 structured update RAW fallback `0.000`, Exp26 spill12 update RAW fallback `0.000`, Exp28 structured update RAW fallback `0.000`, Exp28 frontier update RAW fallback `0.000`, Exp28 frontier mixed RAW fallback `0.000`, Exp28 frontier earliest update collapse `0`, Exp28 frontier earliest mixed promotion `0`, Exp28 boundary-pressure guarded delta `+0.059x`.

## Broader Pool Results

- `IRREGULAR_LINE_V6_SPILL15` guarded pool capacities: boundary-pressure `1.518x`, boundary-crossfire `1.337x`, full-stack `1.336x`.
- `IRREGULAR_LINE_V6_SPILL16` guarded pool capacities: boundary-pressure `1.541x`, boundary-crossfire `1.35x`, full-stack `1.347x`.

## Regressions

- None of the tested candidates regressed the Exp23 checked corpus, the Exp24 broader existing 34-page corpus, the Exp24 spill-heavy adversarial set, the Exp26 boundary set, or the broadened Exp28 structured-boundary pages.

## Conservative Conclusion
`IRREGULAR_LINE_V6_SPILL16` is meaningfully better than `IRREGULAR_LINE_V5_SPILL14`: it removes the Exp28 spill13/spill14 RAW promotions and preserves the already-cleared checked, broader-existing, older spill-heavy, structured-boundary, and spill12-boundary corpora.
Partial bounded candidates: `IRREGULAR_LINE_V6_SPILL15`.

**What did we learn that changes the next experiment?**
