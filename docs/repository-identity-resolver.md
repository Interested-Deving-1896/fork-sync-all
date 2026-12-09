# Repository Identity Resolver

The Repository Identity Resolver is a read-only FSA engine for stable repository identity, classification evidence, and safe rename/reconciliation planning.

## Identity contract

A repository identity is the tuple **provider + host + immutable provider repository ID**. The provider's numeric/string repository ID is authoritative within that provider host. A GitHub node ID is retained as native corroborating metadata. Owner, namespace, full name, URLs, default branch, aliases, descriptions, and commit fingerprints are mutable locators or supporting evidence; none independently establishes identity.

This engine complements rather than replaces `scripts/includes/fsa-node-identity.sh`. That existing include describes the identity and chain position of an FSA *installation*. This engine describes individual repository objects and their relationships.

## Safety

- Read-only: no API discovery, rename, transfer, create, delete, import, or mirror write is performed.
- A missing immutable ID, duplicate provider-qualified ID, invalid registry, unknown identity, or target-name collision fails closed.
- Aliases explain historical names; they do not create identity.
- `intended_future_full_name` is planning metadata only and never proves identity or repository equivalence.
- A rename plan is only a proposal. A separate executor would need explicit scoped authorization and a fresh preflight immediately before mutation.
- Secret values are never read or exported.

## Registries

The versioned JSON Schema is `schemas/repository-identity-registry.schema.json`.

- `config/repository-identity-registry.example.json` is the minimal FSA identity example.
- `config/penguins-eggs-repository-identity.json` records the eight current GitHub repository identities observed for the Suite project: the Suite control plane, next and legacy backend candidates, integration/frontend projects, and separate distribution feeds.
- The next/legacy names are explicitly *intended future names*, not current names. No repository is renamed by this registry.
- The two feed repositories are classified as `distribution-feed`, not source backends.
- Repository IDs and node IDs are provider metadata. Submodule gitlink identity, license compatibility, package signing-key validity, and complete source provenance remain separate audit gates.

Fields support explicit lineage relations: `forked-from`, `mirrors`, `imports-from`, `supersedes`, and `packages-from`. `--audit-lineage` checks exact, provider-scoped current-name references for missing targets, ambiguity, self-reference, duplicate edges, and cycles. It never infers edges from names or aliases. Unknown or conflicting relationships remain unresolved rather than guessed.

`normalize_provider_record()` provides pure GitHub/GitLab-compatible field normalization from provider API payloads into the common identity shape. It requires an immutable provider ID and qualified current name; it does not make network calls. `verify_rename_observation()` compares a caller-supplied post-operation observation against the expected immutable ID and full name. It is a verification primitive, not a rename executor.

## CLI

```sh
python3 scripts/repository_identity_resolver.py \
  --registry config/repository-identity-registry.example.json \
  --provider github --host github.com --repository-id 1168744302

python3 scripts/repository_identity_resolver.py \
  --registry config/repository-identity-registry.example.json \
  --provider github --host github.com --repository-id 1168744302 \
  --plan-rename Interested-Deving-1896/fork-sync-all-next
```

The second command emits a dry-run plan only. A successful plan is not permission to execute it.

Audit explicit lineage without making provider calls:

```sh
python3 scripts/repository_identity_resolver.py \\
  --registry config/penguins-eggs-repository-identity.json --audit-lineage
```

The provider normalizer and post-rename verifier are exposed as library functions so a separately authorized provider adapter can supply fresh observations.

## Tests

Run:

```sh
python3 -m unittest discover -s tests -p 'test_repository_identity_resolver.py' -v
python3 -m json.tool schemas/repository-identity-registry.schema.json >/dev/null
python3 -m json.tool config/repository-identity-registry.example.json >/dev/null
python3 -m json.tool config/penguins-eggs-repository-identity.json >/dev/null
```

## Penguins-Eggs Suite integration

The Suite can consume this registry as the initial identity map. It should preserve the distinction between current identity, historical aliases, and intended future names. The rename sequence must be planned in order: legacy `penguins-eggs` to `penguins-eggs-legacy`, then next-generation `oa-tools` to `penguins-eggs`. The second target remains occupied until the first operation is separately approved and verified. No rename, import, mirror write, or upstream write is performed by this engine.


## Read-only provider discovery

`scripts/repository_identity_provider_discovery.py` supplies a live metadata observation to the pure normalizer. It issues **GET only** requests for a single repository and does not update the registry or call any mutation endpoint.

Examples:

```sh
export FSA_GITHUB_TOKEN=...
python3 scripts/repository_identity_provider_discovery.py \
  --provider github --repository Interested-Deving-1896/fork-sync-all

export FSA_GITLAB_TOKEN=...
python3 scripts/repository_identity_provider_discovery.py \
  --provider gitlab --repository group/subgroup/project

# Self-managed GitLab requires an explicit HTTPS API root.
python3 scripts/repository_identity_provider_discovery.py \
  --provider gitlab --api-root https://gitlab.example/api/v4 \
  --repository group/project
```

The default token variables are `FSA_GITHUB_TOKEN` and `FSA_GITLAB_TOKEN`; `--token-env` can select a separately managed environment variable. GitHub uses a Bearer authorization header; GitLab uses its `PRIVATE-TOKEN` header. Tokens are never accepted as command-line values, printed, or stored in registry output. Missing tokens permit only endpoints that the provider makes public. HTTP 403/429 responses are reported as access/rate-limit restrictions with a numeric retry hint when supplied; response bodies are deliberately not echoed.

The adapter validates HTTPS API roots, requires a qualified repository locator, and normalizes the returned immutable provider ID through `normalize_provider_record()`. It does not follow arbitrary pagination links because this initial slice discovers one repository, not an organization-wide inventory. Organization/group enumeration, reference scanning, webhook inventory, and any write executor remain separate scoped work items.


## Local reference inventory

`scripts/repository_identity_reference_inventory.py` scans explicitly supplied local files/directories for current names, historical aliases, intended future names, and known repository URLs in the registry. It categorizes findings as workflow/CI, submodule, package metadata, documentation/badge, or source/configuration references.

Example:

```sh
python3 scripts/repository_identity_reference_inventory.py \
  --registry config/penguins-eggs-repository-identity.json \
  --root .github --root scripts --root config --root docs --root README.md
```

The report contains file paths, line numbers, repository association, locator, and category; it never emits matched source lines. Secret/credential/key/certificate/environment-named files and common generated/vendor directories are excluded, and files above the size limit are skipped. This is a local static inventory, not a proof that a reference is active or safe to rewrite. Human review is required before updating references. Remote webhook settings, encrypted/secret values, private inaccessible repositories, external package registries, and submodule gitlink provenance are outside this scanner's visibility and must be audited through their respective authorized APIs or source records.


## Paginated owner/group discovery

`scripts/repository_identity_scope_discovery.py` extends the single-repository observer to a bounded, read-only inventory of one GitHub user/organization or one GitLab group. It:

- Determines whether a GitHub owner is a user or organization before selecting the corresponding repository collection endpoint.
- Lists GitLab group projects with subgroup inclusion and shared projects excluded by default.
- Follows GitHub `Link: rel="next"` and GitLab `X-Next-Page` pagination, with a configurable maximum of 1–100 pages (default 50).
- Normalizes each observed repository using the immutable provider ID and deduplicates repeated provider-qualified identities.
- Returns `status: partial` and a nonzero exit status when the page cap is reached; it never presents a truncated inventory as complete.
- Validates pagination links against the configured HTTPS API origin and never prints token values or raw provider error bodies.

Examples:

```sh
export FSA_GITHUB_TOKEN=...
python3 scripts/repository_identity_scope_discovery.py \\
  --provider github --scope Interested-Deving-1896 --max-pages 50

export FSA_GITLAB_TOKEN=...
python3 scripts/repository_identity_scope_discovery.py \\
  --provider gitlab --scope group/subgroup --max-pages 50
```

This remains metadata discovery only. It does not enumerate organization secrets, webhooks, deploy keys, collaborators, or private settings, and it does not change repository state. A complete result means the provider's paginated repository collection was exhausted under the caller's visibility and permissions; it is not proof that inaccessible or hidden repositories do not exist. Rate limits and permission failures remain explicit blockers rather than being silently treated as an empty inventory.
