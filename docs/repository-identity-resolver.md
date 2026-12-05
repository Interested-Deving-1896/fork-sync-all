# Repository Identity Resolver

The Repository Identity Resolver is a read-only FSA engine for stable repository identity, classification evidence, and safe rename/reconciliation planning.

## Identity contract

A repository identity is the tuple **provider + host + immutable provider repository ID**. The provider's numeric/string repository ID is authoritative within that provider host. A GitHub node ID is retained as native corroborating metadata. Owner, namespace, full name, URLs, default branch, aliases, descriptions, and commit fingerprints are mutable locators or supporting evidence; none independently establishes identity.

This engine complements rather than replaces `scripts/includes/fsa-node-identity.sh`. That existing include describes the identity and chain position of an FSA *installation*. This engine describes individual repository objects and their relationships.

## Safety

- Read-only: no API discovery, rename, transfer, create, delete, import, or mirror write is performed.
- A missing immutable ID, duplicate provider-qualified ID, invalid registry, unknown identity, or target-name collision fails closed.
- Aliases explain historical names; they do not create identity.
- A rename plan is only a proposal. A separate executor would need explicit scoped authorization and a fresh preflight immediately before mutation.
- Secret values are never read or exported.

## Registry

The versioned JSON Schema is `schemas/repository-identity-registry.schema.json`. The example registry contains only the observed FSA GitHub repository identity; it deliberately does not invent IDs for other repositories. Populate additional records only from provider metadata responses and preserve native metadata.

Fields support role/generation classification and lineage relations: `forked-from`, `mirrors`, `imports-from`, `supersedes`, and `packages-from`. Unknown or conflicting roles should remain unresolved rather than guessed.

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

## Tests

Run:

```sh
python3 -m unittest discover -s tests -p 'test_repository_identity_resolver.py' -v
python3 -m json.tool schemas/repository-identity-registry.schema.json >/dev/null
python3 -m json.tool config/repository-identity-registry.example.json >/dev/null
```

## Penguins-Eggs Suite integration

The Suite should consume this engine's output after its repository IDs have been collected. Until then, names such as `oa-tools` and `penguins-eggs` remain candidate locators and intended aliases, not resolved identities. Distribution feeds remain a separate role. This first implementation intentionally does not perform repository discovery or rename operations.
