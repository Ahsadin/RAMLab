# Experiment Roadmap

This roadmap is intentionally staged. The goal is to earn complexity only after simpler explanations fail.

## Experiment 0 — Charter and kill criteria

**Purpose**
Define success, failure, and the split between exact and approximate paths.

**Build**
- research charter
- glossary
- exact vs approximate split
- hard kill criteria
- literature-positioning note

**Deliverables**
- `docs/constraints.md`
- `docs/experiment_roadmap.md`
- `docs/glossary.md`
- `docs/discovery_program.md`
- `docs/literature_positioning.md`

**Pass gate**
- The invention target can be explained in one page without hand-waving.

**Kill signals**
- The project cannot state what would falsify the idea.
- The project still uses broad “compressed execution” language without support.

---

## Experiment 1 — Rebuild the world we already know

**Purpose**
Recreate baseline page-compression behavior before claiming novelty.

**Build**
- RAW pages
- ZERO pages
- simple RLE page
- base-delta page
- dictionary-tile page
- fixed-size-line page
- optional software baseline for OS-level in-memory compression

**Deliverables**
- baseline simulator
- benchmark harness
- first report

**Pass gate**
- Baselines run on synthetic traces and produce comparable metrics.

**Kill signals**
- Baselines are incomplete or incomparable, making later novelty claims meaningless.

---

## Experiment 2 — Trace collection

**Purpose**
Learn what memory really looks like across workloads.

**Collect from**
- browser
- IDE
- database
- media processing
- game
- LLM inference
- OS-heavy multitasking
- AGIF and Tasklet workloads

**Capture**
- page entropy
- repeat structures
- pointer density
- write frequency
- hot/cold regions
- line locality
- update patterns

**Deliverables**
- trace capture scripts
- normalized trace format
- corpus summary

**Pass gate**
- Pages can be described as families rather than treated as identical.

**Kill signals**
- Trace format is too weak to capture the phenomena needed for format selection.

---

## Experiment 3 — Page taxonomy

**Purpose**
Discover whether memory has repeatable species.

**Candidate families**
- zero-heavy
- delta-friendly
- repeated-structure
- sparse bitmap
- tokenizable text or code
- tensor-like numeric block
- pointer-rich
- incompressible noise

**Deliverables**
- `docs/page_taxonomy.md`
- classifier
- sample pages for each class

**Pass gate**
- Roughly 60–80% of pages in the corpora fall into recognizable classes.

**Kill signals**
- Most pages appear too heterogeneous for a small format family to be useful.

---

## Experiment 4 — Direct operators and fused decode+op

**Purpose**
Test whether “use while compressed” is possible in a narrow, defensible sense.

**Implement**
- equality compare
- range scan
- hash
- memset
- memcpy
- diff
- pattern search
- optional numeric reduction where suitable

**Deliverables**
- operator library
- per-format operator support matrix
- Tier A vs Tier B classification

**Pass gate**
- Some useful operations complete without full-page decompression, or via fused decode+op without full-page materialization.

**Kill signals**
- Direct operators almost always expand to RAW first and fused paths do not save traffic.

---

## Experiment 5 — TokenRAM v1

**Purpose**
Build the first original candidate family.

**Candidate per-page format set**
- RAW
- ZERO
- BDI
- RLE
- DICT_TILE
- BITPLANE
- STRUCT_TOKEN
- TENSOR_TILE
- PTR_TABLE
- RESIDUAL_BLOCK

**Per-page structure**
- small header
- format id
- bounded metadata
- line-lookup rules
- exception handling
- fallback to RAW

**Deliverables**
- `simulator/page_formats/tokenram_v1.py`
- design spec
- benchmark report

**Pass gate**
- Beats baselines on at least some workloads in capacity without collapsing on random access.

**Kill signals**
- Gains come only from unrealistic access assumptions or vanish under modest churn.

---

## Experiment 6 — Writes and updates

**Purpose**
Attack the hardest systems issue: mutation.

**Test**
- single-byte writes
- small-struct updates
- pointer mutation
- page splits
- metadata rewrite cost
- promotion/demotion RAW ↔ compressed

**Deliverables**
- write-path simulator
- write amplification metrics
- churn analysis

**Pass gate**
- Update cost is bounded and does not erase the gain.

**Kill signals**
- Normal updates cause catastrophic rewrite or promotion behavior.

---

## Experiment 7 — Model-assisted exact compression

**Purpose**
Use models without cheating on exactness.

**Try**
- predictor proposes expected bytes, fields, or structures
- store only exact residuals
- reconstruction remains bit-perfect
- reject the method if predictor cost is too high

**Deliverables**
- learned-exact prototype
- residual overhead analysis

**Pass gate**
- Beats non-learned methods on at least one real page family while staying exact.

**Kill signals**
- Predictor cost or residual size overwhelms the gain.

---

## Experiment 8 — Hardware cost sanity check

**Purpose**
Reject software-only fantasies that are obviously dead in a memory path.

**Estimate**
- decode steps
- metadata fetches
- line address computation
- write update cost
- SRAM overhead
- controller complexity
- likely latency path

**Deliverables**
- hardware plausibility memo

**Pass gate**
- Candidate is not obviously dead on timing or complexity grounds.

**Kill signals**
- Addressing or metadata handling appears poisonous for realistic implementation.

---

## Experiment 9 — Optional approximate branch

**Purpose**
Keep the radical branch alive without contaminating the exact branch.

**Rules**
- Only after Experiment 8
- Separate reports, folders, and conclusions
- No “RAM replacement” language

**Try**
- semantic-residual memory
- AGIF cell memorization of structures
- approximate reconstruction
- media / AI / analytics only

**Pass gate**
- Useful for special domains even if not suitable for exact RAM.

**Kill signals**
- Results are mixed into exact conclusions or framed as exact memory replacement.

---

## Experiment 10 — Selection and invention packaging

**Purpose**
Choose what is real.

At this point, select one of four outcomes:

1. No invention yet, but excellent falsification
2. Workload-specific breakthrough
3. General page-format breakthrough
4. Hybrid architecture:
   - RAW for hot/incompressible
   - TokenRAM for compressible exact pages
   - approximate memory only for opt-in domains

**Deliverables**
- final report
- diagrams
- candidate patent memo
- research-paper draft

**Pass gate**
- The chosen outcome is supported by benchmarked evidence and explicit failure analysis.
