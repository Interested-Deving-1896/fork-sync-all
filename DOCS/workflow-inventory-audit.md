# Workflow Inventory Audit (Issue #1175)

`scripts/audit-workflow-inventory.py` is a read-only companion to
`scripts/generate-workflow-triggers-doc.py`. It reads the generator's literal
`GROUPS` declaration with Python AST parsing, then audits top-level
`.yml`/`.yaml` files in `.github/workflows/`.

## What it reports

- Total workflow file count.
- Per-group counts using the generator's existing first-match behavior, with unmatched files kept in a distinct review bucket.
- Files assigned to `Unclassified / Needs Owner Review` because no explicit pattern matched.
- Multiple matching rules, which are reported because rule order determines
  the selected group.

## Usage

```sh
python3 scripts/audit-workflow-inventory.py
python3 scripts/audit-workflow-inventory.py --json
python3 scripts/audit-workflow-inventory.py --strict
```

`--strict` exits non-zero when unclassified assignments exist. The
default mode is informational and exits successfully when the audit can run.

## Safety and scope

The tool does not parse, rewrite, dispatch, enable, disable, or otherwise
modify workflows. It does not update generated README counts, quota/cost
registries, workflow-sync mappings, or Full Pipeline membership. Overlapping
patterns are reported, not automatically changed: first-match ordering may be
intentional and requires human review.

This is an inventory-classification audit only. It does not establish
engine-to-workflow bindings or prove that a workflow actually invokes or
verifies an engine. Those remain separate #1168/#1175 acceptance requirements.
