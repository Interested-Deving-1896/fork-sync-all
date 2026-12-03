# FSA Static Consumer Reference Resolution v1.2

## Purpose

`scripts/fsa_consumer_reference_resolver.py` adds an offline, source-level
reference graph to the consumer audit. It resolves statically visible local
GitHub reusable-workflow paths, GitLab local/file includes, shell `source` /
`.` paths, and repository-local Python imports.

## Usage

```sh
python3 scripts/fsa_consumer_reference_resolver.py --root .
python3 scripts/fsa_consumer_reference_resolver.py --root . --output /tmp/fsa-reference-graph.json
python3 -m unittest discover -s tests -p 'test_fsa_consumer_reference_resolver.py' -v
```

## Result interpretation

- `resolved_edges` records a source path, reference kind, resolved local target,
  and `resolved` status.
- `unresolved_references` retains dynamic shell references, missing local
  targets, Python imports not proven repository-local, and parse failures.
- `oversized_files_excluded` explicitly lists files omitted by the configured
  size limit; these are not silently treated as scanned.
- `symlink_paths_excluded` explicitly lists symlinked files and directories.
  Their targets are not followed, including targets outside the repository.
- `unreadable_files` records paths that could not be statted or decoded.
- The top-level status is deliberately
  `static_reference_resolution_not_runtime_call_graph`.

The resolver does not execute source files, run workflows, contact GitHub or
GitLab, fetch remote reusable workflows, or infer authorization. A resolved
edge proves only that a static path points to a local file in the scanned
checkout. It does not prove that the caller runs, that the target is invoked,
or that any operation is authorized.

## Known limitations

The implementation is intentionally conservative and incomplete. It does not
fully interpret YAML syntax, GitLab project/ref/component include semantics,
YAML anchors, shell expansion/control flow, Python namespace packages/import
hooks, computed imports, generated files, submodules, remote includes, or
provider-side runtime state. Symlinked targets are deliberately excluded and
may contain additional consumers requiring separate review. Python imports
that cannot be tied to a local module remain external-or-unresolved rather
than being assumed local.

Use the output to prioritize manual tracing. Do not use it as a migration
approval, runtime call graph, production conformance certificate, dispatch
preflight, or authorization decision. Unknown remains unknown/hold.

## Authority boundaries

The resolver creates no new authority. Reconcile results with #1306 operating
mode/evidence policy, #1168 engine registry, #1175 workflow bindings, #1136
dispatch authority, #1237 operation identity/proof, #1149 provider adapters,
and #1011 global authorization gate. Classification, policy eligibility,
recommendation, dispatch, authorization, enforcement and execution outcome
remain separate.
