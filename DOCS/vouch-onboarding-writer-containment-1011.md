# Vouch onboarding writer containment — #1011

## Scope and branch

Dedicated offline-first branch: `fix/vouch-onboarding-writer-fail-closed-1011`.

This change contains the issue-triggered, scheduled, and manually dispatched onboarding writer in
`.github/workflows/vouch-onboard.yml` and its directly invoked
`scripts/vouch-onboard.sh` entrypoint. It is separate from the general writer-entrypoint and
PR-event containment work.

## Fail-closed contract

- The workflow's onboarding job is skipped unless the repository Actions variable
  `FSA_VOUCH_ONBOARDING_WRITES_ENABLED` is exactly `true`.
- The registry commit/push step has its own matching condition.
- The shell entrypoint independently defaults the same flag to `false` and exits before
  sourcing registry helpers, reading credentials, making network requests, writing registry
  data, posting issue comments, or closing issues.
- The workflow passes the variable into the script; no value is configured or enabled by
  this change.
- A dry-run input does not bypass the job-level authorization gate.

## Validation

Run the offline regression suite with:

```sh
python3 -m unittest tests/test_vouch_onboard_authorization_gate.py
```

Also run shell syntax validation:

```sh
bash -n scripts/vouch-onboard.sh
```

These are prescribed checks, not claims that hosted CI or live execution has been performed.
No live onboarding, registry mutation, issue mutation, credential access, workflow dispatch,
schedule/settings change, or production activation is part of this branch.

## Explicit exclusions

No default-branch writes, PR creation, merges, live workflow execution, onboarding submissions,
token/credential inspection or rotation, repository settings changes, schedule changes,
mirror propagation, releases, deployments, or production activation. Any future activation
requires a separate explicit authorization and controlled review of the complete execution path.

## Offline branch validation

The feature branch includes `.github/workflows/vouch-onboarding-offline-tests.yml`, which runs only on pushes to this dedicated branch. It uses read-only repository permissions, disables persisted checkout credentials, and runs the offline authorization tests, Bash syntax check, and YAML parsing for the onboarding workflows. It does not receive provider tokens, dispatch onboarding, or enable the onboarding writer flag.
