# Trace Schema (Draft)

This draft schema is intentionally small and extendable.

## Event fields

- `timestamp`
- `workload`
- `page_id`
- `op` — read, write, alloc, free, promote, demote
- `offset`
- `length`
- `page_size`
- `bytes_changed`
- `is_hot`
- `region_tag`

## Page summary fields

- `page_id`
- `workload`
- `entropy`
- `zero_fraction`
- `byte_repeat_fraction`
- `word_delta_score`
- `pointer_density_estimate`
- `write_rate`
- `read_rate`
- `locality_score`
- `family_label` — `unclassified` at collection time, filled during taxonomy
- `sample_path`
- `sample_sha256`

## Normalized run bundle

Each normalized run should live under `data/traces/<run_id>/` and include:

- `manifest.json`
- `events.csv`
- `page_summaries.csv`
- `pages/<page_id>.bin`
