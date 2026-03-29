# Changelog

## 2026-03-29
- tightened the public wording so the service claims stay trace- and budget-specific
- added an explicit `churn_trace` non-win case
- documented the accepted public mini proof run and separated fresh timestamped reruns from the intended release snapshot
- clarified that the Docker path requires Docker Desktop or another running Docker daemon and recorded the local-run fallback

## 2026-03-28
- created the `hotset_service_v1` project
- added dataset preparation, block packing, RAMLab block serialization, and trace generation
- added the `truth` / `raw` / `ramlab` service engines and HTTP service
- added benchmark harness, Docker packaging, Make targets, and tests
- fixed direct script execution from the repo root so the Make targets work without manual `PYTHONPATH`
- expanded benchmark outputs so each run saves proof files, response hashes, commands, and service logs
- fixed the Docker runner so the service binds to `0.0.0.0` inside the container and host port forwarding works
- fixed the Docker benchmark health check so startup-time connection resets are retried instead of aborting the run
