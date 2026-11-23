# Declared repository source-scope inventory

`scripts/build-declared-source-scope.py` builds a deterministic, offline union of repository identities declared by the current FSA registries:

- `registered-imports.json`: upstream source repositories and their FSA sync targets;
- `config/template-consumers.yml`: template consumers and their tier/profile metadata;
- `config/live-chain-manifest.json`: source projects and declared OSP/OOC mirror counterparts;
- `.gitmodules`: submodule source URLs and paths;
- `config/subtree-manifest.yml`: submodule, subtree, and enabled umbrella declarations;
- `config/shell-tools-registry.yml`: vendored shell-tool upstreams;
- `config/gitlab-mirror-sources.yml` and its referenced subgroup registries: explicitly mapped GitLab mirror targets.

The output deduplicates identities by platform and canonical repository path while preserving every declaration and relationship. Each input is SHA-256 fingerprinted so reports can be tied to the exact registry contents.

## Run

```sh
python3 -m pip install PyYAML
python3 scripts/build-declared-source-scope.py \
  --json-out declared-source-scope.json \
  --markdown-out declared-source-scope.md
python3 -m unittest discover -s tests -p "test_declared_source_scope.py" -v
```

## Evidence semantics and safety

This phase performs no network access. It does not establish that a declared repository exists, is accessible, is owned by the declaring project, or contains the expected source. It does not fetch trees or contents, initialize submodules, execute source, change pins or directories, dispatch workflows, write repositories, publish artifacts, or propagate mirrors.

A declaration is not authorization. Mirror counterparts and sync targets are relationship records only. Non-GitHub namespaces remain visible for a future provider-specific read-only adapter; they are not silently discarded or called clean. Immutable revision, provenance, license, ownership, and remote availability remain unknown until a separate read-only evidence phase establishes them.

The workflow uploads the generated JSON and Markdown as a short-lived artifact. It uses `contents: read` and has no mutation permissions.
