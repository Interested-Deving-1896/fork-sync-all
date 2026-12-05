# CI Required provider transport

The CI Required provider-adapter work reuses `scripts/includes/platform-adapter.sh`.
It does not introduce a second HTTP client or credential store.

## Structured read-only request

`pa_api_get_response URL` returns a JSON envelope containing:

- `http_status`: HTTP status, or null when unavailable
- `curl_exit`: curl process exit status
- `ok`: true only for a successful 2xx response with a successful transport
- `headers`: response headers, lower-cased and represented as arrays
- `body`: response body as text

Request headers and credentials are never included in the envelope. This primitive
does not retry or mutate provider state; callers can make retry decisions while
retaining the original failure evidence.

## Failure-aware pagination

`pa_api_get_pages URL [MAX_PAGES]` consumes provider-advertised pagination:

- GitHub/Gitea-style `Link: ... rel="next"`
- GitLab-style `X-Next-Page`

It returns `items`, `pages`, `complete`, and `errors`. An empty successful
final page can be complete. HTTP/transport failures, malformed JSON, and reaching
the safety cap while another page is advertised remain incomplete. Previously
retrieved items are retained for diagnostics but must not be treated as a complete
evidence set.

## Scope and limitations

These helpers are transport primitives, not the GitHub/GitLab CI evidence
collectors. Branch-protection/ruleset policy discovery, check-run/status and
pipeline/job normalization, exact repository/ref/SHA binding, and evaluator
integration remain follow-on work under issue #1320. Unavailable policy must
remain unknown/inconclusive. No provider writes, workflow dispatches, reruns,
branch-protection changes, merges, or deployments are performed here.

Offline contract coverage is in
`scripts/tests/test-platform-adapter-structured.sh`, registered through
`tests/test_platform_adapter_structured.py`.
