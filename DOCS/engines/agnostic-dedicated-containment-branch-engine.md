# Agnostic Dedicated Containment Branch Engine

**Status:** proposed offline planning engine; not registered or activated  
**Version:** 0.1.0  
**Authorization owner:** #1011 Global Authorization Gate

## Purpose

Create deterministic, reviewable plans for narrowly scoped containment branches. The engine standardizes how FSA turns an incident or risky change into a dedicated branch and draft-PR work package while preserving protected refs and existing production restrictions.

The engine is a planner and evidence normalizer, not a Git client, branch creator, authorization authority, dispatch engine, or deployment controller.

## Responsibilities

1. Require a full base commit SHA and explicit base branch.
2. Require an authorization reference and a declared authorized decision as caller-supplied evidence. The engine records that reference but does not independently verify it; #1011 remains the sole authorization authority.
3. Bind the plan to a unique dedicated branch name, repository identity, explicit path allowlist, and reasoned per-path change list.
4. Reject unsafe paths, duplicate paths, unsupported change actions, malformed refs, and changes outside the allowlist.
5. Produce a deterministic SHA-256 plan digest from canonical JSON.
6. Emit explicit false capability flags for branch creation, commit creation, PR creation, provider access, merge, dispatch, cancellation, deployment, publishing, credential/settings writes, and mirror propagation.
7. Provide a machine-readable plan suitable for review and downstream validation.

## Offline interface

```sh
python3 scripts/agnostic_containment_branch_engine.py < request.json
```

The request contains repository/base identity, branch name, authorization reference and scope, allowed paths, and proposed changes. The engine emits a normalized plan with a stable digest. Invalid or incomplete requests return a rejected result and non-zero exit status.

## Lifecycle and ownership

```text
incident / finding
       |
       v
read-only evidence capture
       |
       v
#1011 scoped authorization decision
       |
       v
containment branch plan (this engine)
       |
       v
separate branch/commit/PR adapter with its own authorization recheck
       |
       v
draft PR + exact-head validation + independent review
       |
       v
separately authorized merge / production recovery, if ever approved
```

The engine may be composed by #962 as a planning/evidence stage after owner acceptance. It does not create a second policy registry or authorization decision point. Registration under #1168 and workflow binding under #1175 require their respective independent owner decisions.

## Safety invariants

- Default deny: absent or malformed authorization evidence rejects the plan.
- Authorization is external: `authorization_verified` is always false in this offline planner.
- Exact source: plans bind a full 40- or 64-character base object ID.
- Narrow changes: every change path must be in the explicit allowlist.
- No implicit operations: unsupported actions are rejected.
- No protected-ref mutation: branch and commit creation remain disabled in the plan output.
- No hidden activation: provider, merge, dispatch, cancellation, deployment, release, publish, credentials, settings, and mirror capabilities are false.
- Digest stability: canonical serialization makes identical normalized requests produce identical digests.
- Revalidation: any execution adapter must independently re-read the current base, verify the authorization record and path set, and enforce expected-old-object checks immediately before its own operation.

## Explicit non-capabilities

No network access, Git subprocess, repository write, branch creation, commit creation, PR creation, approval, merge, workflow dispatch/rerun/cancellation, provider mutation, mirror propagation, credential/settings change, release, deployment, publishing, or production activation.

## Validation

```sh
python3 -m unittest discover -s tests -p 'test_agnostic_containment_branch_engine.py'
```

Tests cover deterministic planning, path allowlists, traversal rejection, duplicate changes, authorization requirements, malformed refs, unsupported actions, and permanently disabled side-effect capabilities.
