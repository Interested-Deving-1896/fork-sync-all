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

FSA-API remains the FSA control-plane API. Its ARTEX integration is limited to discovering a configured ARTEX service and consuming explicitly selected, sanitized assessment metadata. BDFS owns the canonical provider-neutral assessment evidence contract, provenance, qualification, and BUN mapping; UAAPI supplies the reusable ARTEX-specific transport/mapping adapter; FSA-API consumes the BDFS-qualified evidence through those contracts. ARTEX remains responsible for its own task planner, workers, execution isolation, scope enforcement, approvals, budgets, and evidence capture.

FSA-API must not:
- embed or vendor ARTEX's autonomous execution engine;
- invoke ARTEX scans, create or retarget tasks, approve interceptions, or change ARTEX scope;
- expose Docker/socket, shell, worker, proxy, browser, or arbitrary tool execution through FSA routes;
- forward Git-platform credentials, FSA tokens, or unrelated secrets to ARTEX;
- treat ARTEX findings as authorization to change repositories, dispatch workflows, or remediate automatically.

## Initial integration surface

The first implementation tranche is read-only and opt-in:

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
