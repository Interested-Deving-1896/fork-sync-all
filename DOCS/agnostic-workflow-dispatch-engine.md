# Agnostic Workflow-Dispatch Action Engine

## Purpose

The Agnostic Workflow-Dispatch Action Engine (AWDAE) defines one validated,
provider-neutral request contract for starting CI workflows and pipelines.
It separates request validation and dispatch planning from provider transport,
credentials, run correlation, and execution policy.

The first implementation is an offline contract/planner at
`scripts/agnostic_workflow_dispatch_engine.py`. It is deliberately
side-effect-free: it does not read credentials, make network requests, or
start workflows. The FSA API's existing provider adapters remain the transport
and execution boundary.

## Provider adapter contract

| Provider | Native operation | Request mapping | Result correlation |
|---|---|---|---|
| GitHub Actions | Workflow dispatch | `ref` + typed `inputs` | GitHub returns HTTP 204; a run ID must be correlated afterward, never guessed from the latest run |
| GitLab CI | Create pipeline | `ref` + string variables | Pipeline ID and URL from response |
| Gitea Actions | Workflow dispatch | `ref` + `inputs` | Provider-specific run discovery |
| Forgejo Actions | Workflow dispatch | `ref` + `inputs` | Provider-specific run discovery |
| Codeberg | Forgejo-compatible workflow dispatch | `ref` + `inputs` | Provider-specific run discovery |

GitLab does not dispatch a named workflow file. The plan carries the requested
workflow selector in the reserved `FSA_DISPATCH_WORKFLOW` pipeline variable;
the target project's CI configuration must explicitly consume that variable
if it wants to route pipeline behavior by selector. GitLab inputs are normalized
to strings, while GitHub and Forgejo-family workflow inputs retain scalar types.

Gitea/Forgejo/Codeberg support is conditional on the deployed server version
exposing the Actions workflow-dispatch endpoint. Capability discovery must be
performed before live dispatch; the engine must not infer support merely from
a provider label.

## Safety requirements

- Validate provider, repository coordinate, workflow identifier, Git ref, and
  input object before any provider request.
- Reject malformed input rather than silently replacing it with an empty object.
- Keep credentials outside request plans, logs, and returned evidence.
- Require the caller's authorization and provider-specific write permission
  before the transport adapter performs a live dispatch.
- Default new integrations to plan/dry-run; dispatch must be an explicit action.
- Preserve exact provider, repository, workflow, ref, input, and returned run or
  pipeline identifiers in evidence.
- Do not treat HTTP acceptance as successful workflow completion.
- Do not infer a GitHub run ID from an unrelated or merely newest workflow run.
- Keep dispatch, run monitoring, cancellation, retry, and capacity admission as
  separate capabilities with explicit policy gates.

## CLI

```sh
python3 scripts/agnostic_workflow_dispatch_engine.py \
  --platform github \
  --repository owner/repo \
  --workflow build.yml \
  --ref main \
  --inputs-json '{"target":"reven","dry_run":true}'
```

The command prints a credential-free JSON dispatch plan. It performs no
network activity and cannot start a workflow.

## Tests

Run:

```sh
python3 -m pytest -q tests/test_agnostic_workflow_dispatch_engine.py
```

The tests cover provider-specific request mapping, typed inputs, GitLab's
pipeline-variable semantics, invalid refs and inputs, and reserved selectors.

## Follow-up integration

The planner is the common contract for the existing FSA API dispatch adapters.
The next integration increment should make each adapter consume this plan,
add version-aware capability probes for Forgejo-family servers, and implement
exact run correlation for providers whose dispatch response omits a run ID.
