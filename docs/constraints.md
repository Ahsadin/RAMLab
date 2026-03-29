# Constraints and Kill Criteria

## Charter sentence

> RAMLab seeks an exact memory representation with bounded metadata, deterministic line lookup, and fail-closed RAW fallback, such that a limited set of direct-on-compressed or fused decode-and-operate primitives can be supported without universal full-page materialization.

## Claim scope and evidence positioning

Use the following scope rules throughout the repo:

- `zram` and `zswap` are motivation for effective-memory amplification, not evidence of native byte-addressable compressed main memory.
- LCP and Compresso are primary evidence for addressability, layout, and data-movement constraints.
- CRAM and PTMC are primarily evidence that metadata placement and cheap line location are first-order problems.
- CompressDB and ZipServ are evidence that some compressed representations can support direct operators or fused decode+compute when the representation and compute path are co-designed.
- None of the above is, by itself, proof that arbitrary software can generally execute from compressed RAM.

Bandwidth-oriented transparent memory-compression papers are used here as **bottleneck evidence**, not as direct proof of a drop-in compressed-RAM replacement.

## Hard constraints

Any candidate intended for exact memory use must satisfy all of the following:

1. **Exactness**
   Reconstruction must be bit-perfect.

2. **Bounded metadata**
   Per-page metadata must be explicitly bounded.

3. **Deterministic decode**
   The decode path must not depend on hidden global context.

4. **Random-access friendliness**
   The design must explain how a line or byte range is located.

5. **Update tolerance**
   Writes must have a bounded worst-case policy:
   - local update
   - metadata rewrite
   - promotion to RAW

6. **Fail-closed behavior**
   When a page stops fitting the scheme, it must promote safely to RAW.

7. **No universal materialization rule**
   A format whose normal read path requires full-page decompression is not the invention target.

8. **Reproducibility**
   All reported results must be reproducible from committed scripts and configs.

## Operator tiers

### Tier A — direct-on-compressed
The operator produces its result by working from the compressed representation without reconstructing the full original page.

### Tier B — fused decode+op
Decode is streamed or interleaved with the operator so the system avoids full-page materialization and reduces traffic.

Reports must state clearly which tier a result belongs to.

## Exact vs approximate split

### Exact branch
Allowed:
- RAW fallback
- exact transforms
- exact dictionaries
- exact predictive coding with stored residuals
- page-class-specific exact layouts
- direct-on-compressed operators
- fused decode+op paths with exact outputs

Forbidden:
- perceptual reconstruction
- semantic substitution without exact residual coverage
- hidden loss
- mixed reporting that hides exactness boundaries

### Approximate branch
Allowed only after the exact branch has a mature baseline picture.

Requirements:
- separate directory, reports, and claims
- explicit approximate labels
- domain-limited framing such as media, AI, or analytics
- no "RAM replacement" language

## Research kill criteria

A candidate is considered non-viable for the main path if one or more of the following hold:

- it needs full-page decompression for almost every access
- it only works on one toy dataset
- it wins only on cold read-mostly cases but collapses on realistic updates
- its metadata cost erases the compression gain
- its line address computation is too irregular or expensive
- it depends on cross-page state that makes local access unsafe
- it has no clean promotion-to-RAW rule
- it cannot beat or complement simple baselines on any relevant class

## Success criteria by phase

### Discovery success
The project identifies real page families with meaningful prevalence.

### Mechanism success
At least some useful operations run on compressed pages without full decompression, or via fused decode+op without full-page materialization.

### Systems success
A candidate improves effective capacity on some meaningful workloads without unacceptable random-access or write penalties.

### Plausibility success
The candidate is not obviously dead from address calculation, metadata fetches, or controller complexity.

## Metrics and operational definitions

- **compression ratio**: uncompressed bytes / stored bytes
- **effective capacity gain**: apparent usable memory increase under the model
- **metadata overhead**: metadata bytes / stored bytes
- **random access cost**: proxy for locating and serving a byte range
- **read latency**: access-time proxy or measured runtime
- **write latency**: update-time proxy or measured runtime
- **write amplification**: bytes rewritten or structures touched per write
- **promotion frequency**: rate at which pages must revert to RAW
- **bandwidth reduction**: bytes moved compared with RAW baseline
- **tail latency**: P95/P99 of access cost proxies where available
- **CPU overhead**: software runtime overhead attributable to compression path
- **energy proxy**: instruction count, bytes touched, or modeled cost

## Reporting rules

Every report must include:

- workload or corpus
- page size
- format assumptions
- hardware or software model assumptions
- metrics collected
- baseline comparison
- known blind spots
- failure modes observed
- one-sentence next-experiment learning
