# FSA Layout Reconciliation Planner

The reconciliation planner is a **read-only** companion to the FSA Layout Engine.
It inventories a checkout, records file type/mode/size/SHA-256, and evaluates only
explicit path mappings. It does not infer repository relationships from names,
markers, or layout validity.

## Relationship policy

| Relationship | Planner behavior |
|---|---|
| `fsa_managed` | Emits reviewable candidates only for mappings explicitly marked `ownership: fsa_managed`. |
| `fsa_mirrored` | Inspection only. Normalize the canonical source and verify through the directional mirror chain. |
| `fsa_imported` | Inspection only. Preserve upstream tree, history, tags, signatures, and provenance. |
| `fsa_template_consumer` | Emits candidates only for mappings marked `ownership: fsa_template`; consumer-owned paths are excluded. |

Collisions, missing sources, and already-aligned paths are reported separately.
Unknown paths are inventoried and preserved; they are never automatically moved
or deleted. A mapping file is an explicit reviewed input, not authorization.

## Mapping file

Use JSON with schema version `1.0`:

```json
{
  "schema_version": "1.0",
  "mappings": [
    {
      "source": "legacy/docs/guide.md",
      "destination": "DOCS/guide.md",
      "relationships": ["fsa_managed"],
      "ownership": "fsa_managed"
    }
  ]
}
```

Template-consumer mappings must use `ownership: fsa_template` and include
`fsa_template_consumer` in the relationship list. Paths must be repository-
relative POSIX paths without parent traversal. Source and destination paths
must be unique within the mapping file.

## CLI

```bash
python3 scripts/fsa-layout-reconciliation.py \
  --root /path/to/checkout \
  --relationship fsa_managed \
  --base-commit <40-character-commit-sha> \
  --base-tree <40-character-tree-sha> \
  --mapping-file /path/to/reviewed-mappings.json
```

The plan is deterministic JSON on stdout. Supply both `--base-commit` and
`--base-tree` to bind the plan to the checked-out Git revision; both values
must be 40-character Git object IDs. The supplied commit must equal `HEAD`,
the tree ID must match that commit, and the working tree must contain no
tracked modifications or untracked files. Ignored build artifacts may still
appear in the filesystem inventory; those entries are explicitly marked
`tracked_in_base: false`. The plan also contains a SHA-256 digest of the
sorted file inventory. With Git identity supplied, it records Git modes, blob
object IDs, and submodule gitlinks from the selected commit. Symlinked
directories are recorded without traversal, Git LFS pointer files are marked,
and case-folded path collisions are surfaced. Use `--output plan.json` to save it.

The output includes an inventory, base commit/tree identity, Git object
metadata, inventory digest, mapping decisions, case-folded path collisions,
and explicit safety flags. The planner
does not create a migration branch or commit.

## Required next stages

1. Establish relationship bindings from authoritative FSA registries.
2. Review path mappings and ownership with repository maintainers.
3. Compare base commit/tree IDs and produce a signed/traceable plan artifact.
4. Build a proposed tree on a dedicated branch for eligible managed/template paths.
5. Run layout, content-preservation, workflow, import, template, and repository CI.
6. Open a PR; keep mirror/import operations read-only until separately governed.
7. Roll out only after per-repository approval and successful isolated E2E validation.

A normal follow-up commit is preferred. History rewriting and force-push remain
disabled and require separate explicit authorization. #1011 remains the sole
mutation-authority source; this planner's output is evidence, not permission.
