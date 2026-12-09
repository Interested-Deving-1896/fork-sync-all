# FSA Commit Checks Collectors

These read-only provider adapters emit the UAAPI Commit Checks & Status Engine
evidence envelope for exact full commit SHAs. They collect evidence; they do
not duplicate UAAPI's classifier or independently declare a commit green.

## GitHub: collect one commit

```bash
export GH_TOKEN=... # or GITHUB_TOKEN; use a least-privilege read-only token
python3 scripts/commit_checks_github_collector.py \
  --repository Interested-Deving-1896/fork-sync-all \
  --commit-sha FULL_40_OR_64_CHARACTER_SHA \
  --policy config/commit-checks-policy.example.json \
  --output artifacts/github-commit-check-evidence.json
```

## GitHub: collect a recent branch-history window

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

## GitLab: collect one commit

```bash
export GL_TOKEN=... # or GITLAB_TOKEN; use a least-privilege read_api token
python3 scripts/commit_checks_gitlab_collector.py \
  --project Interested-Deving-1896/fork-sync-all \
  --commit-sha FULL_40_OR_64_CHARACTER_SHA \
  --policy config/commit-checks-policy.example.json \
  --output artifacts/gitlab-commit-check-evidence.json
```

The GitLab adapter reads all commit statuses, pipelines filtered to the exact
SHA, and each matching pipeline's jobs including retried jobs. It preserves
provider-native status, pipeline, job, stage, runner, retry, timestamp and URL
metadata. It validates that pipeline and job evidence belongs to the requested
commit. The GitLab adapter currently targets gitlab.com; self-managed GitLab
instances are not yet configurable.

## Policy and evidence contract

The policy file must explicitly provide `required_checks` and
`max_age_seconds`. Repository owners must define their own policy; the
example is deliberately illustrative and is not a production policy.

- Both providers require an exact full 40- or 64-character commit SHA.
- Collectors follow pagination and reject unsafe or non-sequential page links.
- Inaccessible endpoints, malformed responses, pagination gaps, or commit
  identity mismatches make the observation incomplete.
- Empty results from failed or partial collection are never reported as
  `no_checks_reported`; only UAAPI classifies complete, fresh observations.
- GitHub Check Runs `total_count` is verified across pages.
- GitLab statuses request `all=true`; pipelines are SHA-filtered and jobs
  include retried attempts.
- Tokens are read from process environment variables and are never serialized
  into evidence.

## Safety and limitations

Read-only API access only. No status/check writes, workflow dispatch,
rerun/retry/cancellation, branch-protection changes, merges, deployments,
or remediation. Live authenticated collection is not part of pull-request
fixture CI. FSA registry and Full Pipeline binding remain governed by #1168
and #1175; this collector PR does not introduce a second registry or dispatcher.
