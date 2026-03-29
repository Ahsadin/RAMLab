# Demo Validation v1

## Goal
Build one honest local demo that shows the same replayed workload under the same memory budget for:
- RAW baseline
- RAMLab accepted stack

The landing screen must show behavior first. Proof files come after that.

## What this demo shows on the accepted replay set
- It shows whether RAW or RAMLab keeps the chosen replay alive longer under the same byte budget.
- It shows one easy case, one crossover case, and one hard case for each supported workload.
- It lets the owner switch between accepted frozen replay artifacts and a fresh local rerun on the same machine.

## What this demo does not prove
- It does not turn the owner machine into extra operating-system RAM.
- It does not prove universal speedups.
- It does not prove behavior outside the accepted replayed benchmark surface.
- In the hard preset, both RAW and RAMLab can still fail. Lasting longer is not the same as universal success.

## Current supported workloads
- `controller_crossfire_mix_96`
- `controller_full_stack_mix_120`
- `controller_rotation_mix_72`

Each workload ships with 3 preset budgets:
- `Easy`: both RAW and RAMLab fit
- `Crossover`: RAW fails first and RAMLab still completes
- `Hard`: both struggle, but RAW now fails only after several real steps and RAMLab lasts longer

## How to run
1. From the repo root run:
   - `make demo-validation-v1`
2. Open:
   - `http://127.0.0.1:8765`

## Demo screens
### Live comparison
- visible workload cards for all supported workloads
- replay source toggle
- budget preset buttons and budget slider
- run button
- side-by-side RAW and RAMLab result cards

### Timeline
- step slider
- play and reset controls
- resident-byte chart with budget line
- failure markers
- compressed residency signal for RAMLab

### Proof
- quick proof actions above the fold
- exact artifact path in use
- config/report/code paths
- local rerun commands and logs when a local rerun exists

## Source of displayed metrics
- Frozen replay artifacts:
  - `results/demo_validation_v1/frozen/*.json`
- Frozen replay manifest:
  - `results/demo_validation_v1/frozen/manifest.json`
- Exp70 source reports:
  - `results/exp70_baryon_system_program_v1/exp70_baryon_system_program_v1_config.json`
  - `results/exp70_baryon_system_program_v1/exp70_baryon_system_program_v1_pool_rows.csv`
  - `results/exp70_baryon_system_program_v1/exp70_baryon_system_program_v1_report.md`
- Replay source code:
  - `benchmarks/realworld/controller_deployment_v1.py`
  - `benchmarks/realworld/exp70_baryon_system_program_v1.py`

## Verification
- `python3 -m unittest tests/test_demo_validation_v1.py`
- `python3 -m compileall projects/demo_validation_v1/04_execution/demo_app`
- `make demo-validation-v1`

## Output locations
- Frozen replay data:
  - `results/demo_validation_v1/frozen/`
  - accepted public demo evidence kept in the repo
- Local rerun artifacts:
  - `results/demo_validation_v1/runtime/<timestamp>-<workload>/`
  - local-only machine reruns kept out of the intended public release snapshot
