# Commit Incorporation & Consolidation Engine

The initial deterministic planner is implemented in \`scripts/commit_incorporation_planner.py\`. It accepts an immutable target snapshot and a normalized inventory of source changes. It produces a reviewable order and classifies already-incorporated patches, patch-equivalent duplicates, stale targets, unknown dependencies, cycles, unverified sources, and conservative path conflicts.

## Supported directions

- \`branch_stack\`
- \`repositories_to_monorepo\`
- \`monorepo_to_repositories\`

The planner is deliberately read-only. It does not fetch Git refs, calculate patch IDs, rewrite histories, create commits, cherry-pick, push, merge, create repositories, or propagate mirrors. The inventory producer must supply immutable commit identities, patch IDs, paths, dependencies, verification state, and the observed target SHA.

## Ownership and safety

- Merge strategy remains owned by #908 and \`scripts/merge_strategy_classifier.py\`.
- Existing monorepo writes remain owned by the existing consolidation workflow/script; this planner does not replace it.
- PR stack linkage and integration ordering remain with #971/#1029/#1049/#1050.
- Any future mutation must be delegated to its existing owner, separately authorized by #1011, and revalidated against the exact plan and target SHA.
- The output is a plan, not a dispatch, approval, merge, or proof of incorporation.

Run:

\`\`\`sh
python3 -m pytest -q tests/test_commit_incorporation_planner.py
\`\`\`

Canonical registration and workflow binding remain pending #1168/#1175.
