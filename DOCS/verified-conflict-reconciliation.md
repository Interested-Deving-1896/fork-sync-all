# Agnostic Verified Conflict-Aware Reconciliation Facility

**Status:** proposed facility extension; design/documentation only  
**Tracking:** issue #1794  
**Existing implementation:** Agnostic Branch Conflict Management Engine, merged through PR #1746  
**Authority:** Global Authorization Gate #1011 remains the sole authorization authority.

## Purpose

Extend FSA's existing Agnostic Branch Conflict Management Engine with a provider-neutral, verified local Git reconciliation facility. The existing engine classifies separately collected conflict evidence and produces human-review dispositions. This facility would add exact-object ancestry and merge-base analysis, isolated candidate-tree computation, invariant verification, and provenance.

This is not a second branch synchronizer, conflict classifier, branch rebuilder, provider writer, or authorization authority.

## Ownership boundaries

- **Branch Conflict Management (#1746):** classifies supplied conflict inventories and identifies human-review dispositions. It remains read-only.
- **Branch Synchronization (#983):** owns branch relationship and refresh planning.
- **ABRE / AFBRE (#1665 / #1514 / #1532):** own reconstruction planning and execution lifecycle; consume the reconciliation facility rather than duplicating Git merge logic.
- **Git reference management (#987) and branch topology (#902):** retain canonical reference and topology semantics.
- **Global Authorization Gate (#1011):** owns all mutation authorization.
- **Self-Operation lifecycle (#962):** owns discover → plan → authorize → execute → verify → reconcile/report.
- **Engine registry (#1168) and workflow binding (#1175):** remain the only registration and operational-binding authorities.

## Input contract

Every request must bind:
- repository identity and Git object format;
- exact base, source, and target commit object IDs;
- ref snapshots and expected-old object IDs;
- Git version, built-in strategy/options, controlled configuration, platform, and resource limits.

Mutable branch names alone, provider mergeability flags, ahead/behind counts, or incomplete conflict inventories are not sufficient inputs.

## Output contract

Emit a deterministic machine-readable report containing:
- ancestry and merge-base analysis, including multiple merge bases;
- classification: up-to-date, fast-forward candidate, divergent, unrelated, shallow/incomplete, unsupported, or invalid;
- exact input object IDs and toolchain/configuration fingerprints;
- candidate tree/object IDs only for a clean deterministic result;
- structured conflicts with paths, conflict classes, relevant stages/object IDs, and safe diagnostics;
- verification evidence, limitations, provenance, and a fail-closed verdict.

A conflict report is not a resolution. A human-reviewed resolution must be supplied as a separate, identifiable artifact and revalidated against the original pinned inputs.

## Execution and isolation requirements

The future implementation must:
1. Pin and validate every input object before analysis.
2. Use an isolated temporary repository/worktree or object database.
3. Pin the Git executable/version and built-in merge strategy.
4. Disable hooks, network access, credential helpers, external merge drivers, and untrusted filters; never execute repository-provided scripts.
5. Preserve and classify content, add/add, modify/delete, rename, mode, binary, symlink, submodule, and directory/file conflicts.
6. Never guess, drop, reorder, rewrite, or silently resolve conflicting changes.
7. Emit a candidate tree only if no unresolved conflict remains and all invariants pass.
8. Verify source, target, tag, and protected refs remain unchanged.
9. Produce content-addressed, redacted provenance that can be independently checked.

## Security and fail-closed behavior

Reject incomplete history, ambiguous merge bases, malformed repository identities or refs, missing/corrupt objects, unsupported object formats, configuration drift, resource-limit exhaustion, interrupted cleanup, path traversal, symlink/hardlink races, alternate object stores, replacement refs, and any mismatch between pinned and observed state.

Filesystem access must be race-resistant (descriptor-relative/no-follow operations where supported). Ref validation must follow Git-compatible rules or a deliberately narrower documented subset. Reject POSIX rooted paths, Windows drive-qualified and drive-relative paths, and UNC paths.

## Qualification

Required fixtures include fast-forward, up-to-date, clean divergent merge, multiple merge bases, unrelated histories, supported conflict classes, malformed/corrupt objects, shallow history, submodules, symlinks, executable-bit changes, path traversal, Windows drive paths, config injection, external merge drivers, interruption, and cleanup recovery.

Identical pinned inputs and configuration must produce identical verdicts, candidate tree IDs, and normalized provenance. Negative tests must prove that original/protected refs and repository state remain unchanged. Linux and supported Git versions require qualification in a verified disposable environment; Windows must be tested or explicitly declared unsupported.

## Integration and rollout

1. Define the threat model and immutable request/result schemas.
2. Add read-only ancestry and merge-base analysis.
3. Add isolated local candidate-tree computation with no provider adapter.
4. Add independent verification, provenance, and adversarial tests.
5. Integrate with the existing conflict classifier, ABRE, and Branch Synchronization.
6. Seek independent review, then propose canonical registration through #1168 and workflow binding through #1175.

Provider branch creation, ref updates, PR/MR publication, merges, workflow dispatch, mirror propagation, releases, deployments, credentials, and Full Chain Flush remain outside this facility and separately gated. No operational activation is implied by this proposal.
