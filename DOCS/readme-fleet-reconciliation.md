# README fleet registry reconciliation

`scripts/readme-fleet-inventory.py` combines four existing registry sources into
one deduplicated, read-only repository inventory:

- `config/template-consumers.yml` — template tier, profile and disabled state.
- `registered-imports.json` — import provenance and upstream coordinates.
- `config/live-chain-manifest.json` — mirror-chain README audit policy.
- `config/readme-subsystem.json` — canonical profile source and generated consumers.

## Run

The repository's existing Python validation environment uses PyYAML.

```sh
python3 scripts/readme-fleet-inventory.py \
  --output-json /tmp/readme-fleet-inventory.json \
  --output-markdown /tmp/readme-fleet-inventory.md
python3 -m unittest tests/test_readme_fleet_inventory.py
```

## Safety semantics

This is an inventory and reconciliation report, not a repair engine. It does
not call GitHub APIs, fetch README bodies, dispatch workflows, or modify any
repository. Registry membership is not equivalent to write authorization:

- `managed` template consumers can receive non-README template files only; `sync-template.sh` globally excludes `README.md`.
- Protected, delegated and disabled consumers are non-writable.
- A managed mirror README policy grants audit scope, not write permission.
- Registered imports are provenance only and never grant README write access.
- Unknown tiers, duplicate consumer declarations and conflicting ownership
  signals fail closed as unresolved/non-writable.
- Profile subsystem content sources and generated consumers retain their
  distinct ownership classifications.

The report intentionally does not claim README health. The existing mirror
README audit remains responsible for checking live README contents and drift.
A future remediation workflow must consume this inventory and separately
verify canonical ownership, platform permissions and per-project approval
before proposing targeted changes.
