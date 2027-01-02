# Agnostic Verified Patch Application Engine (AVPAE)

## Purpose

AVPAE is FSA's reusable, provider-neutral **isolated patch application and verification primitive**. It admits digest-pinned patch artifacts, applies an explicitly ordered patch set only inside a disposable workspace rooted at an exact Git base, and verifies the resulting tree and declared postconditions.

AVPAE is not a patch planner, defect resolver, branch reconstruction planner, provider adapter, merge engine, or authorization authority.

## Ownership

| Component | Owns |
|---|---|
| Patching & Dry-Run Engine (#1280) | Change intake, deterministic plans, dry-run zero-write policy, patch lifecycle and orchestration |
| AVPAE (#1895) | Patch artifact admission, digest checks, isolated local application, resulting-tree/path/postcondition verification |
| AFBRE / ABRE (#1514, #1665) | Source-history reconstruction planning and umbrella architecture |
| AFBRE executor (#1532) | Reconstruction sequencing, disposable worktree lifecycle, constrained test orchestration and reconstruction provenance; consumes AVPAE |
| #1011 | Sole operation-bound authorization authority |
| #1168 / #1175 | Canonical engine registry / workflow-binding authority |
| #1248 | Operation identity, journal, checkpoint and evidence lifecycle |

AVPAE must not create parallel registries, journals, dispatchers, defect trackers, or authorization systems.

## Initial operating boundary

The initial implementation is local-workspace-only:

- No provider network calls or provider-side writes.
- No branch/ref updates, commits, pushes, PR/MR writes, workflow dispatch, merge, release, deployment, or mirror propagation.
- No execution of patch-provided hooks, filters, build scripts, or tests.
- No mutation of the source repository's refs, index, or working tree.
- No implicit authorization. Any future provider mutation belongs to its existing adapter and requires a fresh #1011 decision bound to exact inputs.

The only permitted mutation target is a newly created disposable workspace. It must be independently identified and ownership-marked. Dry-run is different: it must remain zero-write, including no temporary workspace creation unless a future contract proves that operation is non-mutating.

## Request and result contracts

- Request: `schemas/agnostic-verified-patch-application-request.schema.json`
- Result: `schemas/agnostic-verified-patch-application-result.schema.json`
- Evidence: `schemas/agnostic-verified-patch-application-evidence.schema.json`

The request pins the repository/workspace identity, base commit and tree, Git object format, ordered patch artifacts, SHA-256 artifact digests and byte lengths, allowed/denied paths, resource limits, operating mode and postconditions.

The result records each artifact's exact sequence and digest, outcome, resulting tree, changed paths, source-repository invariance, provider-mutation count, cleanup state and evidence completeness. A zero exit code from `git apply` is not sufficient for `applied_verified`. Local application now requires an exact expected result-tree object ID; omitting it is rejected before workspace creation, and a mismatch cannot produce verified success. The `apply_local` request schema correspondingly requires an `expected-tree-oid` postcondition.

The evidence contract records engine/toolchain identity, exact base, patch artifact provenance, applicability and postcondition results, source-repository invariant, and evidence completeness/limitations.

## Processing lifecycle

1. Validate schema and reject unknown fields.
2. Resolve canonical workspace identity and verify the workspace is disposable and ownership-marked.
3. Re-read the exact base commit/tree and reject any mismatch or drift.
4. Verify each patch artifact's byte length and SHA-256 digest before parsing.
5. Validate patch format, path normalization, path scope, modes, symlinks, gitlinks, collision rules and resource limits.
6. Perform a read-only applicability check. Dry-run ends here and reports zero mutations.
7. In local apply mode, apply the declared patch sequence in the isolated workspace only; stop at the first failure.
8. Compare pre/post tree identities and changed-path inventories; verify every declared postcondition and reject unexpected collateral changes.
9. Record complete or partial evidence, then perform bounded cleanup using the verified ownership marker.
10. Return an explicit outcome; never promote unknown, partial, stale or inaccessible evidence to success.

## Outcome semantics

- `applied_verified`: all admitted patches applied in order, all postconditions passed, source repository invariance was verified, cleanup is complete/not-required, and evidence is complete.
- `rejected`: malformed, unsupported, digest-invalid or out-of-scope input.
- `conflict`: applicability or application conflict; no later patch is attempted.
- `blocked`: preconditions, policy, resource limits or required evidence are unavailable.
- `partial`: some application work occurred but the full declared operation did not complete; never equivalent to success.
- `inconclusive`: evidence is insufficient to prove either successful application or a definitive rejection.

## Security and failure handling

- Treat patch artifacts and all embedded paths as untrusted data.
- Reject absolute paths, traversal, drive-qualified paths, symlink escapes, unsafe hardlink behavior, ambiguous modes, unsupported submodules/gitlinks, case-folding collisions and file/directory collisions unless a later reviewed contract explicitly supports them.
- Never fuzz, reorder, rewrite, drop, skip or auto-resolve a patch.
- Bound patch bytes, total bytes, file count, path count, runtime and cleanup scope.
- On conflict, timeout, cancellation, crash recovery uncertainty or failed cleanup, preserve the failure state and report the limitation.
- Never recursively delete a workspace until canonical path and ownership marker are both verified.
- Do not run untrusted hooks or arbitrary test/build commands as part of patch application. Test execution is a separate constrained responsibility.

## Dry-run invariant

Dry-run is a #1280 policy guarantee, not a label. It must perform zero filesystem and provider writes. Instrumented tests must prove zero writes on success, rejection, failure, timeout, cancellation and cleanup/error paths. If zero-write proof is unavailable, dry-run is failed or inconclusive.

## Qualification requirements

Offline fixtures must prove deterministic one-patch and ordered multi-patch behavior; digest and byte-length rejection; malformed/truncated input rejection; stale-base rejection; first-conflict stop; path/symlink/hardlink/collision defenses; unexpected-change detection; source repository invariance; cleanup safety; zero-write dry-run; evidence tamper detection; and absence of provider mutations.

The first implementation target is Linux with pinned Git versions. Other operating systems and Git versions require separate qualification evidence.

## Lifecycle and rollout

AVPAE remains **pending** until implementation, adversarial tests, independent review, and exact-revision evidence are accepted. A proposed #1168 registration is pending-only; workflow binding through #1175 is separate. Passing schema or documentation checks do not qualify execution, authorize provider writes, or activate the engine.

See [FSA issue #1895](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1895) for the implementation and acceptance plan.


## Implemented local execution slice (pending qualification)

The executable module now includes `apply_patch_sequence`, which creates a fresh temporary clone from a local source repository, checks out the exact requested base commit, admits each digest- and length-pinned artifact, and applies patches in declared order with Git's index-aware applicability check. It stops on the first failed patch, checks the resulting path inventory against the caller's allowlist, checks index/worktree agreement and the resulting tree ID against a mandatory exact expected-tree postcondition, fingerprints source HEAD/tree/status/refs before and after, and removes only its uniquely created temporary parent after validating its AVPAE ownership marker. Without the expected tree, the operation is rejected before creating a workspace.

The apply path now reads and hashes each artifact through one no-follow descriptor, retains those exact verified bytes, and writes them into a private engine-owned snapshot outside the cloned worktree. Git's applicability and application steps consume only that snapshot; the caller-controlled artifact pathname is not reopened after verification. An adversarial fixture replaces the source pathname immediately after descriptor open and asserts that the verified original bytes—not the replacement—are applied. This narrows the artifact-path TOCTOU window, but does not by itself establish a hostile multi-user filesystem or VM isolation boundary.\n\nThis is a first local execution slice, not proof of production isolation. It does not yet implement the complete request/result/evidence schema pipeline, robust process-tree cancellation, crash-recovery cleanup, all path/mode collision defenses, a fully instrumented zero-write dry-run, or verified disposable-VM qualification. The returned qualification field explicitly records that VM qualification is not established. Do not use this function as authorization for hosted execution or provider-side mutation.


## Request-to-executor authorization boundary (review pending)

The public `apply_patch_sequence` entrypoint now accepts the versioned request object, the local source repository, the artifact root, a separately supplied trusted repository identity, and an injected authorization verifier. Each `artifact_id` is interpreted as a safe relative path beneath the trusted artifact root; allow/deny entries use literal path-prefix semantics. It validates the request against the checked-in Draft 2020-12 JSON Schema before reaching the private low-level application primitive. The low-level primitive is now named `_apply_patch_sequence_unchecked` and is an internal implementation detail; production callers must use the public request-bound entrypoint.

For `apply_local`, the entrypoint:

1. Rejects unsupported modes, non-disposable/non-copy workspaces, repository-identity mismatch, stale base commit/tree, and Git object-format mismatch.
2. Requires contiguous zero-based patch ordering, safe artifact identifiers, digest and byte-length descriptors, and executor-bounded per-artifact/aggregate byte limits, a 256-artifact ceiling, and a per-command timeout ceiling.
3. Requires a non-empty allowlist and exactly one expected result-tree postcondition. Denied path prefixes and the max-files result bound are checked before a result can be returned as verified.
4. Computes SHA-256 over canonical JSON for the complete request excluding the authorization envelope. The authorization envelope's operation digest must match this exact digest.
5. Rejects expired or timezone-less decisions and requires an injected verifier. That verifier must resolve the decision through the existing #1011 authority and return the literal boolean `True` for the supplied decision and exact operation context. There is no default verifier, local allowlist, or permissive fallback.
6. Calls the isolated local executor only after all preceding checks and successful #1011 resolution. The returned result includes the decision ID and resolved operation digest.

The verifier is an integration seam, not a second authorization authority: AVPAE does not mint, infer, or approve decisions. Until a real #1011 adapter is injected and independently qualified, the public entrypoint fails closed. This change does not enable provider writes or any provider-side operation.

The current implementation supports only `apply_local`; `inspect` and zero-write `dry_run` remain rejected by this entrypoint until their distinct semantics and zero-write instrumentation are implemented. The `max_files` and deny-prefix checks are result gates on the disposable workspace, not proof that the OS-level work performed before cleanup was bounded by those values. Full pre-application path inventory, complete request postcondition enforcement, process cancellation/recovery, evidence serialization, hostile-filesystem defenses, and verified disposable-VM qualification remain open. This PR therefore closes the direct schema-bypass path for the public executor API but does not qualify AVPAE for hosted or privileged execution.


## Pre-application path-scope admission (pending review)

The local executor now admits and hashes the complete ordered patch set, asks Git to parse each patch into a NUL-delimited path inventory, and checks every path against the allowlist and denylist plus the aggregate `max_files` bound **before creating the disposable workspace**. The exact bytes admitted during preflight are retained and later snapshotted for application, avoiding a second read of caller-controlled artifact paths. Malformed or ambiguous Git path output fails closed. Rename/copy operations and file-mode transitions are rejected pending a reviewed old/new-path and mode contract. This is a local preflight improvement, not hostile-VM isolation or a production #1011 adapter.


## Deterministic evidence sealing (pending review)

The local AVPAE module now exposes seal_evidence_record and
verify_evidence_record for the existing v1 evidence schema. Sealing validates
the complete record, computes SHA-256 over canonical UTF-8 JSON with sorted
keys and compact separators (excluding only the digest field itself), returns
a detached copy, and validates the sealed record again. Verification recomputes
the digest and rejects missing, malformed, or mismatched seals. Offline tests
cover deterministic output, caller-input immutability, schema rejection, and
tamper detection.

This digest is an integrity checksum, NOT a digital signature, trusted
timestamp, attestation, or proof of producer identity. It does not replace
#1248's evidence lifecycle, authenticated evidence collection, independent
review, or disposable-VM qualification. Evidence remains untrusted until
source attribution and lifecycle integration are independently accepted.


### Process-tree timeout containment (pending qualification)

AVPAE's bounded subprocess helper now starts each command in a fresh POSIX
session. If the command exceeds its timeout, the engine sends SIGKILL to the
complete process group and reaps the direct child before returning a timeout
failure. The offline regression test starts a descendant that would write a
marker after the parent times out and proves that the descendant does not
survive. This narrows the process-leak risk for Linux/POSIX execution; it is
not a substitute for VM isolation, cgroup resource limits, crash recovery,
or independently verified cancellation under hostile workloads. The
non-POSIX fallback only kills the direct child and is explicitly not
qualified as process-tree containment.
