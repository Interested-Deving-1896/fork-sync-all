# Agnostic Mirror-Chain Infrastructure Engine

## Purpose

The Agnostic Mirror-Chain Infrastructure Engine (AMCIE) defines, validates, and
eventually observes repository mirror topologies across Git providers and
organizations. It treats a mirror chain as a directed, policy-governed graph,
not as a collection of unrelated pairwise copy jobs.

This engine complements existing FSA synchronization and mirroring workflows.
It does not replace their transport, scheduling, or propagation responsibilities.

## Initial implementation boundary

This first slice is an offline, deterministic topology-contract validator. It:

- validates provider-neutral repository node identities and roles;
- validates directed parent-to-child propagation relationships;
- rejects duplicate identities, missing endpoints, self-edges, duplicate edges,
  cycles, disconnected nodes, and ambiguous canonical roots;
- records per-edge propagation modes and allowed ref patterns;
- emits a machine-readable validation result.

It does **not** call GitHub, GitLab, or other provider APIs; enumerate live
repositories; inspect branch protection or credentials; compare live refs or
objects; dispatch workflows; push, fetch, or modify repositories; or certify
that configured topology matches reality. A valid manifest means only that
the declared graph is internally coherent.

## Core model

### Nodes

Each node has a stable local ID and a provider-neutral coordinate:

- `platform`: github, gitlab, gitea, forgejo, or codeberg;
- `namespace`: organization, group, or owner namespace;
- `repository`: repository name;
- `role`: exactly one `canonical_source`, with remaining nodes classified
  as `mirror`.

A repository coordinate may appear only once. IDs are manifest-local and are
not provider IDs.

### Edges

An edge points from an upstream node to a downstream node. Its mode is:

- `push`: upstream changes are eligible to propagate downstream;
- `pull`: downstream is configured to fetch from the upstream node;
- `proposal_only`: differences may be surfaced as proposals, not applied.

The edge's direction describes the authority relationship, not an assertion
that a live sync has happened. `allowed_refs` is an explicit list of ref
patterns; a wildcard must be intentional. No default broadening is performed.

### Graph invariants

- Exactly one canonical source exists.
- Every other node is a mirror.
- Every edge endpoint exists and differs from the other endpoint.
- No duplicate node coordinate or edge exists.
- The graph is acyclic.
- Every node is reachable from the canonical source.
- Unknown fields and unknown enum values fail closed.

## Lifecycle

1. **Discover** candidate repositories using provider-specific read-only adapters.
2. **Normalize** provider identities into stable node coordinates.
3. **Declare** intended authority, topology, and edge policies.
4. **Validate** graph invariants and policy constraints offline.
5. **Observe** live repositories, refs, object identities, branch defaults,
   protection, and provider capabilities using least-privilege read access.
6. **Correlate** declared topology with observed state and label missing,
   stale, divergent, inaccessible, or contradictory evidence explicitly.
7. **Plan** bounded reconciliation actions without applying them.
8. **Propose** changes through reviewed branches and draft PRs/MRs.
9. **Verify** exact-head evidence after independently reviewed changes.

Missing, inaccessible, stale, or skipped evidence must never be reported as
verified. Configured state and observed state remain separate data classes.

## Safety and governance

- FSA #1011 remains the authoritative authorization gate.
- Default mode is offline/read-only; this validator has no provider client.
- No mirror propagation, branch/ref writes, workflow dispatch, settings changes,
  token operations, releases, deployments, or merges are implemented here.
- Provider credentials must not be embedded in manifests or reports.
- Future collectors must request only the read permissions needed for their
  evidence domains and report coverage gaps.
- Remediation must be proposed as bounded, reviewable changes. Independent
  review and existing branch/CI/security gates remain mandatory.
- The engine must not bypass or compete with the existing mirror workflows.
  Existing workflows remain the only propagation executors unless a separately
  reviewed architecture decision changes that ownership.

## Integration boundaries

- **FSA Layout / FSA-as-Vendor:** repository role and layout contracts.
- **Agnostic Machine-Verifiable Architecture & CI Hardening Engine:** CI,
  workflow, and architecture evidence; AMCIE supplies topology evidence.
- **Agnostic Assimilate & Incorporate Engine:** evaluates candidate repositories
  and integrations; AMCIE determines whether a repository is an admitted chain
  member.
- **Supply-chain threat engine:** contributes provenance and integrity findings.
- **GitHub/GitLab adapters:** future provider-specific observation only.

## Validation

Run:

```bash
python3 scripts/agnostic_mirror_chain_infrastructure.py
python3 -m pytest tests/test_agnostic_mirror_chain_infrastructure.py -q
```

The example manifest is deliberately illustrative and does not claim to be a
complete or live inventory of FSA's GitHub/GitLab mirror topology.
