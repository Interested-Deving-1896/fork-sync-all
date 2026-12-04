# FSA Layout Engine

The FSA Layout Engine is the authoritative layout-contract consumer and validator
for the Fork-Sync-All ecosystem. FSA as vendor owns and versions the contract;
FSA-API, registered imports, template consumers, and mirror instances consume it.

## Responsibilities

- Publish the canonical repository layout and its versioned component manifest.
- Inspect a repository as a source, mirror, or consumer without assuming every
  role contains every source-only component.
- Validate required components and report optional components as warnings.
- Reject unsafe manifest paths and duplicate component identities.
- Provide machine-readable JSON output for FSA-API and automation integrations.
- Define safety constraints for protected mirrors and consumer-owned files.

The first implementation is deliberately read-only. It does not create, move,
delete, overwrite, or migrate repository content. Layout migrations must be
separately planned, dry-run, reviewed, and explicitly approved.

## Contract ownership

| Surface | Owner | Contract |
|---|---|---|
| Canonical layout | FSA vendor | `config/fsa-layout.yml` |
| API discovery | FSA-API | Read-only layout inspection and validation |
| Imported repositories | Registered-imports | Validate role and report compatibility; no implicit rewrite |
| Template consumers | Template engine | Apply only declared profile paths and preserve protected files |
| Mirror chain | Mirror policy | Preserve canonical layout and enforce source-to-mirror direction |

## CLI

```bash
python3 scripts/fsa-layout-engine.py validate --role source
python3 scripts/fsa-layout-engine.py inspect --root /path/to/repository --role mirror --format json
python3 scripts/fsa-layout-engine.py validate --root /path/to/consumer --role consumer
```

Exit codes: 0 valid, 1 required layout component missing, 2 invalid manifest,
invalid role, or unreadable input.

## Compatibility

The current contract is schema 1.0 and layout 1.0.0. Compatibility is major-version
based. Unknown components are reported as warnings; missing required components
are errors. A repository is never auto-migrated merely because it fails validation.
