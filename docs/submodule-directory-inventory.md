# Submodule and directory inventory

The read-only inventory tool extends the existing `config/subtree-manifest.yml`
control plane. It does not create a second dependency registry.

## Run locally

```sh
python3 -m pip install PyYAML
python3 scripts/audit-submodule-directory.py --repo-root .
```

Optional report files:

```sh
python3 scripts/audit-submodule-directory.py \
  --repo-root . \
  --json-out inventory.json \
  --markdown-out inventory.md
```

## Reconciliation

The tool compares three sources of submodule state:

1. `config/subtree-manifest.yml` declarations;
2. `.gitmodules` path and URL declarations;
3. mode-`160000` gitlink entries in the checked-out `HEAD` tree.

It also reports declared subtree prefixes and classifies tracked directories
using conservative path heuristics. Directory ownership is deliberately
reported as `unassigned` until an explicit ownership contract is adopted;
classification is not proof of ownership or provenance.

## Status semantics

- `clean`: all inspected sources reconcile.
- `warning`: non-blocking metadata drift, such as a .gitmodules declaration
  not represented in the manifest.
- `blocked`: conflicting declarations, missing gitlinks, orphan gitlinks,
  duplicate paths, or managed-path collisions.
- `partial`: Git or manifest evidence could not be read completely.

A partial inventory is never treated as clean. The tool is offline and
read-only: it does not initialize submodules, fetch upstreams, run source code,
move directories, update pins, dispatch workflows, or change files.

The existing `scripts/manage-subtrees.sh` and
`.github/workflows/manage-subtrees.yml` remain separate mutation mechanisms.
This validator does not authorize or invoke them.
