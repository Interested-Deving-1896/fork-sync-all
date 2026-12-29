# Vouch Onboard input containment and registry writer boundary

**Status:** source-containment changes are proposed on a dedicated branch. This proposal is not deployed; independent review and exact-head CI remain required.

## Existing containment

- The public `issues` trigger and issue-body parser are absent from the privileged onboarding workflow.
- Workflow-dispatch values are passed as environment data, not inserted into shell program text.
- Registry entry serialization uses `scripts/vouch_entry_builder.py` and `yaml.safe_dump`.
- Offline regression tests cover hostile values, schema validation, and public issue-trigger removal.

## Writer redesign proposed in this branch

- Manual dispatch requires an explicit `authorize_registry_change=true` input and the configured Tier 1 owner identity. Missing or false authorization fails closed.
- Scheduled scans default to read-only dry-run. Creating a scheduled proposal requires the explicit repository variable `VOUCH_REGISTRY_SCHEDULED_PROPOSALS=enabled`; no such setting was changed here.
- Even when explicitly enabled, scheduled changes are confined to a proposal branch and draft PR; they do not write to `main`.
- Registry and generated trust-file changes are committed only to a unique run-scoped proposal branch.
- The workflow opens a **draft PR** targeting `main`; it contains no direct push to `main`, force-push, auto-merge, or merge action.
- The workflow requests only the contents and pull-request permissions needed to publish the proposal branch and draft PR.
- Registry YAML is passed to Python through a temporary data file and parsed with `yaml.safe_load`; it is not interpolated into Python source.
- Existing credential names and values are not changed by this proposal.

## Explicit non-actions and remaining gates

- No workflow was dispatched or rerun while preparing this proposal.
- No live credential, repository setting, protected-branch rule, registry entry, default-branch ref, mirror, release, or deployment was changed.
- This branch does not activate the redesign while it remains unmerged.
- A draft PR is not approval to merge or activate the writer. Review under Global Authorization Gate #1011, exact-head validation, and normal protected-branch requirements remain mandatory.
- Public issue-form self-service intake remains paused.
- No review request, merge, deployment, or mirror propagation is authorized by this branch.

## Validation status

The regression tests in `tests/test_vouch_onboard_containment.py` were extended to assert the explicit authorization gate, draft-PR-only write path, absence of a direct-main push, and data-file YAML parsing. Local execution and hosted exact-head results must be reported separately; no result is inferred from the presence of these tests.
