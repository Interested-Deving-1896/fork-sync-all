# FSA monorepo assembly: integration gap analysis

## Verified baseline

FSA already contains a general-purpose monorepo merge implementation:

- `scripts/merge-to-monorepo.sh`
- `.github/workflows/merge-to-monorepo.yml`

It uses `git-filter-repo` to relocate source history beneath a destination subdirectory, then performs sequential or N-parent merges. This is a useful implementation baseline; the Canada Government Engine must integrate with it rather than introduce a duplicate importer.

## Safety and correctness gaps to close before a production import

The current implementation is not yet a safe execution path for this project:

1. **No manifest-driven execution.** The workflow accepts free-form `url subdir` pairs; it does not consume the reviewed CGE YAML manifest or enforce per-source audit states.
2. **No true dry-run mode.** The workflow can create a repository and write commits. The current input surface does not provide a no-write planning mode.
3. **Conflict fallback is unsafe for an audited import.** The sequential merge path attempts a second merge using `-s ours` after a conflict. That can record a merge while discarding incoming tree content. CGE must fail closed on conflicts and require a reviewed resolution.
4. **Automatic repository creation is not sufficient as a governance gate.** The script can create a destination when a URL is omitted. CGE requires an explicitly verified public destination and a preflight check before any import.
5. **No per-source evidence gate.** License evidence, provenance, archive state, privacy/security review, source commit pinning, and approved destination mapping are not enforced by the workflow inputs.
6. **No independent readback contract.** A successful merge command alone is insufficient. The resulting tree, source history, notices, and source commit identities must be independently verified.
7. **Credential handling needs review.** The script constructs authenticated clone URLs from environment tokens. Any integration must ensure credentials never enter logs, remote configuration, reports, or committed files.

These findings are specific to the inspected implementation and are not a claim that every FSA workflow has the same gaps.

## Required CGE execution contract

A production-capable adapter should:

- Accept only a versioned, schema-validated manifest.
- Select sources only when `status: approved`, the project is explicitly in `approved` state, and the source carries a source-level approval record (`approved_by`, timezone-qualified ISO-8601 `approved_at`, and HTTPS `evidence_url`).
- Require all source evidence references to use absolute HTTPS URLs; preserve approval provenance in the deterministic dry-run plan.
- Require public source visibility and reject private, archived, unlicensed, or unreviewed candidates by default.
- Pin every source to an immutable commit SHA for the planned run.
- Validate destination paths, reject traversal and colliding paths, and never use an overwrite strategy implicitly.
- Support a no-write dry-run that reports planned operations without creating a destination, branch, tag, or commit.
- Fail closed on merge conflicts; never use `-s ours` as an automatic recovery.
- Require explicit approval before the first write and before each reviewed import batch.
- Emit a redacted run manifest with source URL, source commit, destination path, license evidence reference, decision state, and verification results.
- Independently read back the destination and compare expected paths, commit ancestry, notices, and checksums.

## Implemented validation slice

The CGE feature branch now includes:

- `scripts/validate-monorepo-manifest.py`: validates the versioned YAML manifest against the Draft 2020-12 JSON Schema and applies additional fail-closed checks for approved-source evidence, immutable commit pins, duplicate repositories, duplicate/overlapping destinations, path traversal, Windows-style paths, Git metadata destinations, project-level approval gating, HTTPS-only evidence, source-level approval records, and inventory-only organization roots.
- `scripts/plan_monorepo_assembly.py`: emits a deterministic JSON dry-run plan containing only sources explicitly marked approved and pinned to immutable commits. It always reports `writes_performed: false` and `execution_blocked: true`; it never clones, creates branches, or writes to GitHub.
- `tests/test_validate_monorepo_manifest.py`: regression tests for the current candidate inventory and negative cases covering missing source approval records, missing license/commit/evidence, non-HTTPS evidence, project-level approval state, traversal, Windows-style paths, Git metadata destinations, duplicate source/destination entries, organization-root misuse, and read-only planner behavior. The plan preserves the approval record for auditability.
- `.github/workflows/validate-monorepo-manifest.yml`: read-only pull-request CI that installs the validator dependencies, validates the CGE manifest, and runs the regression tests.

Run locally from the FSA repository root:

```sh
python -m pip install PyYAML jsonschema
python scripts/validate-monorepo-manifest.py \
  --manifest config/monorepo-manifests/canada-government-engine.yml \
  --schema schemas/monorepo-manifest.schema.json
python scripts/plan_monorepo_assembly.py \
  --manifest config/monorepo-manifests/canada-government-engine.yml \
  --schema schemas/monorepo-manifest.schema.json
PYTHONPATH=scripts python -m unittest discover -s tests \
  -p 'test_validate_monorepo_manifest.py' -v
```

This validation slice is not an import engine and does not approve any candidate source. The planner now emits a deterministic no-write JSON plan. The reviewed write adapter, conflict-safe subtree assembly, credential isolation, rollback, and independent destination readback remain outstanding. Do not dispatch the existing merge workflow for CGE.

## Rollout decision

The existing merge script may be reused only after these controls are implemented and tested. Until then, this project remains in inventory/specification mode. Do not dispatch `merge-to-monorepo.yml` for the Canada Government Engine, do not auto-create the destination through that workflow, and do not import candidate repositories.

## Test requirements

At minimum, automated tests must cover:

- unapproved or missing-license source rejected;
- private or archived source rejected;
- malformed manifest and unsupported schema version rejected;
- duplicate source URL and destination path rejected;
- path traversal and overlapping destination paths rejected;
- source commit SHA missing or mutable ref supplied rejected for a write plan;
- dry-run produces a plan and performs no writes;
- merge conflict stops the run without an `ours` fallback;
- failed independent readback marks the run failed;
- logs and reports redact credentials and sensitive values;
- rerunning an identical approved manifest is idempotent.
