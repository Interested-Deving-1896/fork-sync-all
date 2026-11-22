# External Services Engine

Fork-Sync-All's external-link checkers use a shared result vocabulary so an
automated request is not mistaken for a definitive statement about a remote
service.

## Result classifications

| Classification | Meaning | Default audit treatment |
|---|---|---|
| `reachable` | Successful response or valid redirect | Pass |
| `not_found` | HTTP 404 or 410 | Blocking failure |
| `blocked_or_restricted` | HTTP 401, 403, or 407 | Visible, non-blocking/inconclusive |
| `rate_limited` | HTTP 429 | Visible, non-blocking/inconclusive |
| `transient_failure` | Retryable server or transport failure | Blocking after the checker's bounded retries |
| `invalid_destination` | Malformed URL or unsupported scheme | Reserved for URL validation |
| `indeterminate` | Response does not establish destination validity | Visible, non-blocking/inconclusive |

A blocked or rate-limited response describes the request, not necessarily the
destination. It must remain in JSON and Markdown reports and must not be
silently converted into a claim that the link is valid. A confirmed 404/410
continues to fail.

## Current implementation scope

The initial rollout adds the shared `scripts/external_services.py` contract,
HTTP/transport classification, and parsing for `Retry-After` delta-seconds and
HTTP dates. The Markdown link checker now consumes this classification and
reports restricted/inconclusive results separately from confirmed failures.
The legacy `--allow-status` option remains for compatibility with existing
workflows; it is not the preferred policy mechanism.

This is a staged rollout, not yet the complete adaptive runtime/live engine.
Per-host budgets, concurrency controls, cache/TTL, circuit breakers, safe
HEAD-to-GET fallback, richer redirect/SSRF validation, and live-mode
revalidation remain follow-up work. No implementation may bypass
authentication, CAPTCHA, bot protection, access controls, or provider terms.

## Operating modes and safety direction

The intended runtime mode is deterministic and bounded for CI. The intended
live mode permits optional revalidation and richer diagnostics, but remains
bounded and uses the same result classifications and safety rules. Neither
mode may silently convert an inconclusive result into a successful
reachability assertion.

Host-specific policy, where justified, must be narrow, documented, reviewable,
and time-limited. Human-maintained README content is never rewritten merely
because an automated request is refused.
