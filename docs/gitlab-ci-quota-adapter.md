# GitLab CI compute-minute adapter

The read-only operational report `scripts/ci-quota-audit.sh` emits two files:

- `ci-quota-usage.csv`: paginated per-project usage attribution.
- `ci-quota-usage.json`: one namespace-level quota snapshot containing the `ciMinutesUsage` total and the namespace shared-runner limit fields.

Run the audit with a GitLab token supplied through the environment (never as a command-line argument or committed value):

```sh
GITLAB_TOKEN=... ./scripts/ci-quota-audit.sh
```

Convert the JSON snapshot into the normalized PRQIME observation contract:

```sh
python3 scripts/adapters/gitlab_ci_quota_observation.py --input ci-quota-usage.json > observations.json
python3 scripts/platform-reliability-engine.py --input observations.json
```

The adapter emits exactly one `ci_compute_minutes` observation for the top-level namespace. It does not create per-project quota observations. Project usage rows are attribution data only; their sum is not substituted for the namespace usage total and the namespace limit is never copied onto each project.

If the namespace usage or either limit component is unavailable, the snapshot carries null values. The engine classifies that evidence as unknown/fail-closed rather than treating it as healthy. The adapter is offline and read-only: it makes no network calls and performs no provider, runner, pipeline, quota, credential, or settings mutations.

The GraphQL usage query remains a live-read operation performed only by the shell audit. This adapter and its tests use local snapshots and fixtures.
