# Operators

This directory holds operator helpers over compressed page formats.

Current exact-only probe:
- `word64.py` implements a minimal 64-bit operator feasibility path for `BASE_DELTA` and `FIXED_SIZE_LINE`
- Tier A: direct-on-compressed equality scan, inclusive range compare, and modular sum
- Tier B: fused decode+op for the same operator set
- selective direct-access helpers now cover:
  - `equality_scan_first_match`
  - `range_compare_count`
  - `point_read_word`
- selective exact update helpers now cover:
  - `point_write_word`
  - `point_increment_word`
  - `compare_and_swap_word`
- selective probes track total bytes touched, metadata bytes, decode work, and read latency proxies separately
- update probes also track write amplification and whether the case stays compressed, recompresses, or promotes to RAW
- the current Exp4 path now exercises actual fast-path updates inside `BASE_DELTA` and `FIXED_SIZE_LINE` page objects for supported 64-bit writes
- repeated-update probes measure whether a page stays compressed over short local and spread edit sequences or collapses to RAW
- RAW full-page materialization remains the ground-truth baseline
- the checked-in adversarial `mixed-irregular` corpus is used to record negative results without changing taxonomy

Planned operators:
- equality compare
- range scan
- hash
- memset
- memcpy
- diff
- pattern search
- selected numeric reductions
