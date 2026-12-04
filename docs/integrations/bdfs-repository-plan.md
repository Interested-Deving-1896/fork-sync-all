# FSA BDFS repository packaging plan (v1)

This implementation is the first executable slice of FSA issue #1197. It deliberately stops before recipe validation or build execution.

## Responsibilities

- **FSA** supplies a forge/source identity already resolved to a full immutable Git commit, classifies repository layout, and produces a deterministic target plan.
- **BDFS** remains authoritative for package recipe and manifest schemas, canonical source/package directories, dependency semantics, build/install behavior, and environment consumption.
- **KPort** remains the native package backend owner for Alpine APK and Android APK as separate ecosystems, Windows EXE/MSI, macOS DMG/PKG, Linux DEB/RPM and AppImage.
- DwarFS images, Btrfs snapshots/subvolumes, rootfs and workspace images remain BDFS filesystem artifacts, not native installers.

The planner consumes a JSON inventory supplied by an upstream source resolver. It does not fetch Git refs or infer a commit from a branch/tag. A full 40- or 64-character object ID is mandatory.

## Input shape

The input contains:
- source: url, human-readable ref, and immutable commit;
- inventory.paths: repository-relative paths from the pinned tree;
- optional explicit_kind: caller-approved classification when marker-based classification is ambiguous;
- optional recipe: BDFS recipe path and SHA-256 digest (presence is recorded, not validated);
- targets: target OS, optional distribution/release, architecture, ABI, and requested output formats.

A repository with conflicting or absent markers remains unknown. The planner never assumes every repository is packageable. Path traversal, absolute paths, incomplete commit IDs, missing recipe paths, unknown architectures, ambiguous generic APK, empty output-format lists and unsupported formats fail closed. APK output identifiers must be ecosystem-specific: `alpine-apk` or `android-apk`.

## Decisions

- requires_explicit_classification
- requires_bdfs_recipe
- requires_target_matrix
- blocked_missing_inventory
- blocked_unsupported_target
- plan_ready

plan_ready means only that supplied metadata is structurally sufficient for a future BDFS-owned recipe-validation stage. It does not mean the recipe passed BDFS schema validation or that a build is possible.

## Non-execution guarantees

The planner does not clone/fetch repositories or resolve mutable refs; read or execute repository recipes; invoke shell commands, package managers, compilers or container engines; write source trees, packages, manifests or BDFS runtime state; publish, sign, install, deploy or propagate mirrors.

The execution_enabled and mutation_enabled fields are always false. The CLI output file uses exclusive creation so it will not overwrite an existing plan.

## Run tests

    python3 -m unittest discover -s tests -p 'test_bdfs_repository_plan.py' -v
    python3 scripts/bdfs-repository-plan.py --input plan-input.json

## Next integration gate

Connect this planner to the existing FSA Origin/Source resolver and .github/workflows/bdfs-package.yml only after the source inventory format and BDFS contract branch are agreed. The next stage must call the BDFS-owned contract validator; it must not copy or fork BDFS schemas into FSA. Build execution remains a separate isolated-runner authorization boundary.
