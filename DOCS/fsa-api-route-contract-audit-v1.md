# FSA API Route Contract Audit v1.1

## Purpose

`scripts/fsa_api_route_contract_audit.py` is an offline static check of route
manifest requirements against the inspected FSA backend wiring. It does not
start a server, make provider requests, read credentials, or certify a
deployed service.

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
the checkout root, and `--output` to write the JSON report. When `--routes` is omitted, the default manifests (including an enabled sidecar consumer manifest) are now resolved relative to the selected `--repo-root`, not the caller's current working directory. Exit status 2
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
duplicate paths, malformed route records, missing path/script fields,
backend-specific script paths that are missing or escape the configured
script root, CGI filename collisions, and webhook hook-ID collisions.

## Backend script-root normalization

The merged FSA server uses `fsa-api/` as the common script root for all
backends. UAA manifest paths are relative to `fsa-api/uaa/`, so
`fsa-api/server/fsa-start.sh` prefixes those UAA paths with `uaa/`
before merging. FSA paths such as `core/adapters/workflows/run.sh` and
consumer paths such as `consumer/adapters/meta/health.sh` remain relative
to `fsa-api/`.

The CGI deployer accepts an explicit third `SCRIPT_ROOT` argument. The
merged FSA server passes `FSA_API_ROOT`; standalone UAA startup omits that
argument and retains its UAA-local default. This keeps standalone UAA route
resolution separate from the merged FSA route contract.

The auditor models this normalization and checks that every merged route
script resolves beneath `fsa-api/` for shell2http, webhook and CGI. A
successful path check proves only that a file exists beneath the root; it
does not prove execution, permissions or runtime reachability.

## CGI filename collisions

The previous CGI deployer defaulted each endpoint filename to the adapter
script basename. The FSA manifests contain repeated basenames such as
`list.sh` and `status.sh`, so later routes could silently replace earlier
symlinks. The deployer now validates the complete route set before creating
the CGI directory, changing permissions or replacing links. It refuses
missing/out-of-root scripts, invalid `cgi_name` values, duplicate
effective CGI names, empty route sets and absolute script paths. This keeps
the deployer's path contract aligned with the offline auditor.

The current manifests still contain basename collisions. Therefore the CGI
backend remains on hold until routes have explicit unique `cgi_name` values
and the Apache URL-to-CGI mapping is independently specified and verified.
The route auditor reports these collisions. The deployer preflight does not
start Apache or modify a live server during tests.

## Interpretation

- `hold`: one or more declared requirements cannot be established by the
  inspected backend adapter, a script path does not resolve under its backend
  root, route identifiers collide, or the manifest is structurally invalid.
- `no_declared_requirements`: no auth/method requirement was declared for
  the scanned routes. This is not proof that the backend is secure.
- `unknown_backend_hold` / `invalid_input_hold`: fail-closed result. Missing
  or empty route collections and malformed auth/method field types are
  invalid input.

The JSON report schema version is `1.1.0`. The output field `startup_allowed_for_declared_contract` is an advisory
static result only. It is not wired into `server/start.sh` and cannot block
or authorize a live server. Do not use it as an authorization decision.

## Safety and limitations

- The tool is read-only with respect to repository/provider state.
- It does not verify a real bearer token, compare secrets, test HTTP methods,
  inspect reverse proxies, or discover deployed listeners.
- Backend profiles can become stale if adapter code changes; update the
  profiles and deterministic tests together after a reviewed source audit.
- The loopback-only guard in `fsa-api/uaa/server/start.sh` must remain in
  place until each backend has independently verified, fail-closed
  authentication, method enforcement, script-path resolution and route
  identity mapping.
- This tool introduces no dispatcher, credential store, authorization gate,
  or policy authority. #1011 remains the sole global authorization gate and
  #1136 remains the sole workflow dispatch authority.

## Executable startup and CGI preflight tests

`tests/test_fsa_api_startup_preflight.py` executes the route-merger Python
block extracted from `fsa-api/server/fsa-start.sh` against temporary route
manifests. It verifies successful UAA path normalization and fail-closed
behavior for an enabled consumer with a missing or absent route manifest and
for malformed route entries. It also invokes the actual CGI deployer in a
temporary directory and checks that duplicate CGI names, empty route sets and
absolute script paths fail before directory creation or script-mode changes.

These are offline subprocess tests. They do not invoke the server startup
entrypoint, launch Apache, start an HTTP listener, or establish deployed
runtime behavior. The tests complement, rather than replace, review of the
server's full shell startup path and backend integration.
