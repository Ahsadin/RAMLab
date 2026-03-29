# Hotset Service v1

## Goal
Build the first outsider-runnable live RAMLab product slice:
- one public arXiv metadata dataset
- one exact HTTP service
- three modes: `truth`, `raw`, `ramlab`
- same API, same trace, same internal memory budget comparison

## What this project shows on the tested service surface
- Under the same dataset, same API, same trace, and same budget, `ramlab` can serve more exact requests before budget failure than `raw` on the accepted `crossover_trace`.
- Every served `raw` and `ramlab` response must hash-match the `truth` run.
- Outsiders can reproduce the comparison with Docker when Docker Desktop or another Docker daemon is running.

## What this project does not prove
- It does not turn a computer into literal extra operating-system RAM.
- It does not prove universal workload wins.
- It does not prove kernel-, hypervisor-, or hardware-level memory integration.
- On `churn_trace`, the honest bar is only non-worse or better under the same cap. That trace is an explicit non-win case where RAMLab may help little.

## Prerequisites
- `python3`
- `make`
- for the Docker path: Docker Desktop on macOS or Windows, or Docker Engine with a running Docker daemon on Linux

## Fast outsider run
Use the checked-in `mini` tier for the shortest reproducible run.

1. Prepare the mini dataset and traces:
   ```bash
   make hotset-service-v1-prepare-mini
   ```
2. Build the Docker image:
   ```bash
   make hotset-service-v1-image
   ```
3. Run the benchmark with the default Docker runner:
   ```bash
   make hotset-service-v1-benchmark-mini
   ```
4. Open the newest proof folder under `results/hotset_service_v1/mini/benchmarks/` and read `benchmark_report.md` plus `commands.txt`.

If Docker Desktop is not installed, or if the Docker daemon is not running, the image build and Docker benchmark commands will fail.
The accepted public mini proof run checked into this repo is `results/hotset_service_v1/mini/benchmarks/20260328T212250Z/`.

## Benchmark tier
The `benchmark` tier fetches the public arXiv metadata snapshot during preparation.

```bash
make hotset-service-v1-prepare-benchmark
make hotset-service-v1-image
make hotset-service-v1-benchmark
```

## Service shape
- `GET /record/<id>`
- `POST /search`
- `POST /filter`
- `GET /stats`
- `GET /health`

## Modes
- `truth`: exact unbounded oracle for response hashes
- `raw`: exact uncompressed resident hotset under budget
- `ramlab`: exact RAMLab-backed resident hotset under budget

## Important design choice
This v1 service keeps a monotonic resident hotset for the benchmark run.
It does not hide budget pressure behind swap or spill behavior.
If the next request cannot be served exactly inside budget, the mode returns:
- HTTP `503`
- `{"error":"BUDGET_EXCEEDED","request_index":<int>}`

## Dataset tiers
- `mini`: checked-in test fixture for unit tests and fast local runs
- `benchmark`: public arXiv metadata snapshot fetched during preparation

## Trace shape
- `crossover_trace`: hot lookup-heavy trace where `raw` is expected to fail earlier and `ramlab` is expected to finish
- `churn_trace`: colder, wider trace where `ramlab` only needs to be non-worse or better under the same cap

## Budget accounting
Counted against the internal budget:
- resident record blocks
- resident token posting blocks
- resident category and year posting blocks
- engine metadata needed to address resident blocks
- response materialization bytes at the moment a response is finalized

Not counted against the internal budget:
- Python process baseline
- HTTP server baseline
- benchmark harness process
- immutable prepared files on disk

All three modes still run under the same Docker memory cap formula:
- `container cap = internal budget + shared headroom`

## Main commands
- `make hotset-service-v1-prepare-mini`
- `make hotset-service-v1-prepare-benchmark`
- `make hotset-service-v1-image`
- `make hotset-service-v1-benchmark-mini`
- `make hotset-service-v1-benchmark`

## Verification
- `python3 -m unittest tests/test_hotset_service_v1.py`
- `make lint`

## Output locations
- prepared datasets, traces, manifests, and benchmark reports:
  - `results/hotset_service_v1/`
- benchmark proof folders:
  - `results/hotset_service_v1/<tier>/benchmarks/<timestamp>/`
  - includes `commands.txt`, per-trace response hashes, and stdout/stderr logs for `truth`, `raw`, and `ramlab`
  - `results/hotset_service_v1/mini/benchmarks/20260328T212250Z/` is the accepted public mini proof run
  - fresh timestamped reruns are local-only unless they are intentionally promoted to canonical evidence
