# Agnostic Multi-factor Passkey Authentication Engine

## Purpose and ownership

UAAPI owns the provider-neutral WebAuthn/FIDO2 ceremony contract. It does not make Yubico, GitHub, Auth0, or any cloud identity provider mandatory. FSA and other consumers bind the engine to their own trusted session, credential store, account lifecycle, authorization policy, audit system, and routes.

The reference implementation uses the pinned WebAuthn 3.0.1 relying-party library. The browser helper calls the native Web Authentication API; cryptographic parsing and signature verification remain server-side in the maintained verifier.

## Supported ceremonies

1. Enrollment begins only after the host reports trusted existing-factor reauthentication no more than five minutes old. A fresh 32-byte challenge is stored with ceremony kind, tenant, principal, RP ID, exact origin, expiry, and a hash of the server-owned session binding.
2. Registration options require a discoverable/resident credential and authenticator user verification. Attestation conveyance is none by default to avoid collecting unnecessary device-identifying attestation.
3. Registration completion atomically consumes the challenge and verifies challenge, origin, RP ID, user presence, user verification, and the returned credential. The tenant-scoped host store receives only credential ID, public key, opaque user handle, sign count, and non-secret device/backup/transport metadata.
4. Authentication options require user verification. They support discoverable (usernameless) credentials or a principal-scoped allow-list.
5. Authentication completion consumes the challenge exactly once, checks session/tenant/principal/RP binding, verifies the assertion signature and WebAuthn flags, and compare-and-swaps the sign counter. It emits an in-process identity assertion with mfa_verified=true plus structured evidence.

## Security invariants

- HTTPS is mandatory except http://localhost development. RP ID must be a DNS name equal to, or a parent suffix of, the configured origin host.
- Challenges are cryptographically random, short-lived, tenant-bound, session-bound, and one-time. The host store must implement atomic consume; a normal get-then-delete is insufficient.
- User presence and user verification are both required for registration and authentication. A hardware key touch without a user-verification ceremony does not satisfy this engine's MFA policy.
- The engine does not infer whether user verification used a PIN or biometric; the authenticator provides the WebAuthn UV flag. Hardware keys must be configured/capable of user verification (for example, a supported FIDO2 PIN or biometric-capable key).
- A credential identifier and public key are stored. Private keys remain with the authenticator; no private key material, password, PIN, or recovery secret is accepted or persisted.
- Credential lookup and writes are tenant-scoped. The credential store must enforce unique (tenant_id, credential_id) records and atomic counter compare-and-swap.
- A verified passkey assertion proves possession plus authenticator user verification. It does not automatically grant application roles, scopes, tenant membership, or permission.
- The in-process assertion is not a bearer token, session cookie, JWT, signed identity token, or durable audit record. The FSA host must bind it to the live server session and fetch roles/scopes from its trusted identity source.
- Enrollment/recovery/revocation policy, backup passkeys, last-key protection, suspicious credential events, and user notifications remain owned by the host application.
- Evaluator, storage, or verifier errors fail closed. A consumed challenge cannot be retried after a failed ceremony.

## Provider interoperability

Yubico FIDO2 security keys can be used through the standard WebAuthn ceremony where their model/configuration supports user verification. Touch-only presence is insufficient; user verification (such as key PIN or built-in biometric on supported products) must be enabled. Platform passkeys (Windows Hello, macOS/iOS, Android) and other conforming FIDO2 authenticators use the same relying-party contract.

GitHub's passkey documentation is used as product behaviour reference, not as an authentication API. Auth0's MFA capabilities provide useful patterns for enrolment, step-up and recovery, but the engine does not call Auth0 APIs or depend on Auth0-specific tokens.

The user-provided Interested-Deving-1896/PassKey project describes an offline-first Windows password manager. It is treated as a complementary client-side vault/password-management reference, not a WebAuthn server verifier or a passkey credential store.

## Host integration contracts

CeremonyStore.create() persists a ceremony; CeremonyStore.consume() must atomically retrieve and delete a non-expired record. CredentialStore must provide tenant-scoped lookup/list/add and an atomic compare-and-swap update. Production adapters need database transactions, uniqueness constraints, encryption at rest, access logging, lifecycle controls, and backup/restore design.

No HTTP routes are registered by this engine. Before production activation the consumer must separately implement and review: trusted authentication/session binding, route middleware before all handlers, provider and policy bindings, persistence, anti-CSRF/origin protection, account recovery, credential deletion/revocation, protected audit evidence, backup/replay response, rate limiting, and incident response.

## Lifecycle

This release is preview. The operations are not wired to UAAPI routes or FSA handlers and do not alter any existing endpoint or authentication defaults.
