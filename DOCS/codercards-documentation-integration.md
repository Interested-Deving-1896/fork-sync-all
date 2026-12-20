# CoderCards-inspired developer documentation integration

**Status:** proposal and integration contract only. No CoderCards API, OAuth flow,
SDK, CLI, or automated service integration is assumed by this document.

## Purpose

[CoderCards.ai](https://codercards.ai/) presents a shareable visual summary of
developer activity and coding habits derived from GitHub activity. FSA can
adapt that card-based communication pattern across its README Subsystem and
documentation engines: make repository and project information easier to scan,
compare, share, and keep current.

This is a complementary presentation layer, not a replacement for README
content, project documentation, release notes, architecture records, or
machine-readable manifests. CoderCards remains an optional external reference
until its supported integration surface, terms, privacy behavior, and
licensing are independently verified.

## Proposed FSA architecture

Use a provider-neutral **Documentation Cards** capability with separate
adapters:

1. **Evidence collector** — reads only explicitly allowlisted public repository
   metadata and checked-in documentation. It records the source repository,
   immutable revision, collection time, and field-level provenance.
2. **Card model** — normalizes verified facts into a versioned JSON contract.
   Keep facts separate from generated prose and derived metrics.
3. **Renderer adapters** — produce Markdown and accessible HTML/SVG (and, where
   a selected renderer supports it, PNG/PDF) without making a single output
   format canonical.
4. **README Subsystem adapter** — inserts or links cards only in explicitly
   managed regions; preserves human-owned sections and existing ownership,
   profile, and publication boundaries.
5. **Documentation-engine adapters** — expose the same card data to mdBook,
   MkDocs, Docusaurus, Pandoc, GitBook, and other registered documentation
   engines through their native page/include/plugin mechanisms.
6. **Validation and publication** — validate schema, links, accessibility,
   rendering, provenance, size limits, and stale-source policy before
   generating reviewable artifacts. Publishing remains a separate gated step.

FSA remains the orchestration and governance layer. CoderCards may be an
optional provider adapter only if its official interface is documented and
reviewed; a browser-only service can remain a manual, user-initiated destination.

## Card families

| Card family | Evidence | Intended audience |
|---|---|---|
| Repository overview | Description, topics, languages, default branch, license, release and CI status | Visitors and contributors |
| Architecture and capabilities | Checked-in manifests, workflow registries, component maps, documented interfaces | Developers and maintainers |
| Build and validation | Reproducible build instructions, supported platforms, test and CI evidence | Integrators and packagers |
| Documentation index | Canonical README, guides, API references, runbooks, release notes | Users and contributors |
| Project activity | Public commit/release/PR metadata with clear time window and attribution | Project maintainers |
| Contributor profile | Explicitly consented, user-selected public activity only | Individual contributors |

A card must distinguish source facts from estimates and generated summaries.
It must not infer personality, competence, productivity, employment suitability,
or other sensitive characteristics from commit patterns. Avoid rankings and
leaderboards by default.

## Data, privacy, and security contract

- Default to repository-level public metadata; do not collect private
  repository activity, private contribution data, issue contents, review
  conversations, emails, or private profile data.
- Never transmit source code, secrets, tokens, CI logs, unpublished patches,
  private repository names, or FSA credentials to CoderCards or another
  third-party service.
- Do not automate OAuth authorization, account linking, or uploads. Any
  contributor-level card requires explicit, informed, revocable consent and
  must be initiated by that contributor.
- Provide an opt-out and exclusion mechanism, including repository and
  contributor exclusions. Respect upstream visibility and deletion changes.
- Treat external service responses and generated card content as untrusted
  input. Escape Markdown/HTML/SVG, reject active content and remote script
  references, and prevent prompt injection from repository metadata.
- Do not add a CoderCards API key, OAuth token, or external credential to FSA
  workflow secrets. If an official integration later requires credentials,
  design a narrowly scoped user-owned credential boundary and obtain separate
  authorization.
- Retain only the minimum data needed for reproducibility; document retention,
  deletion, cache invalidation, and data-subject request behavior before any
  live integration.

## README Subsystem integration

The README Subsystem remains the source of truth for README ownership,
managed-region markers, link policy, rendered-output checks, and publication
direction. Cards are optional derived artifacts:

- Keep the README readable and useful when cards are blocked, unavailable, or
  disabled.
- Use stable local artifacts or ordinary links where possible; do not make
  README rendering depend on a live third-party request.
- Put generated cards in clearly marked managed regions or dedicated
  documentation pages. Never overwrite human-owned content.
- Record the source revision and generator version alongside each generated
  artifact.
- Validate alt text, contrast, keyboard accessibility, responsive layout,
  link targets, and a text-only fallback.
- Preserve the existing one-writer ownership model and reviewed
  cross-port/consumer propagation. Do not add cards to OSP/OOC or other
  consumers merely because the capability exists.

## Documentation-engine integration

The canonical card model should be renderer-neutral. Each engine adapter maps
it to its own navigation and include conventions. A generated page should
remain useful when images or client-side scripts are unavailable. The same
source facts must produce equivalent semantic content across engines, even if
the visual presentation differs.

No engine should publish automatically as a side effect of card generation.
Build and preview first; publication continues to use each engine's existing
authorization and deployment gates.

## Phased implementation

1. **Discovery and contract** — confirm CoderCards' current product behavior,
   official API/CLI/export options, terms, privacy policy, licensing, data
   retention, and whether a supported integration surface exists.
2. **Offline FSA contract** — define a JSON Schema, deterministic fixtures,
   evidence provenance rules, privacy policy, and static renderer tests.
3. **README adapter** — add optional cards to managed README regions with
   text-only fallback and no external runtime dependency.
4. **Documentation adapters** — implement one common renderer interface and
   add mdBook/MkDocs/Docusaurus/Pandoc/GitBook adapters as supported.
5. **Provider adapter (optional)** — only after official interface and privacy
   review; user-initiated, least-privilege, and disabled by default.
6. **Controlled rollout** — preview-only on a small allowlist, independent
   review, accessibility checks, then separately authorized publication.

## Explicit non-goals

This proposal does not authorize repository-wide activity harvesting,
contributor profiling, automatic OAuth linking, sending private data to
CoderCards, installing third-party code, adding secrets, changing README
ownership, automatic card publication, or modifying existing workflow
schedules. It does not register a new engine in the authoritative engine
registry or bind new workflows. Those require their own reviewed contracts and
governance approvals.

## Acceptance criteria

- A versioned, closed schema separates source facts, derived values, and
  generated presentation.
- Every displayed fact has provenance and an immutable source revision.
- Private data and credentials are excluded by construction and tested.
- Generation is deterministic for the same normalized input and renderer
  version.
- README managed-region and profile ownership rules are preserved.
- Markdown and all enabled documentation renderers have accessible,
  text-only fallbacks.
- No external service is required for offline validation.
- Provider use and publication remain disabled until separately reviewed and
  authorized.

## Offline contract delivered in the FSA proposal branch

The initial machine-readable contract and validator are now provided as
reviewable, offline-only artifacts:

- `schemas/documentation-card-v1.schema.json` is a closed JSON Schema. It
  requires a full immutable source commit SHA, field-level provenance, an
  allowlisted evidence class, and an accessible text fallback.
- `tests/fixtures/documentation-card-v1.json` is a deterministic example
  based only on checked-in public documentation.
- `scripts/validate_documentation_card.py` performs dependency-free structural
  and privacy checks. It rejects unknown fields, unpinned provenance,
  contributor-profile data, sensitive fact keys, credentials, private data,
  and publication-enabled cards.
- `tests/test_documentation_card_contract.py` covers the accepted fixture and
  negative cases for privacy, provenance, and unexpected fields.

Run the local checks with:

```bash
python3 scripts/validate_documentation_card.py tests/fixtures/documentation-card-v1.json
python3 -m unittest discover -s tests -p 'test_documentation_card_contract.py'
```

The validator is intentionally not a collector, provider client, renderer, or
publisher. It does not access GitHub, CoderCards, OAuth, network resources, or
workflow credentials. The sample card is illustrative and does not represent
a live activity feed or a claim about current repository status.

This implementation remains a proposal branch. It is not registered in the
authoritative engine registry, bound to workflows, or enabled for automatic
README/documentation publication. Independent review and separate registry,
workflow, provider, and publication approvals remain required.


## Offline Markdown renderer and README preview

The offline implementation includes `scripts/render_documentation_card.py`.
It validates a card before rendering and currently supports Markdown output.
This common Markdown artifact can be included by mdBook, MkDocs, Docusaurus,
Pandoc, or GitBook using each engine's normal include/page mechanism; those
engine-specific build adapters are not yet enabled.

Render a standalone card:

```bash
python3 scripts/render_documentation_card.py \
  tests/fixtures/documentation-card-v1.json \
  --output /tmp/fsa-documentation-card.md
```

To preview a README managed region, place these markers in a README template:

```markdown
<!-- FSA:DOCUMENTATION-CARD:START -->
<!-- FSA:DOCUMENTATION-CARD:END -->
```

Then render to a separate preview path:

```bash
python3 scripts/render_documentation_card.py \
  tests/fixtures/documentation-card-v1.json \
  --readme-template README.template.md \
  --output /tmp/README.preview.md
```

The command refuses to overwrite the README template, requires exactly one
ordered marker pair, preserves all content outside that region, and writes
only a separate preview artifact. It does not edit a repository README,
collect remote evidence, call CoderCards, or publish output. The current
renderer is Markdown-only; HTML/SVG, image export, and engine-specific build
adapters remain future work behind accessibility and security tests.
