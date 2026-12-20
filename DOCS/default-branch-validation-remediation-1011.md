# Default-branch validation remediation (#1011)

## Scope

This feature branch addresses the known validation findings without changing
`main` or enabling any automation. It is limited to source/configuration,
offline regression tests, and documentation.

## Changes

- Pin every external action in `.github/workflows/xnulinux-evidence-gate.yml`
  to a full 40-character commit SHA. The pinned commits correspond to the
  upstream `actions/checkout@v6`, `actions/setup-python@v6`, and
  `actions/upload-artifact@v4` tags at the time this branch was prepared.
- Register the four existing workflows previously omitted from
  `config/workflow-sync.yml` under `github_only`, preserving their
  GitHub-only status rather than inventing GitLab counterparts.
- Add standard-library offline regression tests for immutable action
  references, manifest coverage, and referenced workflow-file existence.

## Validation

Run from the repository root:

```sh
python3 -m unittest discover -s tests -p 'test_default_branch_validation_remediation.py' -v
python3 scripts/validate-workflow-guards.py
```

The regression tests make no network requests and do not access credentials.
The branch-only workflow `.github/workflows/default-branch-validation-remediation.yml`
runs those tests and the read-only validator on pushes to this feature branch
only. It uses read-only repository permissions and disables persisted checkout
credentials. No workflow is manually dispatched by this change.

Latest branch validation: all four regression tests passed, and
`validate-workflow-guards.py` reported all checks passed across 196 workflows,
19 paired jobs, 192 quota-cost entries, and 41 workflow_run triggers.

## Explicit non-actions

No workflow dispatch or activation, live writer execution, credentials,
default-branch changes, pull request creation, merge, mirror propagation,
release, deployment, or provider mutation is authorized or performed here.
