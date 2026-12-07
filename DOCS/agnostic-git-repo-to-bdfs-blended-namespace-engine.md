# Agnostic Git Repository to BDFS Blended Namespace Engine

## Purpose

The engine defines a provider-neutral mapping from Git repository objects to the BtrFS+DwarFS blended namespace. It separates canonical Git branch refs from review objects and makes routing deterministic from a pinned provider snapshot.

## Routing contract

| Git object | BDFS pipeline | Representation |
|---|---|---|
| Every `refs/heads/*` ref, including `refs/heads/main` | DwarFS | Immutable branch content identified by the exact commit SHA |
| GitHub pull request | BtrFS | Isolated copy-on-write review workspace |
| GitLab merge request | BtrFS | Isolated copy-on-write review workspace |
| Other supported forge review object | BtrFS | Isolated copy-on-write review workspace |

**Important identity distinction:** a PR/MR source branch may also exist as a Git branch ref. These are two different objects. The branch ref continues to route to DwarFS. The PR/MR review object gets its own BtrFS workspace based on the pinned base and head SHAs. Review routing never reclassifies or mutates the source branch ref.

The BtrFS review workspace is an overlay/worktree, not a replacement for canonical branch content. The planner records the base/head relationship and derives a deterministic workspace identity from provider, provider-instance origin, repository identity, review identity, and both SHAs. This prevents same-numbered repositories/reviews on separate self-hosted forge instances from sharing a workspace identity.

## Lifecycle and promotion

Open, reopened, and draft review objects are planned as writable BtrFS review workspaces. Closed and merged review objects remain BtrFS-routed but are marked archive-only. A merged review requires an explicit verified merge state and merge commit SHA.

This engine does not merge. It does not infer a merge from a closed review, a moved branch, or a matching head SHA. After an independently observed and verified provider merge, a separate reconciliation step may represent the resulting branch head in DwarFS. That reconciliation is outside this offline engine.

## BDFS relationship

The BDFS repository describes a hybrid namespace combining BtrFS subvolumes/snapshots with DwarFS compressed images, including DwarFS-backed immutable image content and BtrFS copy-on-write snapshots/workspaces. This FSA engine currently maps Git identities to those conceptual pipelines; it does not implement or invoke BDFS storage operations.

## Offline implementation boundary

The Python module accepts a versioned snapshot and returns a deterministic routing plan. It has no provider client, network access, credential access, Git command execution, filesystem mount, BtrFS subvolume creation, DwarFS image generation, or storage writer.

The plan explicitly declares all provider, remote-fetch, Git-ref, mount, subvolume, image, and storage side effects false. It is a contract foundation, not a live router.

## Input binding

Every snapshot binds:
- provider, provider-instance identity (for example, the canonical forge origin), and repository identity;
- operation ID and immutable source revision;
- every branch ref and full commit SHA;
- every review object ID, state, base ref/SHA, and head ref/SHA;
- verified merge commit evidence when state is merged.

Unknown providers, missing provider-instance identity, mismatched provider identities, malformed Git branch refs/SHAs, duplicate identities, unsupported states, and incomplete merge evidence fail closed.

## Integration boundaries

- #1011 remains the global authorization authority.
- #1168 remains the sole FSA engine registry. This engine remains pending/unregistered until that issue resolves the canonical manifest path/schema.
- #1223 owns PR↔MR interoperability and loop prevention.
- #1237/#1248 own operation identity and evidence/verification contracts.
- #1240 owns mutation plans, execution, idempotency, partial failure, and compensation.
- #962 owns the broader operation lifecycle.
- #1059 owns preflight/postflight.
- #1326/#1352 remain relevant for writer-boundary enforcement assurance.

No second registry, authorization gate, mutation executor, scheduler, provider client, or evidence journal is introduced.

## Next phase

A later, separately authorized integration phase must audit BDFS's actual runtime/storage APIs and FSA provider snapshot producers, define a versioned adapter contract, and implement DwarFS/BtrFS writers behind #1011 authorization and #1240 execution. That phase must include exact-revision integration tests, negative bypass tests, independent postcondition verification, and failure/recovery tests. No live storage routing should be claimed until then.


## Provider-instance and ref validation hardening

Repository identity includes the forge instance/origin as well as provider type and repository ID. Workspace IDs include that instance identity, so self-hosted installations cannot collide merely because repository and review IDs happen to match. Branch refs are checked against Git ref-format constraints before planning; malformed names and whitespace-normalized refs are rejected rather than silently normalized.
