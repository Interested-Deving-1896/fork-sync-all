# Deterministic submodule repair review plans

`scripts/plan-submodule-repairs.py` consumes the JSON artifact produced by
`scripts/audit-registered-consumers.py`. It performs no network calls and
does not clone, initialize, or fetch source repositories.

## Run

```sh
python3 scripts/plan-submodule-repairs.py \
  --inventory registered-consumer-inventory.json \
  --json-out submodule-repair-plan.json \
  --markdown-out submodule-repair-plan.md
```

The generator compares committed `.gitmodules` declarations with mode-160000
gitlinks. It reports declaration-without-gitlink and gitlink-without-declaration
as human-review suggestions. Inaccessible, incomplete, malformed, truncated,
or unsafe evidence is blocked rather than called clean.

## Evidence binding and determinism

Each repository record is bound to the exact inventory HEAD and tree SHA,
`.gitmodules` blob SHA, and observed gitlink paths/commit SHAs. The plan ID is
a SHA-256 digest over canonicalized source identity and generated suggestions;
generation time is not part of the digest. Re-running against identical evidence
therefore produces the same plan ID.

A gitlink does not encode its remote URL. The generator does not infer source
identity, desired pins, ownership, licenses, or whether a stale declaration
should be removed or a gitlink restored. It does not automatically classify
directories or resolve URL mismatches.

## Safety boundary

This is a review aid, not an executable mutation plan. Every suggestion has
`review_action: human_review_required` and `proposed_mutation: null`.
No authorization is granted. No repository writes, network access, source
execution, submodule initialization/fetch, pin changes, directory changes,
workflow dispatch, or mirror propagation occur.

Any future mutation adapter must revalidate the expected HEAD, tree,
`.gitmodules` blob and gitlink state, then pass through the shared
discover → plan → authorize → execute → verify → reconcile lifecycle.
Manual subtree writer-safety remediation remains a separate prerequisite.


## Legacy subtree writer status

The legacy `Manage Subtrees` workflow and `scripts/manage-subtrees.sh` are intentionally fail-closed. Only read-only `status` is enabled. All mutation commands are rejected until a separate reviewed implementation provides exact path allowlists, least-privilege credentials and permissions, immutable authorization-plan binding, expected-old-state checks, and post-write verification. Do not manually dispatch legacy mutation commands or restore write permissions as a workaround.
