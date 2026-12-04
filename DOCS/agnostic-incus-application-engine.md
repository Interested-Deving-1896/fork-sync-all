# Agnostic Incus Application Engine (AIAE)

## Purpose and boundary

AIAE is the application-domain layer for declarative application catalogues, component topology, configuration constraints and deployment planning. It is not an Incus/LXD daemon client, container runtime, host bootstrapper, credential broker, scheduler or authorization authority.

Dependency direction:

`application manifest → AIAE validation/planning → existing IES/provider lifecycle → separately authorized execution`

AIAE must consume the existing Incus Engine Subsystem (IES) and provider contracts. It must not duplicate IES discovery, endpoint trust, project/host lifecycle, credentials or resource mutation. The existing AIE contract in PR #1371 describes a related infrastructure lifecycle capability; AIAE is the application-domain consumer above that lifecycle boundary, not a competing runtime.

## Implemented first slice

- `scripts/aiae_engine.py` validates version-1 application manifests.
- It creates deterministic, dependency-ordered plans for single- and multi-component applications.
- It rejects unknown providers/architectures, invalid resource limits, duplicate component IDs, unknown dependencies and dependency cycles.
- It rejects embedded credential fields and high-risk host capabilities by default.
- It has no network/provider client, secret access, host integration or mutation code.
- `schemas/aiae-application.schema.json` defines the versioned provider-neutral input contract.
- `tests/test_aiae_engine.py` exercises safety and determinism using only local fixtures.

Example:

```sh
python3 scripts/aiae_engine.py --input application.json --format json
python3 scripts/aiae_engine.py --input application.json --format markdown
```

The resulting plan is informational. It does not authorize or perform deployment.

## Domain model and future capability slices

| Domain | AIAE responsibility | Authority/dependency |
|---|---|---|
| Catalogue | App identity, version, source, digest, distro/architecture metadata | AIAE |
| Composition | Components, dependencies, topology order, resource requirements | AIAE |
| Deployment plan | Exact app/provider/project/resource intent and expected preconditions | AIAE plan; #1011 authorizes separately |
| Container lifecycle | Create/start/stop/inspect/delete | Existing IES/provider writer only |
| Host/guest GUI | Session profiles for X11/Xwayland/Wayland, GPU/audio requests | IES capabilities plus separate high-risk approval |
| Updates | Source/version/digest selection, staged update and verification plan | AIAE policy; provider writer separately authorized |
| Multi-container topology | Dependency graph, readiness and rollout sequencing | AIAE; no implicit scaling/deployment |
| UX | Shared typed operations consumed by CLI/API/TUI/GUI | UI has no privileged business logic |

## Safety invariants

- Inspect/validate/plan only; live operations are not implemented.
- No privileged container, nesting, raw idmap, GPU/device passthrough, host mounts/network, X11/Wayland host sockets or broad audio access by default.
- No password/token/private-key values in manifests, plans, logs or CLI arguments. Use references only after integration with the existing credential boundary.
- No shell interpolation or unverified curl-to-shell installation.
- Remote trust, server identity and capability discovery remain IES responsibilities.
- Exact target binding, policy recheck at writer boundary, expected-state guards and independent read-back are mandatory before any future writer is enabled.
- Unknown provider capabilities, incomplete provenance and ambiguous target identity fail closed.
- Rollback, deletion, cleanup and host bootstrap are separate mutation classes, not implicit compensation.

## Source provenance and reuse policy

The initial source audit is recorded in [FSA issue #1394](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1394). This first implementation is a clean-room contract/planner based on the requested domain requirements; it does not copy source code or assets.

| Source | Initial disposition |
|---|---|
| `incus-app-container` (MIT, inspected revision pinned in #1394) | Candidate business logic: image selection, idmaps, app data, cloud-init, network planning. Do not port broad Deno permissions or host setup/restarts. |
| `lxd_incus_gui_apps` (no license observed) | Do not copy until reuse rights are established; model GUI capabilities declaratively. |
| `LXC-App-Updater` (no license observed) | Do not copy until rights are established. Treat its embedded MQTT credential as compromised; never reproduce it. A future ADB/F-Droid adapter must use secret references and explicit device/reboot policy. |
| `lxd-gui-apps` (AGPL-3.0) | No source copied. If later reused, preserve AGPL obligations; otherwise independently implement documented behavior. |
| `LXD-Xwayland` (GPL-3.0) | No source copied. Review exact file-level provenance and GPL obligations before reuse. |
| `homelab-lxc` (no license observed) | No source copied; catalogue metadata and post-install hooks require per-file provenance and artifact pinning. |
| `hospital-platform-lxd` (no license observed) | No source copied; topology concepts only. Do not port hard-coded endpoints, shell=True, trust-password bootstrap or broad binds. |

This is not a complete legal/security audit. Re-pin and inspect every tracked source file and dependency before future extraction. Unlicensed public repositories are not automatically reusable.

## Engine registration status

AIAE is intentionally **not registered as operational** in a guessed registry file. Issue #1168 establishes the canonical engine-manifest authority; its registry contract is still under design and PR #1250 remains open/draft. AIAE must be added there as `pending` only after the authoritative manifest schema/path and ownership are accepted. Registration is not evidence of implementation or operational readiness.

## Deferred work and separate authorization

1. Full seven-source tracked-tree, dependency and file-level license/provenance audit.
2. IES capability contract integration and fake-provider conformance tests.
3. GUI session profiles, app update policy, digest/signature verification, readiness and multi-container rollout planning.
4. CLI/API adapter bindings and shared evidence lifecycle.
5. Any provider writer, remote trust setup, live deployment, host/network/storage/device changes, package installation, updates, cleanup or deletion.

No live Incus/LXD endpoint was contacted and no host or application was changed by this implementation.
