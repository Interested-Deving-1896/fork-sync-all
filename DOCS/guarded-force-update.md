# Guarded Force-Update Planning

`scripts/force_update_plan.py` is an offline, read-only classifier for an exact source-ref to target-ref update. It consumes a captured comparison snapshot; it does not call GitHub/GitLab, read credentials, update refs, rebase, reset, delete branches, retarget PRs, merge, or propagate mirrors.

## Input and output

The input contract is `schema/force-update-plan.schema.json`. Supply exact repository identity, source and target refs/SHAs, the expected target SHA, merge-base SHA, provider capability and inventory completeness. The planner distinguishes:

- `already_current`: source and target SHAs match;
- `fast_forward`: target is an ancestor of source;
- `source_behind`: source is an ancestor of target; never move the target backwards;
- `diverged`: neither is an ancestor;
- `stale`, `blocked`, `unsupported`, `incomplete`, or `invalid`: fail closed;
- `rewrite_review_required`: a divergence candidate with checkpoint and authorization references, not permission to execute.

Example:

```sh
python3 scripts/force_update_plan.py --input captured-plan.json
```

## Authority and execution boundary

The planner is not a ref writer and cannot authorize itself. Any later write must be delegated to the existing provider/ref writer under #1011, use an exact expected-head/lease guard, respect branch protections and required reviews/checks, and be independently verified. History rewriting additionally requires a separately scoped authorization, verified checkpoint and recovery plan. GitHub and GitLab adapter semantics must be tested independently.

This is a reviewable planning foundation for #1321. It is not an operational force-update engine and does not register or bind a workflow. Canonical registration remains with #1168 and real executable bindings with #1175.
