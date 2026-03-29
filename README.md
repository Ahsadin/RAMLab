# RAMLab Discovery Program for Exact, Addressable, Operable Memory Compression

RAMLab is a research repository for discovering a new **exact memory-compression architecture** that may allow some classes of memory pages to stay compressed while still supporting **partial direct access**, **direct-on-compressed operators**, or **fused decode+op paths** without universal full-page materialization.

This is a discovery program. It does **not** assume the idea already works.

## Working charter sentence

> RAMLab seeks an exact memory representation with bounded metadata, deterministic line lookup, and fail-closed RAW fallback, such that a limited set of direct-on-compressed or fused decode-and-operate primitives can be supported without universal full-page materialization.

## Research question

Can we find an **exact**, **bounded**, **random-access-friendly**, **update-tolerant** memory representation that improves effective capacity on useful workloads while preserving sane access costs?

## Non-goals

- Not a generic file-compressor project
- Not a claim of universal 2x RAM
- Not a claim that arbitrary software can generally execute from compressed RAM
- Not “just use a stronger codec”
- Not approximate memory unless explicitly isolated in the optional branch
- Not a hardware paper written before software evidence exists

## Why this repo exists

Existing work already suggests the problem shape:

- software systems like `zram` and `zswap` motivate effective-memory amplification, but they are not byte-addressable compressed main memory
- compressed main-memory work shows address computation, metadata placement, and data movement can dominate feasibility
- bandwidth-oriented transparent compression papers are valuable bottleneck evidence, but not direct proof of a drop-in compressed-RAM replacement
- compressed-compute work in databases and LLM inference shows some operations can run on compressed representations, or through fused decode+compute paths, when the format and operator path are co-designed

That points toward a search for a **new representation**, not just a better generic codec.

## Working hypothesis

The best path may be a **small exact family of page formats** with:

- bounded metadata
- deterministic decode
- explicit line-lookup rules
- fail-closed fallback to RAW
- selective support for useful direct operators
- explicit fused decode+op support where direct operators are impossible
- per-page format selection based on observed page family

## Repository map

```text
ramlab/
  AGENTS.md
  README.md
  docs/
  data/
  benchmarks/
  simulator/
  compressors/
  experiments/
  results/
  tasklets/
```

Important top-level areas:

- `docs/` — charter, constraints, roadmap, glossary, literature positioning
- `benchmarks/` — synthetic and real-world benchmark harnesses
- `simulator/` — memory model, page formats, operators, allocators
- `compressors/` — baseline, TokenRAM, and learned-exact implementations
- `experiments/` — one directory per experiment phase
- `tasklets/` — small reproducible research-cell templates
- `results/` — generated outputs and reports

## Current scaffold status

This bootstrap package includes:

- control documents for the research program
- contributor and workflow rules in `AGENTS.md`
- experiment templates for all planned phases
- a small Python benchmark harness for Experiment 1 baselines
- a reference page-format interface
- exact baseline page formats for `RAW`, `ZERO`, `RLE`, `BASE_DELTA`, `DICT_TILE`, and `FIXED_SIZE_LINE`
- a lightweight Experiment 2/3 pipeline for Browser and IDE byte-corpus collection, taxonomy, and real-corpus baseline reruns
- a smoke test and report generator

This remains deliberately conservative. The repo now has a comparable baseline set, but it is still a discovery scaffold rather than a finished research result.

## Fast start

Create a virtual environment, then run:

```bash
make benchmark
make test
make report
make realworld
make report-realworld
make package
```

Baseline outputs appear under `results/exp01_baselines/`, trace/taxonomy outputs appear under `results/exp02_trace_mining/` and `results/exp03_page_taxonomy/`, and packaged archives appear under `dist/`.

## Docker-based hotset path

For the Docker benchmark path used by `projects/hotset_service_v1`, install Docker Desktop or make sure a Docker daemon is already running before you use the Docker commands. The hotset benchmark path calls `docker build` and `docker run` directly. See `projects/hotset_service_v1/PROJECT_README.md` for the shortest outsider-runnable flow.

## Public release scope

This public snapshot is bounded research evidence, not a RAM product release.

- It ships exact, reproducible, workload-specific evidence for the checked benchmark surfaces.
- It keeps one accepted replay-demo artifact set under `results/demo_validation_v1/frozen/`.
- It keeps one accepted outsider-runnable hotset proof run under `results/hotset_service_v1/mini/benchmarks/20260328T212250Z/`.
- It keeps the accepted baseline and staged-memory scorecard snapshots under `results/exp01_baselines/` and `results/exp70_baryon_system_program_v1/`.
- It keeps oversized controller decision logs in exact `.csv.gz` form, with hashes and restore instructions recorded in `results/release_large_artifact_manifest.json`, so the public snapshot stays inside GitHub's file-size limits without dropping evidence.
- Fresh local reruns stay separate from the accepted snapshot. See `results/README.md`.

Current weakness: RAMLab does not help much when pages are weakly compressible or churn pressure stays high enough that the system keeps falling back to RAW. In the current hotset service, `churn_trace` is only required to be non-worse or better, not a guaranteed win.

Current outside-validation scope: one matching outside Windows rerun of the saved literature-scorecard files is attached in the repo. That is useful compatibility evidence, not a broad independent audit.

## Recommended first month

### Week 1
- charter
- glossary
- hard constraints
- baseline simulator

### Week 2
- trace schema
- trace capture
- taxonomy
- first candidate page families

### Week 3
- direct operators on compressed pages
- fused decode+op paths
- operator support matrix
- adversarial cases

### Week 4
- TokenRAM v1
- write/update path
- first kill-or-continue decision

## Parallel research workflow

RAMLab works best when research threads stay scoped and reproducible.

Suggested work split:
- Thread A — baselines
- Thread B — trace collection
- Thread C — page taxonomy
- Thread D — TokenRAM design
- Thread E — adversarial review
- Thread F — reports and plots

Read `AGENTS.md` before doing anything substantial. Use Git checkpoints before and after each experiment, and run validation commands after each substantial task.

## Core discipline

Every experiment must end with:

> What did we learn that changes the next experiment?

That sentence is mandatory because the project is a search process, not an endless idea generator.

## Immediate next steps

1. Run the scaffold benchmark and smoke tests.
2. Read `docs/discovery_program.md` and `docs/literature_positioning.md` before expanding scope.
3. Start with the kept evidence in `results/README.md`, `results/demo_validation_v1/frozen/`, and `results/hotset_service_v1/mini/benchmarks/20260328T212250Z/`.
4. Use `make benchmark`, `make test`, `make report`, and `make realworld` to reproduce the bounded evidence paths.
5. Expand scope only after recording the next hypothesis, exit criteria, and failure modes.

## License

RAMLab is licensed under the Apache License 2.0. See `LICENSE`.
