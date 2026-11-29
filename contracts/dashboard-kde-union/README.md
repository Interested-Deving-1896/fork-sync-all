# Dashboard ↔ KDE Union integration contract

**Status:** initial contract draft; not an implemented or enabled runtime integration.

This contract supports two FSA-owned directional engines:

- **Dashboard To KDE Union Engine** — exposes FSA Dashboard capability descriptors and read models to KDE Union clients.
- **KDE Union To Dashboard Engine** — imports KDE Union capability descriptors for Dashboard discovery and presentation.

Both adapters exchange the same versioned capability descriptor defined in capability-v1.schema.json. The descriptor identifies the owning engine, direction, interaction class, supported client surfaces/form factors, availability, operations, input schemas and authorization requirements.

## Trust and ownership

1. Capability metadata is discovery information, not permission to execute.
2. The engine named by owner.engine_id remains the authoritative implementation and source of truth for its operations.
3. Clients must never call forge/provider APIs or execute shell commands directly.
4. Mutation operations must pass through the FSA Global Authorization Gate (#1011) and the owning engine's actual writer boundary. The descriptor cannot grant or bypass authorization.
5. Never put credentials, bearer tokens, secrets, private paths or other sensitive runtime data in capability descriptors or UI bundles.
6. Unknown contract versions, unknown operations, invalid inputs, stale descriptors and unsupported targets fail closed.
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

## Operation envelope requirements

The capability schema describes operation inputs. The runtime request/response envelope must additionally carry:

- contract version and stable operation ID;
- immutable request/correlation ID;
- exact target identity and validated input;
- creation and expiry timestamps;
- idempotency key where applicable;
- dry-run/preview intent;
- authorization decision reference for mutations;
- execution state, result, audit reference and verification evidence.

The operation envelope is a separate runtime contract and must be specified before invocation adapters are enabled. Do not infer authorization from a UI action, user prompt, descriptor field or client identity alone.

## Form factors

Desktop, Bigscreen, Mobile and Nano are capability profiles, not proof of runtime compatibility. A capability is exposed only when its declared surface/form factor and the actual Qt/Kirigami/Union runtime are verified. Unsupported combinations must be reported as unsupported, not silently omitted or marked healthy.

## Implementation sequence

1. Validate this schema and add positive/negative fixtures.
2. Inventory the actual KDE Union exported interfaces and FSA Dashboard/API integration points.
3. Implement capability discovery in both directions with read-only operations only.
4. Add the shared Qt Quick view-model/client integration and compatibility negotiation.
5. Specify and test the operation envelope, correlation, expiry, replay protection and error model.
6. Integrate #1011 at each actual mutation writer boundary; only then expose mutation operations.
7. Add CI contract tests for version mismatch, invalid schemas, stale/offline providers, unsupported form factors, duplicate requests, denied authorization and partial failures.

Related: #944, #1011, #1129, #1144 and #1200.


## Federated domain capability owners

The capability descriptor may describe capabilities owned by:
- FSA Dashboard (fsa-dashboard);
- KDE Union (kde-union);
- GitHub-Store (github-store);
- KDE Discover (kde-discover);\n- BDFS Web Platform (bdfs), which owns browser/PWA runtime capability semantics.

The owner field identifies the system that actually implements and remains authoritative for the capability. Dashboard and KDE Union may discover, present and route requests to these owners, but must not claim ownership or duplicate their business logic.

Initial GitHub-Store capability candidates are read-only release/repository discovery, asset metadata and format detection, publisher/source provenance, favorites where implemented, update availability, integrity evidence, and target-specific installer handoff descriptors.

Initial KDE Discover capability candidates are backend/resource discovery, application metadata/search/categories, installed/updateable state and transaction status/results. Keep application package backends distinct from firmware (fwupd) and OS/system-image (systemd-sysupdate) operations; reviews are data-only and DummyBackend is test-only.

## PWA resource projection

PWA resources use the optional `resource_type: pwa` classification and are not represented as native package transactions. The BDFS Web Platform Engine (BDFS #89) remains authoritative for browser/runtime feature detection, manifest validation, service-worker scope, offline behavior, installability, permission handling, origin isolation and platform-specific lifecycle evidence.

The Dashboard read model may normalize and display (when verified): canonical origin, app identity, manifest digest, icons, display mode, service-worker/offline evidence, browser/runtime and OS/architecture compatibility, freshness, deep-link/handler capabilities, security posture and a browser-mediated install/open handoff. Do not treat a manifest alone as proof of installability or a service worker alone as proof of offline operation. Keep cookies, browser profiles, tokens and personal browsing data out of descriptors.

KDE Union consumes the normalized read model and invokes only registered, user-consented handoff operations. It must not implement a second browser engine or PWA lifecycle. PWA open/install handoff is distinct from APK/DEB/RPM/AppImage/EXE/MSI/DMG/PKG package installation, and firmware/OS-update transaction flows remain separate.

These are candidate descriptors, not assertions that the provider adapters or runtime invocation paths are already implemented. Read-only discovery is the first integration milestone. Mutations remain disabled until the owning writer boundary and FSA #1011 authorization are proven end-to-end.
