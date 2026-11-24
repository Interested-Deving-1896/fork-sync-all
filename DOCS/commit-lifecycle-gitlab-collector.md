# GitLab Commit Evidence Collector

This is the GitLab provider adapter for the provider-neutral Commit Lifecycle Engine. It performs read-only GitLab REST GET requests and emits the shared commit-lifecycle-observation v1.0 shape.

## Usage

Set GITLAB_TOKEN or GITLAB_ACCESS_TOKEN (recommended for private projects and rate limits), then run:

    python3 scripts/collect_gitlab_commit_evidence.py \
      --project group/subgroup/project \
      --commit-sha FULL_40_CHARACTER_SHA \
      --output observation.json

For a self-managed GitLab instance, set GITLAB_API_ROOT or pass --api-root, for example https://gitlab.example/api/v4. The API root must use HTTPS. The collector follows GitLab's X-Next-Page pagination header, and rejects pagination that leaves the configured host or exact project commit-status endpoint.

The output can be passed to the offline aggregator:

    python3 scripts/commit_lifecycle_engine.py --input observation.json --expected-sha FULL_40_CHARACTER_SHA

Exit status is 0 only when collection is complete; collection failures return 2.

## Evidence and limitations

- Queries commit statuses for the exact full SHA using the GitLab repository commit statuses endpoint.
- Requests all statuses and follows page numbers; detects loops and enforces a page cap.
- Selects the latest status per context by timestamp, not response order.
- Missing/malformed timestamps, malformed records, conflicting same-time states, API failures, and unexpected response shapes make the observation incomplete.
- GitLab commit statuses are represented as shared commit_statuses; check_runs is empty because this adapter does not pretend GitLab statuses are GitHub check runs.
- This adapter does not claim to collect every GitLab signal, such as merge-request approvals, pipeline metadata beyond commit statuses, deployments, protected-branch policy, or external CI not represented by commit statuses.

Only GET requests are issued. No commits, pushes, pipeline triggers, merge requests, settings, secrets, deployments, or downstream mirror writes are performed.
