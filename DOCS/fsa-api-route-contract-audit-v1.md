# FSA API Route Contract Audit v1

## Purpose

`scripts/fsa_api_route_contract_audit.py` is an offline static check of route
manifest requirements against the currently inspected FSA backend wiring. It
does not start a server, make provider requests, read credentials, or certify
a deployed service.

## Usage

From the repository root:

```sh
python3 scripts/fsa_api_route_contract_audit.py --backend shell2http
python3 scripts/fsa_api_route_contract_audit.py --backend webhook
python3 scripts/fsa_api_route_contract_audit.py --backend cgi
```

The default input set mirrors the manifests merged by
`fsa-api/server/fsa-start.sh`:

- `fsa-api/uaa/config/routes.yml`
- `fsa-api/config/fsa-routes.yml`
- `consumer.routes_file` from `fsa-api/config/fsa-consumer.yml`, when
  `consumer.enabled: true` and `consumer.serve_alongside_fsa: true`.

Use `--routes` to supply an explicit manifest set, `--repo-root` to select
the checkout root, and `--output` to write the JSON report. Exit status 2
means the static contract audit found a hold condition or invalid input; it
is not an HTTP server health result. A separately served consumer backend
(`serve_alongside_fsa: false`) is outside this FSA server audit and requires
its own backend review.

## Conservative capability profile

The profiles describe the inspected FSA adapter wiring:

| Backend | FSA_AUTH bearer auth | HTTP method enforcement | Webhook secret header |
|---|---:|---:|---:|
| shell2http | Not verified / not wired | Not wired | N/A |
| webhook | Not wired | Not wired | Supported only when a non-empty route secret is supplied |
| CGI | Not wired | Not wired | N/A |

A configured webhook secret is deliberately not treated as equivalent to
`auth: true`, which declares bearer-token protection. A route can therefore
report a configured webhook secret and still remain on hold for missing
bearer-auth enforcement. The tool also reports unsupported method values,
duplicate path/method pairs, malformed route records, missing path/script
fields, and backend-specific script paths that are missing or escape the
configured script root.

## Backend script-root resolution

The audit models the path roots visible in the current FSA server code:

| Backend | Current script root | Source |
|---|---|---|
| shell2http | `fsa-api/` | `fsa-start.sh` exports `REPO_ROOT=FSA_API_ROOT`; `routes_to_shell2http_args` joins it with each route script |
| webhook | `fsa-api/` | `fsa-start.sh` exports `REPO_ROOT=FSA_API_ROOT`; `routes_to_hooks_json` joins it with each route script |
| CGI | `fsa-api/uaa/` | `deploy-cgi.sh` computes `REPO_ROOT` as the parent of its `server/` directory |

The UAA manifest uses paths such as `adapters/meta/health.sh`, which exist
under `fsa-api/uaa/`; the FSA manifest uses paths such as
`core/adapters/workflows/run.sh`, which exist under `fsa-api/`. The merged
server currently passes both sets through one backend root. Static path
resolution therefore reports the UAA entries missing for shell2http/webhook
and the FSA entries missing for CGI. This is a source-level path-resolution
mismatch; it is not a live server test. Keep the loopback-only guard in place
until route roots are unified and all backend paths are verified.

## Interpretation

- `hold`: one or more declared requirements cannot be established by the
  inspected backend adapter, a script path does not resolve under its backend
  root, or the manifest is structurally invalid.
- `no_declared_requirements`: no auth/method requirement was declared for
  the scanned routes. This is not proof that the backend is secure.
- `unknown_backend_hold` / `invalid_input_hold`: fail-closed result. Missing
  or empty route collections and malformed auth/method field types are
  invalid input.

The output field `startup_allowed_for_declared_contract` is an advisory
static result only. It is not wired into `server/start.sh` and cannot block
or authorize a live server. Do not use it as an authorization decision.

## Safety and limitations

- The tool is read-only with respect to repository/provider state.
- It does not verify a real bearer token, compare secrets, test HTTP methods,
  inspect reverse proxies, or discover deployed listeners.
- Script-path `exists` proves only that a file resolves beneath the selected
  root; it does not prove executability, permissions, call reachability or
  runtime use.
- Backend profiles can become stale if adapter code changes; update the
  profiles and deterministic tests together after a reviewed source audit.
- The loopback-only guard in `fsa-api/uaa/server/start.sh` must remain in
  place until each backend has independently verified, fail-closed
  authentication, method enforcement and script-path resolution.
- This tool introduces no dispatcher, credential store, authorization gate,
  or policy authority. #1011 remains the sole global authorization gate and
  #1136 remains the sole workflow dispatch authority.
