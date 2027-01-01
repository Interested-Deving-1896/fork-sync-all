# FSA-API, FSA-AI, Harness, Vendor, and Layout integration contract

**Status:** architecture and offline-contract tranche; no API exposure, AI execution, vendor publication, workflow dispatch, or consumer propagation is enabled.

## 1. Architectural placement

FSA-API and FSA-AI are complementary, not competing, components:

- **FSA-API — transport and adapter boundary.** Owns HTTP/CLI interfaces, request/response envelopes, route-to-adapter mapping, provider transport adapters, read-only discovery/status surfaces, and compatibility handling. It delegates domain operations to their owning engines. It does not own authorization policy, workflow scheduling, AI policy, or vendor publication approval.
- **FSA-AI — AI domain capability boundary.** Initially lives at fsa-ai/ inside FSA. Owns provider-neutral agent/model/tool capability contracts, model/provider adapters, task decomposition and planning, budget admission, evaluation, provenance, redaction requirements, and sandbox policy. It does not own a second workflow dispatcher, secret store, credential broker, or authorization gate.
- **FSA as Vendor — publication boundary.** Publishes only allowlisted, immutable, versioned, digest-pinned API and AI capability contracts and approved read-only artifacts. It does not expose the FSA control plane, raw credentials, provider secrets, privileged workflow controls, arbitrary repository paths, or unreviewed tool execution.
- **FSA as Harness — composition/consumer profile.** Consumes approved FSA vendor capabilities and binds them to explicit local workflow entrypoints. It is a consumer/integration profile of FSA as Vendor, not a fourth vendor direction or a parallel engine catalogue.
- **FSA Layout — identity and scope foundation.** Establishes canonical repository identity, relationship class, ownership, and component/path scope. It is evidence and compatibility input, never an authorization grant.

## 2. Interaction model

~~~text
FSA Layout ──identity / relationship / path scope──┐
                                                   ▼
FSA as Vendor ──approved versioned capability catalog──► FSA as Harness
       ▲                                                   │
       │                                                   ▼
 FSA-API contracts ◄──bounded adapters── FSA-AI      Agnostic Actions
       │                                  │            Workflow Binding
       │                                  ▼                 Engine
       └──────────────────────────── approved capabilities  ▼
                                                   GitHub Actions /
                                                   GitLab CI/CD /
                                                   future providers

#1011 Global Authorization Gate independently decides whether an operation
may execute. #1168 owns engine identity/registration; #1175 owns binding
acceptance and Full Pipeline membership; #1136 owns workflow dispatch.
~~~

A capability can be exposed in a read-only catalog without being bound to a workflow. A binding can be valid without being enabled or dispatched. Workflow functional group and Full Pipeline DAG membership remain independent, explicit classifications.

## 3. Responsibility and ownership matrix

| Concern | Owner | Explicitly not owned by |
|---|---|---|
| Canonical repository/component identity and path scope | FSA Layout | FSA-API, FSA-AI, Harness |
| Engine IDs and lifecycle | #1168 canonical engine registry | Vendor catalog, Harness |
| Engine-to-workflow binding acceptance | #1175 | #1136 dispatcher, FSA-API |
| Workflow dispatch | #1136 | Binding engine, FSA-AI |
| Authorization decision | #1011 | Layout, vendor subscription, API route metadata, AI agent |
| HTTP/CLI transport and API adapters | FSA-API | FSA-AI policy |
| Agent/model/tool capability semantics and evaluation | FSA-AI | FSA-API transport |
| Vendor allowlist, publication, revocation, provenance | FSA as Vendor / #1205 | Harness |
| Local workflow composition and binding consumption | FSA as Harness / #1755 | Vendor catalog |
| Budget admission | Existing agent budget governance | Model self-report or route toggle |

The canonical registry must not be duplicated. FSA-AI capabilities are registered through #1168 when that contract is accepted; the vendor catalog is a projection of approved capabilities, not a new engine registry.

## 4. FSA Layout relationship and component scope

The canonical layout remains config/fsa-layout.yml. The existing fsa-api/ component remains the API component. This contract adds optional fsa-ai/ as a distinct source/mirror-owned component. Its absence is valid while implementation is pending.

| Layout relationship | Permitted integration posture | Required constraint |
|---|---|---|
| fsa_managed | FSA may expose approved API/AI capability contracts and compose them in local Harness workflows | Canonical FSA ownership; only allowlisted paths/capabilities |
| fsa_mirrored | Consume/inspect approved versioned contracts; preserve upstream canonical identity | No mirror write or propagation implied |
| fsa_imported | Preserve upstream provenance and license; expose only separately approved, compatible components | External source authority remains explicit; no assumption that imported code is trusted |
| fsa_template_consumer | Consume only declared template/API/AI components and pinned versions | Consumer-owned files remain protected; no control-plane inheritance |

The relationship matrix is a compatibility constraint, not permission. A vendor subscription, layout status, successful API call, or valid binding never grants dispatch, write, model/tool execution, or network exposure.

## 5. FSA-API contract

FSA-API remains the common transport surface over the generic UAA foundation and FSA-specific adapters.

- UAA remains generic and reusable; FSA-specific control-plane adapters stay under fsa-api/core/.
- Domain logic stays in its owning engine. AI-facing routes delegate to a typed FSA-AI interface; they do not embed prompts, model-specific policy, tool execution, or budget decisions in route handlers.
- The API may expose read-only discovery, capability metadata, schema/conformance information, health, and evidence summaries after allowlist and redaction checks.
- Any operation endpoint must declare operation class, input/output schema, permission profile, safety class, quota/budget class, idempotency semantics, audit fields, and authorization requirement.
- Do not publish internal control-plane routes, secrets, token references, raw provider endpoints, unrestricted filesystem access, arbitrary shell/browser tools, or generic workflow dispatch through FSA as Vendor.

**Current security blocker:** the existing fsa-api/config/fsa-routes.yml contains sensitive POST routes, while fsa-api/config/fsa-consumer.yml defaults auth_required to false. The FSA-API README also warns that route-level auth: true metadata is not consistently enforced by shared backend wiring. Therefore route metadata is not proof of authentication or authorization. Keep the server loopback/local-contained; do not enable LAN/Internet exposure or advertise these routes as a verified remote API until enforcement is demonstrated by end-to-end negative and positive tests and independent security review.

## 6. FSA-AI contract

The initial FSA-AI component should provide provider-neutral interfaces and offline evaluation before any live model or tool integration.

Required capability families:

1. Agent/provider discovery and capability declaration.
2. Model/task routing based on declared constraints, not unsupported capability assumptions.
3. Task planning/decomposition with bounded depth, steps, and execution budgets.
4. Budget admission using the existing provider-native budget policy; never infer billing equivalence across providers.
5. Tool registry and invocation contracts with per-tool allowlists, schemas, sandbox profile, timeout, resource ceiling, and side-effect classification.
6. Input/output redaction and secret exclusion before persistence, logging, artifact creation, or provider transfer.
7. Evaluation, calibration, regression fixtures, provenance, and claim/evidence linkage.
8. Human approval checkpoints for consequential or write-capable operations.
9. Deterministic offline mode with no network, credentials, provider calls, or tool execution.

Treat prompts, model output, tool output, skills, imported instructions, repository text, and vendor content as untrusted data. Never allow content to override system policy, #1011 authorization, tool allowlists, sandbox boundaries, or repository ownership rules. A model recommendation is not an authorization decision.

## 7. Vendor capability and Harness binding envelope

Each published capability should be immutable and carry:

- stable capability_id, semantic version, immutable digest, source repository/revision, and revocation state;
- contract/schema version, interface and compatibility range;
- owner, provenance, license, integrity/signature/SBOM/attestation references where applicable;
- supported operation classes and explicit read/write/execute classification;
- safety class, required permissions, authorization authority/reference, and approval requirements;
- quota/resource/budget profile, rate limits, timeouts, payload bounds, and redaction policy;
- exact component/path scope derived from a versioned FSA Layout binding.

Each Harness binding additionally identifies the exact local provider/workflow file, workflow identity, implementation entrypoint, invocation type, typed inputs/outputs, expected postconditions, and evidence references. It must distinguish planned, validated, bound, enabled, dispatched, and verified; no state may be inferred from another.

## 8. Delivery sequence and gates

1. Accept this architecture and component ownership contract.
2. Define versioned JSON Schemas and positive/negative fixtures for capability, API interface, AI task/tool, vendor publication, layout binding, and Harness binding records.
3. Audit all existing API routes and adapter behavior; identify unauthenticated, overbroad, or write-capable routes. Keep the service local-only.
4. Establish the optional fsa-ai/ package skeleton and offline contract/evaluation tests; no provider SDKs or credentials required.
5. Connect FSA-AI capability declarations to #1168 only after its canonical manifest schema/path is accepted.
6. Connect approved API/AI catalog entries to FSA as Vendor and consume them from Harness through #1755 and #1175.
7. Add read-only provider adapters with pagination, freshness, redaction, rate-limit, and partial-result tests.
8. Require independent review and exact-revision evidence before any lifecycle promotion.
9. Treat network exposure, live model/tool execution, dispatch, provider writes, consumer propagation, mirror writes, credential changes, release/deploy, merge, and Full Pipeline admission as separate gated work requiring explicit authorization.

## 9. Initial implementation boundary

This tranche is documentation, schemas, fixtures, offline validators, and read-only audits only. No workflow dispatch, API network exposure, AI model/tool execution, provider write, vendor publication, consumer propagation, mirror write, credential change, merge, release, deployment, or production activation is enabled by this contract.

## 10. Related authorities

- Global Authorization Gate: #1011
- Workflow Dispatch Engine: #1136
- Canonical engine registry: #1168
- Engine/workflow binding and Full Pipeline acceptance: #1175
- Vendor interoperability: #1205
- Agnostic Actions Workflow Binding Engine and Harness/Vendor integration: #1755
- FSA-API / FSA-AI integration: #1756


## 11. Agnostic Development and Runtime Kit engine family

The four kit engines are separate first-class engine candidates. They share artifact, provenance, compatibility, and validation contracts, but retain distinct responsibilities and lifecycle identities.

| Engine | Owns | Produces / manages | Does not own |
|---|---|---|---|
| Agnostic Software Development Kit Engine | Reusable software-development interfaces and developer tooling | Libraries, headers, API bindings, generators, SDK manifests, developer tools, conformance suites | Platform toolchain selection, runtime deployment, workflow dispatch |
| Agnostic Platform Development Kit Engine | Platform-specific development environment composition | Toolchains, sysroots, cross-compilers, platform APIs, emulator/device profiles, platform integration manifests | Generic language SDK semantics, runtime activation, platform authorization |
| Agnostic Software Runtime Kit Engine | Language/application execution environments | Interpreters, VMs, runtime libraries, ABI/dependency manifests, runtime profiles and compatibility evidence | OS/platform service ownership, deployment authorization |
| Agnostic Platform Runtime Kit Engine | OS/platform execution environment contracts | Platform services, system libraries, drivers, service interfaces, platform runtime profiles and compatibility evidence | Application SDK production, kernel source ownership, production activation |

### 11.1 Development/runtime relationship

The two development-kit engines describe how software is developed and targeted. The two runtime-kit engines describe where and under what execution contract the resulting software runs.

A compatibility record must explicitly model, where applicable:

- SDK identity/version and consumed API/ABI surface;
- platform development kit and toolchain identity/version;
- target architecture and ABI;
- operating-system/platform identity and supported version range;
- software runtime identity/version and runtime dependency closure;
- platform runtime identity/version and required platform services;
- build inputs, output artifact digest, provenance, license, SBOM and signature/attestation references;
- compatibility result, evidence, limitations, and review status.

Compatibility is a claim supported by evidence, not an automatic consequence of matching names or version strings. Unknown or incomplete compatibility evidence must remain unknown/blocked rather than being inferred as compatible.

### 11.2 Shared contracts without a fifth umbrella engine

The four engines may reuse common libraries and schemas for artifact identity, immutable digests, provenance, license metadata, SBOM/attestation references, compatibility edges, conformance fixtures, and lifecycle evidence. A shared contract layer is not a fifth engine and must not collapse the four engine identities into a generic SDK/runtime engine.

### 11.3 Existing FSA SDK-related capability audit

FSA currently contains a workflow named **Devcontainer SDK** at .github/workflows/devcontainer-sdk.yml. Its documented purpose includes validating Dev Container configuration and building/smoke-testing the Dev Container image, with optional feature publication behavior. FSA also has SDK-related configuration and references to external SDK repositories such as incus-sdk.

These are concrete SDK-related workflows, configurations, and ecosystem references. They do **not**, by themselves, establish that FSA already has a separately registered, reusable **Agnostic Software Development Kit Engine** with a canonical engine identity, versioned contract, artifact model, tests, and accepted workflow bindings.

The implementation audit must inventory and map existing Devcontainer SDK automation, package/toolchain scripts, runtime helpers, vendor workflows, and imported SDK projects to the four ownership boundaries before adding overlapping implementation. Reuse existing functionality where ownership and contracts fit; do not rename an existing workflow as an engine or duplicate it.

### 11.4 Integration with API, AI, Vendor, Harness, and Layout

- FSA-API exposes bounded discovery, validation, and evidence interfaces for these engines; it remains transport and does not implement kit semantics.
- FSA-AI may propose development plans, compatibility investigations, test selection, and evidence summaries. It cannot turn its recommendation into a compatibility approval, build authorization, tool permission, or publication decision.
- FSA Vendor publishes only reviewed, immutable, versioned, digest-pinned kit contracts and approved artifacts.
- FSA Harness binds a selected kit capability to an exact workflow/provider entrypoint with typed inputs/outputs, explicit resource and side-effect classes, and evidence.
- FSA Layout owns repository/component identity, relationship class, and path scope. The four engine identities should be registered through #1168 and accepted for workflow bindings through #1175; Layout membership is not engine registration or permission.
- #1011 remains the sole authorization authority; #1136 remains the workflow dispatcher; #1205 remains the vendor interoperability authority.

### 11.5 Initial safe delivery gates

1. Inventory existing SDK, Devcontainer, toolchain, package, runtime, platform, and vendor capabilities and map each to one owning engine or an explicitly shared contract.
2. Define separate engine manifests and versioned schemas for the four engine identities, plus shared artifact/provenance and compatibility-edge schemas.
3. Add positive and negative fixtures for missing metadata, digest mismatch, unsupported ABI/architecture, incompatible OS/runtime versions, unsigned/unverifiable artifacts, and ambiguous compatibility.
4. Implement deterministic offline validators and compatibility planners before any live build or runtime activation.
5. Propose canonical engine IDs/manifests to #1168 and exact workflow bindings to #1175; do not create a parallel registry.
6. Require independent review and exact-revision evidence before registration, binding acceptance, publication, or lifecycle promotion.

This issue/contract does not authorize live package builds that publish artifacts, signing-key operations, external registry writes, runtime activation, provider writes, workflow dispatch, mirror propagation, releases, deployments, merges, or production activation.
