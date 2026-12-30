# Rename and Documentation Migration Planners

**Status:** executable offline planning foundation  
**Related contracts:** [Repository Rename Engine](agnostic-repository-rename-engine.md), [README & Documentation Migration Engine](agnostic-readme-documentation-migration-engine.md)

This implementation adds two standard-library Python planners. Both are deterministic, read-only and suitable for PR-event validation. They do not call GitHub/GitLab APIs, inspect credentials, change repository files, dispatch workflows or apply provider operations.

## Repository rename plan

Validate a JSON manifest with:

```sh
python3 scripts/repository-rename-plan.py path/to/rename-manifest.json
```

The manifest binds a provider host and immutable repository ID to source and target owner/name coordinates and a full source commit SHA. The first implementation deliberately supports same-owner slug changes only. Owner transfers, provider calls, target-availability checks and execution are out of scope. The plan reports these as unresolved preflight requirements and always sets `execution_enabled=false`.

Schema: `schema/repository-rename-manifest.schema.json`.

## Documentation migration plan

Validate and scan explicitly listed files beneath a caller-supplied repository root:

```sh
python3 scripts/docs-migration-plan.py path/to/docs-manifest.json --root .
```

The manifest supplies exact literal mappings and per-mapping classifications. Only listed UTF-8 documentation/text files are read. Paths are confined beneath the resolved root; missing, escaping, symlink, binary/invalid-UTF-8 and oversized files are reported as blockers or exclusions. Markdown fenced code blocks and unlisted files are preserved. The planner emits per-file change evidence but never writes a patch or changes the working tree.

Schema: `schema/docs-migration-manifest.schema.json`.

## Validation and limitations

- Tests: `tests/test_repository_rename_plan.py` and `tests/test_docs_migration_plan.py`.
- The scripts use only the Python standard library and the repository's existing `run_validator` test helper.
- Exact mapping is intentionally conservative. The planner performs offline checks for straightforward inline and reference-definition Markdown links, HTML `href`/`src` targets, common Markdown heading slugs, explicit `{#id}` anchors and HTML `id`/`name` anchors. It is not a full Markdown/HTML parser: complex nested destinations, renderer-specific slug algorithms, generated-file ownership and cross-file path moves remain outside the current implementation.
- No provider adapter, rename apply command, docs apply command, workflow dispatch, mirror propagation, release or deployment is implemented.
- Any future writer requires a separate exact-scope authorization bound to immutable repository identity and revision, policy-gate enforcement, independent review and tested recovery semantics.
