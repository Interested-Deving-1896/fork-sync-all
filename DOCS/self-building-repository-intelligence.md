# Self-Building + Repository Intelligence integration

**Status:** Phase 0 audit complete; Phase 1/2 offline contract prototype only. This is not a live self-build capability.

## Ownership and call graph

| Capability | Owner | Self-Building integration |
|---|---|---|
| Workspace search and normalized repository evidence | Repository Intelligence, #1137 | Read-only input provider; no catalog is duplicated here |
| Lifecycle orchestration | Self-Operation, #962 | Owns discover → plan → authorize → execute → verify → reconcile/report |
| Authorization | Global Authorization Gate, #1011 | Sole decision point; this planner cannot issue or imply approval |
| Repository identity and live observations | Live Repository Engine, #1126 | Supplies stable provider identity, exact revision, freshness and coverage |
| Immutable checkpoint service | Checkpoint Engine, #1126 | Receives verified evidence through its eventual contract; budget checkpoints are not substitutes |
| Preservation and consolidation | #1127 and existing merger #1044 | Own preservation lineage and Git-history consolidation |
| BDFS packaging | `fsa-api/core/adapters/bdfs/export.sh` | Existing packaging adapter; not a generic self-build orchestrator |
| Runner lifecycle | Existing FSA runner workflows and `scripts/flush-sentinel.sh` | Runner availability/keep-alive only; not authorization or source executor |
| NativeLink | Development-first | No production or mirror-chain activation in this phase |

## Phase 0 reuse and gap audit

The inspected `bdfs/export.sh` validates backend, compression and target boundaries, offers a dry-run plan, and can create DwarFS, BTRFS send-stream or OCI artifacts. Its `incus`, `ostree` and `bootc` branches explicitly fail because no verified single-file artifact contract exists. It does not implement workspace component discovery, dependency planning, pinned multi-repository inputs, isolated untrusted-source execution, independent artifact verification, or #962 journal integration.

The `bdfs-package.yml` workflow declares `contents: write`, runs real exports on `bdfs-native`, uploads artifacts and can upload release assets. It is therefore not a read-only audit workflow and is deliberately not dispatched by this work.

The `bdfs-dev-overlay.yml` workflow runs on the `bdfs-native` environment and uses privileged host/overlay behavior. Any future use needs a separately reviewed disposable-runner and mount-boundary contract.

The `scripts/flush-sentinel.sh` has two distinct operations: queue cancellation (which requires Actions write permission) and keep-alive polling. It is not a build executor, job sandbox, durable checkpoint store, or authorization engine. The existing `scripts/includes/agent-budget.sh` checkpoint helper reads budget state and admits/defer agent work; it is not the immutable repository-state Checkpoint Engine in #1126.

The inspected `ota-self-update.yml` is a source-update writer lifecycle (branch/commit/PR), not a build engine or bootstrap trust root. The inspected `build-selfhosted.yml` is a XanMod kernel build workflow, not the general FSA self-building engine.

## Offline contracts added

- `scripts/self_build_plan.py` consumes a normalized read-only discovery fixture and emits a deterministic plan.
- `schema/self-build-plan.schema.json` defines the versioned output shape.
- `tests/test_self_build_plan.py` tests deterministic ordering, stable digest, pinned immutable source revisions, identity completeness, coverage, freshness, license/provenance gates, dependency closure and cycles, and explicit non-executable flags.

The planner fails closed when discovery coverage is incomplete, repository identity is ambiguous, a commit SHA is not pinned, license policy is not explicitly approved or provenance is unknown/unverified, an observation is stale, or dependency closure is incomplete/cyclic. It never fetches a provider, invokes a runner, runs repository scripts, writes a ref, dispatches a workflow, authorizes a mutation, publishes, deploys or propagates a mirror.

## Offline fixture usage

```bash
python3 -m unittest tests.test_self_build_plan -v
python3 scripts/self_build_plan.py \
  --discovery tests/fixtures/self-build/discovery.json \
  --select core,cli \
  --target linux-x86_64
```

The fixture path above is an example for a future committed fixture; current tests construct their fixtures in memory. No live repository scan or build is performed.

## Remaining end-to-end work

1. Finalize and version #1137's actual query/result envelope; adapt this prototype to that authoritative schema rather than maintaining a parallel discovery model.
2. Map #962's concrete lifecycle journal and #1126's checkpoint APIs, then add a thin integration adapter. Do not write a second journal or checkpoint store.
3. Add reviewed build-recipe identities, dependency-lock digests, toolchain/container digests, target ABI, resource/network policy and expected artifact manifests to the plan.
4. Implement the fixture runner as a separately owned #962 execution adapter. It must execute only allowlisted, reviewed fixture recipes in an isolated environment and must be incapable of accessing write credentials.
5. Verify fixture artifacts independently (manifest, hashes, reproducibility comparison) and record evidence via #962/#1126.
6. Only after offline checks pass, consider a bounded read-only provider pilot under the exact configured #1137 scope. A live build remains a separate approval.

## Trust and safety invariants

- Discovery is evidence, never authority or enrollment.
- A plan is immutable and content-addressed, but it is not authorization.
- A changed source SHA, scope/coverage evidence, policy, toolchain, target or dependency lock invalidates the plan and requires regeneration.
- The initial bootstrap verifier must be independent of the self-built runtime.
- Untrusted repository code is never executed because it appeared in search results.
- Search and planning operate with read-only inputs; execution, repository writes, publication, deployment and mirror propagation are separate, explicitly authorized operations.
- No self-merge or automatic deployment is part of this capability.


## Schema validation and malformed-input hardening

The offline planner rejects malformed top-level documents, non-string dependency
and evidence references, duplicate references, malformed identity/revision
fields, and unsupported nested types with a stable `PlanError` rather than
leaking incidental Python `TypeError` or `AttributeError` exceptions.

The contract workflow validates the generated plan against
`schema/self-build-plan.schema.json` using the pinned JSON Schema validator.
This makes schema drift a CI failure instead of relying only on hand-written
assertions. The discovery schema remains an interim adapter contract until
Repository Intelligence (#1137) publishes its canonical normalized schema.
