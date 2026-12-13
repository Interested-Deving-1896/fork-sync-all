# Agnostic Workflow-Dispatch Action Engine

## Purpose

The Agnostic Workflow-Dispatch Action Engine (AWDAE) defines one validated,
provider-neutral request contract for starting CI workflows and pipelines.
It separates request validation and dispatch planning from provider transport,
credentials, run correlation, and execution policy.

The implementation consists of:
- `scripts/agnostic_workflow_dispatch_engine.py`: deterministic, credential-free
  request validation and provider request planning.
- `fsa-api/core/adapters/workflows/run.sh`: provider transports that consume the
  normalized plan instead of independently rebuilding request payloads.
- `tests/test_agnostic_workflow_dispatch_engine.py`: offline contract and
  transport-boundary regression tests.

The planner itself is side-effect-free. The API adapter performs live dispatch
only when its caller reaches this write endpoint and the existing API/platform
authorization, workflow toggle, quota, and provider credential gates permit it.

## Provider adapter contract and current implementation

| Provider | Native operation | Request mapping | Current response evidence |
|---|---|---|---|
| GitHub Actions | Workflow dispatch | Planned endpoint, `ref`, typed `inputs` | Accepted (HTTP 204); exact run correlation remains pending |
| GitLab CI | Create pipeline | Planned `ref` and string variables, including reserved workflow selector | Pipeline ID and URL from response |
| Gitea Actions | Workflow dispatch | Planned endpoint, `ref`, typed `inputs` | Dispatch accepted; provider run discovery remains pending |
| Forgejo Actions | Workflow dispatch | Planned endpoint, `ref`, typed `inputs` | Dispatch accepted; provider run discovery remains pending |
| Codeberg | Forgejo-compatible workflow dispatch | Planned endpoint, `ref`, typed `inputs` | Dispatch accepted; provider run discovery remains pending |

GitLab does not dispatch a named workflow file. The planner carries the
requested workflow selector in the reserved `FSA_DISPATCH_WORKFLOW` pipeline
variable; the target project's CI configuration must explicitly consume that
variable if it wants to route pipeline behavior by selector. GitLab input values
are normalized to strings, while GitHub and Forgejo-family inputs retain scalar
types. The transport serializes the planner's body directly.

Gitea/Forgejo/Codeberg support is conditional on the deployed server version
exposing the Actions workflow-dispatch endpoint. Version-aware capability
discovery is not yet implemented; do not infer support merely from a provider
label or treat a successful HTTP response as proof of run completion.

## Transport safety

- The API adapter passes request values as quoted process arguments to the
  planner; untrusted values are not interpolated into Python source code.
- Provider transports read the serialized plan and credentials from environment
  variables, then JSON-serialize request bodies.
- The GitLab transport uses the planned request body, preserving the reserved
  workflow selector.
- Provider credentials are never included in the plan or response evidence.
- GitHub HTTP 204 is reported as accepted with `correlation: pending`. The
  adapter deliberately does not sleep and select the newest workflow run,
  because that could misattribute an unrelated concurrent dispatch.
- Provider dispatch acceptance is not workflow completion. Monitoring,
  cancellation, retries, and capacity admission remain separate capabilities.

## Validation

Run:

```sh
python3 -m pytest -q tests/test_agnostic_workflow_dispatch_engine.py
bash -n fsa-api/core/adapters/workflows/run.sh
```

The tests cover provider-specific request mapping, typed inputs, GitLab's
pipeline-variable semantics, invalid refs and inputs, reserved selectors,
preflight ordering, and the transport boundary's plan consumption and
non-interpolating heredocs.

## Remaining end-to-end gates

1. Add version-aware, authenticated-but-read-only capability probes for
   Gitea/Forgejo/Codeberg, with version fixtures and explicit unsupported states.
2. Implement exact run correlation for GitHub's 204 response and provider
   discovery for Gitea/Forgejo/Codeberg. Until then, responses remain accepted
   or correlation-pending, not completed.
3. Add isolated fake-server transport tests that exercise each provider's
   actual HTTP request, malicious quote/newline/backtick inputs, HTTP errors,
   timeouts, and missing credentials without contacting live providers.
4. Keep live dispatch, cancellation, retries, and capacity admission behind
   separate authorization/policy gates. No live provider dispatch is performed
   by the offline tests.

## CLI

```sh
python3 scripts/agnostic_workflow_dispatch_engine.py \
  --platform github \
  --repository owner/repo \
  --workflow build.yml \
  --ref main \
  --inputs-json '{"target":"reven","dry_run":true}'
```

The command prints a credential-free JSON dispatch plan and performs no
network activity.
