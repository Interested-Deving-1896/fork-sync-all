# Prompt Engine

## Purpose

The Prompt Engine is a provider-neutral catalogue and preview layer for reusable prompts and ad-hoc user/agent text. It gives UI, API, workflow and agent integrations a stable prompt identity and parameter contract without making prompt submission an execution permission.

## Phase 1 boundary

This foundation provides a versioned JSON catalogue, schema, deterministic offline validator/renderer, and example prompts. The CLI supports `validate`, searchable `list`, `render` (pinned ID and version with typed JSON parameters), and `ad-hoc` (free-text preview from an argument, file, or stdin). Output is a preview envelope with `execution_requested=false`, `authorization=not_evaluated`, and no backend. It does not call an LLM, fetch context, access credentials, or invoke tools/workflows.

## CLI examples

```bash
python3 scripts/prompt_engine.py validate --registry config/prompt-engine/catalogue.json
python3 scripts/prompt_engine.py list --registry config/prompt-engine/catalogue.json --query "read-only"
python3 scripts/prompt_engine.py render --registry config/prompt-engine/catalogue.json \
  --id repository.health.read-only --version 1.0.0 \
  --params '{"repository":"owner/repo"}'
python3 scripts/prompt_engine.py ad-hoc --text "Review this architecture proposal"
printf "Review this architecture proposal" | python3 scripts/prompt_engine.py ad-hoc --stdin
```

A future textbox/API adapter can call the same ad-hoc preview contract; this phase intentionally stops before backend invocation.

## Catalogue contract

- Stable prompt IDs and immutable semantic versions.
- Human-readable name, description, category, owner, tags and active/deprecated lifecycle.
- Typed parameters (`string`, `integer`, `number`, `boolean`, `enum`), required/default behavior, and explicit template placeholders `{{name}}`.
- Unknown IDs/versions, unknown parameters, invalid types, missing required values, duplicate versions, and unresolved placeholders fail closed.
- Rendered and ad-hoc prompts are limited to 32 KiB. Parameter values are inserted as text only; they are never interpreted as shell, code, paths, or action instructions by this renderer.

## Security and execution boundaries

Prompt text, templates, parameters, retrieved context, and model output are untrusted data. Rendering is not authorization. A later invocation adapter must delegate to the canonical Global Authorization Gate / Execution Boundary Engine and use explicit caller, target, capability, and operation scopes. It must not create a second policy authority or let a prompt grant permissions.

Read-only context retrieval, repository writes, branch updates, workflow dispatch/cancellation, credentials, releases/deployments, and downstream mirror propagation require distinct capabilities and independent policy decisions. Human approval and GitHub/GitLab protections remain authoritative. Secrets must not be interpolated by default and must be redacted from invocation records.

## Target architecture

1. Prompt Registry and schema.
2. Deterministic Template Renderer.
3. UI/API invocation surface with predefined selection and ad-hoc textbox.
4. Explicitly scoped, read-only Context Resolver.
5. Provider-neutral Backend Router backed by the UAAPI/Multi-API contract. The existing `scripts/includes/llm.sh` targets GitHub Models directly and must not be treated as the sole provider-neutral backend.
6. Policy adapter delegating to the canonical authorization boundary.
7. Redacted Invocation Journal with prompt/version, caller, target, backend, policy result and outcome.
8. Workflow/agent adapters that cannot bypass execution boundaries.

## Delivery sequence

1. **Foundation (this change):** schema, example catalogue, offline validation/rendering, tests and threat boundary.
2. **Interface:** API/UI textbox and catalogue search, still preview-only.
3. **Backend:** provider-neutral adapter with mocked/offline tests and explicit limits.
4. **Context and audit:** read-only context resolution, redaction, idempotency and provenance.
5. **Guarded actions:** only after canonical authorization contracts and end-to-end denial tests are verified.

## Non-goals of this phase

No model/backend calls, prompt chaining, repository mutation, workflow dispatch, credentials, context retrieval, action execution, live agent integration, or downstream propagation.
