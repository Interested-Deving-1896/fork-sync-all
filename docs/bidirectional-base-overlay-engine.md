# Bidirectional Base-Overlay Engine

## Status

The canonical engine includes an offline deterministic planner, provider-neutral
batch evidence normalizer, and an opt-in GitHub candidate-PR adapter. The planner
and evidence normalizer never access credentials or mutate repositories. The
GitHub adapter defaults to dry-run and requires an explicit `--live` flag.

## Flow

- Base to overlays: one independent candidate per enabled overlay. Each target
  requires declared capabilities, exclusions, clear conflict state, immutable
  provenance, license disposition, and passed target-specific validation.
- Overlay to base: only explicitly generalizable base_shared, candidate_shared,
  or documentation_only changes can be proposed. overlay_specific changes block.
- Overlay to sibling overlay: direct copying is prohibited. The plan routes
  through reviewed base promotion; a later base fan-out independently evaluates
  the sibling target.

## Evidence normalization and conflict detection

Use `scripts/shared_overlay_evidence.py evidence-batch.json` with a JSON array
of provider-neutral records. Each record carries a stable change ID, origin
overlay, immutable revision, classification, and changed paths. Rename evidence
may include `previous_paths`; both old and new paths participate in conflict
detection.

The normalizer canonicalizes relative POSIX paths, rejects paths escaping the
repository root, deduplicates identical change IDs, and rejects inconsistent
duplicates. It marks both records conflicted when their paths are identical or
one path is an ancestor directory of the other. The conflict flag supplied by
an evidence producer is ignored; the batch result is authoritative for the
paths represented in that batch. Conflict detection is conservative and does
not claim semantic merge-conflict detection.

## GitHub candidate PR adapter

The adapter accepts a reviewed proposal JSON containing:
- a planner result with `status=planned` and `operation=candidate_pull_request`;
- an explicit target repository present in the adapter config allowlist;
- a full immutable source revision and expected target base SHA;
- verified provenance, approved/not-required licensing, clear conflicts, and
  passed target-specific validation;
- the complete UTF-8 file patch bundle, with paths exactly matching evidence.

The adapter config (`config/shared-overlay-github-targets.example.json`) is an
explicit repository allowlist. Each repository has a fixed base branch and
allowed path prefixes. No wildcard repositories or arbitrary branch targets
are accepted.

Dry-run (default):

```sh
python3 scripts/shared_overlay_github_adapter.py \
  --config config/shared-overlay-github-targets.example.json \
  --proposal proposal.json
```

Live candidate PR creation (requires a repository-scoped `GH_TOKEN` with
contents and pull-request write permissions):

```sh
GH_TOKEN=... python3 scripts/shared_overlay_github_adapter.py \
  --config config/shared-overlay-github-targets.example.json \
  --proposal proposal.json --live
```

Live mode checks for an existing PR first, refuses an orphaned deterministic
branch, confirms the target base still equals the validated SHA, creates a new
commit and branch without force-push, then opens a PR with maintainer edits
disabled. Existing PRs are returned idempotently. A stale base, unknown
repository, path outside the allowlist, incomplete patch, untrusted evidence,
or API error fails closed.

The adapter does not merge, update existing branches, delete files, poll target
checks, approve reviews, or reuse build artifacts. It currently supports
add/modify text files only. Rollback is by closing the candidate PR and deleting
its unmerged branch through normal repository governance; the adapter never
rewrites protected history.

## Safety

Stable change IDs and lineage suppress loops. Unknown capabilities, unknown
validation, missing provenance, uncertain licensing, conflicts, and unapproved
security-sensitive changes fail closed. Exclusions match exact paths or
directory prefixes. No force-push, auto-merge, protected-branch writes, or
artifact reuse is possible in the planner. The GitHub adapter only creates
candidate commits on new deterministic branches and review-required PRs.

## Validation

```sh
python3 -m pytest -q tests/test_shared_overlay_engine.py \
  tests/test_shared_overlay_evidence.py \
  tests/test_shared_overlay_github_adapter.py
python3 -m json.tool schema/shared-overlay-policy.schema.json > /dev/null
python3 -m json.tool config/shared-overlay-github-targets.example.json > /dev/null
```

CI validates code and fixtures; it does not exercise live credentials or
create real PRs. GitLab must wait for equivalent adapter tests and authorization
review. Consumers should pin an immutable reviewed engine version, not copy
implementations.
