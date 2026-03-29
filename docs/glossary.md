# Glossary

## exact
Bit-perfect reconstruction of the original bytes.

## approximate
A representation that may not reconstruct the original bytes exactly.

## RAW
An uncompressed page representation used as baseline and fail-closed fallback.

## page family
A recurring type of page structure such as zero-heavy, delta-friendly, or pointer-rich.

## bounded metadata
Metadata whose worst-case size per page is explicitly capped.

## random-access-friendly
A property meaning the design explains how a byte range or line can be located without scanning or fully decompressing the page in the common case.

## update-tolerant
A property meaning normal writes have a bounded policy: local update, metadata rewrite, or controlled promotion to RAW.

## fail closed
When compression cannot be applied safely or cheaply, the system reverts to RAW instead of guessing.

## promotion
Transition from compressed representation to RAW.

## demotion
Transition from RAW to a compressed representation after re-evaluation.

## direct operator
An operation such as equality, hash, or range scan that can run on a compressed representation without full decompression.

## fused operator
An operator that combines partial decode with computation to avoid staging full RAW bytes.

## page taxonomy
A classification system for recurring page families observed in traces or corpora.

## TokenRAM
Working name for a candidate family of exact page formats selected per page from a small controlled set.

## residual
The exact information stored to correct a predictor or structured model back to the original bytes.

## learned exact compression
Compression where a model proposes structure or predictions, but exact residuals preserve bit-perfect reconstruction.

## metadata overhead
The storage cost of headers, indexes, dictionaries, exception tables, and related support structures.

## random access cost
The operational cost of locating and serving a byte range from a compressed page.

## write amplification
Extra bytes rewritten or structures touched because of an update.

## tail latency
High-percentile latency such as P95 or P99 rather than average latency.

## pointer-rich page
A page dominated by values that behave like addresses or structured references and may be difficult to compress safely.

## tensor-like numeric block
A page dominated by fixed-width numeric values with regular structure, such as activations or weights.

## repeated-structure page
A page containing recurring records, fields, or tokens that may support structured exact formats.

## incompressible noise
A page whose content resists useful compression under the tested schemes.
