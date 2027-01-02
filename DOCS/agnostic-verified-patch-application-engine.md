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


## Schema-bound request executor (pending qualification)

The request boundary is implemented in `scripts/avpae_request_executor.py`. It validates the complete request against the Draft 2020-12 request schema (and validates the returned result against the result schema), rejects unknown fields, binds the declared repository identity to the local `origin`, and checks the exact source HEAD commit, tree, and Git object format before admitting artifacts. Patch sequence numbers must be contiguous from zero; only digest- and byte-length-pinned unified diffs are currently accepted. Patch-byte, aggregate-byte, timeout, file-count, allowlist, denylist, and expected-tree constraints are enforced or fail closed.

For `apply_local`, the executor canonicalizes the complete operation excluding only the authorization envelope, computes SHA-256, checks the envelope digest and expiry, and requires an injected verifier for the existing #1011 authority. The verifier receives the exact envelope, operation digest, and operation context; it must return the literal boolean `True`. No verifier is bundled and no AVPAE-local authorization authority is created. A verifier must independently validate the decision ID, scope, subject, expiry, and policy against #1011's trusted decision source.

`inspect` validates request bindings and artifact digests without creating a workspace. `dry_run` deliberately returns `blocked`: a sequential applicability simulation that proves zero filesystem writes has not yet been qualified. Unsupported postconditions and patch formats are rejected. The result is schema-validated before it is returned.

This is a request/execution boundary slice, not full operational qualification. The injected #1011 adapter is an integration seam, not proof that a production verifier is connected. Denied-path and max-file checks currently gate the final result after application inside the isolated clone; they do not prevent transient changes inside that disposable clone. Process-tree cancellation, crash recovery, stronger hostile-same-user cleanup defenses, comprehensive collision/mode defenses, evidence-envelope serialization/tamper validation, independent review, and disposable-VM qualification remain outstanding. The executor must remain pending and must not be wired into hosted or provider-mutating workflows until those requirements are independently accepted.
