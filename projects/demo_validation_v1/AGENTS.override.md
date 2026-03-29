# Demo Validation Override

This project is an honest replay demo for RAMLab, not a research experiment and not a consumer product.

## Goal

Build a local demo that shows RAW and RAMLab under the same replayed workload and the same budget so the owner can see where RAMLab lasts longer.

## Non-negotiable rules

- No hardcoded headline numbers.
- Landing screen must show behavior first, not claim-gate or literature tables.
- Saved frozen replay artifacts and fresh reruns must stay separate.
- Do not silently rerun anything on app startup.
- Keep runtime logs under `results/demo_validation_v1/runtime/`.
- Do not overwrite frozen replay artifacts during normal demo use.
- Do not claim this is a drop-in RAM booster for end users.

## Required project files

Keep these updated:
- `PROJECT_README.md`
- `DECISIONS.md`
- `CHANGELOG.md`
