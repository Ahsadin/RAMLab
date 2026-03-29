# RAMLab Agent Rules

## Goal

Search for a new **exact memory compression architecture** that may allow **partial direct access**, **direct-on-compressed operators**, or **fused decode+op paths** on compressed representations.

This repository is a **discovery program**, not a proof-by-assertion program. Treat every design as a hypothesis until benchmarked.

## Project stance

- We are not trying to “make ZIP better.”
- We are not claiming universal 2x RAM.
- We are not claiming that arbitrary software can generally execute from compressed RAM.
- We are searching for a representation that is:
  - exact
  - bounded
  - random-access-friendly
  - update-tolerant
  - partially operable in compressed form
- Bandwidth-oriented transparent memory-compression papers are used here as **bottleneck evidence**, not as direct proof of a drop-in compressed-RAM replacement.

## Non-negotiable rules

1. Do not overclaim. Treat all ideas as hypotheses until benchmarked.
2. Keep exact and approximate methods strictly separate.
3. Any method proposed for "RAM replacement" must be lossless unless explicitly marked approximate.
4. Every experiment must define:
   - hypothesis
   - design
   - metrics
   - failure modes
   - exit criteria
5. Prefer fixed-layout, bounded-metadata, deterministic schemes over variable-length opaque schemes.
6. Always compare against baselines before proposing novelty.
7. Fail closed: if a page or line cannot stay compressed safely or cheaply, promote it to RAW.
8. Keep all results reproducible with scripts and saved configs.
9. Never hide regressions. Record negative results.
10. Write short reports after each experiment.
11. End every experiment report with the sentence:
    - **What did we learn that changes the next experiment?**

## Hard design constraints

- Fixed layouts where possible
- Bounded metadata
- Deterministic decode
- Explicit line-lookup rules
- Exact reconstruction for all "RAM replacement" paths
- Clear fallback behavior
- No hidden global state required for decode
- No format whose normal read path requires full-page decompression

## Operator scope

Use two explicit operator tiers:

- **Tier A — direct-on-compressed**: produce the result by inspecting the compressed representation without reconstructing full original bytes.
- **Tier B — fused decode+op**: stream or interleave decode with the operator so the system avoids full-page materialization.

Never blur these tiers in reports.

## Core metrics

- compression ratio
- effective capacity gain
- read latency proxy
- write latency proxy
- metadata overhead
- update cost
- random access cost
- bandwidth reduction
- tail latency proxy
- CPU overhead
- energy proxy where possible

## Claim policy

### Exact branch
May make claims about:
- exact compression
- random-access behavior
- bounded metadata
- direct operators without full decompression
- fused decode+op behavior without full-page materialization
- hardware plausibility

May not make claims about:
- universal speedups
- universal memory expansion
- replacing RAM in all workloads
- compressed execution of arbitrary software unless specifically benchmarked and justified by separate literature

### Approximate branch
Must be labeled approximate everywhere.
Never mix approximate results with "RAM replacement" claims.

## Kill criteria

Reject or demote any candidate that:
- requires full-page decompression for almost every access
- only works on one toy dataset
- depends on unbounded metadata growth
- has pathological write amplification
- has address computation that is obviously unrealistic for a memory controller
- cannot explain safe fallback behavior
- wins only by excluding hard workloads

## Experiment output contract

Each experiment directory should contain:
- `README.md` with hypothesis, design, metrics, failure modes, exit criteria
- reproducible scripts or commands
- configs or manifests used
- machine-readable results where possible
- a short report
- the closing learning sentence

## Parallel workflow rules

Contributors and research operators should work in parallel only when the task split stays reproducible and scoped.

### Communication hygiene

- Do not mention the current branch name, routine branch-drift state, or unrelated persistent untracked files in normal updates or closeout messages unless they directly block the task, change the result, or the user explicitly asks.
- If a persistent local-only artifact keeps showing up in `git status` but does not matter to the task, ignore it instead of repeating it.
- Mention worktree state only for:
  - real blockers
  - files changed by the current task
  - validation mismatches
  - explicit user questions about git/worktree state

Expected work split:
- Thread A: baselines
- Thread B: trace collection
- Thread C: page taxonomy
- Thread D: TokenRAM design
- Thread E: adversarial review / rebuttal
- Thread F: reports and plots

Before any substantial task:
1. Read this file.
2. Check the relevant experiment directory.
3. Create a Git checkpoint.
4. Work in a scoped branch or worktree.
5. Save outputs under `results/` or the relevant experiment folder.
6. Write a short report before merging.

After any substantial task:
1. Run the validation commands.
2. Record regressions as clearly as wins.
3. Save configs and commands.
4. Update docs if the experimental picture changed.
5. Create a new Git checkpoint.

## Validation commands

Use the repository commands unless an experiment requires more:

```bash
make test
make benchmark
make report
```

## Preferred invention profile

A strong candidate usually has:
- one page chooses one format from a small family
- small header
- small bounded metadata section
- clear line-lookup rules
- exception handling
- RAW fallback
- at least some direct operator support
- update behavior that is bounded rather than catastrophic

## What success looks like

A successful outcome may be any of:
1. No invention yet, but excellent falsification
2. Workload-specific breakthrough
3. General page-format breakthrough
4. Hybrid architecture:
   - RAW for hot or incompressible pages
   - TokenRAM-style exact page family for compressible pages
   - optional approximate memory only for opt-in domains
