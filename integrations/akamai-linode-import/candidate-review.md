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
