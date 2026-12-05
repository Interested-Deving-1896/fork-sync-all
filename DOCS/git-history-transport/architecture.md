# FSA Git History Synchronization and Transport Architecture

**Status:** implementation baseline; local read-only inventory and planning only. Network transport and remote ref mutation remain disabled.

## Purpose

FSA should have two cooperating engines:

- **History-Level Synchronization Engine:** verifies Git object identity, commit ancestry, tags, refs, and history completeness.
- **Git Transport Operation Engine:** moves Git objects and refs between configured remotes using native Git transport, explicit refspecs, and concurrency-safe leases.

They remain separate engines sharing one operation contract. The history engine decides whether a proposed ref movement is safe; the transport engine moves objects only after policy authorizes it.

## Why both are needed

Matching checked-out files does not prove matching history. Two commits can contain identical trees but have different parents, authorship, signatures, timestamps, or merge topology. Matching branch tips also do not prove annotated-tag object identity, notes, LFS object availability, submodule history, or other ref parity.

The history engine reports independently:
1. Ref-name and ref-target parity.
2. Commit graph and parent-ancestry parity.
3. Reachable object availability and object-format compatibility.
4. Annotated-tag object and peeled-target identity.
5. Shallow-history boundaries and missing ancestors.
6. LFS, submodule, notes, signatures, replace refs, grafts, alternates, and partial-clone coverage. Unchecked coverage is unknown, never success.

## History-Level Synchronization Engine

- Inventory refs, object IDs/types, and peeled annotated-tag targets.
- Inventory reachable commit IDs and parent edges; compute deterministic graph digests.
- Classify equal, source-ahead/fast-forward, destination-ahead, divergent, unrelated, incomplete, and unsupported histories.
- Detect shallow repositories and refuse to claim complete ancestry when history is incomplete.
- Treat tags as immutable by default; distinguish annotated and lightweight tags.
- Report non-allowlisted ref namespaces without changing them.
- Record object format, repository identity, inventory digest, and provenance.
- Treat LFS, submodules, notes, signatures, replace refs, grafts, alternates, and promisor objects as explicit coverage dimensions.

## Git Transport Operation Engine

- Use native Git transport (Git CLI initially; libgit2 may be a later adapter). Forge REST file APIs are not Git transport.
- Provide remote discovery, fetch, push, refspec mapping, pack negotiation/transfer, tag handling, and post-transfer verification.
- Support GitHub, GitLab, Gitea, Forgejo, Codeberg, and generic SSH/HTTPS remotes through provider-neutral descriptors.
- Enforce host allowlists, TLS verification, SSH host-key verification, timeouts, bounded retries, concurrency limits, and isolated temporary workspaces.
- Use protected credential references and credential-helper/askpass channels. Never put tokens in command arguments, URLs, logs, reports, or artifacts.
- Use explicit refspecs and per-ref expected-old-SHA leases. Prefer atomic push only when supported.
- Re-read target refs immediately before mutation and reject stale leases.
- Never use push --mirror, prune, or force by default. Deletion or non-fast-forward updates require a separately approved manifest and expected-old-SHA lease.
- Verify refs and ancestry after transfer. Successful transport alone is not proof of history parity.

## Shared contract

The versioned operation envelope is defined in schemas/git-sync-operation.schema.json. It binds operation/correlation/idempotency IDs; source and destination identities; authority and direction; exact refs/refspecs/SHAs/leases; object format and history digests; shallow/LFS/submodule coverage; capabilities; approvals and dry-run/apply gates; checkpoints; verification; and redacted provenance.

The schema is a contract, not permission to mutate. Runtime policy independently authorizes every operation.

## Authority and safety invariants

1. GitHub Interested-Deving-1896/fork-sync-all remains canonical for FSA-owned implementation and policy. GitLab observations are candidates unless explicitly approved.
2. No implicit bidirectional authority: every repository, ref namespace, and direction has a declared owner.
3. No history rewrite by default: no silent rebase, cherry-pick, squash, recreated commits, or tag replacement.
4. No destructive pruning: destination-only refs are retained and reported. Deletion needs a separate reviewed manifest.
5. No blind force: non-fast-forward changes need separate policy, expected-old-SHA lease, approval, and rollback.
6. Dry-run first: this initial implementation is read-only and plan-only.
7. Fail closed on uncertainty: shallow/incomplete history, unknown object format, unsupported refs, ambiguous mapping, or missing credentials produce manual review.
8. Credential hygiene: secrets are never emitted, committed, passed as command-line arguments, or stored in operation JSON.
9. Idempotency: unchanged repeated operations produce no ref updates or duplicate commits.
10. No stealth migration: existing mirror workflows remain unchanged until parity tests, rollback, and E2E evidence pass.

## Initial implementation boundary

The first slice includes local Git inventory, deterministic read-only history/ref planning, a Git transport argv-preview planner, strict plan-only policy gates, temporary-repository tests, and path-scoped CI. The current inventory verifies ref identities and the reachable commit-parent graph only; it explicitly marks blob/tree payloads, LFS, submodules, notes, and signatures as not checked. It does not claim complete object-store parity. The transport preview emits a dry-run push argv with an expected-old-SHA lease; it does not invoke Git. Because Git's lease option can permit a non-fast-forward update when actually executed, any future executor must independently revalidate ancestry and policy immediately before applying the operation. It does not fetch or push over a network, create remote refs, prune refs, change schedules, or reconcile production GitHub/GitLab refs. The transport preview is not an executor and must not be treated as approval to run the emitted command.

## Delivery stages

1. Read-only contracts, local inventory, planner, fixtures, and deterministic tests.
2. Remote capability discovery, endpoint validation, exact refspec plans, credential-helper integration (still dry-run).
3. Local disposable transport between temporary bare repositories, including tags, merges, divergence, stale leases, interruption, and idempotent replay.
4. Disposable cross-provider GitHub/GitLab E2E with private test repositories.
5. Controlled mirror-chain reconciliation with per-ref leases, approvals, and post-transfer verification.
6. Migrate existing workflows only after parity, failure-injection, observability, and rollback are proven.

## Acceptance criteria

- Equal trees with different commit histories are reported as different histories.
- Parent graphs and ancestry are checked independently of branch-tip equality.
- Source-ahead branches are distinguished from divergent/unrelated branches.
- Shallow history is never reported as fully verified.
- Destination-only refs and changed tags are never silently deleted or overwritten.
- Stale expected-old-SHA blocks an update.
- Repeated operations are idempotent.
- Disposable GitHub↔GitLab tests prove actual native transport and object/ref parity.
- No production mirror changes occur until the full matrix passes.
