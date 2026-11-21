# Provider-neutral Preflight and Postflight engines

**Status:** deterministic offline core plus read-only snapshot normalization. Not a
production interception, authorization, dispatch, or remediation service.

## Architecture

FSA exposes two independently callable evaluators over one operation identity:

1. Preflight evaluates declared requirements and collected evidence before an
   operation. It reports readiness, missing evidence, uncertainty, blockers and
   warnings. A ready result is not permission to execute.
2. Postflight correlates the same operation, target and pinned revision with
   reported acceptance-criterion outcomes and supporting evidence. It reports
   passed, failed, partial, inconclusive or unverifiable results and follow-up needs.

The shared operation and result contracts are defined in
schemas/operation-lifecycle-v1.schema.json. The deterministic implementation is
scripts/operation_lifecycle.py. The JSON interface is
scripts/operation_lifecycle_cli.py.

## Evidence rules

Evidence IDs must be unique. Evidence revisions must match the operation's
pinned revision; mismatches are downgraded to stale and cannot produce a ready
preflight or successful postflight. Declared and inferred evidence can inform a
preflight but produce a warning rather than a clean-ready result. Postflight
requires supporting evidence: empty, stale, incomplete, inaccessible, unknown,
declared-only or inferred-only evidence cannot be reported as a verified pass.
Contradictory evidence blocks preflight and fails postflight.

Result digests exclude evaluation timestamps so identical substantive inputs
produce stable digests. Timestamps remain in the result as audit metadata.

## Read-only evidence adapters

scripts/operation_evidence_adapters.py defines explicit input adapters for
Origins, GitHub, GitLab, CI, artifacts, runners, Android and Samsung evidence.
They accept caller-supplied immutable JSON snapshots and normalize an allowlist
of evidence kinds into the shared lifecycle contract. They do not perform
network requests, read credentials, invoke providers, or mutate provider state.

Snapshot digests detect accidental or post-capture content changes; they do not
authenticate the source or prove that a claim is true. Accordingly, provider
claims marked observed or human_approved are downgraded to declared until a
separate trusted collector/attestation path independently verifies them.
Contradictions and incomplete/stale/unavailable states remain conservative.
Unknown adapter IDs, evidence kinds, malformed timestamps, duplicate IDs,
revision mismatches and digest tampering are rejected or downgraded. These
adapters are an offline normalization seam, not live provider integrations.

## Safety and authority

- The core and snapshot adapters are offline and perform no network, credential,
  model, workflow or repository action.
- Preflight never authorizes an operation. Existing Global Authorization Gate,
  human approvals, protected workflows and canonical budget/quota controls remain
  authoritative.
- Postflight never repairs, rolls back, signs, publishes, flashes or deploys.
  Remediation is a separate operation with its own preflight and authorization.
- Origins remains the provenance authority. Code Archaeology, topology/linkage,
  artifact attestation and budget systems remain authoritative in their domains.
  Adapters may present their evidence; the core does not replace those authorities.
- Agent-generated observations are untrusted unless independently verified.

## Samsung downstream profile

Samsung is a downstream policy profile, not a fork of the generic engine.
The Samsung and Android adapters accept metadata claims for device/model/variant,
pinned Android base, firmware source and redistribution permission, One UI/CSC,
kernel/vendor/userspace compatibility, OTA metadata, filesystem/package artifacts
and servicing stages. Proprietary firmware handling, signing, physical-device
writes, Odin/Heimdall/Thor/ragnaroek operations, release and deployment remain
separately permissioned and gated. Offline fixtures must not require proprietary
firmware.

## Current limitations and next integration steps

This slice validates the operation/evidence contract, evaluates supplied
evidence, and normalizes offline snapshots. It does not yet collect evidence
from GitHub/GitLab, Origins, CI, artifacts, runners, Android/AOSP or Samsung
systems. It does not yet bind to the existing budget governor or Global
Authorization Gate. Live collectors and authority integrations must be added
incrementally and tested against their canonical authorities before the engine
can be called end-to-end or production-ready.

The Origins-first agent contract in PR #1058 is one optional evidence source,
not a second lifecycle authority. PR #1054 supplies the shared Origins parser
foundation. Keep both dependencies stacked and reviewed independently.
