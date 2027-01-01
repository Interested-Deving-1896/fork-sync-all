# Agnostic README & Documentation Migration Engine

**Status:** proposed contract / offline-planning foundation  
**Tracking:** FSA issue [#1625](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1625)  
**Shared identity contract:** [#1620](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1620)  
**Related orchestration:** Generational Migration Engine PR [#922](https://github.com/Interested-Deving-1896/fork-sync-all/pull/922)

## Purpose and ownership

This engine inventories and migrates repository documentation and textual references when canonical repository coordinates, paths, documentation layouts or project generations change.

It is deliberately not a blind replacement tool. It must distinguish repository identity from product identity, compatibility names, upstream projects and historical references.

The engine owns documentation/reference/path migration. The Generational Migration Engine owns generation lineage and semantic code/API compatibility planning. Repository rename execution remains owned by the Agnostic Repository Rename Engine.

## Supported inputs

The initial implementation should support UTF-8 text in Markdown, reStructuredText, AsciiDoc, HTML and explicitly allowlisted text-based configuration/documentation files. Additional formats require dedicated parsers and fixtures.

Binary files, generated output, vendored trees, lockfiles, files over configured size limits and paths outside declared roots are excluded by default.

## Reference classification

Every discovered reference must be classified, with source path and line/column evidence where available:

- canonical web, API, HTTPS clone and SSH clone URLs;
- legacy repository slugs and redirects;
- badges, release links and workflow/action references;
- relative links, anchors, images and other local assets;
- submodule URLs and package/container registry references;
- product names, CLI commands, package/service/profile/hostname/artifact identifiers;
- mirror destinations and direction-specific references;
- external upstream links;
- historical, provenance, changelog and compatibility references;
- generated or vendored content;
- unknown or ambiguous references.

Unknown references are preserved and reported. A missing classification is a plan blocker when the reference could be affected by the requested migration.

## Manifest-driven policy

A versioned manifest must declare:

- source repository identity and exact source commit;
- target canonical identity and optional path mapping;
- approved URL and path transformations;
- explicit legacy alias allowlist;
- deny rules for external upstreams and protected compatibility identifiers;
- included/excluded roots and file classes;
- generated-file ownership and required generator commands (never run implicitly);
- expected link/anchor validation policy;
- migration identifier and manifest version.

A transformation is permitted only when the reference classification and exact source/target mapping are authorized. String similarity or matching a substring is not sufficient.

## Execution lifecycle

1. **Inventory:** read-only scan and classification.
2. **Plan:** deterministic list of candidate transformations, preserved references, unknowns, exclusions and blockers.
3. **Dry run:** generate a patch/diff in memory or as an artifact; do not modify the working tree.
4. **Validate:** check path confinement, local targets, anchors, assets, front matter, code fences and protected content.
5. **Apply:** only on a dedicated feature branch after exact manifest/revision/path authorization; emit a reviewable commit/PR.
6. **Verify:** rerun the inventory, confirm idempotence, validate links and compare the post-migration reference inventory.
7. **Report:** preserve before/after mappings, source revision, manifest digest, test evidence and unresolved references.

The default command must be report-only. Dry-run does not imply apply permission.

## Preservation rules

- Preserve product names and legacy CLI/package/service identifiers unless the manifest explicitly migrates that exact identifier.
- Preserve external upstream URLs and references; never rewrite them merely because they contain a similar owner or project name.
- Preserve historical and provenance statements, changelogs, license notices, copyright statements and generated-file markers.
- Preserve code examples unless the reference is explicitly classified and transformed by policy.
- Do not modify generated files unless the owning generator and output policy are declared; do not execute generators implicitly.
- Keep mirror destinations distinct from canonical source URLs.
- Avoid changing link text when only a destination URL requires migration.

## Safety and path confinement

- Resolve every candidate path under an explicitly declared root and reject traversal, symlink escapes and unexpected file types.
- Enforce file-size and encoding limits.
- Never modify protected/default branches directly.
- Never rewrite Git history, tags, releases or binary assets.
- Never trigger mirror propagation, release, deployment or provider-side rename.
- Network link checks are optional read-only checks; offline validation is preferred and rate-limited network validation must not leak credentials.
- Produce a machine-readable report and human-reviewable diff.

## CLI and workflow shape (proposed)

- `fsa docs-migrate audit --manifest <path>`
- `fsa docs-migrate plan --manifest <path> --format json`
- `fsa docs-migrate validate-plan <plan.json>`
- `fsa docs-migrate diff <plan.json>`

An apply command remains disabled until manifest validation, path-confinement tests, idempotence tests, writer-boundary authorization and independent review are complete.

PR-event CI should validate manifests, fixtures, plans and generated diffs without provider writes or mirror dispatches.

## Required test matrix

Fixtures must cover canonical slug changes, preserved legacy aliases, external upstream links, mirror URLs, badges, relative links, anchors, image paths, front matter, fenced code blocks, generated docs, symlink/path traversal attempts, binary/oversized files, unknown references, duplicate mappings and rerun idempotence.

Negative tests must prove that denied or ambiguous references are preserved and reported, not rewritten.
