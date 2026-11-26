# Accessibility, Rendering and Visual Evidence Integration

FSA reuses the existing Accessibility Workflow group as orchestrator. It consumes
specialist capabilities rather than duplicating the Rendering Engine, Visual
Capture service, Git platform connector or status-check system.

## Ownership

| Capability | Owner | Responsibility |
|---|---|---|
| Policy and orchestration | Accessibility Workflow group | Select checks, apply severity policy and aggregate results |
| Source/static checks | Accessibility engines | README structure, CODEOWNERS, alt text, links, tables and source findings |
| Rendered semantics | Accessibility engines + Rendering Engine | DOM checks on supported rendered targets |
| Presentation profiles and fixtures | Rendering Engine (#1160) | Provider/client profiles, fixtures, comparisons and compatibility findings |
| Screenshot/recording acquisition | Visual Capture (#1174) | Permissioned adapters, media lifecycle, redaction, integrity and retention |
| Provider identity | Connector (#1149) | Provider and instance identity |
| Status aggregation | Existing status-check system | Map unified findings to existing status contracts |

## Pipeline

1. Discover changed content and configured presentation targets.
2. Run source/static checks (README, CODEOWNERS, metadata, links and structure).
3. Render supported fixtures and run axe-core/pa11y only where target DOM is available
   through a verified, security-approved browser runner.
4. Run keyboard/focus, zoom/reflow and assistive-technology checks only when runner
   capability is positively discovered; otherwise report unknown or skipped with reason.
5. Request a screenshot only for an explicitly selected checkpoint and verified,
   authorized capture backend. Bounded recording is a separate opt-in request.
6. Correlate findings with commit SHA, workflow run, target profile, fixture and test step.
7. Aggregate deterministic reports and use existing status checks. Visual diffs
   are diagnostic evidence, not substitutes for accessibility assertions.

## Evidence and safety

Findings distinguish static, rendered-DOM, visual, assistive-technology and human
observations. Automated scans do not establish complete WCAG conformance. Unknown
target or runner coverage is not a pass.

The machine-readable contract at
`config/accessibility/integration-contract.json` is read-only. Capture is disabled
by default; no hidden capture, permission bypass, public upload, unbounded recording
or silent baseline update is permitted. Live viewing requires explicit consent,
authenticated access, a visible indicator, expiry, revocation and audit events.

The existing `check-accessibility.yml` still has repository-write permissions and
a generated-artifact commit path. This first integration slice does not silently
change that legacy behavior. A separate least-privilege migration is required
before treating it as a strictly read-only audit workflow.

## Browser adapter readiness audit (2026-11-26)

The browser capability is owned upstream by
[`Interested-Deving-1896/unified-agnostic-api`](https://github.com/Interested-Deving-1896/unified-agnostic-api).
The FSA paths `fsa-api/uaa` and `vendor/unified-agnostic-api` currently contain
a limited snapshot, not the executable browser adapter scripts. The authoritative
upstream tree contains `adapters/browser/automate.sh`,
`adapters/browser/screenshot.sh` and `adapters/browser/scrape.sh`.

The current upstream implementation is **not approved for unattended FSA
accessibility rendering or evidence capture**:

- The scrape route is not marked authenticated and accepts arbitrary URLs.
- The screenshot route is authenticated, but the adapter does not enforce an
  origin allowlist, reject private/loopback/link-local/metadata destinations,
  or revalidate redirect destinations.
- The Chromium fallback uses `--no-sandbox`.
- Screenshot dimensions, wait time, output size and format are not bounded by
  an explicit adapter policy.
- The server defaults to binding `0.0.0.0`, while bearer-token authentication
  is optional.
- The automation adapter falls back to a dry-run plan when
  `tools/automate.js` is absent. Neither `tools/automate.js` nor
  `tools/screenshot.js` is present in the current upstream tree, so actual
  Puppeteer automation/screenshot execution is not demonstrated.
- The upstream server integration workflow does not exercise browser routes or
  their security boundaries.

These findings are tracked in
[UAA issue #6](https://github.com/Interested-Deving-1896/unified-agnostic-api/issues/6).
That issue requests authenticated routes, strict URL and redirect controls,
sandboxed browser execution, resource limits, explicit helper/dependency
management, fixture-only integration tests and safe artifact handling.

**Integration gate:** do not enable browser scraping, rendered-DOM execution,
screenshots, recordings, live sessions, audio capture or artifact transmission
until the upstream hardening is merged, a pinned source snapshot is synchronized
into FSA, and a disposable local fixture runner proves the expected behavior.
Do not mistake a dry-run plan for executed browser automation. No parallel
Playwright stack is introduced by this integration.

## Validation

Run `python3 scripts/validate-accessibility-integration.py` and
`python3 -m pytest tests/test_accessibility_integration.py -q`.

The validator checks configuration and ownership boundaries only. It does not
claim that browser, OS, device, screen-reader, screenshot or recording backends
have been tested.
