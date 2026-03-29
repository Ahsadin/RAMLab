# RAMLab Discovery Program for Exact, Operable Memory Compression

## Why a discovery program is the right starting point

A credible path toward “some classes of software/data remain compressed while still being accessed or partially executed” has to begin as a **discovery program** because the core uncertainty is **not** “can we compress bytes?”—it is “can we find a representation that stays *exact* while remaining *addressable, mutable enough, and cheap enough* to sit on the critical path of memory access.” Classic compression work often optimizes ratio and throughput; main-memory compression is dominated by **address computation, metadata placement, data movement, and update behavior**, all of which can erase any wins from a stronger codec. citeturn6search3turn6search0turn5search3

Software mechanisms like `zram` show the pragmatic motivation: storing pages in a compressed form *in RAM* can reduce pressure on slower swap/storage and can “fit more” in memory under the right compressibility conditions, but it does so by inserting a compression/decompression step on the I/O path (swap/tmp/caches), not by enabling arbitrary random reads/writes to compressed data at native memory semantics. citeturn7view0 This distinction is exactly why a discovery program—focused on *representation + access model*—is the right framing.

Research on **compressed main memory** increasingly converges on the idea that representation constraints can dominate feasibility. **Linearly Compressed Pages (LCP)** explicitly identifies variable-size layouts as poisonous for main memory because computing where a specific line lives inside a compressed page becomes complex and latency-heavy; LCP addresses this by using a **fixed compressed size for cache lines within a page**, making location computation simple. citeturn6search3turn0search1 **Compresso** shows that even when OS changes are avoided, real systems can pay substantial hidden costs in additional memory accesses and data movement; it focuses on pragmatic placement/movement trade-offs while staying OS-transparent. citeturn6search0turn5search3turn5search15

Separately, compute-over-compressed lines of work demonstrate that “operate while compressed” is not science fiction when the **format and compute path are co-designed**. In databases, **CompressDB** reports pushing some operations to run without decompression (as part of its storage/processing design). citeturn5search0turn5search5 In modern LLM serving, **ZipServ** explicitly argues traditional entropy bitstreams conflict with GPU SIMT, proposing a fixed-length lossless format and **fused decompression + GEMM** to avoid staging decompressed weights, reducing traffic and improving throughput. citeturn1search5turn1search1

The synthesis is: the breakthrough target is a **new exact memory representation** with tight layout constraints, bounded metadata, predictable addressing, and a credible update story—*not* a universal-purpose “stronger ZIP.”

## What prior work implies about the bottlenecks

Main-memory compression is an old idea, but the design constraints recur across decades:

Early deployed-style work such as **IBM Memory Expansion Technology (MXT)** already highlights the need for **real-time hardware compression/decompression** and dynamic placement of variable-sized compressed data while avoiding fragmentation and expensive “garbage collection.” citeturn2search10turn2search6turn2search2 Academic work like **MemZip** frames memory compression as impacting not only capacity but also bandwidth/energy, and it emphasizes that architecture choices about placement, metadata, and access structure drive outcomes. citeturn2search15turn6search19

More recent compressed-memory frameworks clarify the *specific* bottlenecks that should shape a discovery program:

**Addressability and deterministic location.** LCP’s fixed-size-per-line-within-page approach exists because arbitrary variable-length packing creates a long-latency address calculation problem for accessing a specific cache line in compressed memory; forcing uniform size makes the location computation simple and predictable. citeturn6search3turn0search17 LCP also explicitly accommodates “exceptions” (lines that cannot compress to the target size) via an exception region plus metadata, illustrating a recurring structure: **fixed layout + exception escape hatch**. citeturn6search3turn6search11

**Metadata overhead and critical-path accesses.** Hardware compression designs often need metadata to determine compressibility or locate a line; multiple papers show metadata fetches can incur significant bandwidth/performance penalties. **CRAM** motivates “implicit metadata” (marker-based) specifically to avoid metadata bandwidth overheads, citing potential performance degradation when metadata must be accessed/maintained. citeturn6search2turn6search10 **PTMC** similarly proposes inline-metadata to avoid a separate metadata access and adds prediction mechanisms for line location. citeturn6search1turn2search7

**Data movement and compaction costs.** In compressed main memory, keeping data compact can require extra movement (splits, repacking, relocation) that previous work sometimes under-evaluated. **Compresso** explicitly calls out additional data movement as a first-order cost and quantifies substantial additional accesses in some cases, then proposes optimizations to reduce this overhead while keeping the OS unchanged. citeturn6search0turn5search3

**Pattern-aware compression primitives as building blocks.** Many “page family” candidates in your roadmap (e.g., base-delta, RLE, bitplane/tensor tiling) map to known patterns exploited in cache/memory compression. For example, **Base-Delta-Immediate (BDI)** targets low dynamic range within a line by storing a base plus small deltas, while **Frequent Pattern Compression (FPC)** exploits frequent per-word patterns. These are not “the answer,” but they are strong baselines and components for a representation family approach. citeturn2search0turn2search1

**Compute-on-compressed succeeds when the format matches the operator.** CompressDB’s claim is not that “everything computes on compressed,” but that a database engine can be designed to execute useful operations without decompressing to the original representation as a mandatory staging step. citeturn5search0turn5search5 ZipServ makes the same point for LLM inference: variable-length entropy-coded bitstreams disrupt GPU parallelism, so it uses a fixed-length lossless encoding and fuses decode with GEMM to avoid intermediate buffers and redundant traffic. citeturn1search5turn1search1

These results jointly justify a discovery program that searches for **page representations** (small bounded family; deterministic addressing; bounded metadata; exceptions; fail-closed promotion) instead of a single universal codec.

image_group{"layout":"carousel","aspect_ratio":"16:9","query":["Linearly Compressed Pages (LCP) memory compression diagram","Compresso pragmatic main memory compression architecture figure","Linux zram compressed RAM block device diagram","IBM Memory Expansion Technology MXT diagram"],"num_per_query":1}

## Design requirements for a new exact memory representation

A discovery program needs operational definitions that can be turned into pass/fail gates. The key is to specify requirements that are **representation-centric**, reflecting what LCP/Compresso/metadata papers treat as the core constraints.

**Exactness and determinism.** “Exact” should mean bit-perfect reconstruction of every byte written, with deterministic decode and no probabilistic ambiguity. This aligns with the premise of lossless compression in systems like ZipServ (explicitly “lossless”) and the general framing of main-memory compression research as lossless content storage. citeturn1search5turn6search12

**Random-access-friendly addressing.** A target representation must support retrieving an arbitrary subrange (e.g., cache-line-sized or smaller) with a predictable mapping from (page_id, offset) → (where to fetch, how to decode). LCP’s insistence on fixed compressed line sizes is strong evidence that addressing complexity can dominate latency. citeturn6search3turn0search17

**Bounded metadata with locality.** “Bounded” means metadata size per page is capped (constant or small linear in number of lines), and metadata fetch should not add multiple dependent memory accesses on the critical path. The motivation is explicit in CRAM/PTMC: metadata overhead can materially degrade performance and is worth special mechanisms (implicit/inline metadata) to avoid. citeturn6search2turn6search1

**Update tolerance with fail-closed semantics.** Update tolerance is the under-specified trap in many compression ideas. From the compressed-memory literature, the practical danger is that writes can trigger cascading repacks/moves (amplification) or require frequent promotion to raw form, erasing gains. Compresso’s focus on additional data movement shows why write/update-induced movement must be treated as a first-class metric, not an afterthought. citeturn6search0turn5search3 The “fail closed” rule (promote to RAW when invariants break) is consistent with the reality that incompressible or unpredictably changing regions can be more expensive to keep compressed than to store raw. citeturn6search3turn6search11

**Partially operable operators require co-design.** The evidence base here is strongest when the operator set is explicit and bounded (database operators; GEMM-like kernels). CompressDB reports a storage/processing design that can execute without decompression staging; ZipServ reports speedups by fusing decode into compute and using a fixed-length format compatible with GPU parallelism. citeturn5search0turn1search5 Therefore, “partially operable” in RAMLab should be defined as a small library of operators (memcmp/equality, scanning, hashing, memset/memcpy/diff, maybe reductions for numeric tiles) that can run either (a) directly on the compressed form or (b) via a fused decode+op path that avoids materializing full decompressed pages.

A useful discovery-program refinement is to separate “operable” into two tiers, both measurable:

* **Tier A: direct-on-compressed** (algorithm inspects compressed representation and produces result without reconstructing full original bytes).
* **Tier B: fused decode+op streaming** (decode is interleaved with op so the system avoids full-page materialization and reduces traffic), analogous in spirit to ZipServ’s “load-compressed, compute-decompressed” approach. citeturn1search1turn1search5

## Discovery workflow and experiment fabric

Your proposed ENF/Tasklet/AGIF layering is strongest when it uses stable instructions, scoped tasks, explicit verification, and Git checkpoints so parallel work remains reproducible instead of becoming noisy.

**Parallelism and isolation.** Separate threads or worktrees for baselines, trace tooling, taxonomy, operator experiments, and adversarial review help prevent cross-contamination of code and results.

**Workspace-level autonomy with guardrails.** The repository can support parallel operators, but that only works if each cell stays small, reproducible, and tied to explicit gates.

**Instruction layering via `AGENTS.md`.** The repo rules should carry the non-negotiables: exact vs approximate separation, no overclaiming, experiment templates, reproducibility requirements, and validation before merge.

**Git checkpoints as a hard habit.** Create checkpoints before and after each task so changes can be reverted cleanly and regressions stay visible.

A practical mapping from your “parallel research operator” concept to the repo is:

* Use separate worktrees or scoped threads for **concurrent experiment cells** and **separate hypothesis lines**.
* Put experiment acceptance criteria and validation commands in the repo so every cell ends with a reproducible check.

## Repository architecture and artifact contracts aligned to the goal

Your single-repo plan is structurally sound because it encodes a critical research truth: a “new memory representation” is not one file; it is an ecosystem of (a) traces and corpora, (b) format implementations, (c) operators, (d) simulators, and (e) experiment reports that prevent self-deception.

The key improvement a discovery program should enforce is **artifact contracts**—what each directory must contain so results stay reproducible and comparable:

**Docs as constraints, not marketing.** `docs/constraints.md` should be treated as a test oracle: it defines what “random-access-friendly,” “bounded metadata,” and “update-tolerant” mean in measurable terms, shaped by what the literature says is hard (address calculation, metadata traffic, movement amplification). citeturn6search3turn6search2turn6search0

**Simulator as the source of truth for trade-offs.** The simulator should model:
* address translation cost within a compressed page (LCP shows why this matters), citeturn6search3turn0search17  
* metadata access patterns (CRAM/PTMC show why metadata fetch is a first-class cost), citeturn6search2turn6search1  
* compaction/data movement under writes (Compresso quantifies how movement can dominate), citeturn6search0turn5search3  
* promotion/demotion policy (fail-closed RAW fallback).

**Comparability discipline via baselines.** Your Experiment 1 baseline list (RAW, ZERO, RLE, BDI, dictionary tile, fixed-size-line) is well grounded in established value patterns and compression primitives (e.g., BDI, FPC) and in the fixed-layout philosophy exemplified by LCP. citeturn2search0turn2search1turn6search3

**Exact vs approximate split as a directory boundary.** Keeping approximate work in a later, clearly separate branch is consistent with how lossless systems like ZipServ frame “bit-exact” as a hard constraint, and it prevents evaluation drift where approximate wins are misread as RAM replacement viability. citeturn1search5

Below is a tightened, paste-ready `AGENTS.md` that preserves your rules while adding two operational details: (a) end every task with validation commands, (b) use Git checkpoints around tasks.

```markdown
# RAMLab Agent Rules

Goal: Search for a new exact memory compression architecture that may allow partial direct access or operation on compressed representations (without full page decompression).

Non-negotiable rules
1. Do not overclaim. Treat all ideas as hypotheses until benchmarked.
2. Keep exact and approximate methods strictly separate (separate folders, separate reports, separate conclusions).
3. Any method proposed for "RAM replacement" must be lossless unless explicitly marked approximate.
4. Every experiment must define:
   - hypothesis
   - design
   - metrics
   - failure modes
   - exit criteria
5. Prefer fixed-layout, bounded-metadata, deterministic schemes over variable-length opaque schemes.
6. Always compare against baselines before proposing novelty.
7. Fail closed: if a page/line cannot stay compressed safely or cheaply, promote it to RAW.
8. Keep all results reproducible with scripts and saved configs (seeded generators, pinned inputs, captured env).
9. Never hide regressions. Record negative results.
10. Write a short report after each experiment.

Parallel workflow rules
- Use Git checkpoints before and after each experiment task.
- After completing a task, run the repo’s validation commands (lint/test/bench) and record results.

Core metrics
- compression ratio
- effective capacity gain
- read latency proxy (incl. address computation + metadata)
- write latency proxy (incl. repack/movement)
- metadata overhead
- update cost / write amplification
- random access cost
- bandwidth reduction
- tail latency proxy
- CPU overhead
- energy proxy where possible

Target invention profile
- exact
- bounded metadata
- random-access-friendly
- update-tolerant
- partially operable in compressed form (direct ops or fused decode+op)
```

## High-leverage representation hypotheses to explore

The discovery program should explicitly enumerate **representation families** that are consistent with what the literature suggests is feasible: fixed layout for addressability (LCP), bounded metadata/metadata avoidance (CRAM/PTMC), and minimized movement (Compresso). citeturn6search3turn6search2turn6search0 The goal is not to guess the winning format on day one, but to define a compact hypothesis space that can be pruned quickly via trace evidence and operator feasibility.

A “TokenRAM v1” approach—each page selects one format from a small fixed family with bounded headers, deterministic line lookup, and explicit exception handling—is aligned with LCP’s fixed-layout insight and with the general architecture lesson that a single codec rarely fits all data species. citeturn6search3turn2search0turn2search1 The novelty opportunity is in *the family boundaries and the operand/operator co-design*, not in squeezing another 5% ratio from a generic compressor.

Three high-risk/high-payoff families to prioritize (because they plausibly support partial operators) are:

**Structure-token pages for code/text-shaped regions.** The hypothesis is that some memory pages carry tokenizable structure (identifiers, repeated delimiters, small alphabets, repeated substrings), enabling fixed-layout token tables plus residual blocks and supporting operators like equality, substring/pattern search, hashing, and diff without full decompression. This is plausible in principle because success cases in other domains come from co-designing representation with the operations (CompressDB). citeturn5search0turn5search5 The failure mode is that arbitrary in-memory layouts (object headers, allocator noise, pointer churn) break token stability; the discovery program should therefore treat “tokenizable” as an empirical classification derived from traces, not an assumption.

**Numeric-tile pages for tensor-like or columnar blocks.** ZipServ demonstrates that fixed-length lossless encodings can be designed to preserve hardware parallelism and enable fused decode+compute, improving effective bandwidth and throughput in a specialized setting. citeturn1search5turn1search1 A RAMLab analog is “tensor tile” pages where decode is constant-time per lane and certain reductions (sum/min/max) or comparisons can be fused with decode, avoiding full-page materialization. The failure mode is format mismatch: general CPU loads/stores are not structured GEMMs; the feasibility may be limited to well-identified page families (e.g., inference buffers) and to Tier B (fused decode+op) rather than Tier A (direct-on-compressed).

**Pointer-table or delta-friendly pages for pointer-rich, low-dynamic-range regions.** BDI’s success in caches comes from representing values as base+small deltas when dynamic range is low, while main-memory compression work repeatedly finds structured redundancy in real workloads. citeturn2search0turn6search12 A page family that isolates pointer fields (or repeated base addresses) into compact tables with bounded exceptions could plausibly support partial ops like equality, memset-like initialization patterns, and fast zero detection (similar in spirit to ZERO pages). The failure mode is update churn: pointer mutation might force frequent table rebuilds or promotion; Compresso’s emphasis on movement cost argues this must be measured early via write-path stress. citeturn6search0turn5search3

Across all three, the discovery-program discipline is the same: let trace mining (page taxonomy) decide whether the page species exist at meaningful prevalence, let operator experiments decide whether “operable while compressed” is real for any useful subset, and let update-path experiments decide whether the gains survive contact with writes—before investing in more elaborate codecs or learned predictors. citeturn6search3turn5search5turn6search0
