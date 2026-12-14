# Pull-request event intake containment

## Scope

This change isolates the default-branch `pull_request` automation boundary.
The workflow records only event metadata and grants read-only repository,
pull-request, and issue permissions. It does not check out the pull-request
revision, execute repository scripts, invoke third-party actions, read secrets,
or perform provider writes.

## Trust boundary

All values originating in a pull-request event payload—including PR number,
author login, head/base refs, and SHAs—are untrusted event metadata. Logging
them is not proof of current provider state and does not authorize any later
operation. A future writer must independently fetch authoritative provider
state, bind the operation to the exact current revision and target, and obtain
the applicable operation-specific #1011 authorization before making a write.

The intake workflow is intentionally non-authorizing. It must not be used as
a source of approval, reviewer identity, merge readiness, or write permission.

## Legacy compatibility entrypoint

`scripts/pr-automation.sh` is retained only as a disabled compatibility
entrypoint. It performs no API calls, label changes, comments, reviewer
requests, or merge/auto-merge operations, even if credential-like environment
variables are present.

## Validation

The focused tests assert the workflow's event and permission boundary, absence
of checkout/actions/secrets, inert behavior of the compatibility entrypoint
with a fake `curl` executable, and shell syntax. These tests are not a
substitute for full workflow-schema validation, end-to-end provider tests, or
independent security review.
