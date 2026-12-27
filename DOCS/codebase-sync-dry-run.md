# Codebase Sync Dry-Run Boundary

## Invariant

For `POST /api/fsa/codebase/sync`, `dry_run=true` is an unconditional no-write/no-dispatch boundary. It takes precedence over every other request flag, including `force=true`.

The shell adapter checks this invariant before sourcing provider adapters, checking quotas, detecting the node/provider, selecting a workflow, or constructing a dispatch request. It returns a deterministic JSON result with `action: "dry_run"` and `would_dispatch: null`, then exits.

## Force semantics

`force=true` may select the force workflow only on a non-dry-run request. It cannot override, weaken, or bypass dry-run behavior.

| dry_run | force | Behavior |
|---|---|---|
| true | false | Return dry-run result; no adapter or dispatch |
| true | true | Return the same dry-run boundary; no adapter or dispatch |
| false | true | Continue through the existing force path, subject to its existing controls |
| false | false | Continue through the existing normal path, subject to its existing controls |

## Verification

`tests/test_codebase_sync_dry_run.py` executes the actual Bash adapter with both dry-run flag combinations. The tests require no GitHub/GitLab credentials, provider configuration, quota service, network, or live workflow. They also assert that the guard appears before adapter loading and quota checks.

This is a code-level safeguard. It does not authorize workflow dispatch, direct GitLab writes, mirror propagation, or any other live operation.
