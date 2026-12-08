# FSA GitHub Commit Checks Collector

This read-only adapter emits the UAAPI Commit Checks & Status Engine evidence
envelope for exact commit SHAs.

## Collect one commit

```bash
export GH_TOKEN=... # or GITHUB_TOKEN; use a least-privilege read-only token
python3 scripts/commit_checks_github_collector.py \
  --repository Interested-Deving-1896/fork-sync-all \
  --commit-sha FULL_40_OR_64_CHARACTER_SHA \
  --policy config/commit-checks-policy.example.json \
  --output artifacts/commit-check-evidence.json
```

## Collect a recent branch-history window

```bash
python3 scripts/commit_checks_branch_history.py \
  --repository Interested-Deving-1896/fork-sync-all \
  --branch main --max-commits 25 \
  --policy config/commit-checks-policy.example.json \
  --output artifacts/main-commit-check-history.json
```

The history collector evaluates the latest 1-100 commits (25 by default).
Its `scope` field makes clear that the result is a bounded recent window,
not a claim that the entire lifetime of the branch was traversed. Every
commit's check evidence is collected against that exact full SHA.

The policy file must explicitly provide `required_checks` and
`max_age_seconds`. Repository owners must define their own policy; the
example is deliberately illustrative and is not a production policy.

## Collection contract

- Reads GitHub Check Runs and legacy Commit Statuses for each exact commit.
- Follows GitHub pagination links for Check Runs and Commit Statuses and
  validates same-origin, same-endpoint, sequential pages.
- Verifies Check Runs `total_count` and consistency across pages.
- Preserves provider-native source, IDs, app, check-suite identity,
  state/conclusion, timestamps, URLs, and exact head SHA.
- Any inaccessible endpoint, malformed response, pagination gap, or count
  mismatch makes the observation incomplete. Empty results from failed or
  partial collection are never reported as no checks.
- Emits the versioned UAAPI evidence envelope; it does not duplicate the
  UAAPI classifier or decide whether a commit is green.

## Safety

Read-only GitHub API access only. No status/check writes, workflow dispatch,
rerun/cancellation, branch-protection changes, merges, deployments, or
remediation. Secrets are read from the process environment and never written
to evidence. GitLab collection and FSA registry/workflow binding remain
separate follow-up work.
