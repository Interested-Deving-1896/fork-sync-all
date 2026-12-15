# Git Platform Sync dry-run containment

## Safety contract

`scripts/git-platform-sync.sh` requires `DRY_RUN` to be explicitly set to exactly `true` or `false`. Missing, empty, malformed, mixed-case, or otherwise unknown values exit non-zero before the platform adapter is sourced or initialized. The validation runs before provider coordinates or credentials are required, so a safe dry-run does not need provider tokens.

When `DRY_RUN=true`, the script exits successfully before adapter initialization, repository listing/existence checks, repository provisioning, remote cloning, ref discovery, or push preparation. This is intentionally a no-provider-interaction mode, not a simulated inventory preview. In particular, `FORCE` cannot override dry-run.

The Git Platform Sync workflow pins `DRY_RUN: 'true'` for every supported event route (schedule, workflow_run, and workflow_dispatch), and receives no provider credentials or quota API preflight call. The former manual dry-run toggle is removed so a dispatch input cannot silently select live mode. Changing this workflow to permit live operation requires a separate, scoped #1011 authorization and writer-boundary review.

## Offline regression coverage

`tests/test_git_platform_sync.py` includes fake-only subprocess tests that verify:

- dry-run exits without invoking any fake adapter function or git command;
- missing and malformed `DRY_RUN` values fail before adapter initialization;
- the positive `DRY_RUN=false` unit path uses only a fake adapter and fake git executable (no network);
- schedule, workflow_run, and manual workflow routes all pin the environment to `DRY_RUN=true`.

These tests do not authorize provider access, workflow dispatch, mirror propagation, merge, or production activation. The global #1011 gate remains default-deny.
