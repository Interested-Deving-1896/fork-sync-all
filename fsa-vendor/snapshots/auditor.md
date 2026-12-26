# Offline three-way snapshot auditor

`scripts/fsa-three-way-audit.py` compares three explicitly supplied Git tree
inventories against a snapshot-set manifest. It is deterministic, standard
library only, offline, and report-only.

## Inputs

Provide the manifest described by
[`three-way-snapshot.schema.json`](../contracts/three-way-snapshot.schema.json)
and a JSON tree inventory for each usable captured/reconstructed snapshot.
Tree arguments may be omitted for unavailable/unknown snapshots; they must not be
replaced with empty-tree files. Each supplied tree inventory has this
shape:

```json
{
  "entries": {
    "relative/path": {
      "blob_sha": "Git blob object ID",
      "mode": "100644",
      "type": "blob"
    }
  }
}
```

The caller is responsible for retrieving and verifying immutable commit/tree
objects and binding each inventory to the corresponding snapshot record.
This tool does not contact GitHub, GitLab, or any other provider.

## Run

```sh
python scripts/fsa-three-way-audit.py snapshot-set.json \
  --pre-template pre-tree.json \
  --post-first-template-run post-tree.json \
  --current-live current-tree.json \
  --output audit-report.json
```

## Evidence rules

- All three snapshots must be captured or reconstructed, complete, and not
  shallow or rewritten before pairwise comparisons are marked complete.
- An unavailable/unknown snapshot withholds all pairwise comparisons; its tree
  argument is omitted, never replaced by an empty tree.
- Tree differences establish structural change only. They do not establish
  ownership, consumer intent, or attribution to a template run.
- A path disposition is retained only when the manifest supplies a recognized
  disposition and non-empty independent evidence references. Otherwise it is
  `unknown_insufficient_evidence`.
- Rename counts remain zero; no rename is inferred from similar blobs.
- Output always states `execution_enabled: false` and
  `mutations_performed: false`.

This is an offline comparison primitive, not a provider snapshot collector,
fleet census, schema validator, cleanup tool, or authorization decision.
