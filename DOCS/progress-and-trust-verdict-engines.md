# Agnostic progress and trust verdict engines

This offline-only change introduces three deterministic read models.

## Next meaningful milestone

Candidates require a unique ID, explicit planning authorization, verified-satisfied dependencies, no blockers, and bounded value/risk/effort/readiness/confidence inputs. The score is:
0.30 × value + 0.25 × readiness + 0.20 × confidence + 0.15 × (1 − risk) + 0.10 × (1 − effort).
Results are recommendations for human review, never approval or execution authorization. Unknown inputs are rejected rather than guessed.

## Objective completion

Every required criterion must be satisfied and have verified acceptance, independent postcondition verification, and evidence references. Verdicts preserve completed, partial, blocked, failed, incomplete, and inconclusive. Issue closure, a green workflow, operation terminal state, progress percentage, or agent assertion is not acceptance proof. Waived criteria do not silently become satisfied.

## Live trust evidence

The evaluator checks envelope fields, SHA-256 digest shape, timestamp syntax, expiry, and maximum age. A caller-supplied reported trust state is never authenticated. The result explicitly records that live collection, issuer-signature verification, revocation checking, and authorization were not performed.

Production live trust still needs separately reviewed read-only provider adapters, trusted issuer/key policy, signature and trust-root verification, subject/scope binding, revocation and expiry handling, replay protection, clock-skew policy, and independent provider read-back.

## Reuse and ownership

This is a read model, not a new registry, status database, scheduler, dispatcher, execution backend, authorization authority, or evidence store. It is intended to compose with existing sequencing/dependency/readiness owners (#1029, #1103, #1288, #1324), lifecycle/evidence owners (#962, #1050, #1248, #1290), and attestation/enforcement work (#1326, #1335). Canonical registration remains with #1168; workflow bindings and Full Pipeline membership remain with #1175; #1011 remains the sole authorization authority. No engine registration or Full Pipeline/Dashboard integration is claimed.

CLI:
- python scripts/progress_verdicts.py milestones candidates.json
- python scripts/progress_verdicts.py completion objective.json
- python scripts/progress_verdicts.py trust evidence-envelope.json

Inputs are local JSON snapshots. No network, credentials, provider mutation, or workflow dispatch is performed.
