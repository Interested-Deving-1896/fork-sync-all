# FSA Agnostic HandOff Engine

# Agnostic HandOff Engine (AHE)

## Purpose

AHE transfers artifacts and execution context between independently implemented engines and providers through a versioned, provider-neutral contract. It is a transport/orchestration boundary, not a build system, package manager, deployment engine, or authorization bypass.

## Shared contract

The canonical v1 contract is maintained by UAAPI at `schemas/agnostic-handoff/v1/handoff.schema.json`. Producers and consumers must validate the envelope before accepting a handoff. The contract carries sender/recipient identity, artifact name/media type/size/SHA-256/opaque locator, immutable provenance, authorization decision/reference, compatibility requirements, lifecycle state, and timestamps.

## Lifecycle

`pending → validated → staged → accepted`

Terminal alternatives are `rejected`, `expired`, and `failed`. Every transition is recorded with a stable handoff ID and an auditable result. Retries must be idempotent by handoff ID plus artifact digest. A consumer verifies the digest after retrieval and before use. A mismatch, missing provenance, expired request, unsupported schema, ambiguous destination, or denied authorization fails closed.

## Security invariants

- Never serialize tokens, passwords, private keys, cookies, signing material, or other secret values into an envelope, manifest, log, or artifact.
- Use opaque, access-controlled locators; resolve credentials only through the receiving provider's approved credential mechanism.
- Verify SHA-256, declared size, provenance, schema version, expiry, and destination compatibility before acceptance.
- Enforce least privilege, explicit destination allowlists, bounded size/time, replay protection, and audit records.
- No implicit install, execute, deploy, publish, merge, sign, load, boot, or destructive action. Handoff approval is not authorization to perform those downstream actions.
- Preserve original provenance and never silently rewrite source identity or qualification status.

## Direction and compatibility

The envelope supports push, pull, and bidirectional negotiation, but each adapter advertises only implemented modes. Architecture, OS family, consumer version, and capabilities are explicit requirements; unknown or conflicting requirements are rejected rather than guessed.

## Required tests

Schema positive/negative fixtures; missing and malformed digest; size mismatch; unsupported version; expired/replayed ID; denied/missing authorization; unknown destination; unavailable locator; incompatible architecture/capability; retry idempotency; secret-redaction scan; and terminal-state immutability.

## Non-goals for v1

No arbitrary remote command execution, shell interpolation, automatic installation, package-manager invocation, cross-trust-domain secret transfer, or automatic privilege escalation.


## FSA integration

FSA is the cross-repository and cross-provider orchestrator. It discovers eligible producers/consumers, plans a handoff, normalizes evidence, and records each transition. Provider-specific adapters remain behind the common interface; the engine must not infer support from a provider's mere presence.

Every mutating handoff must pass FSA Global Authorization Gate #1011 with an explicit policy decision and scoped approval. Read-only discovery/validation must remain read-only. Branch Updater, PR/MR, Issue, workflow, and repository-creation operations remain separate actions with their own authorization scopes; a handoff cannot grant them permission. Default to dry-run and deny-by-default. No cross-repository write, dispatch, publish, merge, deploy, or delete is implied by creating a handoff.

## FSA acceptance

Provide a provider-neutral CLI/API adapter, dry-run plan, evidence record, redaction, policy check, idempotency, and fixture-backed tests. The engine must use existing FSA adapters and avoid duplicating gh-api/gl-api transport logic.
