# Agnostic Dependabot Engine — offline planner

## Status

This is an initial, **read-only offline planning component** for FSA issue #1577. It is not registered in the canonical engine manifest, has no operational workflow binding, and is not an enabled Dependabot service.

## Boundaries

- Consumes a pre-collected JSON inventory snapshot and optional JSON policy.
- Performs no network access, registry access, package-manager execution, source-code execution, Dependabot invocation, Git/provider API calls, branch writes, or pull-request creation.
- Does not implement or claim a forge-neutral Dependabot service. Dependabot is an upstream capability adapter to be evaluated separately for supported GitHub ecosystems.
- Does not duplicate the dependency graph or readiness authority in #1103, the security-alert inventory in `scripts/audit-dependency-risk.py`, or the infrastructure updater in `scripts/update-infra-deps.sh`.
- Does not register itself in #1168 or create workflow bindings under #1175. It has no dispatch or authorization authority; #1011 remains authoritative.

## Input contract

Inventory JSON:

```json
{
  "schema_version": 1,
  "provider": "github",
  "source_revision": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "dependencies": [
    {
      "id": "pypi:requests",
      "ecosystem": "pypi",
      "name": "requests",
      "current_version": "2.31.0",
      "latest_version": "2.31.1",
      "direct": true,
      "scope": "runtime",
      "observation_status": "ready",
      "security_advisories": []
    }
  ]
}
```

The provider is descriptive provenance only; it does not imply that the planner can query that provider. The source revision must be a full 40- or 64-character commit digest. Observation states are `ready`, `unsupported`, `inaccessible`, `stale`, `unknown`, and `not_applicable`. Unknown or incomplete observations fail closed.

Optional policy JSON:

```json
{
  "allow_ecosystems": ["pypi"],
  "ignore_ids": [],
  "max_routine_update": "patch",
  "allow_security_updates": true
}
```

Defaults are no ecosystem allowlist, no ignored IDs, patch-only routine updates, and security-remediation planning enabled. Security advisories are never collapsed into routine updates. A security plan requires an explicit fixed version; it is still only a proposal, not a writer action.

## Integration gap with #1103

The version-1 inventory above is a provisional planner input, **not** the canonical dependency-readiness contract. It currently lacks the full provenance-bearing dependency-edge model required by #1103, including exact requiring operation/workflow step, declaration or observation source, target platform/runtime, evidence level, confidence, and explicit required-versus-observed state. It also has no canonical dependency-edge identity or transitive-resolution graph.

The existing repository `dep-graph/` generator describes inter-repository `## Origins` relationships; it is not a substitute for #1103's element/dependency graph. Before production integration, this planner must consume #1103's accepted normalized dependency identities, edges, provenance, evidence, target and confidence fields without creating a second graph or readiness authority. Until then, its snapshot format is suitable only for isolated offline fixtures and planner tests.

## Version and support limitations

The initial planner accepts stable `MAJOR.MINOR.PATCH` versions only. It deliberately rejects opaque versions, prereleases, ranges, digest updates, git revisions, and ecosystems whose versions cannot be compared safely using this rule. Those inputs require a separately versioned comparator/capability contract rather than guesswork. Ecosystem allowlisting is policy, not proof of Dependabot support.

## Run locally

```sh
python3 scripts/agnostic_dependabot_engine.py --inventory inventory.json
python3 scripts/agnostic_dependabot_engine.py --inventory inventory.json --policy policy.json --output plan.json
```

The planner sorts dependency results and hashes canonical JSON to provide a deterministic `plan_sha256`. It emits explicit execution flags showing that Dependabot Core was not invoked and no provider mutation or PR creation occurred.

## Follow-up gates

1. Reconcile the inventory with #1103's accepted dependency identity/readiness contract.
2. Extend only the accepted #1168 manifest schema/path; do not create another registry.
3. Add a real, least-privilege workflow binding only through #1175 and the #1136 workflow catalog.
4. Evaluate pinned `dependabot-core` adapter execution separately, in isolation and with explicit ecosystem capability evidence.
5. Keep PR writers, live settings, schedules, security-update toggles, credentials, dispatch, merge, release, deployment, and mirror writes separately authorized under #1011.
