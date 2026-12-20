# KDE mirror parity evidence

The KDE Neon and KDE Groups mirror jobs remain **FSA-owned write operations**.
KPort and KDE Neon Editions consume source and revision evidence; neither
repository receives a GitLab mirror-write credential or runs a mirror push.

## Read-only audit

`.github/workflows/audit-kde-mirror-parity.yml` runs a read-only comparison
against the public GitLab mirror groups and their KDE Invent upstreams. It:

- enumerates all GitLab projects using the paginated Groups API;
- resolves the expected Invent URL from the Neon project name or the KDE Groups
  namespace-relative path;
- compares branch and tag refs using `git ls-remote` without cloning or pushing;
- records exact upstream and mirror object IDs, missing refs, mismatches, and
  per-project errors in a versioned JSON report;
- uploads the report as a workflow artifact and optionally fails on drift.

The audit has no GitLab token, no write permission, and no mutation operation.
A successful audit proves only ref-name/object-ID parity at observation time.
It does **not** prove archive signing-key trust, package metadata freshness,
source-code equivalence beyond advertised refs, or that a repository belongs
in a particular KDE Neon edition.

## Downstream consumption

- **KDE Neon Editions** consumes the curated Neon repository/channel catalog
  and pinned evidence. It must not treat every KDE Groups project as a Neon
  package source.
- **KPort** consumes package/repository identity and verified source metadata.
  Its `kde-builder` vendor update remains review-PR based and separate from
  mirror synchronization.
- **FSA** remains the only component authorized to write the OpenOS GitLab
  mirror refs.

The existing mirror writers are not dispatched by this audit. Their
`dry_run` inputs and Neon project pagination still require a separate,
reviewed hardening change before a dry-run can be relied upon as a no-write
guarantee.
