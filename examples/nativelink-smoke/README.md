# FSA NativeLink smoke fixture

This directory is a deliberately small, dependency-free Bazel workload for a future **authorized, disposable NativeLink pilot**. It creates one deterministic text artifact and does not download dependencies, access credentials, or run repository-provided build scripts beyond the declared `genrule`.

## Local baseline (no network)

With Bazel 7.4.1 already installed locally (or available through a pre-cached Bazelisk installation):

```sh
bazel build --nofetch //:smoke_artifact
sha256sum bazel-bin/smoke.txt
```

Expected file contents:

```text
FSA NativeLink smoke fixture v1
```

Record the local artifact digest as the baseline. Re-running the build should produce the same digest.

## Cache-only pilot (no remote execution)

Only run this after an authorized disposable NativeLink REAPI cache endpoint, TLS/authentication, and a dedicated non-production trusted namespace have been supplied and approved. Keep the executor unset. Never expose credentials to forked or otherwise untrusted pull-request jobs.

```sh
export NATIVE_LINK_CACHE='grpcs://<approved-cache-host>:<port>'
bazel build //:smoke_artifact \\
  $(python3 ../../scripts/nativelink_adapter.py --cache "$NATIVE_LINK_CACHE") \\
  --remote_upload_local_results=true \\
  --remote_download_outputs=all
sha256sum bazel-bin/smoke.txt
```

Use the selected deployment's documented protected credential mechanism; do not put secrets in the endpoint URL, command line, shell history, logs, or artifacts. The placeholder endpoint above is not a usable endpoint. Do not run this section until the endpoint and credentials are provisioned under separate authorization.

To check cache retrieval, run the same target again after a clean local output state, then verify a cache hit using the NativeLink service's authorized audit/metrics surface. Compare the downloaded artifact digest with the local baseline. A successful Bazel command alone is not evidence of cache isolation or a cache hit.

## Pilot evidence to record

- Exact FSA commit, Bazel version, endpoint identity (redacted), and cache namespace.
- TLS/authentication result and confirmation that no secret reached untrusted code or logs.
- First-run upload and second-run cache-hit evidence from the service.
- Local and downloaded SHA-256 digests, expected output contents, and provenance.
- Timeout, cancellation, unavailable-cache, and local-fallback behavior.

## Remote execution is a separate later stage

Do not set `NATIVE_LINK_EXECUTOR` for this fixture during the cache-only stage. Remote execution requires a separately approved isolated worker pool, compatible platform properties, quotas, timeouts, cancellation tests, and independent artifact/provenance verification. This fixture does not authorize or enable any live execution by itself.
