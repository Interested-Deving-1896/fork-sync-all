# README & Documentation Refresh Engine

## Initial milestone: read-only audit and review plan

Run \`python scripts/readme_refresh_engine.py --root . --output readme-refresh-report.json\`. The engine inventories Git-tracked Markdown/MDX/reStructuredText/AsciiDoc files, records the exact repository revision, and invokes the existing README subsystem's local contract validation, provenance-lock check, and README structure check.

The report schema is \`schema/readme-refresh-report.schema.json\`. Findings are review actions only; the tool does not rewrite documentation, create branches/PRs, access remote links, or update consumer repositories. When \`--output\` is supplied, only the JSON report file is written; repository content is not changed.

## Reuse and ownership

This engine orchestrates existing components rather than replacing them:

- \`scripts/readme-subsystem.py\` owns subsystem contract validation, local sync/check, provenance lock generation/checking, and upstream proposal generation.
- \`scripts/readme_policy.py\` owns README quality, accessibility, managed-block, rendering and link policy checks.
- \`scripts/check-markdown-links.py\` and \`scripts/check_rendered_links.py\` own Markdown and rendered-site link validation.
- \`scripts/repair-readme-structure.py\` owns narrowly scoped structural repairs.
- \`config/readme-subsystem.json\`, its schema and lock remain the source of truth for shared artifact ownership and provenance.

The first orchestrator only invokes local, non-network checks. Link checks that contact external hosts remain a separately declared opt-in validation step.

## Coverage and limitations

The initial inventory is limited to Git-tracked files in the supplied working copy. It does not see untracked/ignored files, remote repository state, generated rendered sites, or external link availability. Passing checks do not prove documentation truth or runtime behavior. Each future consumer audit must be revision-pinned and report skipped, inaccessible, stale, or incomplete evidence explicitly.

## Future stages

1. Provider-neutral repository inventory and per-repo documentation profile resolution.
2. Source-to-documentation traceability for code, schemas, APIs, workflows, tests and releases.
3. Contradiction, stale-claim, placeholder, accessibility and translation-parity checks.
4. Reviewable patch/PR generation with file-level rationale and provenance.
5. Canonical Dashboard/CLI/API/agent capability integration through the existing registry and operation/evidence model.

No mass rewrite or default-branch update is authorized. All mutations remain subject to #1011 and owning repository boundaries.
