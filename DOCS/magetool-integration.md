# MageTool integration with Fork-Sync-All

## Status

**Proposed integration; documentation and architecture registration only.** This document does not vendor MageTool, execute its code, enable deployment workflows, or grant it provider credentials.

- FSA integration owner: Fork-Sync-All (FSA).
- Candidate project: [Interested-Deving-1896/magetool](https://github.com/Interested-Deving-1896/magetool).
- Upstream project: [Aero99op/magetool](https://github.com/Aero99op/magetool).
- Inspected fork `main` revision: `55fd2f15418324e80daf742ce2a813cc9ec3003d` (reported commit date 2026-09-13; pin this exact revision for any subsequent implementation review).
- Candidate license: Apache-2.0 (verify the exact upstream revision and retain notices before redistribution).
- Candidate technology: TypeScript/Node CLI and stdio MCP server; Next.js browser media frontend; Python/FastAPI media backend; browser-side FFmpeg/WebAssembly and edge-worker integrations.

The Interested-Deving-1896 repository is a fork of Aero99op/magetool. Its inspected `main` commit dates to 2026-09-13, although the fork repository metadata reports creation on 2026-12-17; repository creation time must not be mistaken for source freshness. Keep that fork as the FSA-facing integration point while retaining explicit upstream provenance and a reviewable upstream-update process. Do not treat the fork as an independently authored or fully audited implementation.

## Recommended FSA role

Integrate MageTool as a **Media Processing & Developer-Agent Toolkit adapter**, not as a new FSA control plane.

1. **Media capability adapter** — expose approved image, audio, video, and document operations to FSA consumers through versioned capability contracts.
2. **Developer-tool adapter** — evaluate the CLI's repository inspection, security-audit, and pull-request-review functions as optional FSA evidence providers.
3. **MCP adapter** — provide an explicitly configured, stdio-only MCP endpoint for approved local tools. MCP tool discovery must not imply authorization to execute a tool.
4. **UI integration** — link or embed the MageTool frontend only after origin, authentication, upload, privacy, and accessibility reviews. Keep the application independently deployable.
5. **Upstream maintenance** — preserve the upstream remote, license notices, provenance, pinned revisions, and a documented sync/reconciliation path.

FSA remains responsible for identity, policy, authorization, audit trails, workflow admission, and platform credentials. MageTool must not receive FSA platform tokens, GitHub App private keys, GitLab credentials, or general-purpose provider credentials.

## Staged adoption

### Stage 0 — inventory and provenance (current)

- Record the upstream and fork relationship, license, component boundaries, and known deployment surfaces.
- Pin the candidate revision before any code import.
- Review repository history, dependency manifests and lockfiles, CI workflows, deployment manifests, scripts, environment-variable use, network egress, file access, and MCP tool implementations.
- Verify that the fork's metadata and package metadata agree. The current CLI package metadata names a different repository URL/author than the FSA-facing fork; resolve this provenance discrepancy before publishing packages or copying code.
- Treat project README feature lists and the historical integration-audit document as claims to verify, not proof of current test coverage or production readiness.

### Stage 1 — offline, read-only developer capabilities

Candidate first integrations:

- repository structure and language/LOC inspection;
- static security/secret scanning against an explicitly selected local checkout;
- diff analysis and draft review-report generation.

Run in an isolated, least-privilege environment. Default to read-only filesystem access, no network, bounded CPU/memory/time, explicit path allowlists, redaction of secret values, and deterministic machine-readable outputs. Reports are advisory evidence only: no automatic comments, approvals, merges, branch writes, or issue/PR mutations.

### Stage 2 — media processing

Introduce media operations individually behind schemas and policy gates. Prefer browser-local processing where technically appropriate. For server-side processing, require:

- explicit user-selected inputs and outputs;
- MIME/content validation and size/duration/pixel/page limits;
- temporary isolated workspaces, safe filenames, and cleanup guarantees;
- no arbitrary URL fetching, path traversal, shell interpolation, or unrestricted filesystem access;
- resource quotas, timeouts, malware/content handling policy, and audit metadata;
- privacy-preserving defaults and no retention beyond the declared operation.

Do not enable watermark removal, face analysis, OCR, identity-related functions, or external media downloads merely because an endpoint exists. Each capability needs a separate purpose, privacy, legal, and abuse review.

### Stage 3 — MCP and workflow orchestration

- Register a narrow allowlist of tool names and JSON schemas; deny unknown tools by default.
- Keep the MCP server on stdio for local integrations unless a separately reviewed authenticated transport is designed.
- Bind each tool to a specific workspace and capability grant; never expose arbitrary shell execution or unrestricted paths.
- Keep tool execution separate from GitHub/GitLab write permissions.
- Require explicit FSA authorization for any future provider mutation, workflow dispatch, deployment, or credential use.

### Stage 4 — UI and deployment integration

Only after the preceding stages pass review, decide whether to link the standalone frontend, package a desktop experience, or host a managed service. Deployment workflows for external providers must remain disabled until separately approved, with secrets provisioned outside source control and reviewed environment/origin/CORS policies.

## Current review findings and cautions

The repository's top-level README describes a browser media suite and an AI-agent CLI/MCP toolkit. The repository contains separate `frontend/`, `backend/`, and `cli/` components. The backend dependency manifest includes heavyweight media/AI packages (including PyTorch, rembg, OpenCV, Real-ESRGAN, EasyOCR, librosa, and document-conversion libraries), so a single all-in-one installation would be unnecessarily large and should not be the initial FSA integration unit.

The repository also contains deployment workflows for Hugging Face and a keep-alive workflow, deployment manifests/instructions for external hosting, and environment examples. These are inventory items for review only. This FSA integration does not enable or dispatch them, configure external hosting, or create/rotate secrets.

The CLI package currently declares Node.js 18+, TypeScript, and an MCP server. Its package metadata points to a different repository URL and author identity than the linked fork; resolve this before packaging or release. The current public repository metadata identifies the linked repository as a fork of Aero99op/magetool. The Apache-2.0 license is reported by GitHub repository metadata and the project README; verify the checked-in license and preserve upstream notices before any code reuse.

No claim is made here that all endpoints, tools, tests, security controls, or deployment configurations have been independently verified. In particular, the repository's historical integration-audit report is not a substitute for current automated tests and a code-level review.

## Targeted source-level findings (initial pass)

The following observations are based on the current `main` branch files inspected for this integration proposal. They are actionable review findings, not a complete security audit:

- **MCP path boundary is absent:** `cli/src/mcp/tools.ts` accepts a caller-supplied `directory` (or defaults to the process working directory) and passes it to the scanner without an allowed-root check. The JSON-RPC server exposes the three tools directly and does not validate tool arguments against the published JSON schemas before dispatch. Do not connect this MCP server to a broader agent workspace until a canonical workspace root, realpath/symlink policy, schema validation, and per-tool authorization are implemented.
- **Scanner coverage is incomplete:** `cli/src/core/scanner.ts` skips every dot-prefixed entry, so hidden files and directories (including common configuration/secret locations) are not scanned. It does not follow directory symlinks, which is a useful conservative default, but there is no explicit maximum file count, traversal depth, or total scan budget. The audit engine is a small regex ruleset, not a comprehensive secret scanner or security analyzer.
- **Potential secret disclosure in reports:** `cli/src/core/audit.ts` includes matched source-line snippets in findings. If a credential is detected, the report can reproduce part of its value. FSA integration must redact matched values before any report, log, MCP response, issue, or PR comment is emitted.
- **Review execution needs hardening:** `cli/src/core/reviewer.ts` invokes `git diff` through `execSync` in the selected repository directory. The command is constant rather than interpolating user input, but execution still occurs in a caller-selected working tree and must be isolated, resource-bounded, and disabled for untrusted workspaces until reviewed.
- **Backend authentication design needs independent review:** the inspected `backend/main.py` middleware accepts either a shared `X-Magetool-Secret` value or a JWT verified with the same configured `API_SECRET`. This is not an FSA identity integration. Do not reuse this shared-secret model for FSA users or services.
- **CORS and request limits need tightening:** the inspected backend config combines explicit origins with broad provider-host regexes and allows credentials; its body-size guard relies on `Content-Length` and therefore should not be the sole upload-size enforcement. Review proxy trust, origin allowlists, streaming limits, file-content validation, and upload quotas before hosting or exposing it.
- **Deployment workflow is privileged:** `.github/workflows/deploy-hf.yml` runs on pushes to `main` and supports manual dispatch; it pushes to several hard-coded Hugging Face Spaces using `HF_TOKEN` and uses force pushes. `.github/workflows/keep_alive.yml` is scheduled and can ping a configured external backend. Keep these workflows and their credentials outside FSA's execution path until ownership, destination, permission, and dispatch controls are explicitly reviewed.
- **Do not infer a security guarantee from middleware names:** the existence of a WAF-like middleware, rate limiter, MIME allowlists, or a security policy does not establish that all routes, parsers, media codecs, temporary files, or distributed workers are safe.

These findings reinforce the staged plan: begin with a hardened offline adapter contract and fixture-backed tests; defer remote MCP, backend hosting, media execution, and external deployment integration.

## FSA authorization and non-goals

This proposal does not:

- copy or vendor the MageTool repository into FSA;
- add MageTool to automatic upstream import/sync or mirror propagation;
- install or activate an MCP server, hosted backend, frontend, or external deployment;
- run media processing or inspect private user files;
- grant network, filesystem, shell, GitHub, GitLab, or cloud-provider write access;
- create, change, or rotate secrets, tokens, App installations, or provider credentials;
- enable live workflow dispatch, releases, deployments, or production activation;
- authorize automatic PR comments, approvals, merges, or other repository mutations.

Any such step requires a scoped implementation review and the applicable FSA authorization gate. The first implementation PR should add only a minimal, offline, read-only adapter contract and fixture-backed validation after the Stage 0 audit is complete.



### Additional backend, worker, and CI findings (expanded pass)

A second targeted pass inspected `backend/routes/tools.py`, `backend/routes/distributed.py`, `backend/services/validation.py`, `backend/worker/main.py`, `backend/.env.example`, the MCP server/tool dispatcher, CLI package metadata, and the repository CI workflow at the pinned revision:

- **Distributed uploads are unbounded in the route:** `backend/routes/distributed.py` streams the entire uploaded file to disk but does not apply an explicit byte ceiling in the upload loop. It also derives task metadata and the input extension from client-controlled fields. The standard media routes' validation helpers do not automatically protect this separate route.
- **Worker endpoints lack visible caller authentication:** the inspected `backend/worker/main.py` exposes chunk processing, task status, and output download routes without an authentication/authorization check in that file. Task identifiers are incorporated into temporary filenames and output paths without a strict identifier allowlist. Treat the worker as an untrusted, internet-reachable service until access control, identifier validation, and path containment are demonstrated across the deployment boundary.
- **Worker CORS is permissive:** the worker config uses wildcard origins together with credential allowance and wildcard methods/headers. Do not expose this worker as a browser-facing service in this configuration.
- **Worker resource controls are incomplete:** chunk uploads are streamed without a maximum byte count; FFmpeg/ffprobe are invoked with timeouts but no explicit per-process CPU/memory/output-size quota is shown. Task state is in-memory and there is no visible concurrency admission limit in the inspected file.
- **MIME validation has fail-open branches:** `backend/services/validation.py` returns success if libmagic fails, and unknown extensions are generally allowed except for a small denylist. This is not sufficient as the only validation boundary for untrusted uploads.
- **QR generation accepts resource-sensitive parameters:** `backend/routes/tools.py` accepts caller-controlled QR version, box size, and border without explicit upper bounds in the route. Bound these values and cap input length before exposing the endpoint.
- **MCP dispatch still trusts caller arguments:** the published schemas are descriptive; `cli/src/mcp/server.ts` passes parsed `params.arguments` to `executeTool`, and `cli/src/mcp/tools.ts` uses caller-supplied directory paths. The new FSA contract does not make the existing upstream MCP server safe; it defines a separate host-side boundary that must be implemented before integration.
- **CI coverage is narrow:** the inspected `.github/workflows/ci.yml` builds/tests the Node CLI across Node versions and runs the CLI self-audit. It does not establish coverage for the FastAPI routes, distributed worker, media parsers/codecs, deployment workflows, or the FSA contract schemas. The workflow uses `npm install`; reproducible dependency installation should be reviewed separately against the committed lockfile.

These are source-level observations limited to the inspected revision and files, not proof that no compensating controls exist elsewhere in deployment infrastructure. They strengthen the decision to keep the worker, distributed processing, upload routes, and browser-facing backend outside the first FSA integration milestone.

## Offline adapter contract (0.1.0 draft)

The branch now includes a deliberately narrow, versioned contract scaffold:

- `schemas/magetool-adapter-request.schema.json` defines the only initial operations: `inventory`, `audit`, and `review`.
- `schemas/magetool-adapter-response.schema.json` constrains results to advisory, redacted findings and declares filesystem-write, network, and provider-mutation capabilities as false.
- `DOCS/fixtures/magetool-inventory-request.json` is a deterministic request fixture.

The request uses an FSA-issued `root_id`, not a caller-provided filesystem path. The FSA host must resolve that identifier to a canonical workspace root, verify containment after realpath resolution, reject unsafe symlink escapes, and pass only the resolved handle to a future adapter. The contract intentionally does not define shell commands, URLs, credentials, arbitrary tool names, or a writable output path.

The response schema forbids source snippets and requires `redacted: true` on each finding. Relative paths and line numbers are optional metadata; absolute paths and raw matched values are not part of the contract. A future implementation must validate both request and response against these schemas and add negative fixtures for unknown fields, invalid operation names, attempted network/write enablement, malformed revisions, oversized limits, and path traversal attempts at the host boundary.

**Implementation status:** schemas and one positive request fixture are documentation/contract artifacts only. No adapter executable, schema-validation dependency, runtime sandbox, or CI test has been added yet. The schema URLs use the reserved `fsa.example` namespace as stable placeholders and are not published endpoints.

## Acceptance criteria for implementation

- [ ] Upstream/fork provenance and Apache-2.0 notice verified at a pinned commit.
- [ ] CLI and MCP tool implementations reviewed; tool allowlist and schemas documented.
- [ ] Frontend/backend deployment and environment configuration reviewed without exposing secrets.
- [ ] Dependency, license, vulnerability, and reproducible-build checks completed.
- [ ] Read-only inspection/audit/review adapters have deterministic fixture-backed tests.
- [ ] Resource, path, network, redaction, and timeout boundaries are enforced and tested.
- [ ] No provider mutation is possible without an explicit separate capability grant.
- [ ] FSA registration, cost profile, workflow admission, and mirror treatment are reviewed before activation.


## Provenance and licensing verification

The following repository metadata and files were checked against the linked fork's `main` branch during this review:

- GitHub identifies `Interested-Deving-1896/magetool` as a fork of `Aero99op/magetool`; the fork's parent and source repository are `Aero99op/magetool`. The pinned source snapshot used for the code review remains `55fd2f15418324e80daf742ce2a813cc9ec3003d`.
- The checked-in `LICENSE` is Apache License 2.0 and carries the copyright line `Copyright 2026 Spandan Prayas Patra (Aero99op)`. Its blob SHA at the time of inspection is `8e54992a5ed67a25c482ff716ed1704d6038223b`. The project README and GitHub repository metadata also declare Apache-2.0.
- A root-level `NOTICE` file was not present (the direct GitHub contents lookup returned 404). This is a snapshot observation, not a claim that no third-party attribution obligations exist in dependencies or bundled assets. Preserve the upstream LICENSE and all applicable dependency/asset notices if any source or binary material is ever redistributed.
- `cli/package.json` declares `license: Apache-2.0`, but its `repository.url` and `bugs.url` point to `Wolvestorm11/magetool`, and its author field is `Wolvestorm11`. Those package fields do not match the observed GitHub fork-parent chain or the copyright holder named in the checked-in LICENSE. Treat this as a provenance/metadata discrepancy to resolve with maintainers before packaging or publishing; do not silently rewrite upstream attribution.
- The license check is limited to the repository-level license declaration and metadata. A complete dependency, bundled-asset, font/model, and transitive-license inventory has not been completed.

### CI verification update

At PR head `32a2e2d70e4cfc189c79572591151a697d52eba7`, the four pull-request workflows completed successfully: Validate Config (run `50195950746`), PR Gate (`50195950875`), PR Automation (`50195950820`), and xnulinux Evidence Gate (`50195950878`). In Validate Config, the `Validator unit tests` job completed successfully, including its dependency-install and test steps. Several unrelated conditional validation jobs were skipped by their workflow conditions; the overall required CI job passed. This confirms the current schema/fixture validator test job passed on this PR head, but it does not constitute a full MageTool application or security test suite.


## FSA host-side prerequisite audit (2026-12-17)

A targeted inspection of the current FSA API implementation confirms that the proposed host boundary is **not yet available** and must not be inferred from the existing filesystem adapter or API launcher:

- `fsa-api/server/host-guard.sh` and `fsa-api/server/fsa-start.sh` restrict the HTTP server to loopback while route authentication is not consistently enforced. This is a useful exposure reduction, not a workspace sandbox or an identity/authorization layer.
- `fsa-api/uaa/lib/http.sh` implements `auth_check` as a no-op when `UAA_AUTH` is unset. The UAA adapter authoring guide explicitly describes route authentication as conditional. Therefore, loopback binding alone is not evidence of authenticated per-user or per-tool authorization.
- The existing filesystem `read.sh` and `ls.sh` adapters resolve caller-provided paths and compare them with allowed roots using a string-prefix test (`"$abs_path" == "$root"*`). That does not enforce a path-component boundary (for example, a sibling whose name merely starts with an allowed root can match), and the inspected implementation does not establish a race-resistant open-by-handle or symlink-safe workspace capability.
- The in-memory UAA capability registry is descriptive adapter metadata; it is not a root-ID registry, scoped authorization grant, or sandbox.
- The existing filesystem API also includes write-capable operations. The MageTool adapter must not reuse or expose those operations as its read-only execution boundary.

**Gate decision:** do not implement or register an executable MageTool adapter against these existing primitives. Before Stage 1 can run, FSA needs a separately reviewed host capability that (1) maps an opaque, FSA-issued `root_id` to a server-held canonical directory handle, (2) enforces component-aware containment and symlink/race safety, (3) exposes only read-only operations, (4) applies explicit CPU, memory, file-count, depth, byte, and wall-clock budgets, (5) performs secret redaction before all output/logging, and (6) enforces caller/tool authorization independently of optional bearer-token configuration. Add adversarial tests for prefix-sibling paths, symlink escapes, root replacement/races, unset authentication, and attempted writes. Until those prerequisites exist and pass review, the contract remains a non-executable schema/test artifact.

This finding is based on the named files on FSA `main` at the time of inspection. It is a blocker assessment, not a claim that no other deployment-level controls exist.
