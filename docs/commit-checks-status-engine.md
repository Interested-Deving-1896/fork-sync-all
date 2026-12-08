# FSA GitHub Commit Checks Collector

This read-only adapter emits the UAAPI Commit Checks & Status Engine evidence
envelope for one repository and one full commit SHA.

## Run

```bash
export GH_TOKEN=... # or GITHUB_TOKEN; use a least-privilege read-only token
python3 scripts/commit_checks_github_collector.py \
  --repository Interested-Deving-1896/fork-sync-all \
  --commit-sha FULL_40_OR_64_CHARACTER_SHA \
  --policy config/commit-checks-policy.example.json \
  --output artifacts/commit-check-evidence.json

python3 -m unittest discover -s tests -p 'test_commit_checks_github_collector.py'
```

The policy file must explicitly provide `required_checks` and
`max_age_seconds`. Repository owners must define their own policy; this
example is deliberately illustrative and is not a production policy.

## Collection contract

- Reads GitHub Check Runs and legacy Commit Statuses for the exact commit.
- Follows sequential GitHub pagination links and validates origin/path/page.
- Verifies Check Runs `total_count` before marking that source complete.
- Preserves provider-native source, IDs, app, check suite, state/conclusion,
  timestamps, URL, and exact head SHA.
- Any inaccessible endpoint, malformed response, pagination gap, or count
  mismatch makes the whole observation incomplete. Empty results from a
  failed/partial request are never reported as no checks.
- Emits the versioned UAAPI evidence envelope; it does not duplicate the
  UAAPI classifier or decide whether a commit is green.

## Safety

The adapter is read-only. It does not create statuses/checks, dispatch or
rerun/cancel workflows, change branch protection, merge, deploy, or remediate.
Secrets are read from the process environment and are never included in the
output. GitLab collection and FSA registry/workflow binding remain separate
follow-up work.
