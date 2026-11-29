# FSA Shared Synchronization Control Plane

**Status:** architecture contract and acceptance plan. The current implementation remains read-only and plan-only; this document does not authorize live transport.

## Decision: five cooperating engines, one production orchestration mode

FSA should implement five distinct capabilities with one shared operation contract:

1. **Shared Synchronization Plan Engine** — the sole producer of a deterministic, immutable synchronization plan.
2. **Provenance Model Engine** — attaches verifiable origin, identity, custody, and decision evidence to every plan and result.
3. **Policy Layer Engine** — independently authorizes or denies each operation using repository/ref authority, direction, risk, approval, and environment gates.
4. **Verification Pipeline Engine** — proves preconditions and postconditions independently of the transport result.
5. **Cross-Platform Transport and Recovery Engine** — executes approved native Git transfers through provider adapters and manages checkpoints, retries, interruption recovery, and safe compensation.

**Production End-to-End Synchronization** is an orchestration profile and acceptance-test suite over these five engines, not a sixth engine and not a privileged bypass. It coordinates the stages and reports the final result; it cannot grant its own permissions.

The previously proposed **Cross-Platform Transport Engine** and **Cross-Platform Transport and Recovery Engine** should be one engine with separate transport and recovery subsystems. A second transport engine would duplicate ownership of ref mutation and create conflicting safety decisions.

## Control-plane flow

```text
Repository/Ref Authority Registry
             |
             v
Shared Synchronization Plan Engine
             |
             +----> Provenance Model Engine (evidence envelope)
             |
             v
Policy Layer Engine ---- deny / approval-required / authorize
             |
             v
Cross-Platform Transport and Recovery Engine
             |
             v
Verification Pipeline Engine
             |
             +----> success / partial / failed / manual-review
             |
             v
Append-only operation record + provenance evidence
```

The plan is the single source of intended changes. Policy evaluates that exact plan digest. Transport accepts only the authorized plan digest and a still-valid approval. Verification checks the resulting remote state against the plan and records evidence. Any change to the plan, refs, endpoints, credentials, or policy version invalidates the authorization and requires replanning.

## 1. Shared Synchronization Plan Engine

Responsibilities:

- Build one provider-neutral plan across all configured repositories and platforms.
- Record exact source/destination repository identities, direction, authority owner, ref namespaces, source and destination object IDs, expected-old values, object format, ancestry result, and operation ordering.
- Classify each ref as no-op, create, fast-forward, destination-ahead, divergent, unrelated, immutable-tag conflict, destination-only, unsupported, or incomplete.
- Include dependencies, capability requirements, risk classification, idempotency key, preconditions, expected postconditions, and rollback/compensation feasibility.
- Produce stable canonical serialization and a cryptographic plan digest.
- Keep planning read-only. Never infer permission from a plan status.

A plan is stale if any source or destination ref, repository identity, endpoint capability, policy version, or relevant approval changes after planning. Stale plans must be discarded and regenerated.

## 2. Provenance Model Engine

Every operation must carry a structured provenance envelope containing:

- operation, correlation, and idempotency identifiers;
- source and destination platform, host, namespace, repository identity, and stable provider IDs where available;
- source commit/ref IDs, object format, history and inventory digests;
- authority declaration and direction;
- planner version, policy version, transport adapter/version, and verification version;
- actor/workflow identity and approval reference (never credential values);
- timestamps, checkpoint sequence, retry lineage, and parent operation when resumed;
- plan digest, executed refspecs, before/after ref snapshots, verification evidence references, and final disposition.

Provenance is append-only. Corrections create superseding records linked to the original; they do not rewrite history. Evidence must distinguish observed facts from inferred classifications. Missing evidence is `unknown`, never a successful verification. Secrets, tokens, credential-helper output, and private key material must never enter provenance.

## 3. Policy Layer Engine

Policy is a separate authorization boundary, not a configuration convenience.

Required decisions:

- Declare one authoritative owner per repository/ref namespace and allowed direction.
- Default GitHub `Interested-Deving-1896/fork-sync-all` as canonical for FSA-owned implementation and policy. GitLab-originated changes remain candidate-only unless explicitly designated otherwise.
- Deny implicit bidirectional synchronization, ambiguous ownership, unknown endpoints, unsupported ref namespaces, stale plans, incomplete ancestry, missing approvals, and insufficient verification.
- Permit only explicitly scoped create/fast-forward operations by default.
- Deny non-fast-forward updates, ref deletion/pruning, tag replacement, history rewrite, and force push unless a separate policy and approval explicitly authorize the exact refs and expected-old IDs.
- Enforce least-privilege credential references, host allowlists, TLS and SSH host-key verification, protected environments, concurrency locks, rate limits, and operation budgets.
- Bind approval to the plan digest, exact refs, direction, destination, and expiry. An approval for one plan cannot authorize a changed plan.
- Keep dry-run enabled by default. A request to apply is not itself authorization.

Policy decisions must be machine-readable: `deny`, `manual_review`, `approval_required`, or `authorize`, with stable reason codes and policy version.

## 4. Verification Pipeline Engine

Verification must be independent of a successful API or Git command exit code.

Stages:

1. **Preflight:** endpoint identity, access, object format, capabilities, branch/tag namespace support, and destination state.
2. **History:** ref target identity, commit graph/ancestry, shallow boundaries, annotated-tag object and peeled target.
3. **Object integrity:** reachable object existence and type, tree/blob identity, pack integrity, and object-format consistency.
4. **Extended content:** Git LFS objects, submodule commits and availability, notes, signatures, replace refs, partial-clone/promisor state, and alternates where applicable.
5. **Transport receipt:** exact refspecs and before/after values, server response, lease result, and transferred object evidence.
6. **Post-transfer:** independently re-inventory source and destination and compare required parity dimensions.
7. **Chain-level:** verify every hop and ensure downstream state matches the same approved plan, not merely the immediately preceding hop.

Each dimension has explicit `verified`, `not_present`, `not_checked`, `unknown`, or `failed` state. Overall success requires all policy-required dimensions to be verified. Partial coverage must be reported as partial/manual review, never green.

## 5. Cross-Platform Transport and Recovery Engine

### Transport subsystem

- Use native Git transport for Git objects and refs; provider REST APIs are for metadata and orchestration, not substitutes for Git fetch/push.
- Support provider adapters for GitHub, GitLab, Gitea/Forgejo, Codeberg, and generic SSH/HTTPS remotes behind a common capability interface.
- Use explicit refspecs, isolated workspaces, protected credential references, TLS verification, SSH host-key verification, bounded retries, rate limits, and per-repository concurrency controls.
- Re-read remote refs immediately before mutation and enforce expected-old-SHA leases.
- Prefer atomic updates where supported; record when the server cannot provide atomic semantics.
- Never use `push --mirror`, implicit pruning, or force by default. Never put secrets in command arguments, URLs, logs, artifacts, or operation records.

### Recovery subsystem

- Persist checkpoints before and after each independently recoverable transfer unit.
- Resume only when the original plan digest, endpoint identities, policy version, approval, and expected-old refs remain valid.
- Make retries idempotent and bounded; use backoff for transient failures and stop on authorization, integrity, lease, or divergence failures.
- Distinguish safe retry, resume, manual reconciliation, and compensation.
- Prefer forward repair over destructive rollback. If a destination mutation has occurred, compensate only when the exact prior state is known, the destination has not changed since, policy permits it, and the operation has a fresh lease and approval.
- Never claim rollback when only a partial operation was observed. Record partial state and require manual review when safe compensation cannot be proven.

## Production E2E orchestration and acceptance

The production profile coordinates the five engines through a staged state machine:

`DISCOVERED -> PLANNED -> POLICY_APPROVED -> PREFLIGHT_VERIFIED -> TRANSFERRING -> POST_VERIFIED -> COMPLETE`

Terminal alternatives: `DENIED`, `CONFLICT`, `PARTIAL`, `FAILED`, `MANUAL_REVIEW`, `RECOVERY_REQUIRED`.

Production acceptance requires:

- disposable private repositories on each provider, with no production refs involved;
- branch create, fast-forward, equal history, identical-tree/different-history, divergent history, annotated/lightweight tags, destination-only refs, and shallow history cases;
- object, LFS, submodule, notes, signature, and unsupported-object-format coverage or explicit fail-closed outcomes;
- stale-lease race, interrupted transfer, retry, duplicate dispatch, partial multi-hop failure, and recovery/compensation injection;
- credential redaction and least-privilege tests;
- exact plan-digest binding for policy approval;
- independent post-transfer verification at every hop;
- proof of idempotent replay and no unintended ref deletion or rewriting;
- recorded evidence and a human-readable report for every case.

Only after this matrix passes should the existing mirror workflows be considered for migration. GitLab CI quota and account/runner restrictions must not be treated as passing checks. A missing or unexecuted check is not a pass.

## Current implementation boundary

The existing history/transport PR provides a local inventory, deterministic history/ref planner, dry-run transport argument preview, and local tests. It does not yet provide remote transport execution, full object-store verification, provider adapters, durable checkpoints, recovery execution, or disposable cross-provider E2E. The production profile remains disabled. This document defines the target contract; it does not claim those capabilities are implemented.
