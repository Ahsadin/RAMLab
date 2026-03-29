# Bootstrap Benchmark Report

This report comes from the scaffold benchmark harness. It is a smoke-testable baseline, not a research conclusion.

- Page size: 4096 bytes
- Samples: 120 format-page evaluations

## Family x Format summary

| Family | Format | Avg Ratio | Avg Stored Bytes | Avg Metadata | Avg Access Cost | Verified |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| delta | RAW | 1.000 | 4096.0 | 0.0 | 1.0 | 1.000 |
| delta | RLE | 1.000 | 4093.2 | 8.0 | 255.0 | 1.000 |
| random | RAW | 1.000 | 4096.0 | 0.0 | 1.0 | 1.000 |
| repeated | RAW | 1.000 | 4096.0 | 0.0 | 1.0 | 1.000 |
| sparse | RAW | 1.000 | 4096.0 | 0.0 | 1.0 | 1.000 |
| sparse | RLE | 12.366 | 331.2 | 8.0 | 19.9 | 1.000 |
| zero | RAW | 1.000 | 4096.0 | 0.0 | 1.0 | 1.000 |
| zero | RLE | 97.524 | 42.0 | 8.0 | 2.0 | 1.000 |
| zero | ZERO | 512.000 | 8.0 | 8.0 | 1.0 | 1.000 |

## Notes

- ZERO only compresses all-zero pages in this scaffold.
- RLE is a conservative reference implementation for repeated-byte structure.
- More realistic baselines belong in Experiment 1.
