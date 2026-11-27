# UAA Browser Adapter Readiness Gate

**Status:** not approved for unattended FSA accessibility rendering or visual-evidence capture.

The browser adapters are owned by the upstream
[unified-agnostic-api repository](https://github.com/Interested-Deving-1896/unified-agnostic-api).
FSA must consume a pinned, reviewed upstream revision rather than maintaining a parallel
browser implementation.

## Verified upstream blockers

The upstream `main` tree currently has these issues:

- `POST /api/browser/scrape` is not marked authenticated and fetches caller-supplied
  URLs with redirects enabled.
- The screenshot adapter calls the shared authentication helper, but accepts arbitrary
  URLs without an origin allowlist, private-address rejection, or redirect revalidation.
- The Chromium fallback uses `--no-sandbox`.
- Screenshot dimensions, wait duration, format, navigation time and response size do
  not have a complete bounded policy.
- The server defaults to `0.0.0.0`, while `UAA_AUTH` is documented as optional.
- The automation adapter can return a dry-run plan when its helper is absent; the
  current tree does not contain `tools/automate.js` or `tools/screenshot.js`.
- Existing server integration tests do not exercise browser-route authentication,
  URL policy, redirect handling, resource limits or fixture-only capture.

The shared authentication boundary is also incomplete: `auth_check` succeeds when
`UAA_AUTH` is unset, and the route-manifest `auth` and `method` declarations are not
consistently enforced by the shell2http, webhook and CGI registration paths.
See upstream issues
[#5](https://github.com/Interested-Deving-1896/unified-agnostic-api/issues/5) and
[#6](https://github.com/Interested-Deving-1896/unified-agnostic-api/issues/6).

## Required upstream completion

1. Implement and test a backend-neutral HTTP route guard that enforces manifest
   authentication and allowed methods for shell2http, webhook and CGI.
2. Preserve local CLI semantics; do not globally make local adapter invocations
   require HTTP credentials.
3. Require protected network routes to fail closed when no secret is configured.
   Keep bearer-token authentication separate from operation-scoped human approval.
4. Enforce HTTP/HTTPS URL policy, block loopback/private/link-local/reserved/metadata
   destinations, validate DNS results and every redirect, and defend against DNS
   rebinding.
5. Use explicit fixture-only origins in CI; remove unsandboxed browser fallbacks and
   fail closed if a supported sandbox cannot be established.
6. Bound dimensions, timeouts, formats, response bytes and total execution time.
7. Make browser helpers and dependencies reproducibly pinned; distinguish
   `executed=false` dry-run responses from actual execution.
8. Add offline unit tests and local disposable-fixture integration tests for positive
   and negative cases before enabling any FSA caller.

## FSA integration boundary

Until the upstream fixes are merged, pinned into FSA and proven by fixture tests:

- Keep browser scraping, rendered-DOM execution, screenshots, recordings, live
  sessions, audio capture and artifact transmission disabled in unattended workflows.
- Do not treat a dry-run plan as execution evidence.
- Do not add a parallel Playwright/browser stack to FSA.
- Keep capture consent, access control, retention and redaction under the existing
  Visual Capture ownership boundary (#1174).
- Keep provider identity and transport under the existing connector (#1149).

This document records an integration gate; it does not claim that the upstream
security fixes or browser runtime have been implemented or tested.
