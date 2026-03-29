# RAMLab Discovery Program for Exact, Addressable, Operable Memory Compression

## Working charter sentence

**RAMLab seeks an exact memory representation with bounded metadata, deterministic line lookup, and fail-closed RAW fallback, such that a limited set of direct-on-compressed or fused decode-and-operate primitives can be supported without universal full-page materialization.**

## Why this starts as a discovery program

The real uncertainty is not whether bytes can be compressed. The real uncertainty is whether a compressed representation can stay **exact**, **addressable**, **update-tolerant**, and **cheap enough** to sit near the critical path of memory access.

That is why RAMLab is framed as a discovery program rather than a proof of a predetermined invention. Classic compression work optimizes ratio and codec throughput. Main-memory compression lives or dies on a different set of constraints: line location, metadata placement, extra accesses, data movement, and write behavior.

## What prior work establishes

### 1. Linux shows the motivation, not the final mechanism

`zram` and `zswap` are useful motivation because they show that compressing memory-resident data can increase effective memory and reduce swap pressure.

But they are not evidence of native byte-addressable compressed main memory with ordinary load/store semantics:

- `zram` is a compressed RAM-backed block device.
- `zswap` is a compressed cache for swap pages.

They support the argument for **memory amplification**, not the claim that ordinary software can transparently read and write arbitrary compressed bytes as if they were raw DRAM.

### 2. LCP and Compresso point at the real bottlenecks

LCP matters because it makes the addressability problem explicit. If compressed lines inside a page have arbitrary sizes, locating one line becomes complicated and latency-heavy. LCP’s fixed-size-per-line-within-a-page approach is important because it makes line location simple enough to reason about.

Compresso matters because it treats extra memory accesses and data movement as first-order costs. It is a reminder that any candidate format that looks good on compression ratio but causes repacking, relocation, or hidden movement can lose in practice.

### 3. CRAM and PTMC support the metadata and location story

CRAM and PTMC are highly relevant, but primarily as evidence that metadata placement and cheap line location are central design problems.

RAMLab should therefore use them as **bottleneck evidence**, not as direct proof that a general compressed-RAM replacement has already been validated.

### 4. CompressDB and ZipServ justify a narrower “operable while compressed” claim

CompressDB and ZipServ show that some compressed representations can support useful computation when the representation and compute path are co-designed.

That supports the following claim:

- some pages may support **direct-on-compressed operators**, or
- some page families may support **fused decode+op paths** that avoid full-page materialization.

It does **not** support the broader claim that software can generally be “executed from compressed RAM.”

For that reason RAMLab should use the phrase:

> **partially operated on, or serviced through fused decode+op paths**

instead of “partially executed.”

## Design requirements

Any candidate on the exact branch should satisfy all of the following:

1. **Exactness** — bit-perfect reconstruction.
2. **Bounded metadata** — explicit per-page cap.
3. **Deterministic line lookup** — clear mapping from `(page, offset)` to the metadata and bytes needed.
4. **Update tolerance** — bounded local rewrite, bounded metadata rewrite, or controlled promotion to RAW.
5. **Fail-closed RAW fallback** — no vague recovery path.
6. **Page-local reasoning** — no hidden cross-page state required for a normal read.
7. **Partial operability** — either direct-on-compressed operators or fused decode+op on defined page families.

## Reporting discipline

RAMLab should separate claims into two operator tiers:

### Tier A — direct-on-compressed
The operator works from the compressed representation itself and does not reconstruct the whole page.

### Tier B — fused decode+op
Decode is interleaved with the operator so the system still avoids full-page materialization and avoids redundant traffic.

These tiers must never be blurred in reports.

## What RAMLab is not trying to prove

RAMLab is not trying to prove any of the following in advance:

- a universal drop-in compressed-RAM replacement
- arbitrary software execution from compressed memory
- universal 2x effective RAM
- superiority of one generic codec across all page types

The search target is narrower and more defensible: a **small family of exact page representations** that may be useful on recurring page species, with bounded metadata and credible access rules.

## Parallel workflow model

A parallel research workflow is most useful here:

- separate worktrees for baselines, traces, taxonomy, direct operators, candidate formats, adversarial review, and reporting
- repo-level rules in `AGENTS.md`
- Git checkpoints before and after tasks
- validation commands after each substantial change

That structure matches the repo’s use of ENF-style hard constraints, Tasklet Cells as reproducible experiment harnesses, and scoped specialization across multiple concurrent research threads.

## First four milestones

### Milestone 1 — charter and baselines
Define the exactness boundary, language discipline, kill criteria, and baseline page formats.

### Milestone 2 — traces and taxonomy
Find out whether memory pages cluster into recurring, useful families.

### Milestone 3 — direct operators and fused decode+op
Measure whether any useful operations actually avoid full-page materialization.

### Milestone 4 — TokenRAM v1
Build the first serious candidate family and test whether it survives random access and writes.

## The key discipline sentence

Every experiment must end with:

> **What did we learn that changes the next experiment?**

That keeps the project from drifting into endless speculation.

## Selected references

- Linux kernel documentation for `zram`
- Linux kernel documentation for `zswap`
- *Linearly Compressed Pages* (LCP)
- *Compresso: Pragmatic Main Memory Compression*
- *CRAM: Efficient Hardware-Based Memory Compression for Bandwidth Enhancement*
- *PTMC: Enabling Transparent Memory-Compression for Commodity Memory Systems*
- *Compressed Data Direct Computing for Databases* (CompressDB)
- *ZipServ: Fast and Memory-Efficient LLM Inference with Hardware-Aware Lossless Compression*
- *Base-Delta-Immediate Compression*
- *Frequent Pattern Compression*
- IBM *Memory eXpansion Technology (MXT)*
