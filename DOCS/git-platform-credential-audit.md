# Git Platform Credential Audit & Renewal Exercise Engine

## Delivery status

This first slice is offline, metadata-only, read-only and dry-run. It does not authenticate to providers, enumerate secret stores, create credentials, write secrets, update consumers, or revoke credentials.

It extends issue #1234 and reuses the existing token monitor, rotation workflow, forge adapter and issue #905 credential contracts. It does not replace or silently change production workflows.

## Input and execution

Run: `python3 scripts/credential-audit-engine.py --inventory config/credential-inventory.example.json`

Inventory contains credential references and metadata only. Required fields: id, platform, host, credential_type, owner, purpose, consumers and evidence. Never include token or secret values. The example is intentionally incomplete and unknown.

## Fail-closed behavior

- Healthy requires fresh positive authentication, permission and expiry evidence.
- Missing expiry is unknown, not non-expiring.
- Stale evidence, invalid authentication, insufficient permissions, duplicate IDs, secret-bearing fields and incomplete inventory cannot be healthy.
- Renewal plans are advisory. They do not create credentials or authorize writes.
- Provider-native credential types remain distinct.

## Verification

`python3 -m unittest discover -s tests -p 'test_credential_audit_engine.py' -v`

## Remaining phases

1. Connect #905's credential-reference registry and measure secret-store inventory completeness.
2. Add GitHub and GitLab adapters with explicit capability declarations and shared conformance tests.
3. Add authorized read-only live audits.
4. Add separately approved credential creation, secret writes, consumer cutover, rollback verification and revocation.

Read, create, secret-write, consumer-update and revoke permissions remain separate. The engine cannot authorize itself.
