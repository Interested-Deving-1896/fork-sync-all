# FSA open-PR repository mirror admission

**Snapshot date:** 2026-12-24  
**Source repository:** `Interested-Deving-1896/fork-sync-all`  
**Scope:** repositories explicitly referenced in descriptions of the 527 open FSA pull requests returned by the paginated GitHub listing at the time of this inventory.

## Admission model

The canonical source namespace is `Interested-Deving-1896`. The live-chain manifest admits each listed source repository to both configured GitHub mirror namespaces:

- `OpenOS-Project-OSP`
- `OpenOS-Project-Ecosystem-OOC`

This is an admission/configuration change only. It does not dispatch mirror workflows, create downstream repositories, push refs, or assert that downstream copies are already present or synchronized. Existing FSA mirror workflows remain the only propagation executors. The live-chain manifest remains the gate for project admission.

## Repositories newly admitted

All repositories below were confirmed to exist in the canonical `Interested-Deving-1896` namespace and were not already listed in `config/live-chain-manifest.json` at the time of this change. Their default branches are intentionally not changed by this manifest.

| Repository | Referencing open FSA PRs |
|---|---|
| [`Agnostic-Unified-AI-Agent-Framework`](https://github.com/Interested-Deving-1896/Agnostic-Unified-AI-Agent-Framework) | [#1590](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1590), [#1639](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1639) |
| [`ARTEX`](https://github.com/Interested-Deving-1896/ARTEX) | [#1590](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1590) |
| [`Incus-Engine-Subsystem`](https://github.com/Interested-Deving-1896/Incus-Engine-Subsystem) | [#1371](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1371), [#1381](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1381) |
| [`LXD-Manager`](https://github.com/Interested-Deving-1896/LXD-Manager) | [#947](https://github.com/Interested-Deving-1896/fork-sync-all/pull/947) |
| [`New-Democratic-Green-Liberal-Socialist-Party_NDGLSP`](https://github.com/Interested-Deving-1896/New-Democratic-Green-Liberal-Socialist-Party_NDGLSP) | [#1582](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1582) |
| [`apps-projectcenter`](https://github.com/Interested-Deving-1896/apps-projectcenter) | [#1644](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1644) |
| [`blincus`](https://github.com/Interested-Deving-1896/blincus) | [#888](https://github.com/Interested-Deving-1896/fork-sync-all/pull/888) |
| [`calamares-upstream`](https://github.com/Interested-Deving-1896/calamares-upstream) | [#977](https://github.com/Interested-Deving-1896/fork-sync-all/pull/977) |
| [`downdetector-mcp`](https://github.com/Interested-Deving-1896/downdetector-mcp) | [#1642](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1642) |
| [`instl`](https://github.com/Interested-Deving-1896/instl) | [#1609](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1609) |
| [`magetool`](https://github.com/Interested-Deving-1896/magetool) | [#1584](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1584) |
| [`ntlinux`](https://github.com/Interested-Deving-1896/ntlinux) | [#1332](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1332), [#1466](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1466) |
| [`oa-tools`](https://github.com/Interested-Deving-1896/oa-tools) | [#922](https://github.com/Interested-Deving-1896/fork-sync-all/pull/922) |
| [`penguins-eggs`](https://github.com/Interested-Deving-1896/penguins-eggs) | [#922](https://github.com/Interested-Deving-1896/fork-sync-all/pull/922), [#1256](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1256) |
| [`penguins-eggs-integrations`](https://github.com/Interested-Deving-1896/penguins-eggs-integrations) | [#922](https://github.com/Interested-Deving-1896/fork-sync-all/pull/922) |
| [`reactos`](https://github.com/Interested-Deving-1896/reactos) | [#1332](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1332), [#1466](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1466) |
| [`unified-agnostic-api`](https://github.com/Interested-Deving-1896/unified-agnostic-api) | [#1086](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1086), [#1087](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1087), [#1250](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1250), [#1346](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1346), [#1385](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1385), [#1407](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1407), [#1454](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1454), [#1478](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1478), [#1482](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1482), [#1639](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1639), [#1652](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1652) |
| [`union`](https://github.com/Interested-Deving-1896/union) | [#943](https://github.com/Interested-Deving-1896/fork-sync-all/pull/943), [#1212](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1212) |
| [`yamler`](https://github.com/Interested-Deving-1896/yamler) | [#609](https://github.com/Interested-Deving-1896/fork-sync-all/pull/609), [#610](https://github.com/Interested-Deving-1896/fork-sync-all/pull/610), [#611](https://github.com/Interested-Deving-1896/fork-sync-all/pull/611) |
| [`yamllint-ts`](https://github.com/Interested-Deving-1896/yamllint-ts) | [#612](https://github.com/Interested-Deving-1896/fork-sync-all/pull/612) |

## Already admitted

These repositories were referenced by open FSA PR descriptions but were already present in the live-chain manifest, so no duplicate entries were added:

- `Interested-Deving-1896/fork-sync-all` — canonical FSA repository.
- `Interested-Deving-1896/btrfs-dwarfs-framework`.
- `Interested-Deving-1896/KPort`.
- The OSP and OOC organization profile repositories are already represented by the existing profile-repository exception entries.

## Excluded references

- `Interested-Deving-1896/FSA-AI` was referenced by PR #1590 but GitHub returned 404 for the repository lookup. It is not admitted until the repository exists and is verified.
- A PR description contained `Incus-Engine-Subsystem.` with trailing punctuation. The actual verified repository is `Incus-Engine-Subsystem`; only the verified canonical spelling is admitted.
- References to repositories outside the canonical namespace, ordinary documentation links, and third-party dependencies are not automatically admitted as canonical mirror projects by this inventory.

## Why this does not modify `registered-imports.json`

That file is an active upstream synchronization registry. Its worker bare-clones each declared source and pushes all branches and tags into the corresponding `Interested-Deving-1896/<target_name>` repository. The repositories inventoried here are already owned by the canonical namespace. Registering them as imports with themselves as sources would create self-sync entries, not useful upstream imports, and could cause unnecessary provider writes.

Accordingly, this change uses the correct live-chain admission boundary for canonical projects and leaves the 156 existing upstream-import entries unchanged. If FSA later needs one unified registry for both upstream imports and owned mirror projects, it should introduce explicit record types and ensure the import worker processes only upstream-import records.

## Validation and safety

- The existing live-chain manifest validator is the validation contract for the changed admission list.
- All additions use the existing `managed` README policy; the separate README audit remains responsible for detecting downstream README drift.
- No mirror propagation, branch/ref writes, repository creation, settings changes, credentials, workflow dispatch, releases, deployments, or merges were performed.
- FSA authorization policy #1011 remains authoritative. This draft PR requires exact-head CI and independent review before any merge or live propagation.
