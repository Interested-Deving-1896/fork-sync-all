# Workflow-dispatch operation exposure

This is a read-only capability within the existing Workflow Dispatch Engine
(#1136), not a second dispatcher or authorization authority.

## First implementation boundary

\`scripts/workflow_dispatch_operation_exposure.py\` reads the checked-out
\`.github/workflows/\` directory using safe YAML parsing and emits a deterministic
catalog. It reports only source-declared \`workflow_dispatch\` triggers and input
definitions. It does not contact GitHub, inspect credentials, or infer that a
provider endpoint is reachable or authorized.

Run the catalog:

\`\`\`sh
python3 scripts/workflow_dispatch_operation_exposure.py --repository owner/repo
\`\`\`

The catalog explicitly distinguishes source declaration from runtime capability
and credentialed-access verification. Both runtime verification fields remain
false until a separately authorized provider capability probe is implemented.

## Plan previews

The module's \`build_plan_preview\` function validates declared input names,
types, required values, and choices, then binds the provider, repository,
workflow, ref, normalized inputs, input digest, principal, credential-class
reference, mutation class, expected preconditions, idempotency identity, expiry,
and operation ID into a deterministic plan digest.

Every preview is marked \`dry_run_preview_only\`, \`execution_authorized: false\`,
and \`authorization.decision: not_requested\`. It names FSA #1011 as the sole
authorization authority and requires a fresh plan-digest-bound decision plus
revalidation at the final writer boundary. The preview is not a dispatch token.

The JSON Schema is
\`schemas/workflow-dispatch-operation-exposure.schema.json\`.

## Explicit non-goals

- No provider API calls, credential reads, or workflow/pipeline creation.
- No dispatch route migration or changes to existing writer adapters.
- No run correlation, cancellation, retry, queue, scheduling, or orchestration.
- No claim that source-declared workflows are currently reachable, enabled, or
  authorized on a live provider.
- No #1168 registration or #1175 workflow binding; capability remains pending.


## Writer-boundary status

The read-only audit snapshot is documented in
\`DOCS/workflow-dispatch-writer-boundary-audit.md\`. It identifies the current
FSA API workflow, docs, deployment and flush routes, plus additional direct
dispatch-script search hits. Route authentication, allowlists, toggles and
quota checks do not replace #1011's plan-bound decision at the final writer.
Those existing writer paths remain outside this PR's code changes and must not
be treated as cleared for live dispatch.
