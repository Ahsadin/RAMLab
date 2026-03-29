# Traces

Store trace captures and normalized trace artifacts here.

Normalized run convention:

```text
data/traces/<run_id>/
  manifest.json
  events.csv
  page_summaries.csv
  pages/
    <page_id>.bin
```

Current lightweight collection mode:
- real byte corpora from exported Browser and IDE directories
- modeled `alloc` / `read` / bounded `write` events
- 4096-byte pages with zero-padded final chunks

Record:
- source workload
- capture method
- page size
- sampling rules
- timestamp
