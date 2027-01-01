# Vouch constrained intake and gated writer architecture

**Status:** offline-first architecture proposal; no operational writer changes or activation.
**Authorization basis:** dedicated branch, design/contracts/tests, and draft PR only.
**Current residual risk:** .github/workflows/vouch-onboard.yml still has manual-dispatch and scheduled paths that can commit and push registry changes with privileged credentials. This proposal does not remove or activate those paths.

## 1. Security objective

Separate untrusted onboarding requests from every credential capable of changing the trust registry. Intake must be read-only and produce a bounded, immutable request record. A distinct authorization stage must produce an independently verifiable decision bound to the exact request digest, target repository, target ref, expected base commit, permitted operation, and expiry. Only a separately protected writer may turn a currently valid approval into a proposed change.

The writer's default output is a dedicated branch and pull request, never a direct write to main. No request payload, issue body, profile field, workflow input, or artifact may select executable code, a repository, a branch, a credential, or an arbitrary output path.

## 2. Trust zones and flow

1. **Public intake (untrusted):** accepts a narrow request; no contents-write permission, no registry token, no GitLab token, no deployment environment, and no write-capable checkout credential. It validates syntax and size, canonicalizes fields, calculates a canonical SHA-256 digest, and stores an append-only request artifact/record. It does not assert that claims are true.
2. **Evidence collection (read-only):** independently queries allowed provider APIs for profile/marker/org-membership evidence. Evidence records include provider, subject, observed-at, source URL or stable object identifier, result, and evidence digest. Missing, stale, conflicting, or unavailable evidence is not a pass.
3. **Authorization decision (separate principal):** a human or approved policy engine reviews the request and evidence. It emits a signed, immutable decision with a unique decision ID, reviewer identity, allowed action, exact request digest, exact repository/ref/base SHA, expiry, and replay-protection nonce. Intake cannot mint or modify this decision.
4. **Offline admission/planning:** validates schemas, policy, decision binding, evidence freshness, allowlisted fields, deterministic registry transformation, expected base SHA, and idempotency. It emits a plan and a proposed diff only. It has no credentials and no network dependency.
5. **Gated writer (protected environment):** re-fetches the request, evidence, approval, target repository/ref, and base SHA independently. It verifies the decision signature against pinned trusted keys, checks expiry/replay state, re-runs admission, and compares the recomputed plan digest. Any mismatch fails closed. Secrets are made available only to the final narrowly scoped job after all read-only checks pass.
6. **Publication:** writer creates a uniquely named branch and opens a PR. It does not push to the default branch, merge, enable auto-merge, alter settings, propagate mirrors, release, deploy, or modify credentials. Human merge remains a separate authorization and review boundary.

## 3. Request contract

schemas/vouch-intake-request.schema.json defines a versioned, bounded request. Unknown properties are rejected. The requester identity is an assertion, not proof. The request contains no approval fields, secrets, executable expressions, arbitrary repository/ref, or output path. The target is fixed by trusted policy, not by requester input.

Canonicalization rules:
- Normalize Unicode to NFC; trim only fields whose semantics permit trimming.
- Enforce UTF-8 byte limits and reject control characters except explicitly permitted whitespace.
- Normalize handles according to provider-specific rules; never infer identity from display names.
- Parse URLs, then enforce scheme/host/path allowlists; do not fetch arbitrary URLs.
- Serialize canonical JSON with sorted keys and fixed separators before SHA-256 hashing.
- Preserve the original submitted bytes separately for audit; never use them as executable input.

## 4. Authorization decision contract

schemas/vouch-authorization-decision.schema.json binds an approval or denial to one request digest and one exact operation. An approval is invalid if any binding differs, if the signature cannot be verified, if the key is not currently trusted, if it is expired, or if its nonce/decision ID has already been consumed. A decision is not an instruction to bypass policy; it is one required input to admission.

The schema describes the signed payload envelope; JSON Schema validation is not cryptographic signature verification. The verifier must use a pinned trust store, an explicitly defined canonical signing representation, algorithm allowlist, key validity/revocation checks, and test vectors. Never trust a public key supplied by the request or approval itself.

## 5. Writer admission invariants

All of these must hold before credentials are exposed:
- Repository numeric ID and full name match a static allowlist.
- Target branch and permitted paths are fixed by policy; no user-selected target.
- Request schema and decision schema validate with unknown fields rejected.
- Decision status is approved, signature is valid, and exact request digest/action/repository/ref/base SHA match.
- Decision is unexpired and not previously consumed; replay state is atomically reserved before publication.
- Evidence is fresh, complete, non-conflicting, and independently fetched.
- Current base SHA equals the approved expected base SHA; no implicit rebase or moving-target acceptance.
- Deterministic planner output digest matches the approved plan digest.
- Changed paths are a strict allowlist (registry data and generated trust index only); symlinks, submodules, workflow files, scripts, and policy files are rejected.
- Registry mutation is idempotent and rejects duplicate/conflicting identities.
- The writer runs trusted code from a pinned protected ref, never code from the request branch or artifact.
- Concurrency is serialized per registry; retries are idempotent and use compare-and-swap semantics.
- On any API outage, missing field, timeout, unexpected response, stale SHA, or partial failure: stop without publication and emit a redacted audit event.

## 6. Credential and workflow design

- Intake/evidence/planner jobs: contents: read at most; no long-lived provider tokens.
- Authorization: independent identity and signing key, ideally external approval service or protected environment attestation. The signing key is not available to intake or writer build steps.
- Writer: short-lived credential scoped to the single repository and branch/PR creation. Do not reuse broad SYNC_TOKEN or GITLAB_SYNC_TOKEN; do not expose credentials to checkout, dependency installation, tests, or untrusted artifacts.
- Prefer a GitHub App installation token with minimum repository and permission scope, minted only after admission. Never store tokens in request records, artifacts, logs, summaries, or PR bodies.
- No direct default-branch push. The writer creates a PR and then revokes/discards the token.
- Scheduled discovery may create read-only candidate requests only. It cannot approve or publish.
- Manual dispatch may select an existing request ID only; it cannot provide an arbitrary payload or toggle verification off.

## 7. Audit, replay, and recovery

Record immutable event IDs for request receipt, evidence observation, decision issuance, admission result, writer attempt, publication result, and revocation. Each event includes timestamp, actor/principal, correlation ID, input/output digests, policy version, and outcome. Redact personal data and credentials. Preserve a tamper-evident chain or append-only store with restricted writers.

Replay protection requires a durable, atomic consumed-decision ledger keyed by decision ID and nonce. A failed pre-publication attempt may release a reservation only when no publication side effect occurred and the release is itself audited. Once a branch/PR is created, retries must discover and reconcile that exact publication rather than create duplicates.

Recovery is forward-only: close or supersede invalid requests/decisions, preserve audit evidence, and issue a new decision against the new request/base digest. Never silently rewrite an approval or mutate a consumed decision.

## 8. Offline implementation status and rollout stages

The following offline-only implementation now exists in this PR:

- `scripts/vouch_offline.py` provides strict JSON parsing (duplicate-key rejection), NFC canonicalization, SHA-256 request/evidence/plan digests, schema validation, evidence-shape and freshness checks, deterministic plan-only generation, and Ed25519 decision-signature verification.
- The planner is deliberately limited to individual Tier 3 entries, fixes the repository ID/name, target ref, registry path, and operation in code, rejects duplicate handles, constrains profile hosts, and always emits `publication_enabled=false` and `writes_performed=0`.
- The verifier checks the exact request and recomputed plan digest, fixed repository/ref/path policy, decision expiry, signature algorithm, and a caller-supplied trusted public-key snapshot. It fails closed if the pinned `cryptography` dependency is unavailable.
- `requirements-vouch-offline.txt` pins the verifier/test dependencies. The existing read-only `validate-config.yml` PR validation installs these dependencies before running the repository test suite. It does not expose secrets or grant write permissions.

Important limits: the evidence envelope is treated as supplied evidence; this code validates its shape, digest format, binding, allowlisted source URL, and freshness but does not fetch provider data or independently prove the underlying claim. Trusted-key validity/revocation management is external to this offline function. The consumed-decision input is only a read-only snapshot: there is no durable atomic nonce/decision ledger or replay reservation. The planner and verifier perform no network calls, filesystem writes, Git operations, credential access, or publication. A verified decision is not writer authorization: the result explicitly keeps publication disabled.

A. **Offline contracts and threat model:** implemented in this PR.
B. **Offline planner:** implemented as deterministic plan-only output; evidence collection and provider adapters remain future work.
C. **Offline Ed25519 verifier:** implemented against caller-supplied pinned keys; key lifecycle and durable replay protection remain future work.
D. **Read-only intake/evidence collection:** not implemented.
E. **Protected PR writer:** not implemented.
F. **Shadow evaluation:** not implemented.
G. **Separate activation authorization:** still required before workflow wiring, credentials, environment protection, or any live writer activation.

Acceptance still requires independent evidence adapters, trusted-key lifecycle/revocation, durable atomic replay prevention, adversarial tests for concurrent writers and partial publication, and a separately authorized protected writer. Tests must prove that skipped/unknown checks never count as success.

## 9. Explicit non-goals and boundaries

This proposal does not change vouch-onboard.yml, the existing registry, secrets, GitHub App permissions, branch protection, environment settings, CODEOWNERS, mirrors, releases, or deployments. It does not enable public self-service, scheduled auto-registration, verification bypass, direct main pushes, merge automation, or production use of an authorization key. The existing manual/scheduled writer remains a known residual risk until separately replaced and validated.
