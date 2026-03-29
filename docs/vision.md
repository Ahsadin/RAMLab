# Vision

## Working charter sentence

> RAMLab seeks an exact memory representation with bounded metadata, deterministic line lookup, and fail-closed RAW fallback, such that a limited set of direct-on-compressed or fused decode-and-operate primitives can be supported without universal full-page materialization.

## The invention target

RAMLab is searching for a memory representation that sits between raw bytes and opaque compressed blobs.

The target is **not** a generic stronger codec. The target is a representation that is:

- exact
- bounded
- deterministic
- page-local
- random-access-friendly
- update-tolerant
- partially operable while still compressed

## Scope correction

The repo should use the narrower phrase:

> **partially operated on, or serviced through fused decode+op paths**

instead of broad claims that software can generally be “executed from compressed RAM.”

Compute-over-compressed evidence in databases and LLM inference is real, but it is evidence for **co-designed format + operator paths**, not for arbitrary compressed main-memory execution.

## Why that target matters

Classic compression asks: “How small can this get?”

Memory systems ask harder questions:

- Can I find the line quickly?
- Can I read a slice without expanding the whole page?
- Can I handle writes without blowing up metadata?
- Can the controller or runtime explain the access path simply?
- Can I fail safely to RAW when the page stops behaving?

That means the real object of study is **representation design under access constraints**.

## Research stance

This project starts as a discovery program because the key uncertainty is not whether bytes can be compressed. The key uncertainty is whether we can find page-local representations that remain exact while preserving acceptable addressing, update, metadata, and operator costs.

The literature implies a few non-negotiable lessons:

- fixed-layout addressing matters
- metadata accesses matter
- write-induced data movement matters
- a small set of useful direct operators may be feasible on some page families
- fused decode+op is often more realistic than universal direct execution

Bandwidth-oriented transparent memory-compression papers are used here as **bottleneck evidence**, not as direct proof of a drop-in compressed-RAM replacement.

## Research questions

1. Do real workloads contain enough recurring page families to justify specialized exact formats?
2. Can some useful operators execute directly over compressed pages without full decompression?
3. Can fused decode+op paths avoid full-page materialization on page families where direct operators are unrealistic?
4. Are writes and updates bounded enough to keep the scheme practical?
5. Can address computation stay simple enough for plausible hardware or low-level runtime support?
6. Does a learned exact residual scheme help on page families that classical methods miss?

## What would count as success

Any of the following would be meaningful:

- a strong falsification of bad directions
- a workload-specific exact breakthrough
- a generally useful page-family architecture
- a hybrid architecture that cleanly separates:
  - RAW hot or incompressible pages
  - exact compressed pages
  - optional approximate memory for opt-in domains

## What would count as failure

- universal claims without workload evidence
- formats that require near-constant full-page decompression
- wins that disappear under writes
- metadata that grows without clear bound
- ideas that only work on toy corpora
- designs with impossible or hand-waved address paths
