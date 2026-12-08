# GitHub App & Token Management Engine

## Purpose

This engine provides two distinct but connected artifacts:

1. A **reusable GitHub App security profile**: a versioned desired baseline used by FSA onboarding for FSA-managed repositories and registered imports.
2. A **per-installation snapshot and permission planner**: compares observed installation metadata with the desired policy and emits a deterministic dry-run plan.

The profile is not an installation, credential, verified identity, or authorization grant. Every installation is independently checked and attested. An installation is eligible only for explicitly selected repositories that are already FSA-managed or registered imports; an App profile never grants access to an unregistered repository.

The candidate profile currently identifies the user-reported Fork-Sync-All Control Plane App (App ID 6079928). This ID and its owner identity still require authenticated GitHub read-back. The candidate is deliberately marked `candidate`, not verified.

## Profile lifecycle

- **Define:** version the desired permission baseline, allowed repository classes, disabled features, verification gates, and required human actions.
- **Validate:** run the offline profile validator and JSON Schema checks. This establishes structural consistency only.
- **Observe:** a future read-only GitHub collector must retrieve App metadata, owner identity, permission/event configuration, installation IDs, selected repository IDs, and pagination-complete state. It must record provenance and collection time without reading secret values.
- **Compare:** produce a deterministic profile-to-App and profile-to-installation drift report. Unknown or incomplete observations are never treated as compliant.
- **Attest:** independently verify App identity, installation owner, exact selected repository set, permissions, key/secret references, webhook endpoint challenge (if enabled), and policy revision. Each installation receives its own signed attestation.
- **Monitor:** periodically re-observe and compare; drift, stale evidence, revoked credentials, unknown repository membership, or missing attestations place the installation in a non-compliant/blocked state.
- **Authorize:** a verified profile or attestation never authorizes a write. Every privileged operation still requires a fresh exact operation-bound FSA #1011 decision and writer-boundary recheck.

The reusable profile is a baseline. Higher-privilege capabilities, if ever needed, must be separately named, reviewed, versioned, and scoped; do not silently broaden this baseline to make a feature work.

## Candidate baseline

The candidate profile is stored at `config/github-app-profile-fsa-candidate.json` and defined by `schema/github-app-profile.schema.json`.

- Selected-repository installations only; no “all repositories” installation.
- Only FSA-managed repositories and explicitly registered imports.
- Read-only Metadata, Contents, Actions, Checks, and Pull requests.
- No write permissions, webhook events, OAuth, Device Flow, or webhooks enabled.
- Per-installation owner approval and signed attestation required.
- Unknown, missing, stale, or inaccessible evidence is non-compliant, not a pass.

This is a conservative starting point, not a claim that these permissions are sufficient for every FSA workflow. Permission expansion requires endpoint/operation evidence and separate review.

## Automated vs human-required steps

Automation can validate schemas, compare observed state with the profile, calculate permission drift, verify evidence completeness and freshness, produce redacted reports, detect installation/repository drift, and block non-compliant onboarding. Future read-only collectors and monitors must be added only with complete pagination, provenance, rate-limit handling, and no secret-value access.

The following remain explicit human gates:

| Human action | Responsible role | Evidence required |
|---|---|---|
| Confirm App owner and App identity | App owner | Authenticated GitHub metadata read-back |
| Generate/rotate private key and approve custody | App owner | Secret-manager reference and public fingerprint; never the key |
| Approve exact repository selection for each installation | Installation owner | Installation ID, owner, selected repository IDs |
| Configure and verify webhook receiver, if later required | Security reviewer | TLS, challenge and delivery evidence; secret remains outside source control |
| Approve any permission expansion or privileged capability | App owner + security reviewer | Reviewed endpoint/operation justification and change plan |

The validator intentionally reports `verification_status=not_verified`, `installation_authorization=not_granted`, and `execution_enabled=false`. A human action being listed or a test passing does not complete that action.

## Safety contract

- No provider network client or API mutation exists in this version.
- No PAT, installation token, OAuth token, private key, webhook secret, or other credential value is accepted or emitted. Only validated opaque references and status metadata are allowed.
- The planner's input snapshots are caller-supplied and are not live evidence. Snapshot provenance, collection timestamp, API pagination, and independent verification remain future collector responsibilities.
- Every proposed operation requires owner approval and has `execution_enabled: false`.
- `--apply` is intentionally rejected. There is no token mint, revoke, rotate, permission update, App update, installation update, or repository-access writer.
- GitHub App configuration permissions and installation repository selection are separate control surfaces and require their respective owners.
- No candidate profile, passing validation, signed installation attestation, or successful authentication can replace FSA #1011 authorization.

## Run

```bash
python3 scripts/validate-github-app-profile.py config/github-app-profile-fsa-candidate.json
python3 scripts/github-app-token-management.py \
  --current current-app.json \
  --desired desired-app-policy.json \
  --output permission-plan.json
python3 -m unittest discover -s tests -p 'test_github_app_*.py' -v
```

The supplied `config/github-app-token-management-readonly.json` is an illustrative target snapshot, not a live inventory. Its installation ID is a placeholder and must be replaced with the real non-secret identifier before comparison.
