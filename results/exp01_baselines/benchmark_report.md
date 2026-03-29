# Experiment 1 Baseline Benchmark Report

This report is baseline evidence for the discovery program. It is not a novelty claim or a RAM-replacement claim.

- Page size: 4096 bytes
- Families: delta, dictionary, line_delta, random, repeated, sparse, zero
- Samples: 336 format-page evaluations
- Read probe size: 64 bytes
- Write probes per page: 3

Compression, metadata, and random-read metrics are taken from the initial compressed state.
Write amplification and promotion metrics are taken after the same deterministic small-write probe sequence for every format.

## Overall format summary

| Format | Avg Ratio | Avg Stored Bytes | Avg Metadata Bytes | Avg Metadata Overhead | Avg Random Read | Avg Write Amp | Promotion Frequency | Verified |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BASE_DELTA | 3.770 | 2203.4 | 9.1 | 0.013 | 5.6 | 1357.7 | 0.429 | 1.000 |
| DICT_TILE | 10.856 | 1939.9 | 280.0 | 0.434 | 4.1 | 2408.6 | 0.286 | 1.000 |
| FIXED_SIZE_LINE | 3.465 | 2240.0 | 45.7 | 0.059 | 1.6 | 1906.3 | 0.429 | 1.000 |
| RAW | 1.000 | 4096.0 | 0.0 | 0.000 | 1.0 | 32.0 | 0.000 | 1.000 |
| RLE | 16.417 | 2978.5 | 3.3 | 0.031 | 35.6 | 1711.0 | 1.000 | 1.000 |
| ZERO | 74.000 | 3512.0 | 1.1 | 0.143 | 1.0 | 616.0 | 1.000 | 1.000 |

## Family x Format summary

| Family | Format | Avg Ratio | Avg Metadata Overhead | Avg Random Read | Avg Write Amp | Promotion Frequency | Verified |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| delta | BASE_DELTA | 3.938 | 0.015 | 9.0 | 3120.0 | 0.000 | 1.000 |
| delta | DICT_TILE | 1.098 | 0.277 | 9.0 | 11196.0 | 0.000 | 1.000 |
| delta | FIXED_SIZE_LINE | 3.710 | 0.072 | 2.0 | 3312.0 | 0.000 | 1.000 |
| delta | RAW | 1.000 | 0.000 | 1.0 | 32.0 | 0.000 | 1.000 |
| delta | RLE | 1.000 | 0.001 | 159.8 | 2587.0 | 1.000 | 1.000 |
| delta | ZERO | 1.000 | 0.000 | 1.0 | 32.0 | 1.000 | 1.000 |
| dictionary | BASE_DELTA | 1.000 | 0.000 | 1.0 | 32.0 | 1.000 | 1.000 |
| dictionary | DICT_TILE | 20.480 | 0.680 | 3.0 | 792.0 | 0.000 | 1.000 |
| dictionary | FIXED_SIZE_LINE | 1.000 | 0.000 | 1.0 | 32.0 | 1.000 | 1.000 |
| dictionary | RAW | 1.000 | 0.000 | 1.0 | 32.0 | 0.000 | 1.000 |
| dictionary | RLE | 1.000 | 0.000 | 1.0 | 32.0 | 1.000 | 1.000 |
| dictionary | ZERO | 1.000 | 0.000 | 1.0 | 32.0 | 1.000 | 1.000 |
| line_delta | BASE_DELTA | 3.938 | 0.015 | 9.0 | 3120.0 | 0.000 | 1.000 |
| line_delta | DICT_TILE | 1.000 | 0.000 | 1.0 | 32.0 | 1.000 | 1.000 |
| line_delta | FIXED_SIZE_LINE | 3.710 | 0.072 | 2.0 | 3312.0 | 0.000 | 1.000 |
| line_delta | RAW | 1.000 | 0.000 | 1.0 | 32.0 | 0.000 | 1.000 |
| line_delta | RLE | 1.000 | 0.001 | 64.5 | 1054.0 | 1.000 | 1.000 |
| line_delta | ZERO | 1.000 | 0.000 | 1.0 | 32.0 | 1.000 | 1.000 |
| random | BASE_DELTA | 1.000 | 0.000 | 1.0 | 32.0 | 1.000 | 1.000 |
| random | DICT_TILE | 1.000 | 0.000 | 1.0 | 32.0 | 1.000 | 1.000 |
| random | FIXED_SIZE_LINE | 1.000 | 0.000 | 1.0 | 32.0 | 1.000 | 1.000 |
| random | RAW | 1.000 | 0.000 | 1.0 | 32.0 | 0.000 | 1.000 |
| random | RLE | 1.000 | 0.000 | 1.0 | 32.0 | 1.000 | 1.000 |
| random | ZERO | 1.000 | 0.000 | 1.0 | 32.0 | 1.000 | 1.000 |
| repeated | BASE_DELTA | 7.758 | 0.030 | 9.0 | 1584.0 | 0.000 | 1.000 |
| repeated | DICT_TILE | 24.381 | 0.810 | 3.0 | 696.0 | 0.000 | 1.000 |
| repeated | FIXED_SIZE_LINE | 6.919 | 0.135 | 2.0 | 3312.0 | 0.000 | 1.000 |
| repeated | RAW | 1.000 | 0.000 | 1.0 | 32.0 | 0.000 | 1.000 |
| repeated | RLE | 1.000 | 0.000 | 1.0 | 32.0 | 1.000 | 1.000 |
| repeated | ZERO | 1.000 | 0.000 | 1.0 | 32.0 | 1.000 | 1.000 |
| sparse | BASE_DELTA | 1.000 | 0.000 | 1.0 | 32.0 | 1.000 | 1.000 |
| sparse | DICT_TILE | 3.651 | 0.464 | 9.0 | 3416.0 | 0.000 | 1.000 |
| sparse | FIXED_SIZE_LINE | 1.000 | 0.000 | 1.0 | 32.0 | 1.000 | 1.000 |
| sparse | RAW | 1.000 | 0.000 | 1.0 | 32.0 | 0.000 | 1.000 |
| sparse | RLE | 12.395 | 0.024 | 19.9 | 4120.0 | 1.000 | 1.000 |
| sparse | ZERO | 1.000 | 0.000 | 1.0 | 32.0 | 1.000 | 1.000 |
| zero | BASE_DELTA | 7.758 | 0.030 | 9.0 | 1584.0 | 0.000 | 1.000 |
| zero | DICT_TILE | 24.381 | 0.810 | 3.0 | 696.0 | 0.000 | 1.000 |
| zero | FIXED_SIZE_LINE | 6.919 | 0.135 | 2.0 | 3312.0 | 0.000 | 1.000 |
| zero | RAW | 1.000 | 0.000 | 1.0 | 32.0 | 0.000 | 1.000 |
| zero | RLE | 97.524 | 0.190 | 2.0 | 4120.0 | 1.000 | 1.000 |
| zero | ZERO | 512.000 | 1.000 | 1.0 | 4120.0 | 1.000 | 1.000 |

## Notes

- Every format is exact. If a page stops fitting the layout safely, it promotes to RAW.
- `RLE` remains a conservative baseline with write-time RAW promotion.
- `FIXED_SIZE_LINE` is a simple fixed-slot, line-local baseline, not a claim of a production LCP clone.
