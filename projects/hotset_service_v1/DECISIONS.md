# Decisions

- 2026-03-28: start with a Docker-first read-mostly service instead of another replay-only demo because outsiders need something live and runnable.
- 2026-03-28: use `truth`, `raw`, and `ramlab` modes so every served response can be checked against an exact oracle.
- 2026-03-28: keep the first product slice on a public arXiv metadata dataset because it is explainable, exact, and naturally supports lookup/search/filter.
- 2026-03-28: use a monotonic resident hotset instead of an eviction-heavy cache in v1 so the budget failure point stays deterministic and easy to audit.
- 2026-03-28: keep all modes on the same 4 KiB logical block layout so the comparison stays apples-to-apples.
- 2026-03-29: keep `results/hotset_service_v1/mini/benchmarks/20260328T212250Z/` as the accepted public mini proof run and treat fresh timestamped benchmark folders as local reruns unless intentionally promoted.
- 2026-03-29: make the Docker requirement explicit in public instructions and keep `RUNNER=local` as the simple fallback verification path when Docker is unavailable.
