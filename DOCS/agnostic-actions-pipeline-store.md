# Agnostic Actions / Pipeline Store — initial inventory slice

## Purpose

The Agnostic Actions / Pipeline Store is FSA's provider-neutral catalog and
interoperability layer for automation assets. It records what exists, where it
came from, what consumes it, and what can be ported without silently changing
semantics. It is not a second workflow dispatcher, scheduler, runner manager,
engine registry, repository store, artifact store, or authorization authority.

## Local worktree inventory

The offline scanner reads checked-in files only:

```bash
python3 scripts/automation-asset-inventory.py
python3 scripts/automation-asset-inventory.py --root /path/to/checkout --output inventory.json
```

It recognizes GitHub Actions workflows, workflow templates, local action
implementations, the root GitLab CI pipeline, and static GitHub `uses:` /
GitLab `include:` references. It emits SHA-256 digests, deterministic asset
IDs, consumer edges, immutable-SHA pin detection, and safe configuration
reference names. Secret values are never collected.

## Remote provider source-path inventory

A second read-only stage now enumerates visible repositories and their
automation source paths through the existing `scripts/includes/platform-adapter.sh`
GET/list functions. It does not introduce another connector.

GitHub:

```bash
PLATFORM_TOKEN="$GITHUB_READ_TOKEN" python3 scripts/automation-provider-inventory.py \
  --platform github --namespace Interested-Deving-1896 --max-projects 100 --project-offset 0
```

GitLab group and subgroup inventory:

```bash
PLATFORM_TOKEN="$GITLAB_READ_TOKEN" python3 scripts/automation-provider-inventory.py \
  --platform gitlab --namespace openos-project --include-subgroups --max-projects 100 --project-offset 0
```

The platform adapter also accepts its existing `GH_TOKEN` / `GITLAB_TOKEN`
environment fallbacks. Tokens must be supplied through the caller's secure
environment; never put them in command arguments, inventory output, issue
comments, or logs. For a self-hosted instance, pass `--host` with its base
URL. The command only invokes the adapter's `pa_api_get` and
`pa_list_project_coordinates` functions.

Use `--project-offset` with `--max-projects` to scan large namespaces in
bounded windows (for example offsets 0, 100, 200). Every report records the
discovered count, selected count and offset; a window that does not cover the
entire visible namespace is explicitly partial. The reports are window-level
evidence and must be reconciled before anyone claims a complete namespace
inventory.

This stage pins each repository observation to the default branch's commit,
records matching source paths and provider object IDs, and reports repository
permission failures, provider tree truncation, and configured limits as
partial coverage. It fetches only selected workflow, composite-action metadata, and pipeline YAML
files at that pinned commit, parses them in memory, and emits static consumer
edges for GitHub/Gitea/Forgejo `uses:` references (including composite-action
dependencies) and GitLab `include:` references.
It never serializes or persists source contents or secret values. Content
parsing is bounded by `--max-content-files-per-project` (default 25) and a
2 MiB per-file limit. It does not execute workflows, inspect Marketplace
listings, query run history, or make any provider writes.
GitHub, GitLab, Gitea, Forgejo, and Codeberg are supported through the
existing shared adapter. Gitea and Forgejo require `--host`; Codeberg defaults
to `https://codeberg.org`. Gitea/Forgejo/Codeberg inventory uses the shared
Forgejo-compatible v1 repository/tree API contract. API/version differences
are recorded as inaccessible or partial rather than being inferred as success.

Gitea example:

```bash
PLATFORM_TOKEN="$GITEA_READ_TOKEN" python3 scripts/automation-provider-inventory.py \
  --platform gitea --host https://git.example --namespace my-organization
```

Forgejo and Codeberg use the corresponding `--platform forgejo` or
`--platform codeberg` values. The scanner recognizes `.gitea/workflows/`, `.forgejo/workflows/`, and their
local action directories in addition to GitHub and GitLab automation paths.

The provider inventory schema is
`schema/automation-provider-inventory.schema.json`. The local inventory
schema is `schema/automation-asset-manifest.schema.json`. These are separate
evidence shapes: provider path discovery is not yet the full canonical asset
catalog, provenance graph, or consumer graph.


## Portability and import/export dry-run assessment

The first portability planner is deliberately conservative and never writes to a
provider. It parses one local source file, computes its SHA-256 digest, detects
semantic feature categories without serializing YAML values, and emits a
versioned plan:

```bash
python3 scripts/automation-portability-plan.py \
  --source-file .github/workflows/ci.yml \
  --source-provider github_actions \
  --target-provider gitlab_ci \
  --asset-kind pipeline
```

Same-provider plans are classified `lossless` only as byte-preserving native
exports; no import/export mutation is performed. Cross-provider pipeline plans
remain `blocked` until semantic equivalence and explicit feature mappings are
proven. Action implementations, reusable workflows, and workflow templates
without a native target equivalent are `unsupported`. The planner reports
feature categories such as permissions, triggers, concurrency, environment
protection, matrix/parallelism, caches, artifacts, runner selection, secrets,
variables, reusable contracts, and deployment semantics. It does not echo
source YAML values or secret literals.

The planner rejects source paths outside the selected repository root and
symlink traversal. Its schema is
`schema/automation-portability-plan.schema.json`. The output is a non-executable
assessment, not an authorization token or provider write plan.

## Observed GitHub Actions run and artifact metadata

A separate read-only evidence collector now records observed GitHub Actions runs
and job/step-status and artifact metadata. It reuses the same provider adapter
and does not download logs or artifact archives:

```bash
PLATFORM_TOKEN="$GITHUB_READ_TOKEN" python3 scripts/automation-github-run-evidence.py \\
  --namespace Interested-Deving-1896 \\
  --max-projects 25 --project-offset 0 \\
  --max-runs-per-project 20 --max-artifacts-per-run 20 \\
  --output github-actions-evidence.json
```

The versioned output schema is
`schema/automation-github-run-evidence.schema.json`. Each run is tied to its
repository, workflow ID/path, run ID/attempt, event, conclusion, branch and
head SHA. Job metadata includes job IDs, names, status/conclusion and
timestamps; step metadata includes only step number and status/conclusion
(step names are deliberately omitted). Artifact metadata includes ID, name,
byte size, expiry, creation time and provider digest where supplied. It
deliberately excludes actors, runner identifiers, job logs, archive download
URLs and artifact contents.

The collector is GitHub Actions-specific in this first slice. It marks
repository/run/job/artifact limits and inaccessible API responses as partial
coverage. Defaults are bounded to 25 repositories, 20 runs per repository,
100 jobs per run and 20 artifacts per run. A run conclusion is observed
provider metadata, not an independent attestation that the run or its
artifacts are trustworthy. GitLab execution evidence is collected separately
with its provider-specific pipeline/job model; Gitea, Forgejo and Codeberg
execution evidence is not yet implemented and is not inferred from
source-file inventory.

GitLab pipelines, jobs and artifact metadata are collected separately because
GitLab's execution model differs from GitHub Actions:

```bash
PLATFORM_TOKEN="$GITLAB_READ_TOKEN" python3 scripts/automation-gitlab-run-evidence.py \\
  --namespace openos-project --include-subgroups \\
  --max-projects 25 --project-offset 0 \\
  --max-pipelines-per-project 20 --max-jobs-per-pipeline 20 \\
  --output gitlab-pipeline-evidence.json
```

The output schema is
`schema/automation-gitlab-run-evidence.schema.json`. Both execution-evidence
collectors accept `--project-offset` so large namespaces can be scanned in
bounded windows; each output records its offset and selected/discovered counts
and remains partial until the full visible namespace is covered and the
windows are reconciled. It records pipeline IDs,
commit/ref, source/status and timestamps; job IDs/names/stages/status/timings;
and artifact filenames, formats, sizes and file types where the API exposes
them. It records only whether a runner is assigned, not runner IDs, IPs,
manager identifiers or host details. It never retrieves job traces/logs,
pipeline variables, artifact archives or artifact contents. Repository, pipeline, job and artifact limits
and inaccessible responses are explicit partial coverage. This is metadata
observation, not independent verification of successful delivery or artifact
integrity.

## Provenance rules

Every local asset starts as `unknown-or-unverified`. A file's presence in an
FSA-controlled checkout is not evidence that FSA authored, generated, imported,
or adapted it. The root `registered-imports.json` is a repository-level upstream
sync registry; it can establish a repository's declared upstream relationship,
but it does not prove that any particular workflow/action file was copied from
that source or authored by FSA. Author, asset origin, license, upstream
lineage, creation time, and revision require independent file-level commit,
generator, import, fork, or attribution evidence. Repository lineage and asset
lineage must remain separate.

## Consumer graph semantics

A consumer edge represents a declared/static reference found in source. It does
not prove that a workflow or pipeline ran, succeeded, or behaved correctly.
The local scanner resolves local references only against the scanned checkout.
The remote provider scanner resolves local workflow/action references against
the same repository's pinned automation-path inventory and resolves positive
cross-repository references only when the target repository and exact asset
path are both present in the bounded namespace inventory. A visible repository without a matching asset path is marked
`repository-visible-asset-unresolved` only when its tree inventory is complete;
a truncated or capped target tree is marked
`repository-visible-inventory-incomplete`. Repositories outside the scan
remain `external-or-provider-native`. These
states are not conflated with observed execution. Remote
workflow/pipeline YAML is parsed in memory only, and URL credentials/query
material in references is redacted before output.

## Boundaries and next integrations

- Reuse the provider adapters and contracts owned by existing FSA
  interoperability work; do not create another forge connector.
- Register the engine only through the canonical #1168 engine manifest and
  bind operator entrypoints only through #1175.
- Keep dispatch under #1136, authorization under #1011, runner placement under
  #1163, store federation under #1216, and operation/evidence correlation under
  #1237/#1248.
- Use #1359 import-assessment results for repository assimilation rather than
  duplicating that capability.
- Keep the automation-asset catalog distinct from the current
  [GitHub-Store](https://github.com/Interested-Deving-1896/GitHub-Store)
  application. Its public README describes an app store for installable GitHub
  release assets, not an Actions Marketplace or pipeline registry. Its current
  app import/export code handles tracked installed-app repository metadata,
  not workflow or pipeline definitions. A future integration, if separately
  agreed, should project compatible release/package metadata and verified
  evidence into the app store; it must not treat Actions or pipelines as
  installable packages.
- Previously proposed sponsorship tiers, paid entitlements, listing webhooks,
  and store-side commercial policy are not verified as existing GitHub-Store
  capabilities and are not assumed by this engine.
- BDFS remains the owner of runtime, filesystem, package, and artifact payload
  semantics. Workflow run artifacts are evidence/output references, not
  automatically promoted into source assets or a durable blob store.

## Known limitations

- Provider inventory covers only repositories visible to the supplied token.
- Provider inventory supports GitHub, GitLab, Gitea, Forgejo, and Codeberg via
  the shared adapter; Gitea/Forgejo require an explicit host.
- GitHub recursive tree truncation, configured repository/file limits,
  inaccessible projects, and bounded GitLab pagination are explicit partial
  coverage, not silently treated as complete.
- The remote stage parses selected workflow/pipeline source in memory to build
  static consumer edges, but does not persist file contents or collect secret
  values. It does not inspect Marketplace records.
- GitHub, GitLab, Gitea, Forgejo, and Codeberg run-evidence collectors record
  bounded run/pipeline, job, step-status, and artifact metadata only. They do
  not fetch logs or artifact archives, and metadata is not independent
  attestation of correctness. Gitea-compatible endpoint availability varies
  by instance/server version and unsupported responses remain partial.
- Provenance remains unknown until independent file-level authorship,
  generator, import, fork, or source-control lineage evidence is joined.
- Provider-specific portability and lossless import/export are not yet
  implemented. YAML parsing alone is not semantic compatibility.
- Marketplace catalog records, licenses, attestations, vulnerabilities,
  runner capabilities, protected variable scopes, and complete run-history
  coverage are not inferred by the source inventory.
- No workflow dispatch, imported automation execution, provider writes,
  import/export mutation, secret access, or cross-repository propagation.


## Source and execution observation graph

The reconciliation stage joins the bounded source inventories with GitHub
Actions and GitLab pipeline metadata without treating a declared reference as
proof of execution:

```bash
python3 scripts/automation-observation-graph.py \
  --source-inventory github-source.json \
  --source-inventory gitlab-source.json \
  --github-run-evidence github-runs.json \
  --gitlab-run-evidence gitlab-pipelines.json \
  --output automation-observation-graph.json
```

The output contract is
`schema/automation-observation-graph.schema.json`. It creates repository,
automation-asset, automation-reference, and observed-execution nodes. Static
consumer references remain `declared-static-consumer` edges; provider run
records remain `observed-execution-for-repository` edges. A GitHub run is
linked to a specific workflow asset only when repository, exact source
revision, and workflow path all match the source snapshot. Historical runs
whose SHA differs from the currently inventoried default-branch revision are
retained as repository-level observations, not incorrectly attached to the
current file. GitLab pipeline observations are linked to their repository;
this version does not infer which included YAML file caused a pipeline.

The graph carries input coverage records and propagates partial or unknown
coverage. Asset provenance remains `unknown-or-unverified`; a provider run
conclusion is not an attestation. No provider writes, workflow execution,
secret-value collection, log downloads, or artifact downloads occur. This is
a deterministic reconciliation view over supplied JSON reports, not a new
canonical operation/evidence store and not a replacement for #1237/#1248.


## Per-asset Git history observation (provenance is not inferred)

The local Git-history audit adds revision-pinned history observations for each
asset path emitted by the local inventory:

```bash
python3 scripts/automation-asset-inventory.py --output /tmp/automation-assets.json
python3 scripts/automation-provenance-audit.py \
  --root /path/to/fsa-checkout \
  --inventory /tmp/automation-assets.json \
  --output /tmp/automation-provenance.json
```

The versioned contract is
`schema/automation-provenance-audit.schema.json`. For each current asset
path it records the current repository HEAD, available commit count, earliest
and latest commit observations, and whether the local Git history is shallow.
Missing paths, symlinks, and shallow history remain incomplete coverage.

This is deliberately **not** an authorship or origin classifier. A file being
present in FSA, a commit author identity, or the earliest commit visible in a
clone does not prove that FSA created the asset. The report always leaves
`origin_classification` as `unknown-or-unverified` and emits zero origin
claims. It does not infer upstream/import/fork/generator lineage from the
repository-level `registered-imports.json` file. Those classifications need
file-level provenance evidence and verified source relationships. The audit
is local, read-only, and never reads secret values.


## GitHub Marketplace Actions evidence boundary

The provider inventory now separates Marketplace *candidates* from verified
Marketplace listings. For GitHub repositories it records root-level
`action.yml` / `action.yaml` presence and nested action metadata paths.
A single root metadata file is only a candidate signal; nested action files
are recorded separately. Every record keeps Marketplace listing membership
as `not-verified` and repository visibility as `not-queried`. It does not
claim that an action is published merely because its source metadata exists.

This distinction follows GitHub's publishing requirements: a Marketplace
action must be in a public repository and have one root action metadata file;
nested metadata files are permitted but are not automatically listed. The
Marketplace REST API documentation explicitly applies to publishing apps,
not Actions. GitHub documents Marketplace Actions discovery through the
Marketplace search UI / Marketplace filter, rather than documenting an
Actions-listing endpoint in that REST API. Accordingly, a future listing
verifier must use a separately verified Marketplace listing source and must
not treat the app subscription API or repository metadata as proof of an
Action listing.

References:
- https://docs.github.com/en/actions/how-tos/create-and-publish-actions/publish-in-github-marketplace
- https://docs.github.com/en/apps/github-marketplace/using-the-github-marketplace-api-in-your-app/rest-endpoints-for-the-github-marketplace-api
- https://docs.github.com/en/enterprise-cloud@latest/search-github/searching-on-github/searching-github-marketplace


## Gitea / Forgejo / Codeberg Actions run evidence

A third read-only collector now covers the Gitea-compatible Actions API surface
for Gitea, Forgejo, and Codeberg. It reuses the existing provider adapter and
collects bounded workflow-run, job, step-status, and artifact metadata:

```bash
PLATFORM_TOKEN="$FORGEJO_READ_TOKEN" python3 scripts/automation-forge-run-evidence.py \
  --platform forgejo --host https://git.example \
  --namespace my-organization \
  --max-projects 25 --project-offset 0 \
  --max-runs-per-project 20 --max-jobs-per-run 100 \
  --max-artifacts-per-run 20 \
  --output forgejo-actions-evidence.json
```

For Codeberg, use `--platform codeberg` and omit `--host`; for a self-hosted
Gitea instance use `--platform gitea --host https://git.example`. The collector
uses the provider's documented Actions run, job, and run-artifact metadata
endpoints. It never retrieves logs, traces, artifact archives or contents, and
does not serialize actors, runner identifiers, runner names, or step names.
Missing endpoints, unsupported server versions, malformed responses, access
denials, and configured limits remain explicit partial coverage.

The versioned output contract is
`schema/automation-forge-run-evidence.schema.json`. Run observations use the
same neutral `runs` collection shape as GitHub evidence, while retaining the
actual provider identifier. This lets the observation graph correlate a run
with an automation asset only when the repository revision and workflow path
match exactly; provider run metadata remains an observation, not an
attestation.

Add the report to reconciliation with:

```bash
python3 scripts/automation-observation-graph.py \
  --source-inventory forgejo-source.json \
  --forge-run-evidence forgejo-actions-evidence.json \
  --output forgejo-observation-graph.json
```

The graph accepts Gitea, Forgejo, and Codeberg evidence in the same
`--forge-run-evidence` option and preserves the report's provider identity.
It does not infer that all three platforms expose identical API behavior:
each instance's actual response coverage remains authoritative.

References:
- https://docs.gitea.com/api/operations/get-workflow-runs/
- https://docs.gitea.com/api/operations/list-workflow-run-jobs/
- https://docs.gitea.com/api/operations/get-artifacts-of-run/
- https://forgejo.org/docs/latest/user/actions/overview/
- https://forgejo.org/2026-10-release-v17-0/
