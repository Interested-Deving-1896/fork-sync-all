# External Services Engine

Fork-Sync-All uses a shared result vocabulary so automated requests are not
mistaken for definitive statements about remote destinations.

| Classification | Meaning | Default audit treatment |
|---|---|---|
| `reachable` | Successful response or valid redirect | Pass |
| `not_found` | HTTP 404 or 410 | Blocking failure |
| `blocked_or_restricted` | HTTP 401, 403, or 407 | Visible, inconclusive |
| `rate_limited` | HTTP 429 | Visible, inconclusive |
| `transient_failure` | Retryable server or transport failure | Bounded retries, then failure |
| `invalid_destination` | Malformed URL or unsupported scheme | URL validation |
| `indeterminate` | Response does not establish destination validity | Visible, inconclusive |

A blocked or rate-limited response describes the request, not necessarily the
destination. It remains visible in reports and is not silently converted into
a successful reachability assertion. Confirmed 404/410 responses remain
blocking failures.

## Initial implementation

The first recovery slice provides shared HTTP/transport classification,
`Retry-After` parsing for delta-seconds and HTTP dates, and integration with
the Markdown link checker. This is not yet the complete adaptive engine.

Per-host concurrency and budgets, cache/TTL, circuit breakers, safe
HEAD-to-GET fallback, redirect/SSRF validation, bounded response handling,
and runtime/live revalidation remain follow-up work. No mode may bypass
authentication, CAPTCHA, bot protection, access controls, or provider terms.
Host-specific overrides must be narrow, justified, reviewable, and time-limited.
