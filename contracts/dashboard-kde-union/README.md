# Dashboard ↔ KDE Union integration contract

**Status:** contract and validation foundation; runtime discovery and invocation are not yet implemented or enabled.

This contract supports two FSA-owned directional engines:

- **Dashboard To KDE Union Engine** — exposes FSA Dashboard capability descriptors and read models to KDE Union clients.
- **KDE Union To Dashboard Engine** — imports KDE Union capability descriptors for Dashboard discovery and presentation.

Both adapters exchange the same versioned capability descriptor defined in [capability-v1.schema.json](capability-v1.schema.json). Requests use [operation-envelope-v1.schema.json](operation-envelope-v1.schema.json). These schemas define interoperable metadata; they do not themselves authenticate a caller, authorize an operation, prevent replay, or execute anything.

## Trust and ownership

1. Capability metadata is discovery information, not permission to execute.
2. The engine named by `owner.engine_id` remains the authoritative implementation and source of truth for its operations.
3. Clients must never call forge/provider APIs or execute shell commands directly.
4. Mutation operations must pass through the FSA Global Authorization Gate (#1011) and the owning engine's actual writer boundary. A descriptor or request field cannot grant or bypass authorization.
5. Never put credentials, bearer tokens, secrets, private paths or other sensitive runtime data in capability descriptors, operation envelopes or UI bundles.
6. Unknown contract versions, unknown operations, invalid inputs, stale descriptors, expired requests and unsupported targets fail closed.
7. The Dashboard capability catalogue (#1200) remains the single FSA catalogue. KDE Union is an external consumer/provider of capabilities, not a second FSA registry.

## Directional flow

### Dashboard → KDE Union

1. Dashboard reads registered capability descriptors from the FSA catalogue.
2. The adapter filters by negotiated contract version, client surface, form factor and current availability.
3. KDE Union receives read-only descriptors and read models through an authenticated, least-privilege transport.
4. A request returns to the owning FSA engine through its registered operation adapter.
5. The response includes a correlation identifier, outcome, freshness and audit/evidence references.

### KDE Union → Dashboard

1. The adapter discovers descriptors published by KDE Union's supported integration boundary.
2. It validates schema/version, owner identity, provenance, availability and declared operation schemas.
3. Dashboard presents supported capabilities with clear unavailable/unsupported/stale states.
4. Invocation is routed to the owning KDE Union adapter/service boundary, never to arbitrary client-provided URLs or commands.
5. Dashboard receives a correlated result and renders status/evidence without claiming ownership of the operation.

## Operation envelope

The request envelope requires stable request and correlation UUIDs, capability/operation IDs, an explicit owner and target, typed input, creation/expiry timestamps, execution mode and an authorization decision object.

- Read-only requests declare authorization as not required.
- Mutation requests declare the Global Authorization Gate as required.
- A mutation in `execute` mode additionally requires an approved decision reference, a SHA-256 immutable plan digest and an idempotency key.
- A mutation may be previewed without exposing an executable writer path; preview is not approval to execute.

The schema validates shape and required fields only. Runtime code must still verify that the request has not expired, that `expires_at` is after `created_at`, that the UUID/idempotency key has not been replayed, that the owner/capability/operation/target/input match the current registered descriptor, and that the authorization decision is valid, unexpired and bound to the exact plan and target. The writer must re-check authorization immediately before mutation. No invocation adapter is enabled by adding this schema.

## Form factors

Desktop, Bigscreen, Mobile and Nano are capability profiles, not proof of runtime compatibility. A capability is exposed only when its declared surface/form factor and the actual Qt/Kirigami/Union runtime are verified. Unsupported combinations must be reported as unsupported, not silently omitted or marked healthy.

## Implementation sequence

1. Validate both schemas and positive/negative fixtures.
2. Inventory the actual KDE Union exported interfaces and FSA Dashboard/API integration points.
3. Implement capability discovery in both directions with read-only operations only.
4. Add the shared Qt Quick view-model/client integration and compatibility negotiation.
5. Implement and test request lifecycle enforcement: expiry, replay protection, owner/target/input binding, correlation and errors.
6. Integrate #1011 at each actual mutation writer boundary; only then expose mutation operations.
7. Add CI contract tests for version mismatch, invalid schemas, stale/offline providers, unsupported form factors, duplicate requests, denied authorization and partial failures.

Related: #944, #1011, #1129, #1144, #1200, #1211 and #1229.

## Federated domain capability owners

The capability descriptor may describe capabilities owned by:
- FSA Dashboard (`fsa-dashboard`);
- KDE Union (`kde-union`);
- GitHub-Store (`github-store`);
- KDE Discover (`kde-discover`);
- BDFS Web Platform (`bdfs`), which owns browser/PWA runtime capability semantics.

The owner field identifies the system that actually implements and remains authoritative for the capability. Dashboard and KDE Union may discover, present and route requests to these owners, but must not claim ownership or duplicate their business logic.

Initial GitHub-Store capability candidates are read-only release/repository discovery, asset metadata and format detection, publisher/source provenance, favorites where implemented, update availability, integrity evidence, and target-specific installer handoff descriptors.

Initial KDE Discover capability candidates are backend/resource discovery, application metadata/search/categories, installed/updateable state and transaction status/results. Keep application package backends distinct from firmware (fwupd) and OS/system-image (systemd-sysupdate) operations; reviews are data-only and DummyBackend is test-only.

## PWA resource projection

PWA resources use the optional `resource_type: pwa` classification and are not represented as native package transactions. The BDFS Web Platform Engine (BDFS #89) remains authoritative for browser/runtime feature detection, manifest validation, service-worker scope, offline behavior, installability, permission handling, origin isolation and platform-specific lifecycle evidence.

The Dashboard read model may normalize and display (when verified): canonical origin, app identity, manifest digest, icons, display mode, service-worker/offline evidence, browser/runtime and OS/architecture compatibility, freshness, deep-link/handler capabilities, security posture and a browser-mediated install/open handoff. Do not treat a manifest alone as proof of installability or a service worker alone as proof of offline operation. Keep cookies, browser profiles, tokens and personal browsing data out of descriptors.

KDE Union consumes the normalized read model and invokes only registered, user-consented handoff operations. It must not implement a second browser engine or PWA lifecycle. PWA open/install handoff is distinct from APK/DEB/RPM/AppImage/EXE/MSI/DMG/PKG package installation, and firmware/OS-update transaction flows remain separate.

These are candidate descriptors, not assertions that provider adapters or runtime invocation paths are already implemented. Read-only discovery is the first integration milestone. Mutations remain disabled until the owning writer boundary and FSA #1011 authorization are proven end-to-end.


## Default FSA presentation layer: KDE Union

FSA's intended default GUI presentation provider is KDE Union, integrated through the shared Qt Quick application owned by #944. This is a presentation-layer choice, not a merger of engine ownership or business logic.

- **KDE Union** supplies the default visual language, reusable components and presentation conventions where its actual package/runtime compatibility is verified.
- **FSA Dashboard (#1200)** remains the canonical capability catalogue, read-model owner, navigation model and operation-routing surface.
- **Accessibility (#1178)** remains the owner of accessibility policies, checks, findings and evidence. The Union-based client is itself an accessibility test target; use of a toolkit does not prove conformance.
- **README and Documentation engines** retain content ownership, generation, preservation, validation, translation, build and publishing logic. The shared client presents their read models, previews and typed operations.
- **#944** owns the shared Qt Quick application, view models and form-factor adaptation. CLI/TUI clients use the same API and capability contracts but do not depend on Qt or Union.
- If Union is unavailable or incompatible on a verified target, use the documented Qt Quick/Kirigami fallback and report the actual provider in client diagnostics.

The presentation-provider contract should version component/token mappings, accessibility semantics, navigation, responsive behavior, input modalities, localization, user preferences (including contrast and reduced motion), compatibility and fallback behavior separately from operation envelopes. A theme or component descriptor never grants permission to invoke an operation.

The current `Interested-Deving-1896/union` repository README is a scaffold and does not establish a complete FSA application, API or runtime integration. Before making it a required dependency, verify its real exports, license, versioning, Qt/Kirigami compatibility and maintained package boundary. Do not move FSA APIs, capability registries, authorization, accessibility policy or documentation business logic into the styling library.

Initial integration remains read-only. All mutations continue to require #1011 authorization at the owning engine's writer boundary.
