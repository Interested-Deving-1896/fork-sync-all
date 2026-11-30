# GitHub Token Engine

## Purpose

The GitHub Token Engine is FSA's GitHub-specific credential adapter. It plugs
into the provider-neutral Git Platform Credential Audit & Renewal Exercise
Engine tracked by [issue #1234](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1234)
and the credential broker architecture in
[issue #905](https://github.com/Interested-Deving-1896/fork-sync-all/issues/905).

It is not a second credential registry and does not replace the shared
lifecycle, authorization, audit-evidence, dependency-mapping, or reporting
services.

## Ownership boundary

The provider-neutral credential engine owns:

- credential references and normalized lifecycle states;
- inventory completeness, evidence provenance and freshness;
- credential-to-consumer dependency mapping;
- policy, authorization decisions, renewal plans and audit trails;
- redacted reports and cross-platform reconciliation.

The GitHub adapter owns GitHub-native semantics and capability discovery:

- GitHub.com and explicitly configured GitHub Enterprise hosts;
- credential classification and provider-specific metadata;
- GitHub API authentication/identity checks when a safe runtime reference is
  authorized and available;
- GitHub App installation and permission preflight;
- Actions secret metadata where the caller is authorized;
- explicit supported, unsupported, and unknown operation declarations.

GitLab and other forge credentials remain in their own adapters. Shared
interfaces must not erase provider-native credential types or scope semantics.

## Credential classes

Keep these classes distinct:

- classic personal access token;
- fine-grained personal access token;
- GitHub App private key;
- GitHub App JWT;
- GitHub App installation access token;
- Actions `GITHUB_TOKEN`;
- OAuth token;
- deploy key.

An App private key, App JWT, and installation access token are not
interchangeable. Installation access tokens are short-lived (normally one
hour); do not describe them as non-expiring. Actions `GITHUB_TOKEN` is a
workflow-scoped token with its own permission and lifetime model.

## Security invariants

1. The adapter accepts and emits credential references and metadata only;
   secret bytes are resolved by an approved runtime broker.
2. Never accept secret values in workflow_dispatch inputs, chat, command-line
   arguments, source, issue bodies, logs, summaries, artifacts, or AI context.
3. Separate read/audit, credential creation, secret-store write, consumer
   propagation, cutover, and revocation permissions.
4. Prefer narrowly scoped, short-lived GitHub App installation tokens when
   the required installation and permissions are verified.
5. Do not combine unrelated PATs into one broad credential merely to simplify
   secret management. Separate by owner, purpose, host, and blast radius.
6. Missing expiry, missing permissions, stale evidence, inaccessible secret
   stores, or incomplete consumer discovery must remain unknown/incomplete;
   none is evidence of health.
7. A replacement must be validated and each consumer independently verified
   before cutover. Keep a tested rollback path. Retire the old credential only
   after a separate authorization gate passes.

## Initial implementation

The first implementation is a metadata contract and deterministic tests in
`scripts/credential_adapters/github_token.py`. It intentionally does not
create tokens, install GitHub Apps, read secret values, write Actions secrets,
propagate credentials, or revoke anything.

The Token Health Monitor remains an observation-only compatibility path.
The Rotate Secret Token workflow has been changed to fail closed and perform
no credential operation: the former `workflow_dispatch` input accepted a
replacement value that GitHub could retain in recorded workflow request
metadata. Runner log masking and edits to the local event file cannot erase
that record. The workflow now accepts no credential value and references no
secret; it emits a clear blocker and exits non-zero.

Do not re-enable live rotation until an independently authenticated,
approved secret-manager broker is implemented and tested. The broker must
support redaction, denial and recovery paths, and must not depend solely on
the credential being rotated. Keep secret writes, consumer cutover, rollback,
and revocation as separately authorized actions.

## Next stages

1. Add the shared schema and adapter conformance tests for GitHub and GitLab.
2. Implement an independently authenticated secret-manager handoff; the
   current rotation workflow is intentionally fail-closed until this exists.
   Test denial, redaction, recovery, and rollback behavior.
3. Add read-only GitHub identity, scope, installation and secret-metadata
   preflight with explicit coverage gaps.
4. Map every dependent workflow, repository, organization and mirror-chain
   consumer before renewal planning.
5. Add dry-run renewal plans, mocked secret-store writes, consumer canaries,
   rollback evidence and separately gated retirement.
6. Run observe-only in CI before any production credential mutation is
   considered.

Live credential creation, secret writes, app installation, consumer cutover,
and revocation remain separately authorized operations.
