# Literature Positioning Notes

This note keeps the repo honest about what prior work does and does not establish.

## Motivation layers

### zram / zswap
These are motivation for **effective-memory amplification** inside Linux.

- `zram` is a compressed RAM-backed block device.
- `zswap` is a compressed cache for swap pages.

They are useful evidence that compression in memory can relieve pressure and reduce swap I/O, but they are **not** evidence of native byte-addressable compressed main memory with ordinary load/store semantics.

## Main memory compression papers closest to the charter

### LCP
Linearly Compressed Pages is key evidence that **address computation becomes a core bottleneck** when compressed lines have variable sizes. Its fixed compressed-line size within a page is directly relevant to the repo’s focus on deterministic line lookup.

### Compresso
Compresso is key evidence that **extra accesses and data movement** are first-order costs in compressed main memory. It is relevant because it treats movement cost and layout choice as part of the feasibility story, not an afterthought.

## Bottleneck evidence, not proof of replacement

### CRAM / PTMC
CRAM and PTMC are very relevant, but primarily as evidence that **metadata accesses and cheap line location** are critical. They strengthen the bottleneck argument. They are not, by themselves, proof of a future general compressed-RAM replacement architecture.

## Direct-operator evidence

### CompressDB
CompressDB is evidence that some compressed representations can support **direct processing without decompression** when the storage format and operator set are co-designed.

### ZipServ
ZipServ is evidence that a **fixed-length lossless format plus fused decompression+compute** can outperform naive staging for LLM inference. It supports the repo’s Tier B “fused decode+op” idea, not broad claims about arbitrary compressed main-memory execution.

## Baseline primitives

### BDI / FPC
BDI and FPC are good baseline primitives and important historical building blocks, but they are not the whole research thesis. In RAMLab they belong in the baseline and page-family toolbox.

### IBM MXT
IBM MXT is a useful historical anchor showing that real-time hardware memory compression and variable-sized placement were deployed concerns long before current work.

## Language discipline

Use these phrases:
- “partially operated on”
- “serviced through fused decode+op paths”
- “without universal full-page materialization”

Avoid these phrases unless separately justified:
- “executed from compressed RAM”
- “drop-in RAM replacement”
- “universal 2x RAM”
