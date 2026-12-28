# Akamai / Linode candidate review (read-only snapshot)

**Snapshot date:** 2026-12-26  
**Purpose:** shortlist potentially relevant upstream repositories for later, separately authorized Docker-to-Incus adapter work.  
**Status:** discovery evidence only. Nothing in this report is an import allowlist or publication authorization.

## Organization inventory

The connected GitHub repository-search endpoint returned:

| Organization | Public repositories returned | Pages |
|---|---:|---:|
| `akamai-developers` | 64 | 1 |
| `linode` | 122 | 2 |

The search results reported all 64 Akamai entries and all 122 Linode entries as public. The Linode results included 14 archived repositories. These are the results visible to the connected GitHub search endpoint at the snapshot time; re-run discovery before any future action. Search results are not a substitute for a canonical full organization export.

## Initial technical shortlist

The following candidates were selected for relevance to API access, Kubernetes/LKE, cloud control-plane integration, or provider abstractions. Source commits are the latest repository-scoped commit-search results observed on 2026-12-26. They have not yet been independently confirmed as the current default-branch tip through a Git ref read.

| Repository | Default branch | Reported size (KiB) | Latest observed commit | Root license evidence | Initial disposition |
|---|---|---:|---|---|---|
| [akamai-cloud-mcp](https://github.com/akamai-developers/akamai-cloud-mcp) | `main` | 280 | [`8d4ca7d8203b6e691ed3da3dd6643a209eda0a2a`](https://github.com/akamai-developers/akamai-cloud-mcp/commit/8d4ca7d8203b6e691ed3da3dd6643a209eda0a2a) | [Apache-2.0](https://github.com/akamai-developers/akamai-cloud-mcp/blob/main/LICENSE) | Further review candidate; preserve GET-only and credential-scrubbing boundaries. |
| [akamai-functions-mcp-server](https://github.com/akamai-developers/akamai-functions-mcp-server) | `main` | 2,105 | [`b7028f645f3221479cd55cc90f8638df5ec87a77`](https://github.com/akamai-developers/akamai-functions-mcp-server/commit/b7028f645f3221479cd55cc90f8638df5ec87a77) | [MIT](https://github.com/akamai-developers/akamai-functions-mcp-server/blob/main/LICENSE) | Further review candidate; inspect Functions-specific API and execution behavior. |
| [edge-lke-gateway](https://github.com/akamai-developers/edge-lke-gateway) | `main` | 20,242 | [`2f1a1422a49cd248a3788fad56aa276a05876706`](https://github.com/akamai-developers/edge-lke-gateway/commit/2f1a1422a49cd248a3788fad56aa276a05876706) | Root `LICENSE` fetch returned 404 | Blocked pending license evidence; README and deployment behavior require review. |
| [linode_api4-python](https://github.com/linode/linode_api4-python) | `dev` | 2,525 | [`8ca158d6cf2c90aca3e7f4826d3915ad54868370`](https://github.com/linode/linode_api4-python/commit/8ca158d6cf2c90aca3e7f4826d3915ad54868370) | [BSD-3-Clause](https://github.com/linode/linode_api4-python/blob/dev/LICENSE) | Strong API-adapter candidate; SDK includes mutating capabilities, so any future wrapper must enforce GET-only at the boundary. |
| [linodego](https://github.com/linode/linodego) | `main` | 7,333 | [`27e8186c9dec7471fb048c02abfd06d11b3335f7`](https://github.com/linode/linodego/commit/27e8186c9dec7471fb048c02abfd06d11b3335f7) | [MIT](https://github.com/linode/linodego/blob/main/LICENSE) | Strong API-adapter candidate; mutating API methods require a read-only facade. |
| [terraform-provider-linode](https://github.com/linode/terraform-provider-linode) | `dev` | 27,584 | [`10346d4060a5c4bb1d2b5c2b4d5e93283ba912b5`](https://github.com/linode/terraform-provider-linode/commit/10346d4060a5c4bb1d2b5c2b4d5e93283ba912b5) | [MPL-2.0](https://github.com/linode/terraform-provider-linode/blob/dev/LICENSE) | Provider/reference candidate only; Terraform apply is a live writer and must remain out of scope. |
| [cluster-api-provider-linode](https://github.com/linode/cluster-api-provider-linode) | `main` | 14,680 | [`945f9677019c3ff934a5455e161ffdd37f1d491b`](https://github.com/linode/cluster-api-provider-linode/commit/945f9677019c3ff934a5455e161ffdd37f1d491b) | [Apache-2.0](https://github.com/linode/cluster-api-provider-linode/blob/main/LICENSE) | Kubernetes infrastructure-provider reference; provisioning behavior is explicitly not authorized. |
| [linode-cloud-controller-manager](https://github.com/linode/linode-cloud-controller-manager) | `main` | 12,752 | [`8ee4ad2d9240318c391f8b22fdc545909e091566`](https://github.com/linode/linode-cloud-controller-manager/commit/8ee4ad2d9240318c391f8b22fdc545909e091566) | [Apache-2.0](https://github.com/linode/linode-cloud-controller-manager/blob/main/LICENSE) | Kubernetes integration reference; inspect cloud API write paths before considering any reuse. |

## Evidence still missing for every candidate

- A direct Git ref read confirming the exact current default-branch commit.
- Fork status; the repository-search response used for this snapshot did not expose it.
- LFS and submodule inventory.
- Full license compatibility review, including bundled dependencies, generated assets, notices, and any nested licenses.
- Source provenance and ownership review beyond the public repository URL.
- Destination-name collision checks.
- Per-repository allowlist decision and independent review.

The manifest remains intentionally empty. No candidate is approved, and no destination repository name is reserved.

## Safety and execution boundary

This snapshot used read-only GitHub repository search, commit search, and file reads. No source repository was cloned, no code was executed, and no upstream write was performed. No FSA clone/import/merge/registration/mirror workflow was dispatched. No credentials were read or changed. No Akamai/Linode account operation, infrastructure provisioning, EdgeWorkers/EdgeKV, DNS, webhook, release, or deployment action was performed.

A future import stage requires a separate authorization tied to exact repository names, verified commit SHAs, license evidence, destination names, and the exact permitted write operations. Until then, this report is evidence for review only.


## README-level capability and write-risk observations

A read of the first 55 README lines adds these distinctions:

- **Akamai Cloud MCP** is the strongest first adapter candidate for a constrained inventory surface. Its README explicitly describes a read-only server with a GET-only client, allowlist serialization, recursive secret scrubbing, a runtime HTTP-verb guard, and read-only-scoped Linode tokens. Preserve those constraints and independently test the implementation; README claims are not a substitute for code review.
- **Akamai Functions MCP Server** is not a safe default import for this read-only milestone. Its README requires login through the Spin `aka` plugin and describes interaction with edge applications. Treat it as a separate, potentially privileged integration requiring tool-by-tool operation classification and explicit EdgeWorkers/Functions authorization.
- **linodego** is a general Linode API v4 Go client. It is useful as an adapter dependency/reference, but its breadth means a future FSA-facing facade must expose only approved read methods and reject every mutating method.
- **terraform-provider-linode** is expressly an infrastructure provisioning provider. Keep it as an architecture/reference source only; do not execute Terraform plans/applies or provider binaries as part of this integration.
- **cluster-api-provider-linode** expressly creates, configures, and manages Kubernetes clusters. It is a provisioning writer and must remain outside this read-only qualification/import phase.

These observations strengthen the initial preference for the Akamai Cloud MCP read-only design plus a separately implemented, tested read-only Linode API facade. They do not approve either repository for import or execution.


## 2026-12-27 source-level qualification update

This section supersedes the earlier "direct Git ref read" and fork-status gaps **only for the three repositories named below**. The reads were against public GitHub metadata and source files; no source was cloned or executed.

### Akamai Cloud MCP — source-level review

- Direct recursive Git tree read confirms the current `main` tree SHA is `8d4ca7d8203b6e691ed3da3dd6643a209eda0a2a`, matching the previously observed commit. The repository metadata reports `fork: false`, public visibility, unarchived state, default branch `main`, and Apache-2.0. The root `LICENSE` file was fetched and identifies Apache License 2.0.
- The inspected tree contains no `.gitmodules` file and no gitlink/submodule entries. This is a tree-level observation, not a full dependency or LFS-content audit; LFS and transitive dependency licensing remain open.
- Source inspection covered `client.py`, `serialize.py`, `scrub.py`, `server.py`, `domains/escape_hatch.py`, `tests/test_readonly_guard.py`, `tests/test_escape_hatch.py`, and `tests/test_scrub.py`.
- The inspected request gateway uses the Linode SDK's `get` method and `httpx.get`; the escape hatch normalizes relative API paths, rejects absolute/protocol-relative paths and traversal, blocks several known credential-bearing endpoints, caps raw list output, and scrubs returned values. Curated serializers copy explicit field allowlists instead of dumping SDK objects. The inspected LKE serializer omits kubeconfig; Object Storage bucket serializer omits access/secret keys.
- The repository includes a static source scan for selected mutating-call patterns, a runtime guard that replaces HTTP `post`/`put`/`delete`/`patch` with raising stubs during representative tool calls, and a check that all exposed tools carry `readOnlyHint: true`. These are useful controls, but the static scan is regex-based and the runtime exercise covers representative paths, not every possible call path. Independent test execution and broader audit are still required.
- The HTTP transport is a sensitive deployment boundary: it uses one shared server-side account token, requires bearer authentication by default, but contains an explicit insecure override. Any later FSA reuse should prefer local stdio or a separately reviewed deployment profile; it must not enable the insecure override or expose the shared-account transport publicly.
- The escape-hatch scrubber uses key-name and value-shape heuristics. This is defense in depth, not a formal guarantee that arbitrary future API response schemas cannot contain unrecognized sensitive fields. Keep raw escape-hatch access opt-in and separately review endpoint/data exposure before enabling it in FSA.
- **Disposition:** best first read-only adapter candidate; not approved for import or runtime execution. Preserve its GET-only boundary, curated field allowlists, credential-denylist, scrubbing, and HTTP-auth safeguards. Require independent review, dependency/license audit, complete LFS/provenance check, and FSA-side deny-by-default tests before any import.

### Linode SDKs — provenance and dependency notes

- `linode/linodego` direct metadata confirms public, unarchived, non-fork repository; default branch `main`; current tree SHA `27e8186c9dec7471fb048c02abfd06d11b3335f7`; root license MIT. Its tree includes `.gitmodules`, declaring the `e2e_scripts` submodule at `https://github.com/linode/dx-e2e-test-scripts`. The submodule's pinned gitlink/revision and license have not been independently qualified. Its README explicitly documents POST/PUT writes, so it remains dependency/reference-only behind a strict FSA read-only facade.
- `linode/linode_api4-python` direct metadata confirms public, unarchived, non-fork repository; default branch `dev`; current tree SHA `8ca158d6cf2c90aca3e7f4826d3915ad54868370`; root license BSD-3-Clause. Its `pyproject.toml` declares BSD-3-Clause. This SDK also has mutating API capabilities; no unrestricted use is approved. Its full source, submodule/LFS, and dependency audit remain outstanding.
- The MIT and BSD-3-Clause root licenses are evidence of the root projects' declared licenses only. They do not complete third-party dependency, bundled asset, NOTICE, patent, or compatibility review.

### Remaining gates

No candidate has been placed in `manifest.example.json` as an approved import. The actual candidate list remains empty. No destination name is reserved. Before any source import: verify full source provenance and exact immutable revision; complete LFS/submodule and dependency/license inventory; run collision checks; prepare notices/attribution; define a per-repository allowlist; add FSA-side read-only containment and offline tests; and obtain independent review. Import, registration, monorepo creation, mirror propagation, provider execution/provisioning, account operations, credential changes, releases, and deployments remain outside this qualification work.


## 2026-12-27 dependency and submodule qualification update

This pass inspected dependency manifests and the exact LinodeGo submodule gitlink using public GitHub reads only. No source was cloned or executed.

### Akamai Cloud MCP dependency lock

- The current main pyproject.toml declares runtime dependencies fastmcp>=3,<4, linode-api4>=5,<6, httpx>=0.27, and pydantic>=2.6; development dependencies include pytest, pytest-asyncio, Ruff, and mypy.
- The committed uv.lock resolves 92 package records: the project itself plus 91 external packages. The external package sources inspected are all the configured PyPI registry; package records carry source-distribution and/or wheel artifact URLs and SHA-256 hashes. The four direct runtime dependencies are pinned in the lockfile (FastMCP 3.4.2, linode-api4 5.45.0, httpx 0.28.1, and Pydantic 2.13.4).
- The lockfile is useful reproducibility evidence, but it does not provide license expressions or prove license compatibility. A package-by-package license/NOTICE and transitive dependency review remains open; the lockfile alone is not a software bill of materials or import approval.
- The repository SECURITY.md reinforces the GET-only and scrubbed-output design, but also confirms that the generic escape hatch can return raw API objects after heuristic scrubbing and that HTTP deployment shares one server-side account token. Keep the escape hatch disabled by default for FSA integration and prefer local stdio unless a separate HTTP deployment threat model is reviewed.

### LinodeGo dependency and submodule findings

- At the inspected main tree SHA 27e8186c9dec7471fb048c02abfd06d11b3335f7, .gitmodules declares e2e_scripts from https://github.com/linode/dx-e2e-test-scripts. The recursive Git tree confirms the exact gitlink revision 6b71cb72eb20a18ace82f9e73a0f99fe1141d625.
- The pinned submodule repository is public, unarchived, and non-fork at the inspected revision, but GitHub reports no repository license and the pinned tree has no root LICENSE, COPYING, or NOTICE file. Its license status is therefore unresolved; do not vendor or import this submodule absent separate license evidence.
- More importantly, the pinned submodule tree contains executable Ansible firewall create/delete playbooks, Terraform-related scripts, and scripts for test-result/object-storage workflows. These are operational test utilities, not inert SDK fixtures. Do not initialize, execute, or import the submodule as part of the read-only integration.
- The LinodeGo go.mod declares its Go module dependencies, and go.sum records checksums for 15 module paths. Go checksums establish content integrity for resolved modules, not their licenses or compatibility. A full dependency license inventory remains outstanding.
- Disposition update: LinodeGo remains reference-only. Any later use must exclude the e2e_scripts submodule from source import and execution, resolve its full dependency/license inventory, and expose only an independently tested GET-only facade. The unqualified submodule is a hard exclusion, not an approval with conditions that can be waived by the existing root MIT license.

### Linode Python SDK dependency boundary

- The inspected dev branch pyproject.toml declares runtime dependencies requests, polling, and deprecated, plus optional test, integration-test, lint, and documentation dependency groups. The root BSD-3-Clause license does not license those third-party dependencies.
- The README includes explicit instance creation and deletion examples and integration-test instructions that require a Linode token. This confirms that the SDK is a general-purpose client with write-capable features; it remains unapproved for unrestricted use. A read-only adapter must constrain allowed methods at the transport boundary rather than relying on caller discipline.
- Its transitive dependency/license inventory, source provenance beyond the checked tree, and complete LFS/submodule review remain open.

### Updated qualification gates

1. Akamai Cloud MCP: retain as the leading read-only design candidate, but keep it unapproved until the 91 external locked packages have a license/NOTICE inventory, the complete source/LFS provenance review is finished, and independent security review plus FSA-side deny-by-default tests pass.
2. LinodeGo: do not import or execute the pinned e2e_scripts submodule. Treat its missing license evidence and operational scripts as a hard exclusion for that submodule; any SDK-only consideration needs a clean source selection and dependency/license review.
3. Linode Python SDK: keep reference-only until its read-only facade, source and dependency audits, and independent review are complete.
4. The example manifest remains empty. No import, registration, monorepo creation, provider call, account operation, mirror write, credential change, release, or deployment is authorized by this qualification report.
