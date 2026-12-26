# FSA Agnostic Vault Engine

## Purpose

The FSA AVE discovers and classifies vault-related repositories and produces deterministic, offline-only integration plans. It does not store secrets, broker credentials, manage keys, or execute vault operations.

## Capability classes

| Kind | Meaning | Example candidate |
|---|---|---|
| `encrypted_file` | Local encrypted file/document formats | ZeroVault, ciph-vault |
| `secret_encryption` | Encrypt/decrypt tooling for configuration or payloads | vaulted |
| `kms` | External key-management service adapters | crypt |
| `audit` | Central audit/evidence storage | Governed by FSA #1446 |
| `knowledge` | Notes/document vaults | mcpvault / Obsidian |
| `snippet` | Developer snippet stores | Code-Vault |
| `key_recovery` | Specialized key-recovery primitives; not general vault storage | fuzzy-encryption |
| `credential_vault` | Software that may maintain local credential material; classification only | Proton Drive Linux CLI |

These classes are deliberately distinct. A repository's name or README claim does not qualify it as a secrets backend. `key_recovery` is not a storage provider. `credential_vault` is a high-sensitivity classification only: FSA does not read, migrate, expose, broker, or operate its credentials.

## Trust and qualification

Descriptors move through `unreviewed`, `reference_only`, `quarantined`, `offline_qualified`, and `adapter_ready`. The offline planner never activates a provider. Qualified states require a pinned Git object ID and independently verified license status. Unknown or unsupported behavior remains blocked.

## Candidate source snapshot audit (metadata/readme only)

The fixture pins the inspected repository branch heads so plans are reproducible. These pins identify snapshots; they are not trust endorsements or proof of cryptographic safety. The following checks were limited to public repository metadata and README text; no source code was executed and no cryptographic review was performed.

| Candidate | Observed repository metadata | Disposition |
|---|---|---|
| ZeroVault | MIT declared; Rust encrypted-document CLI claims AES-256-GCM and Ed25519; last push observed 2025-05-01 | Keep `encrypted_file`, unreviewed; stale maintenance signal and crypto audit outstanding. |
| mcpvault | User-owned fork has no declared license and a template-style README with pending description/architecture; upstream `bitbonsai/mcpvault` separately declares MIT and describes Obsidian note/file read and edit operations | Keep `knowledge`, reference-only; do not conflate the fork snapshot with upstream or qualify either as a secrets backend. |
| Code-Vault | MIT declared; local SQLite developer-snippet manager; last push observed 2026-11-21 | Keep `snippet`, reference-only; license and source review outstanding. |
| fuzzy-encryption | Apache-2.0 declared; C++/Python Fuzzy Vault key-recovery library; last push observed 2021-02-07 | Keep `key_recovery`, reference-only; old maintenance signal and independent cryptographic review outstanding. |
| Proton Drive Linux CLI | Repository metadata reports `NOASSERTION` while README displays a GPLv3 badge; last push observed 2025-11-19 | Keep `credential_vault`, unreviewed; license conflict and credential-handling audit unresolved. |

The pinned `source_sha` values are the inspected branch heads at the time of this audit. License values remain `declared_unverified` or `unknown`; no candidate is `offline_qualified` or `adapter_ready`. Candidate descriptions and README claims are not security evidence. The Proton Drive CLI remains a classification-only high-sensitivity record; no credential or provider access is authorized.

## Usage

Run the planner against a JSON array of non-secret descriptors:

```sh
python3 scripts/agnostic_vault_engine.py fixtures/agnostic-vault/candidates.json
```

Add `--inventory-complete` only when the caller has independent evidence that discovery and pagination were complete. Output is deterministic and includes a SHA-256 plan identity.

## Security boundaries

- No credentials, keys, plaintext secrets, decrypted payloads or secret-bearing URLs.
- No network, shell, provider API, key service or vault payload access.
- No encryption/decryption, key rotation, credential retrieval, vault read/write, retention mutation or activation.
- FSA #1011 remains the sole authorization authority; #1240 remains the writer boundary.
- FSA #1446 retains centralized audit-vault and evidence ownership.
- BDFS AVE and BDFS AAME #238 retain their separate storage/identity boundaries.

The implementation is a metadata-only contract foundation, not a cryptographic product or security certification.
