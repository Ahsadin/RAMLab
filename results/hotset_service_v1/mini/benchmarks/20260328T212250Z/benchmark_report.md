# Hotset Service v1 benchmark (mini)

- runner: `local`
- image: `ramlab-hotset-service-v1:latest`
- record count: `12`
- commands: `commands.txt`

## crossover_trace
- budget bytes: `49152`
- raw served: `6`
- raw failure: `BUDGET_EXCEEDED` at `crossover-search-0006`
- ramlab served: `30`
- ramlab failure: `None` at `None`
- raw exact match: `True`
- ramlab exact match: `True`
- proof folder: `crossover_trace/`

## churn_trace
- budget bytes: `81920`
- raw served: `13`
- raw failure: `BUDGET_EXCEEDED` at `churn-search-a-0007`
- ramlab served: `22`
- ramlab failure: `None` at `None`
- raw exact match: `True`
- ramlab exact match: `True`
- proof folder: `churn_trace/`
