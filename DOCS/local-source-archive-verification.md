# Local source archive verification

Implementation: `scripts/verify-source-archive.py`.

This stage joins three already supplied inputs: an immutable source lock, a
provider-evidence record, and a local gzip-compressed tar archive. It validates
the lock and evidence with the existing validators, confirms that the source
URL, observed ref, and full commit agree, then computes the archive snapshot
digest with `fsa-source-snapshot-v1` and compares it byte-for-byte with the
locked `source_digest`.

Example:

```sh
python scripts/verify-source-archive.py \
  config/source-lock.example.json \
  config/provider-evidence.github.example.json \
  ./acquired-source.tar.gz \
  --source-id example-runtime --strip-root
```

The command is local and read-only. It does not make network requests, obtain
credentials, download or extract archives, execute source, write repositories,
or propagate mirrors. The archive must already have been acquired separately.
It rejects symlinks and special files as the archive input and inherits the
archive normalizer's path, link, duplicate-entry, file-count, and byte limits.

A successful result establishes only that the supplied local archive's
normalized content digest matches the selected source-lock entry and that the
supplied provider metadata is internally consistent with the locked
repository/ref/commit. It does **not** authenticate the evidence submitter,
prove the provider served the archive, establish archive completeness,
validate signatures/attestations, or approve redistribution. License states
remain unchanged and review-required/restricted/unknown sources remain gated.

Offline tests cover matching inputs and rejection of digest, commit, repository,
and source-ID mismatches. The next stage is a separately reviewed constrained
provider acquisition client; this verifier intentionally has no downloader.
