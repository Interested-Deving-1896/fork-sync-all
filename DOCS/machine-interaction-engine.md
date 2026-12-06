# Machine Interaction Engine

**Status:** offline implementation proposal; not registered or operational.

## Purpose

The Machine Interaction Engine is a provider-neutral capability family for machine discovery, inspection, reading, diagnosis, planning, controlled writes and independent verification. It composes existing FSA authorities; it is not a second control plane.

## Capability map

| Capability | Responsibility | Boundary |
|---|---|---|
| Machine Audit | Inventory, evidence classification, configuration/integrity assessment and coverage | Read-only; reports unknown/inaccessible/stale separately |
| Machine Read | Bounded retrieval of machine state and metadata | Read-only adapter contract; no write fallback |
| Machine Resolve | Diagnosis, root-cause hypotheses, impact and remediation plans | Delegates repair to existing owners |
| Machine Write | Machine-specific operation request/plan and writer-boundary adapter contract | No live adapter in this slice; fresh #1011 authorization and #1240 mutation ownership required |
| Machine Verified | Independent read-back and postcondition verification | Does not trust writer success; reuses #1237/#1248 and #1059 |

Supporting extension points: Discovery & Inventory, Identity & Classification, Capability Detection, Diagnostics, Session & Connectivity, Recovery Planning, and Attestation Consumption. Preflight/Postflight is owned by #1059 and is reused rather than duplicated.

## Lifecycle composition

`#962` owns the outer lifecycle:

`discover → audit/read → diagnose → immutable plan → #1011 authorize → #1240 execute → independent read-back → verify → reconcile/report`

Machine Interaction supplies machine-specific contracts and composition. It does not authorize, schedule, dispatch workflows, own mutation journals, or persist a competing evidence store.

## Contracts in this implementation

- Machine identity is provider + machine ID + machine type + optional tenant scope; a stable fingerprint binds evidence and plans to that target.
- Evidence has a stable ID, source reference, timestamp, subject fingerprint and explicit state: observed, inferred, inaccessible, unsupported, stale or unverified.
- Capability detection is adapter-declared and evidence-backed. Unknown remains unknown; names never imply capability.
- Audit reports coverage and evidence-state counts; partial evidence is not described as complete.
- Operation plans bind operation ID, target fingerprint, source revision, operation/mutation class, inputs digest and preconditions digest.
- A write receipt is only a reference to a #1011 decision. Exact binding, expiry and an injected global-gate verifier are required before the writer adapter can be called.
- Replay/idempotency persistence and partial-failure/compensation semantics remain with #1240.
- Verification consumes independent read-back evidence pinned to the requested machine and source revision. Missing/non-observed evidence is inconclusive; mismatches fail.

## Adapter rules

Read and write protocols are distinct. Read-only code must not receive a writer object. Capability declarations require evidence. A future live adapter must declare its supported machine types and operations, expose exact identity and revision evidence, enforce #1011 at the actual writer boundary, delegate operation lifecycle to #1240, and provide independent read-back through a separate reader path.

This branch supplies no SSH, WinRM, Incus, container-runtime, hypervisor, CI-runner, Android, embedded, firmware or hardware adapter. It performs no remote connections, shell commands, machine writes, recovery, deployment or credential access. `OfflineFakeWriter` exists only to test the authorization boundary and never contacts a machine.

## Authority ownership

- #1011 — sole authorization authority
- #1168 — sole canonical engine registry; this capability remains pending/unregistered until the manifest contract is accepted
- #1175 — workflow bindings
- #962 — top-level lifecycle
- #1240 — mutation plans, execution correlation, idempotency and partial-failure handling
- #1237/#1248 — operation identity, evidence and verification contracts
- #1059 — Preflight & Postflight
- #1280 — patching/dry-run and defect resolution
- #1326/#1352 — enforcement and writer-boundary assurance

## Local validation

Run:

```sh
python -m unittest discover -s tests -p 'test_machine_interaction.py' -v
```

No provider credentials or network access are needed.
