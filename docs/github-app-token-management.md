# GitHub App & Token Management Engine

## Purpose

This engine provides two distinct but connected artifacts:

1. A **reusable GitHub App security profile**: a versioned desired baseline for FSA-managed repositories, FSA mirror nodes, registered imports, template-provisioned consumers, and explicitly authorized UAAPI downstream repositories.
2. A **per-installation snapshot and permission planner**: compares observed installation metadata with the desired policy and emits a deterministic dry-run plan.

The profile is bound to FSA's canonical vendor identity, `fsa.vendor.fork-sync-all`, version `1.0.0`, owned by `Interested-Deving-1896/fork-sync-all` under the Vendor Interoperability contract (#1205) and canonical repository-layout contract (#1382). This identity is intended to remain stable across every FSA-managed, FSA-mirrored, FSA-imported, and FSA-template-provisioned repository relationship.

The profile is not an installation, credential, verified identity, or authorization grant. Every installation is independently checked and attested. An installation is eligible only for explicitly selected repositories in one of the registered classes; an App profile never grants access to an unregistered repository.

The intended topology is one FSA-managed GitHub App shared by FSA, UAAPI, FSA-managed repositories, mirrors, registered imports, template consumers, and explicitly authorized UAAPI downstream repositories. This is one App identity and one credential-management implementation, not a second UAAPI-specific App. UAAPI remains the canonical provider-neutral API; FSA-API orchestrates the shared integration; FSA #1011 remains the sole privileged-operation authorization authority.

The candidate profile currently identifies the user-reported Fork-Sync-All Control Plane App (App ID 6079928). This ID and its owner identity still require authenticated GitHub read-back. The candidate is deliberately marked `candidate`, not verified.

## Permanent vendor binding and repository classes

The candidate profile's `vendor_binding` pins:
- `vendor_id=fsa.vendor.fork-sync-all`
- `vendor_version=1.0.0`
- authority repository `Interested-Deving-1896/fork-sync-all`
- Vendor Interoperability owner issue #1205
- canonical layout identifier `fsa.repository`

The App profile requires all four FSA relationship classes:
- `fsa_managed`: FSA-managed repositories.
- `fsa_mirrored`: admitted FSA mirror-chain repositories; source-to-mirror direction and protected-target policy remain authoritative.
- `fsa_imported`: registered imports; upstream source ownership, provenance, license and source revisions remain intact. FSA identity records the relationship and does not authorize writes to upstream sources.
- `fsa_template_consumer`: repositories provisioned or maintained by FSA template/propagation engines; consumer-owned files and target-specific exclusions remain protected.
- `uaapi_downstream`: explicit UAAPI downstream scope, subject to independent OSP/OOC installation-owner approval.

A repository must not be classified from its name, organization, fork status, or an FSA marker alone. Its relationship must be admitted by the relevant canonical registry/policy and bound to provenance evidence. Missing or ambiguous classification is blocked. The identity and class do not grant GitHub App installation, permissions, repository access, or mutation authority.

## Profile lifecycle

- **Define:** version the desired permission baseline, canonical vendor binding, allowed repository classes, disabled features, verification gates, and required human actions.
- **Validate:** run the offline profile validator and JSON Schema checks. This establishes structural consistency only.
- **Observe:** a future read-only GitHub collector must retrieve App metadata, owner identity, permission/event configuration, installation IDs, selected repository IDs, and pagination-complete state. It must record provenance and collection time without reading secret values.
- **Compare:** produce a deterministic profile-to-App and profile-to-installation drift report. Unknown or incomplete observations are never treated as compliant.
- **Attest:** independently verify App identity, installation owner, exact selected repository set and relationship classes, permissions, key/secret references, webhook endpoint challenge (if enabled), and policy revision. Each installation receives its own signed attestation.
- **Monitor:** periodically re-observe and compare; drift, stale evidence, revoked credentials, unknown repository membership, or missing attestations place the installation in a non-compliant/blocked state.
- **Authorize:** a verified profile or attestation never authorizes a write. Every privileged operation still requires a fresh exact operation-bound FSA #1011 decision and writer-boundary recheck.

The reusable profile is a baseline. Higher-privilege capabilities, if ever needed, must be separately named, reviewed, versioned, and scoped; do not silently broaden this baseline to make a feature work.

## Candidate baseline

- Selected-repository installations only; no “all repositories” installation.
- All four FSA repository classes and the dedicated `uaapi_downstream` class are eligible categories; each installation must still select exact repositories.
- For UAAPI downstreams, the only intended targets are `OpenOS-Project-OSP/unified-agnostic-api` and `OpenOS-Project-Ecosystem-OOC/unified-agnostic-api`; each organization must independently install/authorize the same App and select only its exact UAAPI repository.
- Read-only Metadata, Contents, Actions, Checks, and Pull requests.
- No write permissions, webhook events, OAuth, Device Flow, or webhooks enabled.
- Per-installation owner approval and signed attestation required.
- Unknown, missing, stale, or inaccessible evidence is non-compliant, not a pass.

The UAAPI class is an eligibility category in the desired profile, not an installation grant. It does not let the FSA account install the App into OSP or OOC, select repositories in those organizations, or bypass their organization owners. The profile does not include either downstream installation as verified or authorized.

This is a conservative starting point, not a claim that these permissions are sufficient for every FSA workflow. Permission expansion requires endpoint/operation evidence and separate review.

## Automated vs human-required steps

Automation can validate schemas, compare observed state with the profile, calculate permission drift, verify evidence completeness and freshness, produce redacted reports, detect installation/repository drift, and block non-compliant onboarding. Future read-only collectors and monitors must be added only with complete pagination, provenance, rate-limit handling, and no secret-value access.

The following remain explicit human gates:

| Human action | Responsible role | Evidence required |
|---|---|---|
| Confirm App owner and App identity | App owner | Authenticated GitHub metadata read-back |
| Generate/rotate private key and approve custody | App owner | Secret-manager reference and public fingerprint; never the key |
| Approve exact repository selection for each installation | Installation owner | Installation ID, owner, selected repository IDs and relationship classes |
| Authorize OSP UAAPI downstream installation | OSP installation owner | Independent App installation/authorization, exact OSP UAAPI repository selection, signed attestation |
| Authorize OOC UAAPI downstream installation | OOC installation owner | Independent App installation/authorization, exact OOC UAAPI repository selection, signed attestation |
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

## Per-installation attestation envelope

The schema at `schema/github-app-installation-attestation.schema.json` defines a versioned, signed-evidence envelope for one concrete installation. The validator at `scripts/validate-github-app-installation-attestation.py` performs offline structural and cross-binding checks:

- binds the attestation to the exact candidate profile ID, version, and canonical SHA-256 digest;
- binds the App ID/slug and App owner to the profile;
- binds one installation ID, an explicit selected-repository set with unique positive repository IDs, and an installation-owner approval for that account;
- records observed permission/event/feature state, pagination-complete authenticated metadata evidence, owner-identity evidence, permission review, and a non-secret key-custody reference/public fingerprint;
- requires a verified receiver challenge if a webhook is observed enabled;
- checks timezone-aware validity timestamps and a canonical signed-payload digest; and
- accepts only an Ed25519 signature envelope shape.

**Important:** this is not cryptographic signature verification. The validator deliberately reports `signature_status=not_cryptographically_verified`, `installation_verification=not_verified`, `installation_authorization=not_granted`, and `execution_enabled=false`. Signature/key validity and revocation must be checked by the separately owned FSA trusted-verifier path (#1462); current GitHub evidence and installation ownership still require independent authenticated verification. This contract does not collect GitHub data, inspect private-key material, install or modify an App, or grant #1011 mutation authority.

### Malformed-input handling

The installation-attestation validator rejects duplicate JSON object keys, non-object nested sections, malformed permission values, invalid canonical JSON values (including non-finite numbers), invalid timestamps, and malformed signature encodings. These are structural checks only: a structurally valid digest or Ed25519-shaped value is not proof of signature authenticity. Any malformed or incomplete input must remain blocked and must never enable execution.
