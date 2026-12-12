# FSA Patching & Dry-Run — read-only planning slice

This is the first implementation slice for the Patching & Dry-Run Engine described
in issue #1280. It is deliberately **plan-only**. It does not apply patches or
call GitHub/GitLab APIs.

## What it does

`scripts/fsa_patch_plan.py` accepts a JSON request and an existing local Git
worktree. It:

- verifies that the supplied full base SHA equals the worktree's current HEAD;
- requires each existing target file's expected SHA-256;
- rejects absolute, traversal, non-normalized, symlinked and non-file targets;
- enforces bounded file sizes and change counts;
- rejects duplicate paths, stale content and no-op replacements;
- emits a deterministic, path-sorted unified diff and content hashes;
- emits a canonical plan digest, `mutations_performed: 0`, and
  `write_capability: false`.

The implementation contains no file-write, chmod, symlink, Git-ref, commit,
provider, issue, PR, workflow-dispatch, deployment or mirror-write operation.

## Request format

The request is a UTF-8 JSON file:

```json
{
  "base_sha": "FULL_GIT_COMMIT_SHA",
  "changes": [
    {
      "path": "README.md",
      "expected_sha256": "SHA256_OF_CURRENT_FILE_BYTES",
      "replacement": "# Proposed README\n"
    }
  ]
}
```

Run:

```sh
python3 scripts/fsa_patch_plan.py --root /path/to/worktree request.json
```

The plan is written to standard output. The request and worktree are read only.

## Deliberate limitations

- No patch-application command exists in this slice.
- No #1011 authorization adapter or provider adapter is implemented here.
- The planner supports replacement text for existing UTF-8 files; create/delete,
  binary, rename and atomic multi-file apply are not supported.
- The base revision is checked against the local worktree HEAD; remote branch
  freshness and provider-side compare-and-swap are not checked.
- `mutations_performed: 0` describes this plan-only implementation; the test
  suite additionally snapshots the worktree and verifies its HEAD is unchanged.
  This is not yet a complete instrumented proof across every FSA caller,
  subprocess, timeout, cancellation and cleanup path.
- The resolver, canonical engine registration and workflow binding remain
  separate integration milestones. This script is not yet an operationally
  registered engine.

## Verification

The offline tests in `tests/test_fsa_patch_plan.py` use temporary Git
worktrees and cover deterministic output, unchanged worktree state, exact HEAD,
stale content, path traversal, symlink rejection, duplicate paths, no-op
changes, malformed requests and bounded input size/count.

## Defect Resolver — read-only intake/triage slice

`scripts/fsa_defect_triage.py` accepts a JSON array of defect observations and
emits deterministic normalized records. It groups equivalent observations by
repository, component and caller-supplied fingerprint while preserving distinct
occurrences and their exact source revisions/evidence references.

The normalizer distinguishes ordinary reproduction candidates from high-risk
or critical records requiring human triage. Root cause remains
`unconfirmed`, remediation authorization remains `not_authorized`, and the
report states `mutations_performed: 0`.

Run:

```sh
python3 scripts/fsa_defect_triage.py observations.json
```

This slice does not discover CI failures, call issue trackers, diagnose root
causes, generate or apply patches, run tests, close defects, dispatch workflows
or grant authorization. Fingerprints are supplied by the caller and are not
treated as proof that two observations share a root cause. These records are
advisory normalized evidence, not an authoritative issue tracker.

Offline tests in `tests/test_fsa_defect_triage.py` cover deterministic grouping,
occurrence preservation, duplicate-event idempotency, high-risk human review,
conflicting classifications and malformed provenance.
