# Agnostic Actions / Pipeline Store — initial inventory slice

## Purpose

The Agnostic Actions / Pipeline Store is FSA's provider-neutral catalog and
interoperability layer for automation assets. It records what exists, where it
came from, what consumes it, and what can be ported without silently changing
semantics. It is not a second workflow dispatcher, scheduler, runner manager,
engine registry, repository store, artifact store, or authorization authority.

The first implementation slice is intentionally local and read-only:

```bash
python3 scripts/automation-asset-inventory.py
python3 scripts/automation-asset-inventory.py --root /path/to/checkout --output inventory.json
```

The scanner reads checked-in files only. It recognizes:

- GitHub Actions workflow files in `.github/workflows/`;
- GitHub workflow templates in `.github/workflow-templates/`;
- local GitHub Action implementations (`action.yml` / `action.yaml`);
- the root `.gitlab-ci.yml` pipeline definition;
- static GitHub `uses:` and GitLab `include:` consumer references.

It emits a versioned JSON inventory with SHA-256 content digests, deterministic
asset IDs, local consumer edges, immutable-SHA pin detection, and safe
configuration-reference names. Secret values are never collected. GitLab shell
variable names are reported as unclassified because a local YAML file cannot
prove whether a CI variable is protected or secret.

## Provenance rules

Every local asset starts as `unknown-or-unverified`. A file's presence in an
FSA-controlled checkout is not evidence that FSA authored, generated, imported,
or adapted it. The scanner deliberately does not infer author, origin, license,
upstream lineage, creation time, or commit revision. Those classifications
require commit, generator, import, fork, or attribution evidence from the
canonical provenance contracts.

## Consumer graph semantics

A consumer edge represents a declared/static reference found in source. It does
not prove that a workflow or pipeline ran, succeeded, or behaved correctly.
Remote references are not resolved by this offline scanner. Full provider/store
coverage, Marketplace listings, observed runs, and artifacts require the
existing provider adapters and operation/evidence contracts.

Local references are marked resolved only when the referenced local asset is
present in the scanned checkout. External and unresolved references remain
explicit rather than being guessed.

## Boundaries and next integrations

- Reuse the provider adapters and contracts owned by the existing FSA
  interoperability work; do not create another forge connector.
- Register the engine only through the canonical #1168 engine manifest and
  bind its operator entrypoints only through #1175.
- Keep dispatch under #1136, authorization under #1011, runner placement under
  #1163, store federation under #1216, and operation/evidence correlation under
  #1237/#1248.
- Use #1359 import-assessment results for repository assimilation rather than
  duplicating that capability.
- Keep the automation-asset catalog distinct from the current
  [GitHub-Store](https://github.com/Interested-Deving-1896/GitHub-Store)
  application. Its public README describes a free/open-source app store for
  installable GitHub release assets (for example APK, EXE, DMG, DEB, RPM, and
  AppImage packages), not an Actions Marketplace or pipeline registry. Its
  current app import/export code handles tracked installed-app repository
  metadata, not workflow or pipeline definitions. A future integration, if
  separately agreed, should project compatible release/package metadata and
  verified evidence into the app store; it must not treat Actions or pipelines
  as installable packages.
- The previously proposed sponsorship tiers, paid entitlements, listing
  webhooks, and store-side commercial policy are not verified as existing
  GitHub-Store capabilities and are not assumed by this engine.
- BDFS remains the owner of runtime, filesystem, package, and artifact payload
  semantics. Workflow run artifacts are evidence/output references, not
  automatically promoted into source assets or a durable blob store.

No remote API calls, Marketplace requests, workflow dispatches, imported
automation execution, provider writes, imports/exports, secret access, or
cross-repository propagation occur in this slice.

## Known limitations

- Only the local worktree is scanned; this is not an organization-wide or
  cross-forge inventory.
- The source revision is `null` unless a future adapter supplies verified
  commit/tree evidence.
- Provenance is unknown until independent evidence is joined.
- Remote action/workflow references are recorded but not fetched or resolved.
- Provider-specific portability and lossless import/export are not yet
  implemented. YAML parsing alone is not semantic compatibility.
- Workflow run history, artifacts, marketplace records, licenses, attestations,
  vulnerabilities, runner capabilities, and protected variable scopes are not
  inferred.
