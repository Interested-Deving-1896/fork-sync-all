# FSA Unified Operator Surfaces

## Status and intent

This document defines the target architecture for operating Fork-Sync-All (FSA) through multiple first-class interfaces. It is an architecture contract and staged implementation plan; it does not claim that every surface is implemented or production-ready today.

**FSA is one control plane with multiple operator surfaces.** GitHub Actions/workflows, command-line interfaces (CLI), terminal user interfaces (TUI), graphical user interfaces (GUI), web interfaces, and the Dashboard Engine must operate the same underlying FSA capabilities through versioned contracts. They must not become separate implementations of FSA business logic, policy, state, or provider integrations.

This document extends the universal FSA API integration mandate in PR #927, the shared KDE Union application direction in issue #944, and the Dashboard read-model work in issue #1129. It does not replace those tracks or create a second API, workflow registry, monitoring collector, scheduler, or authorization authority.

## Operator surfaces

| Surface | Primary role | Required integration |
|---|---|---|
| GitHub Actions and other supported workflows | Event-driven, scheduled, repeatable and manually dispatched automation | Versioned FSA operation contracts; bounded inputs/outputs; execution identity; lifecycle evidence |
| CLI | Scriptable local and remote administration, automation and diagnostics | Same command and capability contracts as the API; machine-readable JSON plus human-readable output |
| TUI | Interactive terminal operations, queues, logs, status and guided workflows | Same CLI/core command layer and Dashboard read model; keyboard navigation and accessible text states |
| GUI | Native graphical operation, including supported desktop/form-factor applications | Shared API/client contracts and view models; no duplicated domain logic |
| Web UI | Browser-based administration, collaboration and remote operation | Authenticated FSA API and shared Dashboard read model; server-side authorization and safe session handling |
| Dashboard Engine | Cross-engine operational overview, drill-down, evidence and guarded operator entry points | Shared read model from authoritative domain engines and monitoring; links/actions routed through canonical execution path |

The initial GUI target should reuse the shared Qt Quick/KDE Union direction from #944. Desktop, Bigscreen, Mobile and Nano are presentation profiles, not separate business-logic implementations. A profile is supported only when its runtime, dependencies, input model and packaging are verified.

The Dashboard Engine is a consumer and presentation surface. It is not the owner of monitoring collection, workflow definitions, scheduler state, runner capacity, provider credentials, or authorization decisions.

## One contract, multiple transports

The architecture must follow the canonical FSA API integration mandate:

1. Domain engines expose stable, versioned operation and observation contracts.
2. In-process callers may use a local core/library interface.
3. Remote clients use authenticated FSA HTTP API routes.
4. Workflows use a workflow adapter that invokes the same operation contract.
5. CLI and TUI commands map to those same operations; they do not implement their own provider calls.
6. GUI, Web UI and Dashboard consume the same read models and submit operator intents through the same plan/authorize/execute/verify lifecycle.

HTTP is not required for every in-process call. Contract parity is required regardless of transport.

## Shared operation lifecycle

Every operation that can change state must use the following lifecycle:

`discover → plan → validate → authorize → execute → verify → record`

- **Discover:** resolve the requested capability, provider, target and current evidence.
- **Plan:** produce an immutable, target-bound plan with expected effects and idempotency identity.
- **Validate:** check inputs, policy, freshness, completeness, dependencies, quotas and execution capacity.
- **Authorize:** apply the canonical FSA governance gate (including #1011 where applicable). UI visibility, CLI access, workflow identity or API authentication alone is not mutation authorization.
- **Execute:** use a registered provider/execution adapter with bounded retries and explicit cancellation semantics.
- **Verify:** inspect postconditions against the exact target and expected result.
- **Record:** persist lifecycle events, provenance, checkpoints and sanitized results for all surfaces.

Read-only operations may omit mutation authorization but must still enforce access controls, scope, redaction, completeness and audit requirements.

A dry-run or preview is the default for newly introduced mutation paths. Force flags, UI controls, workflow inputs and alternate transports must never bypass dry-run or authorization policy. No client may silently convert a preview into a live operation.

## Shared read model and Dashboard

The Dashboard and all supported clients should consume a versioned, provider-neutral read model rather than scrape one another's screens or independently poll every provider.

A normalized observation should preserve, where applicable:

- resource, repository, provider and namespace identity;
- originating engine, source revision and original provider/run/job/step identifiers;
- observed and collected timestamps, last successful refresh, freshness and expiry;
- normalized state and the source-specific state;
- evidence references, confidence and provenance;
- completeness, pagination/truncation, permission scope and collection errors;
- policy status and whether an action is preview-only, authorized, executing or verified.

Normalized states include healthy, degraded, failed, queued, running, succeeded, skipped, blocked, unknown, stale and inaccessible. Unknown, stale, skipped, inaccessible or incomplete evidence must never be promoted to healthy/succeeded in summaries. The UI must distinguish live, cached, stale, partial and unavailable data.

The Dashboard should provide portfolio, repository, workflow/run/job, engine, runner/capacity, queue, incident, provider and recovery views; drill-down to evidence and redacted logs; filters and correlation across retries; and clear loading, empty, partial, stale, permission-denied and provider-unavailable states. Reuse #1129 and existing status/reporting contracts instead of adding duplicate collectors or registries.

## Security and trust boundaries

- No secrets, raw credentials, privileged tokens or unredacted sensitive provider payloads in browser bundles, desktop resources, TUI logs, workflow outputs or dashboard read models.
- Authenticate remote clients; authorize each operation server-side against caller, scope, target, operation and policy.
- Treat workflow dispatch permissions and runner identity as caller context, not blanket permission.
- Bind approvals to the exact immutable plan, target and expected effect; invalidate approval if any material field changes.
- Keep read-only inventory separate from mutation capabilities.
- Apply least privilege, redaction, rate limits, quotas, bounded output, request limits and audit correlation consistently across transports.
- Fail closed on incomplete scans, stale evidence, ambiguous target identity, unavailable policy, pagination truncation or unverifiable postconditions.
- Do not expose arbitrary shell execution as a general-purpose dashboard/API feature. Any terminal or command execution capability must be separately scoped, sandboxed and policy-gated.
- A rendered button, CLI subcommand, workflow input or API route is not proof that an operation is safe or authorized.

## Capability parity and conformance

Each engine/capability should publish a machine-readable descriptor containing its stable identifier, contract version, supported operations, supported transports, read/write classification, required permissions, policy requirements, input/output schemas, idempotency behavior, evidence outputs, and unsupported states.

A surface must report a capability as unavailable or unsupported when it cannot safely execute it. It must not hide missing functionality behind a success-looking placeholder.

Conformance tests should verify:

1. Equivalent requests through local core, HTTP API, CLI, workflow and UI adapters resolve to the same canonical operation and policy decision.
2. Read-only operations do not mutate provider or repository state.
3. Mutation attempts without authorization are rejected identically on every surface.
4. Dry-run cannot be bypassed by force flags, UI actions, workflow inputs or alternate transports.
5. Operation identity, target, idempotency key, evidence and final status remain correlated across surfaces.
6. Unknown, stale, partial, inaccessible and truncated data remain visible as such.
7. Secrets and sensitive data are redacted from responses, logs, events and client bundles.
8. Unsupported capabilities and transport failures are explicit, not silently treated as success.
9. Accessibility, localization, keyboard, pointer, touch, remote/DPAD and responsive layout behavior are tested for each supported form factor.
10. Offline fixtures cover provider/API failures, timeouts, duplicate events, retries, cancellation, stale approvals and unverifiable postconditions.

## Current repository baseline

This table records the initial source-tree/documentation inspection and is not a production-readiness certification.

| Surface | Existing evidence | Current assessment |
|---|---|---|
| Workflows | Large GitHub Actions workflow catalog; `.github/workflows/fsa-api.yml` provides validate, serve-smoke-test and direct adapter-call modes | Existing and substantial; operation-to-workflow parity and common authorization still require inventory and conformance testing |
| CLI | `fsa-api/cli/fsa.sh` exposes workflow, repo, notification, quota, chain, skills, support, toggle and server commands | Existing but partial; inventory command coverage and harden mutation defaults/gates before declaring parity |
| TUI | No dedicated FSA TUI entry point was identified in the inspected non-vendored source tree | Not yet established; implement as a client of the shared command/read-model contracts |
| GUI | #944 defines the shared Qt Quick/KDE Union application and form-factor direction | Architecture track exists; do not claim a complete FSA GUI until implementation and builds are verified |
| Web UI | FSA API documentation describes WebUI/HTTP clients, but no dedicated first-party FSA web application was identified in the inspected source tree | API foundation exists; first-party web interface remains to be implemented/verified |
| Dashboard Engine | #1129 defines the shared Dashboard read model and Monitoring & Observability integration | Architecture track exists; full Dashboard implementation and cross-surface integration remain |

The current CLI and workflow files contain mutation-capable paths and inputs whose defaults must be audited against the current governance model before they are exposed as equivalent safe controls. This document does not certify those paths as safe, does not authorize live dispatches, and does not change credentials, environments, settings, downstream mirrors or production deployments.

## Delivery sequence

1. **Contract and inventory:** reconcile #927, #944 and #1129; inventory every workflow, API route, CLI command, engine operation and existing dashboard/report.
2. **Safety foundation:** define shared schemas, caller identity, operation IDs, plan/approval binding, dry-run semantics, error taxonomy, evidence and audit contracts. Add offline conformance tests.
3. **Workflow and CLI parity:** migrate workflow entry points and CLI commands to shared operation contracts; close mutation-default and authorization gaps before enabling live actions.
4. **Read-only Dashboard/Web foundation:** publish the versioned read model and read-only API; show accurate freshness, completeness and evidence; add web Dashboard views.
5. **TUI:** add interactive terminal views and commands using the same contracts and read model.
6. **GUI:** implement the shared Qt Quick client and verified form-factor profiles through #944.
7. **Guarded operator actions:** expose selected actions only after canonical authorization, immutable plan binding, execution adapters, postcondition verification and audit evidence pass acceptance.
8. **End-to-end certification:** test the same representative operations across all supported surfaces and verify that each produces the same policy result, operation identity, evidence and final state.

Do not make mirror propagation, production deployment, privileged operator actions or broad live provider mutations prerequisites for the read-only foundations. Each live acceptance test requires its own explicit authorization and protected target.

## Definition of done

FSA is interface-independent only when:

- all supported surfaces use the same versioned capability and operation contracts;
- each engine declares transport support and safe read/write capabilities;
- the same caller/target/policy decision is enforced across workflow, CLI, TUI, GUI, web and Dashboard paths;
- operation state and evidence are consistent and correlated across surfaces;
- every surface distinguishes unavailable, unsupported, stale, incomplete and failed states;
- the read-only Dashboard is accurate and useful without privileged credentials;
- guarded actions cannot bypass authorization, dry-run, idempotency or postcondition verification;
- offline conformance tests pass, and each claimed live deployment/form factor has separately verified evidence.

**Target outcome:** one FSA platform, one governed operation model, one trusted read model, and multiple interchangeable ways for humans and automation to operate it.
