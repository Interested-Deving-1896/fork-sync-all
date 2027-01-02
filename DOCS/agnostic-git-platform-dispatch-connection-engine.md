# Agnostic Git-Platform Dispatch-Capable Connection Qualification

This is a subsystem of the canonical Workflow Dispatch Engine tracked by
[#1136](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1136),
not a second dispatcher, credential store, provider registry, scheduler, queue,
or authorization authority.

## What is implemented

`scripts/dispatch_connection_qualification.py` is an offline, deterministic
evaluator for supplied connection and capability evidence. It keeps these
questions separate:

1. Is the provider connection configured and its adapter available?
2. Is authentication established for a named principal, with non-secret
   credential provenance represented by a constrained opaque identifier?
3. Is the provider API reachable?
4. Are discovery, dispatch, and run-lookup permissions evidenced?
5. Does the caller/tool surface actually expose a dispatch operation?
6. Does this exact workflow support the requested dispatch event and have a
   verified input schema?
7. Is the requested branch/ref resolved to an exact Git object ID (40- or
   64-character hexadecimal SHA)?
8. If a protected environment is involved, are its provider-side controls
   evidenced?

Evidence is timestamped and freshness-bounded. Unknown, missing, stale, future,
or contradictory evidence cannot produce a qualified result. Credential-bearing
fields are rejected, and provenance values must be opaque identifiers rather
than arbitrary strings. This is input hygiene, not proof that supplied evidence
is authentic; a future provider adapter must obtain and verify the evidence.

## Critical separation of concerns

A `qualified` result means only that the supplied evidence describes a
dispatch-capable connection for the exact target and resolved Git object. The
evaluator always emits `execution_authorized=false` and
`dispatch_executed=false`.

- #1011 remains the sole operation-bound authorization authority.
- #1136 remains the sole dispatch contract and provider-adapter owner.
- #1175 remains the workflow-binding authority.
- #1168 remains the canonical engine/capability registry authority.
- Provider-side protections, required reviewers, branch protections and token
  scopes remain in force.
- A provider adapter's theoretical ability to dispatch does not establish that
  the connected ChatGPT/GitHub tool surface exposes a dispatch operation.

## Input and output

Input is one JSON object with schema version 1, exact provider/instance/repository/
workflow/ref identity, resolved Git object ID, observation and evaluation
timestamps, freshness policy, connection/authentication/endpoint evidence,
operation-specific permissions, caller-surface capability, and workflow-specific
dispatch evidence.

Run with:

```sh
python3 scripts/dispatch_connection_qualification.py evidence.json
cat evidence.json | python3 scripts/dispatch_connection_qualification.py
```

The command performs no network access and makes no provider calls. Invalid
inputs return exit code 2. A machine-readable report contains each check,
failed checks, evidence age, and the qualification outcome.

## Existing implementation inventory and gaps

The current FSA source contains overlapping provider-specific dispatch paths:
the general workflow adapter, docs dispatch, deployment dispatch, shared FSA
API helpers, and legacy scripts. GitHub Actions, GitLab CI/CD, Gitea/Forgejo and
Codeberg paths exist in source. The current generic workflow adapter is
plan-only and rejects live dispatch before the legacy provider POST branches;
those older branches remain in the file after an unconditional exit and are
not an enabled execution path through that adapter.

The read-only inventory also found that existing catalog/listing code reports
some workflow trigger metadata but does not yet provide one normalized,
revision-pinned schema across providers. Existing source-audit documentation
explicitly records that dispatch correlation and transport tests do not prove
#1011 authorization, and that the writer graph is not yet complete.

## Remaining work — not claimed complete

- Consolidate the existing API/CLI facades behind the #1136 canonical contract
  only after parity and reachability tests.
- Implement provider adapters that produce authenticated, revision-pinned
  evidence rather than trusting caller-supplied assertions.
- Add provider-specific discovery, input-schema, pagination, run-correlation and
  postcondition conformance suites.
- Integrate the trusted #1011 decision verifier at every final writer boundary;
  this evaluator is not that verifier.
- Bind the implementation through #1175 and register it through #1168 after
  their independent contract acceptance.
- Qualify live provider behavior only against an explicitly authorized
  disposable target and a genuinely dispatch-capable execution surface.
- Obtain independent review and exact-head hosted CI.

No live provider request, workflow dispatch, pipeline trigger, credential read,
provider mutation, settings change, mirror propagation, merge, or production
activation is part of this implementation.
