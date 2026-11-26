# Agnostic Git Platform Connector Engine

Status: contract foundation v1.0. No production adapters or route cutovers are enabled.

## Purpose and ownership

The connector is FSA's provider-access foundation for GitHub, GitLab, Gitea, Forgejo, and Codeberg. It standardizes provider identity, granular capability discovery, normalized operation results, and trust-boundary checks.

It does not own repository lifecycle policy, workflow authorization, PR/MR merge policy, mirror direction, or credential issuance. Those remain with Project Creation, Workflow Dispatch, merge, and synchronization engines. UAAPI remains the upstream API contract; FSA-API remains the FSA-facing API.

## Layers

1. Domain engines authorize and audit requested actions.
2. Connector contract defines provider-neutral operations and result/error envelopes.
3. Provider adapters implement native API paths, pagination, payload normalization, rate limits, and provider-specific metadata.
4. Shared transport enforces HTTPS, host trust, redirect policy, timeouts, bounded retries, response limits, and redacted diagnostics.
5. Credential broker/runtime supplies scoped credentials without returning or persisting them in connector objects.
6. Git data transport (fetch/push) is separate from hosting control-plane API authorization.

The initial Python module defines contract types and pure trust-boundary helpers only. It intentionally has no HTTP client and no credentials.

## Capability semantics

Every capability is instance-specific and operation-specific:

- native: provider supports the operation directly.
- emulated: adapter provides a tested implementation using multiple native operations.
- read_only: inspection is supported; mutation is not.
- unsupported: adapter has established that the operation is unavailable.
- unknown: no verified evidence; fail closed.

An absent capability record resolves to unknown. CLI presence, endpoint guesses, or support on another instance do not prove capability. PR and MR remain distinct capabilities.

## Trust and credential invariants

- Platform instances require HTTPS and an exact hostname (and non-default port, if used) in an explicit trust list.
- Instance URLs cannot contain userinfo, query, fragment, or API path suffixes.
- API targets and redirects must remain on the configured HTTPS origin.
- Credentials are supplied out-of-band by a credential broker; they are not fields on provider identity, capability records, or operation results.
- Never put tokens in clone URLs, Git remotes, process arguments, logs, audit events, or API responses. Use an approved credential helper or askpass transport with tightly scoped lifetime.
- Do not forward authorization across origins. Validate every redirect before forwarding any credential.
- Git fetch/push authorization is independent from hosting API permissions.
- Errors preserve retryable and ambiguous-outcome signals. Ambiguous mutations are not automatically retried.
- Provider error bodies and secret-bearing inputs must be redacted before diagnostics.

The URL helpers are defense-in-depth primitives, not a complete HTTP transport. Production transport must disable automatic cross-origin credential forwarding and validate every redirect hop itself.

## Existing implementation audit and migration

The current scripts/includes/platform-adapter.sh supports five provider identifiers and implements repository listing/existence, default branch, file reads, repository creation, rate-limit observations, and capacity observations. scripts/git-platform-sync.sh performs bare-clone and ref pushes. Separate GitHub API helpers and FSA-API repository/workflow/docs/deployment adapters also exist.

Security and correctness gaps identified:
1. The shell adapter embeds tokens in clone URLs; sync passes those URLs to Git and stores the destination as a remote. This can expose credentials through process inspection, remote configuration, diagnostics, or artifacts.
2. The generic API GET helper accepts an arbitrary URL while attaching configured authorization. Host/origin validation and redirect policy are not centralized.
3. Host overrides are not validated against an explicit trust registry.
4. Repository creation logic is duplicated across provider branches and other helpers.
5. Pagination, namespace identifiers, permissions, rate limits, visibility, default branches, and PR-vs-MR semantics need provider-specific conformance evidence.
6. Existing API routes should become compatibility facades only after operation-by-operation parity tests.

No legacy helper, route, workflow, credential, repository setting, or mirror behavior is changed by this contract-only milestone.

## Implementation sequence

1. Contract, capability vocabulary, provider identity, and pure trust-boundary tests.
2. Shared transport and credential-broker interface; redirect, timeout, size, retry, and redaction tests.
3. Provider adapter conformance suite and GitHub/GitLab/Gitea/Forgejo/Codeberg read-only adapters.
4. Inventory and parity tests for existing shell helpers and FSA-API routes.
5. Compatibility facade migration, then consumers in Workflow Dispatch and Project Creation.
6. CLI/API/OpenAPI and Dashboard capability visibility.
7. Disposable provider-instance E2E; separate review before any production enablement.

## Validation

Run: python -m unittest tests.test_agnostic_git_platform_connector -v

Tests perform no network calls or live provider mutations.
