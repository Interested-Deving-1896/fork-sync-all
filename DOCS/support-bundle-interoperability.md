# Support Bundle Interoperability and Exchange

This implementation adds an offline-first foundation for the three coordinated
support-bundle workstreams tracked by issues #1260, #1265 and #1266.

## Engines and ownership

- **Parent/Child Support Bundle format (#1260):** a parent manifest indexes
  separately captured child bundles by stable ID, kind, digest, status, platform,
  revision, run and artifact references. Child records are sorted for stable
  output. Duplicate/self-referencing IDs and invalid digests are rejected.
- **Git Platform Support Bundle Interoperability (#1265):** the
  `PlatformArtifactAdapter` contract defines capability reporting, discovery,
  fetch and publish. Fixture adapters cover GitHub Actions, GitLab CI, Forgejo,
  Gitea and Codeberg identifiers. They consume supplied fixture data only;
  publishing is deliberately disabled. They are not live API clients.
- **Support Bundle Intake & Outtake (#1266):** versioned exchange envelopes
  correlate platform, repository, revision, run, job, artifact and bundle digest.
  Intake quarantines bytes, applies ZIP limits/path checks and digest verification,
  and writes idempotent receipts. Outtake normalizes validation results, findings,
  annotations, test reports, remediation proposals and processing receipts while
  preserving source provenance.

The canonical engine registry and global authorization authority remain the
existing FSA systems; this module does not create a competing registry or policy.

## Offline CLI

Inspect an archive without extracting it:

```sh
python3 scripts/support_bundle_exchange.py inspect path/to/bundle.zip
```

Build a parent manifest from JSON containing `bundle_id`, `children` and
optional `metadata`:

```sh
python3 scripts/support_bundle_exchange.py parent children.json --output parent.json
```

Intake a bundle using an exchange envelope (the payload remains in quarantine):

```sh
python3 scripts/support_bundle_exchange.py intake envelope.json bundle.zip \
  --quarantine .fsa/quarantine --receipts .fsa/receipts
```

The Python API also exposes `FixturePlatformAdapter`,
`make_exchange_envelope`, `normalize_outcome` and `write_outtake`.

## Safety and current limitations

- No network access, credential loading, provider dispatch or provider writes.
- Fixture adapters advertise read-only capability and reject publish attempts.
- ZIP members are inspected but never extracted during intake.
- Intake is size-bounded, checks archive paths, duplicate entries, compression
  ratios, ZIP integrity and the envelope SHA-256.
- Duplicate exchange IDs with the same digest return a duplicate receipt;
  replays with different bytes are rejected.
- Outtake payloads are prepared locally only. `execution_authorized` is always
  false and provider submission is marked not performed.
- This first vertical slice does not yet provide live GitHub/GitLab artifact API
  pagination, upload/download, or remote receipts. Those require separate
  least-privilege provider adapters and authorization under the existing #1011
  authority. The current support-bundle CLI commands remain backward compatible.

## Tests

Run the offline contract tests with:

```sh
python3 -m pytest -q tests/test_support_bundle_exchange.py tests/test_support_bundle.py
```
