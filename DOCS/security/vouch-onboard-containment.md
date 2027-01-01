# Vouch Onboard input containment and registry writer boundary

**Status:** least-privilege writer separation is proposed on a dedicated branch. This proposal is not deployed; independent #1011 review and exact-head validation remain required.

## Existing containment

- The public `issues` trigger and issue-body parser are absent from the privileged onboarding workflow.
- Workflow-dispatch values are passed as environment data, not inserted into shell program text.
- Registry entry serialization uses `scripts/vouch_entry_builder.py` and `yaml.safe_dump`.
- Offline regression tests cover hostile values, schema validation, and public issue-trigger removal.

## Writer redesign proposed in this branch

- Manual dispatch requires an explicit `authorize_registry_change=true` input and the configured Tier 1 owner identity. Missing or false authorization fails closed.
- Scheduled scans default to read-only dry-run. Creating a scheduled proposal requires the explicit repository variable `VOUCH_REGISTRY_SCHEDULED_PROPOSALS=enabled`; no such setting was changed here.
- The planner job has `actions: read` and `contents: read` only; its ephemeral `GITHUB_TOKEN` is scoped to the planner step. The Actions read permission supports workflow inventory/discovery and grants no write capability. It receives no PAT, GitLab token, or write-capable credential.
- The planner uploads only the two proposed registry files as a short-lived artifact when changes exist.
- A separate publisher job runs only when the planner reports a proposal. It receives `contents: write` and `pull-requests: write`, and uses the ephemeral workflow `GITHUB_TOKEN` only to create a unique proposal branch and draft PR.
- No job writes directly to `main`; there is no force-push, auto-merge, or merge action.
- Registry YAML is passed to Python through a temporary data file and parsed with `yaml.safe_load`; it is not interpolated into Python source.
- Existing `SYNC_TOKEN` and `GITLAB_SYNC_TOKEN` secrets are no longer referenced by this workflow; their values are not changed.

## Explicit non-actions and remaining gates

- No workflow was dispatched or rerun while preparing this proposal.
- No live credential, repository setting, protected-branch rule, registry entry, default-branch ref, mirror, release, or deployment was changed.
- This branch does not activate the redesign while it remains unmerged.
- A draft PR is not approval to merge or activate the writer. Independent review under Global Authorization Gate #1011, exact-head validation, and normal protected-branch requirements remain mandatory.
- Public issue-form self-service intake remains paused.
- A scoped independent review request for this PR is authorized by the 2026-12-30 owner instruction; review approval, merge, deployment, and mirror propagation are not implied.

## Validation status

The regression tests assert the manual authorization gate, scheduled dry-run default, isolated least-privilege publisher, absence of long-lived sync-secret references, draft-PR-only publication, and data-file YAML parsing. Local execution and hosted exact-head results must be reported separately.
