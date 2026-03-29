# Experiment 27 Report — 2026-03-26

## Plain-Language Summary
1. Did this boundary study produce a real result? Yes. The Exp26 spill12 cliff was still a bounded irregular-format problem, and the first clean bounded fix was `IRREGULAR_LINE_V5_SPILL14`.
2. Progress level: strong narrow progress.
3. What worked in simple words? One more spill line was still not enough at the spill12 boundary, but two more spill lines were. `IRREGULAR_LINE_V5_SPILL14` is the first bounded release that clears the new spill12 failures while keeping the checked corpus, the broader existing corpus, the older spill-heavy adversarial set, and the Exp26 structured-boundary pages clean.
4. What did not work? The smallest bounded follow-up still left the spill12 boundary exposed, so it does not count as an acceptable fix.
5. What is the honest conclusion? The bounded irregular path was not exhausted after Exp26. The next clean release was still small, but it needed more than one extra spill line.

## Hypothesis
If the Exp26 failure is still just a bounded irregular spill-budget cliff, then the smallest acceptable `IRREGULAR_LINE_V5` release should remove the spill12 RAW promotions without harming the checked corpus, the broader existing pages, or the structured-boundary pages.

## Design
- Keep taxonomy unchanged.
- Keep selector routing fixed.
- Keep `STRUCTURED_DELTA_V3_SLOT8` fixed.
- Keep `IRREGULAR_LINE_V4_SPILL12` as the irregular baseline.
- Search only bounded irregular `IRREGULAR_LINE_V5` spill-budget candidates.
- Re-run the Exp23 checked corpus, the Exp24 broader spill-heavy set, and the Exp26 boundary set after each candidate.

## Candidate Search

- `IRREGULAR_LINE_V5_SPILL13` (`13` spill lines, slack `24` bytes, verdict `partial`): checked update `mixed_hot_cold` earliest collapse `0`, checked update `bursty_local_then_scattered` earliest collapse `0`, checked mixed `mixed_hot_cold` earliest promotion `0`, checked mixed `bursty_local_then_scattered` earliest promotion `0`, Exp24 broader-existing update RAW fallback `0.000`, Exp24 spill-heavy earliest update collapse `0`, Exp26 structured update RAW fallback `0.000`, Exp26 spill12 update RAW fallback `0.500`, Exp26 spill12 mixed RAW fallback `0.375`, Exp26 spill12 earliest update collapse `48`, Exp26 spill12 earliest mixed promotion `48`, Exp26 boundary-heavy guarded delta `+0.033x`.
- `IRREGULAR_LINE_V5_SPILL14` (`14` spill lines, slack `24` bytes, verdict `winner`): checked update `mixed_hot_cold` earliest collapse `0`, checked update `bursty_local_then_scattered` earliest collapse `0`, checked mixed `mixed_hot_cold` earliest promotion `0`, checked mixed `bursty_local_then_scattered` earliest promotion `0`, Exp24 broader-existing update RAW fallback `0.000`, Exp24 spill-heavy earliest update collapse `0`, Exp26 structured update RAW fallback `0.000`, Exp26 spill12 update RAW fallback `0.000`, Exp26 spill12 mixed RAW fallback `0.000`, Exp26 spill12 earliest update collapse `0`, Exp26 spill12 earliest mixed promotion `0`, Exp26 boundary-heavy guarded delta `+0.046x`.

## Broader Pool Results

- `IRREGULAR_LINE_V5_SPILL13` guarded pool capacities: boundary-heavy `1.436x`, full-stack `1.27x`.
- `IRREGULAR_LINE_V5_SPILL14` guarded pool capacities: boundary-heavy `1.449x`, full-stack `1.277x`.

## Regressions

- None of the tested candidates regressed the Exp23 checked corpus, the Exp24 broader existing 34-page corpus, the Exp24 spill-heavy adversarial set, or the Exp26 structured-boundary pages.

## Conservative Conclusion
`IRREGULAR_LINE_V5_SPILL14` is meaningfully better than `IRREGULAR_LINE_V4_SPILL12`: it removes the Exp26 spill12 RAW promotions and preserves the already-cleared checked, broader-existing, older spill-heavy, and structured-boundary corpora.
Partial bounded candidates: `IRREGULAR_LINE_V5_SPILL13`.

**What did we learn that changes the next experiment?**
