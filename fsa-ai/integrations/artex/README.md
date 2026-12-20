# ARTEX integration boundary

## Decision

Integrate ARTEX as an **optional, externally maintained security-assessment capability**, not as the FSA-AI runtime, a trusted agent, or an automatically enabled scanner.

Sources:
- Upstream project: https://github.com/BaaRai/ARTEX
- Maintained downstream fork: https://github.com/Interested-Deving-1896/ARTEX

The upstream README describes ARTEX as a self-hosted, LLM-driven penetration-testing platform with planner/worker orchestration, tool execution, asset and exploration graphs, captured HTTP evidence, and scope/approval/budget controls. Its capabilities are security-sensitive and can perform real target interaction. FSA-AI therefore begins with metadata discovery, offline contract mapping, and imported-evidence validation only.

## Intended composition

- **Agnostic-Unified-AI-Agent-Framework** owns generic agent, tool, evidence, policy, and namespace contracts.
- **ARTEX** remains an independently owned assessment system and execution authority.
- **FSA-AI** provides an optional adapter descriptor and maps ARTEX task/finding/evidence metadata into FSA's capability and evidence model.
- **FSA** remains authoritative for its engine registry, runner lifecycle, repository/workflow operations, and Global Authorization Gate (#1011).
- **BDFS Blended Namespace** remains the mandatory namespace for framework-managed artifacts and imported evidence. ARTEX asset/exploration graph identifiers are preserved as external provenance, not treated as a replacement namespace.

## Initial adapter contract (offline only)

The first adapter should:
1. Discover and describe ARTEX installation/API capabilities without contacting a live instance.
2. Normalize task, scope declaration, asset, intent, finding, retest, and evidence metadata into versioned framework schemas.
3. Preserve source repository, source revision, ARTEX task/finding IDs, timestamps, evidence digests, and original evidence references.
4. Validate evidence integrity and declared scope metadata offline; report missing or unverifiable fields rather than upgrading trust.
5. Import reports/exports only as untrusted input, subject to size limits, schema validation, content-type checks, and quarantine.
6. Store accepted artifacts through BDFS logical namespace references; never infer a native mount where only a gateway is available.
7. Expose ARTEX as an optional capability that is disabled by default and cannot be selected as a live FSA runner/provider merely because it appears in a catalog.

## Explicit exclusions

No ARTEX server is contacted or launched. No scans, target discovery, browser sessions, proxying, HTTP replay, exploit checks, shell/Kali/Bash tools, worker containers, Docker socket access, egress proxy, credential use, LLM calls, retests, or other active security testing is enabled. No workflow dispatch, repository mutation, credential change, mirror propagation, merge, release, deployment, or production activation is performed.

Any future active assessment must be separately designed and authorized per target and operation. It must retain ARTEX's own scope/deny/approval/budget controls and also pass FSA #1011; neither system's approval substitutes for the other. Untrusted imported findings never authorize remediation or write actions.

## Source and license provenance

Both named repositories currently expose an AGPL-3.0 LICENSE file. The two license files have the same Git blob SHA in the inspected snapshots; that is not proof that their complete source trees or current branch heads are identical. The upstream and fork are recorded as distinct sources. Do not assume the fork is automatically authoritative or merge the two histories without a reviewed source-lineage decision.

This integration adds no ARTEX source code and does not vendor, link, modify, or redistribute ARTEX. Before any code-level incorporation, packaging, hosted deployment, or distribution, perform a file-level provenance and dependency review and determine AGPL-3.0 obligations for the proposed form of combination and conveyance. Preserve upstream notices and corresponding-source requirements where applicable; obtain legal review for ambiguous linking/derivative-work questions.

## Qualification status

reference-only / offline-contract-design. No immutable ARTEX commit is pinned yet. Pin only after inspecting both repository histories, selecting the intended source of truth, reviewing the exact commit and license notices, and recording an immutable SHA. No operational or security-effectiveness claim is made.
