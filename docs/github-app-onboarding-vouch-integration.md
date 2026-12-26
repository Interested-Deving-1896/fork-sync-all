# GitHub App Installation bridge for onboarding and vouch

## Purpose

Connect the candidate FSA GitHub App profile (PR #1431) to the existing repository onboarding and contributor-vouch workflows without creating a second identity, credential, trust, or authorization system.

The bridge is consumed by:

- `.github/workflows/onboard-repo.yml` — repository enrollment/onboarding context.
- `.github/workflows/vouch-onboard.yml` — human vouch registration context.
- `.github/workflows/vouch-manage.yml` — human vouch change context.
- `.github/workflows/vouch-check-pr.yml` — contributor trust-gate context.

## Separation of responsibilities

1. **GitHub App profile and installation attestation** identify the candidate App, installation owner, selected repository IDs, relationship classes, and supplied permission evidence.
2. **Repository onboarding** reports whether the target repository appears in the candidate installation evidence. It does not treat that evidence as permission to configure the repository.
3. **Human vouch** remains owned by the existing vouch registry, `VOUCHED.td`, tier rules, and maintainer review. App installation never creates or changes a human vouch record or trust tier.
4. **PR vouch checks** continue to evaluate contributor identity, vouch status, sensitive paths, and collaborator policy independently. App evidence is supplemental telemetry only.
5. **Credential issuance and provider operations** remain separate. This bridge does not mint installation tokens, dispatch workflows, modify installations, or perform repository writes.
6. **FSA #1011** remains the sole authorization authority. An installation attestation cannot authorize a protected operation.

## Runtime contract

Run `python3 scripts/github-app-onboarding-vouch-bridge.py --repository OWNER/REPO [--principal LOGIN]`.

The command emits a redacted JSON observation and a GitHub Actions step summary when `GITHUB_STEP_SUMMARY` is set. Evidence states are `missing`, `invalid`, `target_not_in_candidate_attestation`, or `candidate_structurally_valid_unverified`.

Even the last state is explicitly **not verified**: the existing attestation validator checks structure, cross-bindings, time bounds, and payload digest but does not verify Ed25519 signatures or authenticate GitHub metadata. A separate live verifier and owner-approved installation evidence are prerequisites for any later activation.

## Activation prerequisites (not performed)

- Authenticated GitHub App and installation metadata read-back, with complete pagination.
- Independent App-owner and installation-owner identity/approval verification.
- Cryptographic Ed25519 signature verification using a trusted key and revocation/rotation policy.
- Verified repository-ID-to-canonical-source mapping and current permission review.
- Secret custody and a separately reviewed short-lived token broker.
- Explicit #1011 operation-bound authorization and writer-boundary enforcement.

No token, secret, private key, installation mutation, permission change, live dispatch, merge, deployment, or mirror propagation is part of this integration.
