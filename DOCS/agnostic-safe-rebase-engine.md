# Agnostic Safe Rebase Operation Engine

Issue: #1678. Stable ID: agnostic-safe-rebase.

## Ownership

This is a read-only, provider-neutral planner for deciding whether a branch/PR head is a candidate for rebase onto its declared base. It is not a Git transport, provider writer, PR merger, authorization authority, or replacement for existing branch systems.

Reuse existing owners:
- #902/#903: branch topology and dependency evidence.
- #983: branch synchronization orchestration; rebase is a separately selected strategy, not the default merge-update plan.
- #987: normalized Git reference identity and guarded ref semantics.
- #930/#971: stacked-PR sequencing.
- #1011: sole Global Authorization Gate.
- #1168: sole canonical engine registry; registration remains pending until its manifest contract is accepted.
- #1237/#1240: operation identity, evidence journal and postcondition lifecycle.
- Existing provider/Git adapters: transport and mutation.

## Snapshot and CLI

The input contract is schemas/agnostic-safe-rebase-snapshot.schema.json. The CLI consumes a complete, revision-pinned JSON snapshot:

    python3 scripts/agnostic_safe_rebase.py --input snapshot.json --format json
    python3 scripts/agnostic_safe_rebase.py --input snapshot.json --format markdown

Each PR record includes exact base/head repository, ref and SHA identities; merge-base SHA; ancestry counts and consistency; ref existence; head protection and sharing; known branch consumers; signed-commit state; required-check and review state; provider rebase capability; stack descendants; and mergeability.

## Eligibility

A PR receives planned_review only when all evidence is affirmative: same-repository head and base; open and non-draft; head strictly behind base; exact merge-base and refs; unprotected, unshared head with no consumers; no signed commits; successful required checks; approved review; provider rebase capability; no stacked descendants in this initial implementation; and clean or conflict-free-behind mergeability.

Identical and head-ahead branches are no-ops. Diverged branches require manual conflict review. Missing, stale, incomplete, or unknown evidence blocks a candidate.

## Plan semantics

Plans bind exact expected base/head/merge-base SHAs and a policy revision. Reports carry a SHA-256 digest, commit-ID rewrite and CI invalidation consequences, and explicit authorization, fresh-read and expected-head-lease requirements.

planned_review means only that this planner's evidence criteria are met. It is not authorization to execute. This implementation has no writer, provider API, workflow dispatch, retry, PR update, merge, force-push, or mirror-propagation path. Every report records execution as none.

## Future writer requirements

Any future writer must obtain fresh #1011 authorization bound to repository, refs, old SHAs, operation, plan digest, actor/provider and expiry; re-read exact refs immediately before mutation; use an expected-old-head lease; never fall back to unconditional force; and independently verify the new head and ancestry. A lease mismatch or ambiguous result requires fresh reconciliation, not blind retry.

## Legacy path audit

The existing scripts/rebase-prs.sh and .github/workflows/rebase-prs.yml are legacy operational paths, not this planner. Source inspection found that the script delegates rebase mode to gh pr update-branch --rebase, can break pagination on a failed page without marking inventory incomplete, and counts a successful command/API response before independent head-SHA and ancestry read-back. Consolidation requires a separately reviewed change. This planner does not activate or dispatch that workflow.

## Lifecycle

This PR adds a read-only planner, schema, tests and documentation. It does not register the capability as operational because #1168 has not yet accepted a canonical manifest contract/path. Unit tests do not establish provider integration or live rebase capability.
