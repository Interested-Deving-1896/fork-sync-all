# GitHub Commit Evidence Collector

This collector is the first provider adapter for the Commit Lifecycle Engine. It is read-only and uses only GitHub REST GET requests.

## Usage

Set `GITHUB_TOKEN` or `GH_TOKEN` (recommended to avoid anonymous rate limits), then run:

    python3 scripts/collect_github_commit_evidence.py \
      --repository Interested-Deving-1896/fork-sync-all \
      --commit-sha FULL_40_CHARACTER_SHA \
      --output observation.json

The resulting JSON follows `schema/commit-lifecycle-observation.schema.json` and can be passed to the offline aggregator:

    python3 scripts/commit_lifecycle_engine.py --input observation.json --expected-sha FULL_40_CHARACTER_SHA

Exit status is 0 only when collection is complete; collection/API failures return 2. The collector does not create commits, push branches, dispatch workflows, alter repository settings, or merge pull requests.

## Safety and completeness

- Requires a full 40-character SHA and `owner/name` repository.
- Fetches check runs and legacy commit statuses for that exact SHA.
- Follows GitHub's `Link` pagination and rejects links outside `api.github.com` or the requested repository path.
- Enforces a page limit and detects pagination loops.
- Verifies check-run `total_count` against collected records.
- Selects the latest legacy status per context by timestamp; malformed or conflicting timestamp evidence makes the collection incomplete.
- Records HTTP, transport, JSON, response-shape, and pagination failures instead of treating them as empty success.
- Uses only GET requests. Authentication is optional for public repositories and supplied only through environment variables.

## Limitations

This first adapter does not claim to collect every GitHub signal (for example, deployments, required-review state, merge queue state, or external CI not represented by check runs/commit statuses). The observation is limited to the two commit-scoped endpoints above. GitLab support and broader provenance evidence remain separate work.
