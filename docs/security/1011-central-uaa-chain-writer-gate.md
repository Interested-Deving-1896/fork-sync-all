# #1011 centralized UAA and chain writer gate

## Scope

This tranche adds one shared fail-closed writer-boundary gate and applies it to
three identified paths:

- UAA GitHub release creation: `uaa.github.releases.create`
- UAA organization/team permission mutation: `uaa.github.org.permissions`
- FSA full-chain flush workflow dispatch: `fsa.chain.flush.dispatch`

The two UAA scripts and the chain-flush adapter now stop at the shared gate.
The UAA writers do not read provider credentials. The chain-flush adapter loads
only the UAA response/gate helpers and avoids the platform adapter, so none of
the three paths initializes provider credentials, performs quota checks, calls
GitHub APIs, or dispatches workflows.

## Gate contract

- Missing `dry_run` defaults to `true` for JSON UAA requests and for the
  chain-flush adapter.
- Only JSON objects and an actual boolean `dry_run` value are accepted by
  the UAA JSON gate.
- Plan-only requests return a non-sensitive result with
  `live_execution: false`.
- Explicit `dry_run: false` is rejected with HTTP 403.
- Invalid values or malformed/non-object request bodies fail closed.
- No environment variable, request field, bearer token, or mutable file is
  accepted as proof of #1011 authorization.

## Important limitation

This is a containment layer, not the completed Global Authorization Gate.
There is deliberately no live authorization path yet: a separately reviewed
verifier for signed/immutable, one-time decisions bound to exact operation,
repository/organization, ref, and payload must be designed and integrated
before any of these writers can execute live. The gate does not establish that
other writer paths in FSA are covered.

## Explicit exclusions

No merge, approval, workflow dispatch/rerun, provider-side mutation, mirror
propagation, release creation, deployment, cancellation, credential/secret
operation, repository-settings change, or production activation is authorized
or performed by this branch. In particular, no live operation is enabled.

## Offline validation

```bash
python3 -m pytest tests/test_1011_central_writer_gate.py -q
bash -n fsa-api/uaa/lib/1011-writer-authorization.sh
bash -n fsa-api/uaa/adapters/github/create-release.sh
bash -n fsa-api/uaa/adapters/github/bulk-permissions.sh
bash -n fsa-api/core/adapters/chain/flush.sh
```

These tests establish source-level and local helper behavior only. They do not
prove HTTP backend route authentication, exercise a disposable VM, verify
provider-side controls, or replace exact-head hosted CI and independent review.
