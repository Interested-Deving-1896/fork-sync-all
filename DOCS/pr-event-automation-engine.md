# PR-Event Automation — offline foundation

This slice implements a deterministic, offline event-envelope normalizer and
batch-local duplicate classifier for GitHub pull_request and pull_request_review.

## Contract

- A provider delivery ID is mandatory. Missing identity fails closed; timestamps
  and payload hashes are not substituted for delivery identity.
- Repository identity and pull-request number are required and validated.
- Known actions are classified as record_only; unknown actions are deferred.
- Event IDs bind provider, repository, event type, and delivery ID.
- Duplicate detection is limited to the supplied batch. It does not claim durable,
  cross-run replay protection; that requires a separately owned evidence store.
- Arrival order and timestamps do not establish causal ordering. Ordering is
  explicitly marked unverified.
- Output always states execution is unauthorized and no dispatch/provider write
  occurred.

## Explicit non-goals

No GitHub API calls, webhook server, event listener, durable journal, scheduler,
queue, workflow dispatcher, PR labels, reviewer requests, comments, approvals,
auto-merge, branch changes, or provider mutations. Dispatch remains owned by
FSA #1136 and requires a fresh #1011 decision at the final writer.

## Validation

Run: python -m pytest -q tests/test_pr_event_automation.py

The module uses only the Python standard library. Tests use pytest. This branch is
intentionally not opened as a PR and no hosted PR-event CI is triggered while the
existing write-capable PR Automation path remains uncontained.
