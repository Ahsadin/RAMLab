# Exp7 Exact Requirements — 2026-03-24

This document turns the Exp6 failure evidence into explicit exact format requirements for the next candidate family or families. It does not define a syntax, and it does not claim a new format already exists.

## Measured bounds taken directly from Exp6
- local base exception estimate: `8` bytes
- wider local delta estimate: `6` extra bytes
- fixed-line spill/slack estimates by checked family:
  - `delta-friendly`: `48` bytes
  - `mixed-irregular`: `24` bytes
  - `pointer-rich`: `40` bytes

## Exact requirements by family

- `delta-friendly` / `BASE_DELTA-like` / `essential`: Need one bounded wider local delta slot sized from Exp6 so late local deltas do not fall off the compact tier. (measured bound `6` bytes; dominant cause `delta_width_overflow`).
- `delta-friendly`: Exp6 dominant collapse on delta-friendly pages was delta-width overflow at +6 bytes beyond the current local width.
- `delta-friendly` / `BASE_DELTA-like` / `optional_but_supported`: Base-shift tolerance looks secondary but still useful on bursty structured traces that overwrite the unique minimum word. (measured bound `8` bytes; dominant cause `base_shift_invalidation`).
- `delta-friendly`: Exp6 only hit base-shift invalidation on the bursty structured update pattern for this family.
- `mixed-irregular` / `separate_exact_family_or_fixed-line` / `essential`: Need a separate exact family for irregular pages, plus one bounded spill/slack line of +24 bytes if we keep using a fixed-line proxy. (measured bound `24` bytes; dominant cause `already_incompressible_or_raw_only`).
- `mixed-irregular`: Exp6 showed BASE_DELTA is RAW-only from the start on mixed-irregular pages, while the fixed-line reference fails one line at a time and can be approximated by a bounded spill slot.
- `pointer-rich` / `BASE_DELTA-like` / `essential_for_bounded_mutation`: Need one bounded local absolute exception so unique minimum-pointer updates do not break the local base immediately. (measured bound `8` bytes; dominant cause `base_shift_invalidation`).
- `pointer-rich`: Exp6 first failures on pointer-rich pages were driven by base-shift invalidation before later wider-delta collapse.
- `pointer-rich` / `BASE_DELTA-like` / `essential_for_compressed_lifetime`: Need one bounded wider local delta slot so later pointer updates do not force immediate RAW promotion. (measured bound `6` bytes; dominant cause `delta_width_overflow`).
- `pointer-rich`: Exp6 collapse on pointer-rich pages shifted from base invalidation to later delta-width overflow.

## Minimum viable next design
- one structured exact family should cover `pointer-rich` and `delta-friendly` pages with:
  - one bounded local absolute exception
  - one bounded wider local delta slot
- one separate exact irregular family should cover `mixed-irregular` pages with:
  - clear RAW fallback
  - one bounded spill/slack line at the Exp6-measured size if we stay close to a fixed-line shape

## Optional vs essential
- essential: wider local delta on the structured family
- essential: separate irregular family or an equally bounded exact substitute
- essential for bounded mutation, but not enough by itself for lifetime: the local base exception
- optional on current checked traces: extra line slack beyond the measured one-spill bound

## One family or multiple families
- A single unified BASE_DELTA-like family still looks unrealistic on the checked irregular pages because they stay RAW-only before any structured aid can help.
- The evidence supports multiple future exact families more strongly than one unified family.
