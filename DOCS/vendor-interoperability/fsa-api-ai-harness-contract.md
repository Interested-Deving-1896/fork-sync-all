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
