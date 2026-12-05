# FSA Backport Engine

**Status:** offline planning foundation only. No Git operations, provider reads,
branch writes, pull-request creation, or workflow execution are enabled.

The source audit of
[Interested-Deving-1896/backportbot](https://github.com/Interested-Deving-1896/backportbot)
is pinned to its observed `master` revision
`803d1e9ffef7570ab84e87cf8527d8d3564642f8`. The source declares
`AGPL-3.0-or-later` in `package.json` and includes a `COPYING` file. The
implementation is TypeScript and uses Octokit, `simple-git`, `p-queue`,
and Vitest. This FSA foundation is independently written; it does not copy
Backportbot source.

## Source behavior and integration findings

- Webhook handlers process `issue_comment.created` and `pull_request.closed`.
- The source hard-codes an allowed organization list and checks GitHub
  `author_association` values. Immediate requests require a stronger
  association than ordinary requests.
- It obtains GitHub App installation tokens, reads PR commits, filters merge
  commits, and attempts to infer landed commits for squash/rebase merges.
- A single-concurrency in-process queue serializes tasks.
- The backport path checks for an already-open backport PR, clones/caches a
  repository, creates a worktree from the target branch, cherry-picks commits,
  pushes a branch, creates a PR, requests reviewers, copies selected labels,
  assigns the original author, and compares source/target PR change counts.
- The current Git helper retries conflicts with the `ours` strategy, may skip
  commits that cannot be applied, and pushes the generated branch with
  `--force`. These are unsafe defaults for FSA and are deliberately not
  reproduced.
- The source's error-comment helper redacts some token patterns, but FSA must
  use its own shared redaction and evidence contracts.

## Offline planner

`scripts/backport-plan.py` consumes a captured JSON observation described by
`schema/backport-observation.schema.json` and emits a deterministic plan.
The input shape is strict: unexpected fields (including token/credential
fields), URL/credential-bearing repository identities, and missing parent
observations are rejected. It resolves requested commit prefixes only against the
source PR's observed non-merge commit set, excludes merge commits, checks an
explicit target-branch allowlist, binds the plan to the observed target head,
and distinguishes standard wait-for-merge from immediate policy mode.

The planner always emits `execution_enabled: false`,
`authorization_required: true`, `network_accessed: false`,
`force_push: false`, and
`conflict_policy: stop_and_require_manual_resolution`. It does not assess
patch applicability or perform a duplicate lookup; both remain explicit
preconditions for any future executor.

## Non-negotiable execution boundary

- A command, label, reaction, contributor association, or immediate marker is
  not FSA authorization.
- Any future executor must delegate to the existing global authorization gate
  and existing provider writer boundary for each mutation.
- Authorization must bind exact repository, source PR/commit set, target
  branch, and expected target head.
- Re-check source commit set and target head immediately before any future
  execution; stale observations block.
- Conflicts stop for manual resolution. No automatic `ours` strategy, silent
  skip, commit rewrite, or force-push.
- Idempotency and existing-PR checks must be independently verified before
  branch/PR creation.
- Keep source PR linkage, commit mapping, reviewer context, and provenance.
- No registration is implied until the canonical registry in FSA #1168
  establishes its authoritative schema and workflow bindings.

## Offline tests

Run:

```sh
python3 -m pytest -q tests/test_backport_plan.py

```

The tests cover full and selected commit requests, merge-commit exclusion,
merge gating, immediate-mode policy, contributor restrictions, closed
unmerged PRs, branch allowlists, traversal rejection, unknown selectors,
determinism, and malformed source commit IDs.
