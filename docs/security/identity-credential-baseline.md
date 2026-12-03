# FSA identity, credentials and security baseline

Status: implementation baseline and audit plan. This document does not certify existing workflows or credentials as secure.

## Purpose

FSA coordinates repository and workflow operations across GitHub, GitLab and other providers. Identity must be explicit at every boundary. A successful API call is not proof that the credential was appropriately scoped, the actor was authorized, or the resulting change was verified.

## Credential classes

1. **GitHub Actions runtime identity:** prefer the job-scoped `GITHUB_TOKEN` with explicit, minimal `permissions:` for each job. Use read-only permissions by default; grant contents, pull-requests, issues, actions, deployments or packages only to jobs that need them.
2. **GitHub App installation identity:** prefer short-lived installation tokens for cross-repository automation. Restrict installation repository selection and permissions to the smallest operational set.
3. **Personal access tokens:** treat classic and fine-grained PATs as exceptional compatibility credentials. Record owner, purpose, resource boundary, permissions, creation/expiry, rotation owner and dependent workflows in a metadata registry. Never store token values or reversible token encodings in that registry.
4. **GitLab tokens and deploy credentials:** use the narrowest project/group scope and role; prefer short-lived job tokens or workload identity where supported. Separate read, write, administration and release identities.
5. **External provider credentials:** keep provider-specific credentials behind named adapters and explicit scopes. Do not reuse a GitHub or GitLab credential as a universal engine credential.

## Mandatory controls

- No credential values in Git, workflow artifacts, logs, issue bodies, support bundles, caches, generated documentation or command-line arguments.
- Mask secrets before any diagnostic output; redaction is defense in depth, not permission to log raw payloads.
- No `pull_request_target` write path that executes untrusted pull-request code with privileged credentials.
- Pin third-party Actions to reviewed immutable commit SHAs; review updates and permissions as code.
- Every workflow declares minimum `permissions:`; avoid repository-wide write defaults.
- Separate read-only discovery, plan, approval, apply and independent verify stages.
- Require environment protection and explicit approval for production, organization-wide, destructive, credential-rotation and mirror-write operations.
- Use concurrency/idempotency controls for writes; record actor, run, target, intent, approval, result and verification without recording secrets.
- Fail closed when identity, scope, expiry, audience, repository boundary or authorization cannot be established.
- Revoke credentials promptly on suspected exposure, owner departure, scope change or purpose completion. Rotation must not silently broaden permissions.

## PAT and token lifecycle

The registry stores metadata only: opaque identifier, provider, credential class, owner/service principal, purpose, scope summary, allowed repositories/projects, created/expiry timestamps, rotation/revocation procedure, dependent workflows and last verification timestamp. It must never store token material, token prefixes beyond provider-approved identifiers, or secret values.

Expiry monitoring may create alerts but must not claim a token is valid merely because an expiry date is in the future. Verification should use a non-destructive, minimum-scope identity query and report only identity, granted scope where available, expiry and result. Rotation is a two-phase operation: provision and verify replacement, switch consumers, verify consumers, then revoke old credential. On failure, preserve the known-good credential and stop; never revoke first.

## Evidence and verification

Each automated operation should produce a redacted evidence record with: provider, actor identity, credential class/opaque ID, requested scope, effective permission evidence, target, policy decision, approval reference, run/commit identifiers, operation, before/after fingerprints where safe, verification result and timestamp.

Security checks should cover secret scanning, dependency and action pinning, workflow permission audits, shell injection/input validation, artifact redaction, token expiry metadata, negative authorization tests, replay/idempotency and provider-adapter contract tests.

## Implementation sequence

1. Inventory every credential consumer and workflow permission; classify read/write/admin and production impact.
2. Audit existing token-health and rotation workflows for secret exposure, scope escalation, false validity assumptions, safe cutover and revocation behavior.
3. Establish provider-neutral identity, credential metadata, authorization decision and evidence schemas.
4. Migrate workflows to least-privilege job permissions and short-lived identities where supported.
5. Add dry-run, approval gates, independent verification and rollback for write operations.
6. Add scheduled drift/expiry checks and incident response/revocation runbooks.
7. Prove the controls with negative tests and disposable repositories/projects before enabling broad automation.

## Current limitations

This baseline is a design and audit contract, not evidence that all FSA workflows have been inspected or remediated. Existing PATs, GitLab tokens, organization secrets and GitHub App installations are not visible through ordinary repository contents and must not be inferred from workflow names. Credential values must never be requested in chat or committed to an issue.

## Initial workflow audit finding — credential rotation

A first-pass read of `.github/workflows/rotate-token.yml` found that the workflow accepts the replacement credential as a required `workflow_dispatch` input (`token_value`). The workflow masks the value in runner logs and removes it from the runner's local copy of `GITHUB_EVENT_PATH`, but that local edit cannot erase the original workflow-dispatch event/input from GitHub's service-side run record. A manually supplied credential is therefore not equivalent to an Actions secret or a dedicated secret-manager write channel.

**Risk treatment:** do not use this workflow to submit high-value production credentials until the input channel and retention exposure have been reviewed and replaced with a secure out-of-band mechanism. The masking step is useful defense in depth but must not be treated as proof that the input is absent from run metadata. This review did not inspect any actual secret values or secret-store contents and did not trigger the workflow.

The workflow also grants `contents: write` to the rotation job for tracked expiry updates. That permission should be separated from the secret-update capability where practical, so the job performing a secret write does not receive unrelated repository write authority. The exact minimum permissions and cutover design require tests before changing the workflow.
