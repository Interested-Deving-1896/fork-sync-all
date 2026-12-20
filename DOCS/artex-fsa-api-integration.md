# ARTEX interoperability contract for FSA-API

Status: design contract / offline integration baseline. This document does not enable a connection or run a security assessment.

## Upstream and maintained fork

- Upstream: [BaaRai/ARTEX](https://github.com/BaaRai/ARTEX)
- Maintained fork: [Interested-Deving-1896/ARTEX](https://github.com/Interested-Deving-1896/ARTEX)
- Observed default-branch revision for both repositories: `2da648a86574281a769bf7016abb595cc202842f` (2026-12-19).
- Both repositories report SPDX license identifier `AGPL-3.0`.

The fork is currently byte-for-byte aligned at the Git commit level with upstream. Keep the upstream/fork relationship explicit in provenance and never imply that the fork contains independent patches until a divergence is observed. Pin integrations to an exact reviewed commit or release; do not follow a floating branch in a deployed environment.

## Responsibility split

ARTEX is an autonomous, multi-agent offensive-security application. It plans and executes security-testing tasks, uses external tools and network access, and stores target assets, task state, findings, and evidence. It is not a passive scanner library.

FSA-API remains the FSA control-plane API. The intended ARTEX integration is limited to consuming explicitly selected, sanitized assessment metadata after the required contracts and security reviews are accepted; no such runtime integration is currently available. BDFS is the intended owner of the canonical provider-neutral assessment evidence contract, provenance, qualification, and BUN mapping; UAAPI is the intended reusable ARTEX-specific transport/mapping adapter; FSA-API may consume only evidence conforming to an accepted BDFS contract. ARTEX remains responsible for its own task planner, workers, execution isolation, scope enforcement, approvals, budgets, and evidence capture.

FSA-API must not:
- embed or vendor ARTEX's autonomous execution engine;
- invoke ARTEX scans, create or retarget tasks, approve interceptions, or change ARTEX scope;
- expose Docker/socket, shell, worker, proxy, browser, or arbitrary tool execution through FSA routes;
- forward Git-platform credentials, FSA tokens, or unrelated secrets to ARTEX;
- treat ARTEX findings as authorization to change repositories, dispatch workflows, or remediate automatically.

## Initial integration surface

A future implementation tranche, if separately approved, is intended to be read-only and opt-in. These are target capabilities, not current functionality or authorization to establish a live connection:

1. Report integration configuration state without disclosing credentials.
2. Perform a bounded health/connectivity check against one explicitly configured ARTEX origin.
3. Import only a user-selected, schema-validated finding summary or report reference, mapped to the versioned BDFS evidence contract, with provenance (ARTEX origin, release/commit, task/report identifier, retrieval time, and evidence availability). Preserve source-reported values separately from BDFS qualification.
4. Preserve source severity and confidence as source-reported values; do not silently map them to FSA policy verdicts.
5. Mark missing, stale, malformed, unauthenticated, or unavailable data as unknown/degraded, never as clean.

Do not assume an endpoint, token format, API permission model, or stable report schema until it has been verified against the pinned ARTEX release. Do not scrape the UI or infer an API contract from internal database tables. The integration must fail closed when the remote contract is unknown.

## Security requirements

- Disabled by default behind a dedicated `artex_integration` feature toggle.
- Require explicit local operator configuration of a single HTTPS origin; reject URL userinfo, fragments, unexpected ports, and redirects to a different origin.
- Use a dedicated least-privilege ARTEX credential only if ARTEX documents/supports one. Never reuse `GH_TOKEN`, `SYNC_TOKEN`, `FSA_AUTH`, or UAAPI credentials.
- Apply TLS verification, strict connection/read timeouts, response-size limits, JSON content-type checks, and bounded pagination.
- Never accept an ARTEX-provided URL as a fetch destination. Resolve report identifiers only against the configured origin and an allowlisted path.
- Treat all remote fields, finding text, evidence, HTTP captures, and LLM-generated content as untrusted data. Escape output and prevent prompt/tool-output injection.
- Do not persist raw requests/responses, cookies, authorization headers, secrets, or full evidence blobs in FSA logs, support bundles, or Git issues.
- Keep imported evidence read-only and provenance-linked. Human review is required before any issue creation, workflow dispatch, repository write, or remediation action.
- Security assessments must remain confined to assets owned by the operator or covered by explicit written authorization. FSA must not broaden or infer ARTEX target scope.

## Test and acceptance gates

Before enabling an adapter, add offline fixtures for success, unauthorized, forbidden, timeout, TLS failure, redirect, oversized response, malformed JSON, unknown schema version, stale report, untrusted URL, and redaction. Tests must use a fake local HTTP server and synthetic findings only; they must never contact a real target or start ARTEX workers.

Acceptance requires:
- pinned upstream/fork provenance and license metadata;
- a documented and verified ARTEX API contract for the pinned release;
- read-only adapter and explicit default-off toggle;
- negative tests proving no task-start, scope-change, approval, shell, Docker, or arbitrary URL operation is reachable;
- independent security review before any runtime enablement.

## Licensing and provenance

ARTEX reports `AGPL-3.0`. Keep it as a separately maintained service and integrate through a documented protocol boundary rather than copying its source into FSA-API. Any future code reuse, distribution, or combined-work packaging requires a separate license review; this document is not a legal conclusion. Preserve upstream notices and exact SPDX metadata where applicable.


## Verified ARTEX MCP interface and revised implementation boundary (2026-12-19)

Inspection of the pinned ARTEX source identified `cmd/artex-mcp-server`, a supported MCP JSON-RPC 2.0 server over stdio. Its documentation lists eight read-only tools: `artex_health`, `artex_list_tasks`, `artex_get_task`, `artex_list_findings`, `artex_get_task_coverage`, `artex_get_task_frontier`, `artex_get_task_egress`, and `artex_get_task_report`. It also exposes `artex_create_task` and `artex_start_finding_retest`; these two operator-action tools are explicitly prohibited from the FSA integration surface. The MCP source marks the first group read-only and the latter two non-read-only. FSA-API and UAAPI must enforce a hard allowlist of the eight read-only names and deny unknown/future tools by default.

ARTEX configures this MCP server with `ARTEX_URL` and optional/recommended `ARTEX_TOKEN` (Bearer JWT). It refuses redirects, validates numeric task/finding IDs, caps JSON-RPC input at 1 MiB and HTTP response bodies at 512 KiB, and applies a 30-second HTTP timeout. The MCP server internally calls ARTEX HTTP API paths, but FSA-API must integrate through the documented MCP stdio boundary rather than inventing or independently depending on internal REST paths.

UAAPI's current adapter authoring guide is based on shell scripts and HTTP routes; no MCP client/runtime was found in its current repository tree. Accordingly, the present branch intentionally records the verified contract and does not pretend a runtime connector exists. The next implementation tranche requires a reviewed UAAPI MCP stdio client/bridge with explicit executable/version pinning, no inherited shell/Docker/browser/task workspace capabilities, bounded framing/deadlines/output, strict JSON-RPC validation, default-off configuration, and offline fake-server tests proving that task creation, finding retests, and unknown tools cannot be invoked. FSA-API must consume only the UAAPI read-only result and must not expose ARTEX process execution or credentials through FSA routes.

For non-loopback deployments, require HTTPS and a dedicated ARTEX credential; never pass tokens as command-line arguments or log them. Do not forward GitHub, GitLab, FSA, or UAAPI credentials. The upstream MCP server's own timeout/body limits do not replace client-side limits.

### BDFS evidence-contract verification

The inspected BDFS repository tree currently contains filesystem/Linux profile schemas and an LFS storage adapter, but no identifiable canonical security-assessment evidence schema or ARTEX-specific contract. BDFS remains the intended owner of provider-neutral assessment evidence, provenance, qualification, and BUN mapping, but the implementation must locate or establish and review that contract before UAAPI can claim BDFS conformance or FSA-API can call an imported result BDFS-qualified. Until then, preserve the ARTEX source provenance and mark qualification as pending/unknown.


## Current implementation status (2026-12-19)

UAAPI's corresponding feature branch now carries a default-off ARTEX policy manifest and CI test for the exact eight-tool read-only allowlist, the two prohibited operator-action tools, and the absence of registered ARTEX routes. This is policy metadata and containment only; there is still no executable MCP client or live ARTEX connection. FSA-API must therefore treat ARTEX integration as unavailable/deferred, not as a functioning provider.

The BDFS repository currently has no verified security-assessment evidence schema. FSA-API must not persist, publish, or label imported ARTEX data as BDFS-qualified until BDFS establishes and reviews that canonical contract and UAAPI implements a conforming mapper. The current work remains branch-only and requires independent review before any PR or runtime activation.


## BDFS draft evidence contract proposal (2026-12-19)

A separate BDFS branch now contains a draft provider-neutral schema proposal at `schemas/bdfs/security-assessment-evidence.schema.json`, version `0.1.0-draft`, with synthetic fixtures and a lightweight standard-library structural guard. It is explicitly a review proposal, not an accepted canonical contract, qualification policy, or BUN mapping. It does not authorize ingestion or runtime activation.

FSA-API must continue to treat ARTEX as unavailable/deferred. It must not consume or label data as BDFS-qualified based on the draft schema. Adoption requires BDFS maintainer approval, independent security review, full pinned JSON Schema validation in CI, and a reviewed UAAPI mapper/MCP client with synthetic-only tests. Even after schema adoption, records remain unqualified until the BDFS qualification process explicitly records an authorized reviewer, timestamp, and policy.


## UAAPI MCP process-boundary decision

UAAPI's current runtime is Bash-script/HTTP-route oriented and does not contain an established MCP client or subprocess-isolation layer. The UAAPI branch records a dedicated [ARTEX MCP client readiness decision](https://github.com/Interested-Deving-1896/unified-agnostic-api/blob/codex/artex-interoperability-contract-20261219/docs/artex-mcp-client-readiness.md), including the required isolated runtime, exact tool allowlist, process/resource bounds, and offline acceptance tests. Until those requirements and the BDFS contract are independently reviewed and accepted, FSA-API must not attempt to launch the ARTEX MCP server, call an invented REST endpoint, or expose an ARTEX route.
