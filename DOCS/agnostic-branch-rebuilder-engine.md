# Agnostic Branch Rebuilder Engine (ABRE)

## Purpose

The **Agnostic Branch Rebuilder Engine (ABRE)** is the FSA-level capability for planning, qualifying, and (only through separately authorized components) publishing a fresh branch that reconstructs the intended changes from an existing stale or divergent branch or PR/MR against a newly pinned authoritative base.

ABRE is an umbrella capability, not a second patch-replay implementation. It adopts the **Agnostic Fresh-Branch Reconstruction Engine (AFBRE)** as its initial reconstruction planner and preserves AFBRE's existing provider-neutral contract and compatibility.

- **Branch Synchronization Engine (#983)** evaluates and plans updates to an existing PR/MR branch.
- **ABRE / AFBRE** plans a separate reconstruction candidate on a new branch while preserving the original source branch.
- **Branch topology** supplies dependency context; it does not decide patch applicability.
- **Provider adapters** are optional publication boundaries, not part of offline planning.

## Lifecycle and capability boundaries

| Stage | Responsibility | Initial authority |
|---|---|---|
| Discover | Collect repository, source ref, source base/head, target ref/base, and available history evidence. | Read-only evidence only |
| Plan | Validate complete, pinned source history and produce deterministic oldest-first replay intent. | Existing AFBRE planner |
| Qualify | Determine patch applicability in an isolated local candidate and collect declared test evidence. | Future, separately reviewed local executor; tracked by #1532 |
| Publish | Create a distinct candidate branch from the exact target base and verify the resulting ref. | Future provider adapter; separately authorized |
| Review | Open or update a PR/MR for independent human review. | Separate capability and authorization |
| Integrate | Merge, release, deploy, or propagate mirrors. | Outside ABRE; separate authorization and owning workflows |

A stage may consume evidence from an earlier stage, but a later stage must not be inferred to have happened merely because an earlier stage succeeded. A planned replay is not proof of patch applicability, passing tests, branch publication, or integration.

## Core invariants

1. Pin repository identity, source ref, source base SHA, source head SHA, target ref, and target base SHA. Reject ambiguous or incomplete evidence.
2. Require a complete, ordered source commit inventory. The AFBRE planner blocks incomplete, discontinuous, duplicate, merge, and unsupported root-commit histories rather than guessing.
3. Preserve the original source branch and its history. Reconstruction produces a separate candidate; it is not a blind rebase or replacement.
4. Preserve deterministic oldest-first ordering and trace each planned change to its source commit and patch-artifact digest.
5. Stop qualification at the first applicability conflict. Never silently drop, rewrite, or invent a resolution for a source change.
6. Keep planning, local qualification, provider branch creation, PR/MR publication, merge, and mirror propagation as distinct capabilities.
7. Require the FSA Global Authorization Gate (#1011) for any operation that crosses from offline evidence/planning into a write or execution boundary. Missing or insufficient authorization means no operation.
8. Record provenance and exact resulting object IDs for any future separately authorized publication. A successful API response alone is not independent verification.

## Relationship to existing work

- **AFBRE planner PR #1514** is the initial implementation foundation. It is currently open and not marked as a draft; it remains unmerged and must be independently reviewed and accepted before being treated as part of the default branch.
- **Executor follow-up #1532** tracks the separately reviewed local qualification and provider-adapter work. This document does not implement or authorize that executor.
- **Branch Synchronization Engine #983** remains the owner of existing-branch synchronization decisions. ABRE must not duplicate or silently invoke that writer path.

The formal ABRE name does not rename or invalidate the AFBRE schema, CLI, input snapshots, or existing PR history. A future compatibility migration may add an ABRE-facing entry point while retaining the established AFBRE interface.

## Explicit exclusions

ABRE does not, by itself:

- overwrite, delete, force-push, or replace the source branch;
- update the target/base branch;
- guess or automatically resolve conflicts;
- execute untrusted repository hooks or source-provided commands;
- access secrets or credentials as part of planning;
- merge PRs/MRs, release, deploy, or activate production services;
- dispatch protected workflows or propagate mirrors.

No live provider writes, branch creation, patch application, merge, deployment, release, credential operation, or mirror propagation is performed by this documentation tranche.

## Acceptance sequence

1. Independently review and accept the AFBRE planner contract and exact-head tests.
2. Complete local-only executor design and qualification under #1532, with conflict-stop behavior and verifiable provenance.
3. Review provider-specific branch creation as a separate opt-in capability, including exact-base revalidation and read-back verification.
4. Bind each write-capable capability to its explicit authorization profile and independent review.
5. Keep PR/MR publication, merge, deployment, release, and mirror propagation separately gated.

Until these stages are completed, ABRE's delivered capability is the documented architecture plus the AFBRE read-only planner proposal—not an end-to-end branch-writing service.
