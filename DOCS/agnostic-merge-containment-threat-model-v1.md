# Agnostic Merge-Containment Engine — Threat Model v1

## Assets

- Integrity of protected source branches and release/tag references.
- Trustworthiness and freshness of route inventory and assurance reports.
- Separation of evidence, recommendation, authorization, and execution.
- Confidentiality of credentials and provider security configuration.

## Trust boundaries

1. **Evidence producer → engine:** input may be incomplete, stale, forged, or contradictory. The engine validates structure and fails closed; it does not authenticate the collector or provider.
2. **Workflow/event metadata → route model:** event payloads and PR-controlled files are untrusted. Event data cannot grant authority or prove a writer is inert.
3. **Route model → assessment:** classification is deterministic, but the assessment is only as complete as its evidence. Unknown caller/callee paths prevent containment.
4. **Assessment → plan:** recommendations are inert data. No shell, API, workflow, or provider execution surface is exposed.
5. **Plan → authorization/execution:** entirely outside this engine. #1011 and #1240 retain ownership; a plan is never an authorization token.

## Threats and controls

| Threat | Control in v1 | Residual limitation |
|---|---|---|
| Hidden/indirect writer | Require complete writer and alternate-path flags; otherwise unknown | No recursive whole-repo graph builder yet |
| PR-controlled workflow/script | Distinguish event entrypoint and writer evidence; no execution | Fixture tests do not parse every repository workflow |
| pull_request_target / workflow_run privilege pivot | Treat caller/permission incompleteness as unknown | Requires full YAML AST/call graph analysis |
| Native auto-merge / merge queue | Separate route classes; enabled routes exposed | Live provider settings are not collected |
| Force push / direct ref update | Separate operation classes | Endpoint inventory still incomplete |
| Stale provider configuration | Evidence expiry and source revision required | Provider observation signatures not implemented |
| Authorization bypass | No authorization or execution API; plan flags fixed false | External systems must preserve #1011 enforcement |
| Secret leakage | No secret values accepted or emitted; credential class only | Upstream collectors must redact before ingestion |
| False whole-repo assurance | Aggregate report requires complete coverage and no unknown/exposed routes | Coverage completeness is asserted by caller and must be independently evidenced |

## Abuse cases tested

- Missing writer inventory, unaccounted alternate paths, incomplete permissions.
- Unknown operation or credential class.
- Expired/stale evidence.
- Enabled native auto-merge.
- Incomplete GitLab mirror writer fixture.
- Attempted use of a plan as authorization/executable action.

## Security invariants

Automatic merging remains disabled. The engine cannot approve, merge, queue, rebase, push, force-push, update refs, dispatch workflows, or change provider settings. It has no credentials or network dependencies. A future writer, if ever separately authorized, must be a different component with exact operation-bound #1011 authorization, #1240 lifecycle coordination, least-privilege credentials, and independent read-back.
