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
