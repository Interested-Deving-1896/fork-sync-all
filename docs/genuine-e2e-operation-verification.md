# Agnostic Genuine End-to-End Operation Verification

FSA adds two complementary engines:

- **Agnostic Genuine End-to-End Operation Verification Engine**: gathers and evaluates evidence across request, authorization, preflight, execution, postcondition, and evidence-seal stages.
- **Agnostic Genuine End-to-End Operation Verified Engine**: emits a durable verified record only when the verification contract is fully satisfied.

A result is verified only when a real operation is completed; a fresh operation-bound allow decision from FSA Global Authorization Gate #1011 exists; every required lifecycle stage succeeds with an evidence reference; artifact SHA-256 digests are present; timestamps are timezone-aware and ordered; and a trusted verifier attestation is verified and bound to the same operation ID.

Missing, stale, contradictory, partial, skipped, simulated, dry-run, untrusted, or unbound evidence fails closed to not_verified. A green workflow check, agent assertion, or successful dry-run is not sufficient.

The evaluator is provider-neutral and offline. It does not execute operations, access credentials, call providers, dispatch workflows, change trust, mint tokens, merge, deploy, or propagate mirrors. The initial implementation validates the trusted-attestation contract but does not implement cryptographic signature verification or claim a live provider operation occurred. Provider adapters and a separately trusted verifier must supply authenticated receipts before a genuine verified record can be issued.

Run tests with:
python3 -m unittest discover -s tests -p 'test_genuine_e2e_operation_verification.py' -v

Evaluate an evidence file with:
python3 scripts/genuine-e2e-operation-verification.py evidence.json
