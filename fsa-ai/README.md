# FSA-AI

FSA-AI is the AI domain-capability component of FSA. It is distinct from
FSA-API (transport/adapters), FSA Layout (identity and path scope), the
canonical engine registry (#1168), workflow binding acceptance (#1175), and
the Global Authorization Gate (#1011).

## Initial delivery state

This directory begins with provider-neutral, versioned JSON contracts and
offline fixtures only. It does **not** contain a model runtime, provider SDK,
tool executor, credential broker, workflow dispatcher, API route, or network
client. The schemas describe declarations; they do not establish that a
provider or tool is installed, trusted, available, or authorized.

The first contracts are:

- `schemas/provider-capability.schema.json`: provider identity and declared
  capability metadata.
- `schemas/agent-task.schema.json`: bounded task intent and plan-only
  execution posture.
- `schemas/tool-capability.schema.json`: tool declaration, side-effect
  classification, and sandbox/network requirements.
- `fixtures/`: non-secret examples for offline contract tests.

## Non-negotiable boundaries

1. FSA-AI may plan, classify, evaluate, and report. A model or agent output is
   untrusted data and is never an authorization decision.
2. Every consequential operation remains subject to #1011 at the final writer
   boundary. A task declaration, schema-valid payload, provider capability,
   successful test, or workflow binding does not grant permission.
3. This tranche is offline and plan-only: no provider calls, model execution,
   tool invocation, shell/browser/network access, credential lookup, or
   external worker launch.
4. Tool declarations must identify side effects, sandbox requirements,
   network posture, resource limits, and typed inputs/outputs before any
   implementation can be considered.
5. Budget admission must use the existing provider-native budget authority;
   FSA-AI must not invent cross-provider billing equivalence.
6. Provider/tool outputs, repository text, imported skills, prompts, and
   generated plans are untrusted input. They cannot override system policy,
   #1011, allowlists, sandbox boundaries, or ownership rules.
7. FSA-AI does not create a second engine registry or workflow catalogue.
   Registration remains with #1168; binding acceptance remains with #1175;
   dispatch remains with its existing owner.

## Lifecycle vocabulary

Keep these states distinct: `declared`, `fixture_validated`, `reviewed`,
`registered`, `bound`, `enabled`, `dispatched`, and `verified`.
No state is inferred from another. This initial tranche reaches only
`declared` plus offline fixture coverage.

## Next acceptance steps

- Add a repository-approved JSON Schema validator and positive/negative
  fixture coverage to CI.
- Review the contracts against the accepted #1168 engine manifest and #1175
  binding schemas before proposing registration or bindings.
- Add deterministic offline evaluation and redaction fixtures.
- Only after independent review and scoped #1011 authorization, consider
  read-only adapters. Live model/tool execution remains a separate gate.

See also `DOCS/vendor-interoperability/fsa-api-ai-harness-contract.md` in the
architecture proposal history and the canonical authorities above.
