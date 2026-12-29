# #1011 writer-containment reconstruction

This isolated branch reconstructs a narrow, source-based containment slice from the
current `main` revision. It does not modify or depend on the existing #1779 branch.

## Scope implemented

- FSA API codebase sync defaults to dry-run, rejects force, and rejects live sync
  before quota/provider operations until a verified immutable #1011 decision is
  enforced at the writer boundary.
- Generic workflow dispatch is plan-only by default. GitHub, GitLab, Gitea,
  Forgejo, and Codeberg dispatch paths are unreachable while the authorization
  contract is absent. Inputs must be valid JSON objects; output does not echo
  potentially sensitive input values.
- Deployment dispatch is plan-only by default and rejects live execution before
  quota/provider operations. Inputs must be valid JSON objects.
- Focused offline regression checks assert these source-level invariants.

## Explicitly not solved

This is not the complete Global Authorization Gate, nor proof that every workflow,
script, API route, credential, or provider writer in FSA is contained. It does not
implement signed/immutable authorization decisions, a complete call graph, GitLab
pagination, or end-to-end provider verification.

No live provider calls, workflow dispatches, pipeline triggers, cancellations,
repository writes, mirror propagation, settings/credential changes, releases,
deployments, merges, or approvals are performed or enabled by this change.

## Validation

Run:

```bash
python3 -m pytest tests/test_1011_adapter_writer_containment.py -q
bash -n fsa-api/core/adapters/codebase/sync.sh
bash -n fsa-api/core/adapters/workflows/run.sh
bash -n fsa-api/core/adapters/deployments/dispatch.sh
python3 -m ast tests/test_1011_adapter_writer_containment.py
```

These checks are source-level/offline evidence only. They do not substitute for
exact-head hosted CI, independent review, provider-side verification, or the
remaining #1011 graph audit.
