# Workflow Dispatch Engine

The Workflow Dispatch Engine is the canonical policy boundary for exposing and
requesting workflow or pipeline executions across supported Git platforms.
"Workflow exposure" is its read-only catalog capability, not a second engine.

## Initial contract

The first implementation is a provider-neutral Python core in
`scripts/workflow_dispatch_engine.py`. It intentionally has no network client:
provider adapters are injected and implement:

- `list_workflows(repository)` — read-only workflow discovery.
- `dispatch(workflow, ref, inputs, request_id)` — one provider dispatch request.
- `get_run(repository, run_id)` — independent run-status lookup.

The engine owns normalized descriptors, input validation, repository/ref/provider
allowlists, explicit authorization, protected-workflow confirmation, request
fingerprints, duplicate-request protection, and secret redaction. Adapters own
provider-specific API details and must preserve provider-side permissions and
protected-environment controls.

## Safety and state semantics

- Catalog, inspect, and plan operations are read-only.
- Dispatch defaults to `dry_run=True`; a live dispatch requires
  `dry_run=False` and `authorized=True`.
- Protected workflows require the exact confirmation
  `DISPATCH <repository> <workflow_id> <ref>`.
- A provider response with `accepted=true` is not proof that a run completed.
  The engine reports `dispatch_accepted` or `run_correlated`; status is a
  separate read operation.
- An exception after a dispatch attempt is marked ambiguous and is never
  automatically retried. Callers must reconcile provider state first.
- Secret-like input and response fields are redacted from returned metadata.
- The initial default provider allowlist contains GitHub only. GitLab,
  Gitea/Forgejo, and Codeberg adapters require independent conformance work.
- No production dispatch is enabled by this core alone.

## Integration sequence

1. Implement and test the provider-neutral contract.
2. Add GitHub Actions discovery, dispatch, and run lookup adapter. The
   adapter paginates workflow discovery (bounded to 100 pages), uses PyYAML
   `safe_load` by default, and permits an injected loader for tests.
3. Add GitLab CI/CD and Gitea/Forgejo adapter conformance.
4. Route existing FSA API, docs, and deployment dispatch facades through the
   engine after behavioral parity tests.
5. Add API/CLI schemas, Dashboard catalog/status views, audit persistence, and
   disposable-target end-to-end tests.
6. Enable production callers only after exact-head CI and security review.

Scheduling, queues, retries/recovery, and orchestration remain separate
systems. They may call this engine, but they retain their own lifecycle policy.
