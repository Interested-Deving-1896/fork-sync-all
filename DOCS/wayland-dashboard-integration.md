# Wayland integration for FSA Dashboard and userspace

**Status:** architecture proposal; documentation-only; no compositor or remote-session service is enabled by this change.

## 1. Intent and current integration point

FSA already hosts `vendor/infra-dashboard`, described as a config-driven infrastructure platform containing status pages, mirror management, build dashboards, package search/browse UI, and a Rust API backend. The Wayland work should extend that product with an optional graphical-session capability, not replace its existing frontend/backend or turn the dashboard into a compositor.

The proposed architecture separates four concerns:

1. **Dashboard frontend:** discover eligible graphical workspaces, request a session, show lifecycle/health, and embed a browser compositor only after authorization.
2. **Session broker/backend:** authenticate the caller, authorize the target workspace, allocate an isolated runtime, mint short-lived session credentials, proxy the stream, enforce quotas, and emit audit events.
3. **Wayland runtime/provider:** one selected compositor implementation per session, with a narrow provider-neutral contract.
4. **Native userspace:** Qt/QML applications use QtWayland; KDE/Plasma sessions use KWin and relevant KDE Wayland interfaces. These are not interchangeable with browser compositor providers.

No browser or dashboard client should receive a privileged host Wayland socket, container runtime socket, arbitrary filesystem path, or long-lived backend credential.

## 2. Component assessment and intended roles

| Project | What it provides | FSA role | Disposition |
|---|---|---|---|
| [wland](https://github.com/pithings/wland) | Small Zig compositor compiled to WebAssembly, browser client, and host relay for unmodified Wayland apps | First browser-session prototype candidate; embeddable frontend/view layer and optional relay provider | **Prototype first**, behind broker and strict isolation |
| [Greenfield](https://github.com/udevbe/greenfield) | HTML5/browser Wayland compositor with remote native-app and WebAssembly-app support | Alternative browser compositor/runtime and protocol compatibility candidate | **Evaluate as alternative**, not co-deployed by default |
| [Domicile](https://github.com/cprussin/domicile) | Experimental Linux desktop combining a Rust/Smithay Wayland compositor with a patched Chromium renderer; native windows and web content become DOM elements | Separate experimental desktop-shell research track for web-native UI/UX | **Research only**; not a dashboard dependency |
| [QtWayland](https://github.com/qt/qtwayland) | Qt Wayland platform plugin (Qt apps as Wayland clients) and QtWaylandCompositor API | Native Qt/QML client integration; optional Qt/QtQuick compositor implementation where justified | **Integrate client path first**; compositor path opt-in |
| [KWayland](https://github.com/KDE/kwayland) | Qt-style client wrappers around Wayland client APIs | KDE/Qt application-level Wayland integration and protocol access | **Client library**, not a compositor and not a QPA replacement |
| [KWin Wayland](https://community.kde.org/KWin/Wayland) | KDE Plasma's native Wayland compositor/window manager | Primary KDE Plasma compatibility and native desktop target | **Native desktop target**, keep distro/session-owned |

### 2.1 wland

The upstream design splits a small host relay from a WebAssembly compositor running in the browser. The relay retains file descriptors and forwards framed protocol data; the browser handles surfaces, focus, input and window management. Its SDK exposes distinct engine, view, input, window-manager and clipboard/drag-and-drop pieces, which makes selective embedding plausible.

Important upstream constraints from its README:
- the default listener is loopback-only;
- the documented implementation does not provide authentication;
- whoever owns the WebSocket session can observe keystrokes and clipboard contents;
- widening the listener is unsafe without an independent access-control boundary;
- the passthrough browser compositor session can be lost when the browser link closes, while the session profile keeps the compositor in the relay.

Therefore wland is a promising **isolated prototype**, not a directly exposed production service. FSA must add broker-enforced authentication and authorization, per-session isolation, origin validation at the trusted edge, short-lived capabilities, lifecycle handling, and explicit clipboard/file-transfer policy before any deployment.

### 2.2 Greenfield

Greenfield is a browser-oriented Wayland compositor designed for native Linux applications remotely and WebAssembly applications in-browser. Its component documentation describes a compositor library implementing core Wayland and xdg-shell, with application surfaces rendered using WebGL into HTML canvas outputs.

Greenfield is a useful comparison point for protocol breadth, multi-client behavior, rendering, remote-app architecture and long-term extensibility. Its upstream repository declares AGPL-3.0; review network-use and distribution obligations with the exact version and deployment model before bundling, modifying or offering it as a hosted service. Do not assume the license is interchangeable with the wland license.

### 2.3 Domicile

Domicile is an experimental desktop architecture, not a drop-in widget. It combines a Rust Wayland server/compositor with a modified Chromium engine so native Wayland windows can be represented as DOM elements and laid out with CSS alongside web content. The upstream README identifies MIT licensing for Domicile while modified Chromium components retain Chromium's own licenses.

This is valuable UI/UX research for a future web-native shell (panels, launchers, overlays, tiling and workspace layout), but its patched browser engine, native compositor and large build surface should remain isolated from the FSA dashboard service. Do not embed its modified Chromium into the dashboard process or treat browser tabs as a security boundary for native applications.

### 2.4 QtWayland, KWayland and KWin

Keep these responsibilities distinct:

- **QtWayland QPA/client plugin:** allows Qt applications to run as Wayland clients.
- **QtWaylandCompositor:** API for creating a compositor using Qt and QtQuick; optional only if FSA has a concrete Qt-shell requirement.
- **KWayland Client:** Qt-style wrappers for interacting with Wayland objects and protocols. Its upstream documentation explicitly says it is not a replacement for the QtWayland QPA plugin.
- **KWin:** native KDE Plasma compositor/window manager and the compatibility target for KDE-first userspace.

For FSA's KDE/Qt direction, prefer native QtWayland clients running under KWin rather than introducing a new compositor solely to host Qt applications. Probe optional protocol support at runtime and degrade gracefully. The cited Plasma 6.9 Picture-in-Picture change is a KWin capability milestone, not a guarantee that every compositor or older Plasma release supports the same behavior.

## 3. Target architecture

```text
FSA Dashboard (web frontend)
  |  authenticated request; capability-scoped session ID
  v
Dashboard API / Wayland Session Broker
  |-- identity + authorization policy
  |-- workspace/provider selection
  |-- quotas, lifecycle, audit and health
  |-- short-lived stream capability
  v
Isolated session supervisor (one provider per session)
  |-- wland relay + WASM browser compositor
  |-- OR Greenfield runtime
  |-- OR future provider behind the same contract
  |
  +--> isolated Linux user/container/VM and Wayland socket

Native KDE/Qt path (separate from browser-session path)
  Qt/QML apps --> QtWayland client --> KWin / Plasma Wayland session
                 KWayland client helpers where needed
```

Domicile remains a separately provisioned experimental desktop profile. It is not a provider automatically selected by the session broker.

## 4. Provider-neutral session contract

The dashboard should depend on a provider-neutral API, not compositor-specific socket or protocol details. A first contract can use the following logical resources:

- `SessionRequest`: requested workspace profile, application allowlist, display constraints and optional capabilities.
- `Session`: opaque ID, owner, provider ID, state, creation/expiry timestamps, resource budget and policy version.
- `SessionEndpoint`: short-lived, audience-bound stream URL/token; never a raw host socket or reusable secret.
- `SessionCapabilities`: supported protocols/features such as pointer, keyboard, touch, HiDPI, multi-output, clipboard, drag/drop, audio, screen sharing and file transfer.
- `SessionEvent`: created, ready, disconnected, reconnected, resized, capability-changed, policy-denied, terminated and failed.
- `SessionAuditRecord`: actor, action, session ID, provider, policy decision, timestamp and correlation ID; do not log keystrokes, clipboard payloads or file contents.

Suggested lifecycle: `requested -> authorized -> allocating -> starting -> ready -> stopping -> stopped`, with explicit `denied` and `failed` terminal/error states. Expiry and revocation must be enforced server-side even if the browser remains open.

Provider adapters should expose capability discovery and health checks, but must not weaken broker policy. Unknown capabilities default to unavailable.

## 5. Security and privacy requirements

Before any runtime is enabled:

- Bind relay listeners to loopback or a private per-session network by default. No public unauthenticated listener.
- Put the broker/authentication layer in front of every stream. Use short-lived, single-session, audience-bound tokens; support immediate revocation.
- Isolate each session by OS identity and container/VM boundary. Do not share writable home directories, runtime directories, D-Bus sockets or Wayland sockets across tenants.
- Do not mount the Docker/Podman/Incus host control socket into a session container.
- Apply seccomp/AppArmor or equivalent, cgroup CPU/memory/PID limits, filesystem quotas, process limits and bounded session duration.
- Disable clipboard bridging, drag/drop and file transfer by default. Require explicit per-session grants, direction controls and audit metadata; never persist payloads.
- Validate browser origin and trusted proxy headers at the edge. Origin checks alone are not authentication.
- Protect against CSRF, cross-site WebSocket hijacking, session fixation, token leakage, DNS rebinding and unauthorized reconnect/takeover.
- Use TLS outside loopback; prevent direct bypass of the broker.
- Provide explicit consent/indicators for screen capture, audio, clipboard and file transfer.
- Ensure session teardown revokes tokens, terminates child processes, removes temporary data and releases resources.
- Keep operational logs metadata-only and redact tokens, environment variables, command arguments containing secrets and user content.

## 6. UI/UX and accessibility requirements

The dashboard may provide a workspace launcher, session status, reconnect/terminate controls and an embedded viewport. It must remain usable without a graphical session.

Required UX:
- keyboard-only navigation and visible focus;
- accessible labels and announcements for session state;
- responsive layout, zoom and HiDPI scaling;
- explicit fullscreen entry/exit and browser permission handling;
- multi-output/monitor capability discovery with graceful fallback;
- touch, pointer, keyboard and IME behavior;
- reduced-motion support and configurable shortcuts;
- connection-loss/reconnect explanation and clear session-expiry warning;
- user-visible clipboard/file-transfer permission indicators;
- no silent clipboard synchronization or surprise file upload/download.

## 7. Compatibility and validation matrix

Validate independently for each provider and target desktop:

| Area | Minimum validation |
|---|---|
| Protocol | Core Wayland, xdg-shell, required optional protocol versions and unknown-protocol failure behavior |
| Rendering | Software fallback, EGL/GBM/dmabuf where supported, WebGL fallback, HiDPI and resize |
| Input | Keyboard, modifiers, pointer, wheel, touch, focus, IME and shortcuts |
| Window behavior | Move, resize, maximize, minimize, fullscreen, popups and multi-window focus |
| Interop | GTK, Qt, terminal, file manager, XWayland/X11 compatibility where claimed |
| Clipboard / DnD | Disabled defaults, direction grants, text-only first milestone, MIME filtering and size limits |
| Lifecycle | Browser reload, tab takeover, disconnect, expiry, revocation, crash and cleanup |
| Isolation | Cross-user/session access denial, filesystem boundary, socket boundary and resource exhaustion |
| Accessibility | Screen-reader semantics for dashboard controls, keyboard operation, contrast and reduced motion |
| Observability | Health, provider version, capability set, latency/error counters and metadata-only audit |

Do not claim support merely because a protocol XML exists. Record the tested compositor/provider version, client, graphics stack, kernel, desktop and test result.

## 8. Licensing, provenance and update policy

- Preserve upstream license files, notices, attribution and third-party notices in each fork.
- Recheck license and dependency notices at the exact pinned commit before distribution or hosted modification.
- Maintain upstream URL, fork URL, default branch, pinned commit, import date, local patch set and update status in a machine-readable provider manifest.
- Do not copy source files between repositories until provenance and license compatibility are checked.
- Prefer upstream submodules or pinned source snapshots consistent with FSA's vendor policy; avoid floating branch references in reproducible builds.
- Keep Domicile's Chromium patch/license obligations separate from Domicile's own MIT-licensed files.
- Review Greenfield's AGPL-3.0 implications before shipping modified or hosted variants.

## 9. Phased implementation

1. **Inventory and architecture (this change):** verify the existing dashboard structure, compare upstreams/forks, document boundaries, security, API and acceptance criteria.
2. **Offline provider contract:** schema, state machine, capability manifest, mock providers and validation fixtures; no sockets or runtime launch.
3. **wland isolated prototype:** disposable test environment only, loopback-only, authenticated broker, no clipboard/file transfer initially; capture performance and lifecycle evidence.
4. **Greenfield comparison:** same test harness and security model; decide whether it offers material benefits before selecting or maintaining it.
5. **Qt/KDE native integration:** package/build detection, QtWayland client validation, KWayland API checks and KWin protocol capability probes.
6. **Domicile research:** isolated build evaluation and UX experiments; no production dependency until maintenance, security and resource costs are justified.
7. **Deployment review:** separate explicit authorization for network exposure, host privileges, persistent services, production users or deployment changes.

## 10. Current evidence and references

### Supplied repositories

- https://github.com/pithings/wland
- https://github.com/Interested-Deving-1896/wland
- https://github.com/udevbe/greenfield
- https://github.com/Interested-Deving-1896/greenfield
- https://github.com/cprussin/domicile
- https://github.com/Interested-Deving-1896/domicile
- https://github.com/qt/qtwayland
- https://github.com/Interested-Deving-1896/qtwayland
- https://github.com/KDE/kwayland
- https://github.com/Interested-Deving-1896/kwayland
- https://community.kde.org/KWin/Wayland

### Technical references

- wland architecture, relay and security: https://github.com/pithings/wland
- Greenfield architecture: https://greenfield.app/pages/design/
- Domicile architecture: https://github.com/cprussin/domicile/blob/main/docs/architecture/ARCHITECTURE.md
- Domicile Chromium surface integration: https://github.com/cprussin/domicile/blob/main/docs/architecture/ENGINE-FORK.md
- QtWayland module: https://github.com/qt/qtwayland/blob/dev/README
- KWayland client API: https://github.com/KDE/kwayland
- Domicile background: https://www.phoronix.com/news/Domicile-Desktop-Wayland
- Plasma 6.9 Wayland PiP: https://www.phoronix.com/news/KDE-Plasma-6.9-Wayland-PiP

### Local FSA context

- Existing dashboard overview: `vendor/infra-dashboard/README.md`
- FSA architecture and vendor boundary: `DOCS/architecture.md`
- Governance gate: FSA #1011
- Tracking issue: #1861

## 11. Non-goals for this milestone

This proposal does not enable a compositor, start a remote desktop, install system packages, change host display sessions, open network ports, expose clipboard/file transfer, provision public endpoints, deploy services, change credentials, publish releases, propagate mirrors, or merge itself. Those actions require separate review and authorization under FSA's governance gate.


## 12. Repository baseline snapshot (2026-12-31 UTC)

The following are exact default-branch head observations from the GitHub repository API. They are inventory evidence, **not** a recommendation to consume floating branches. Pin reviewed commits in a future provider manifest.

| Project | Upstream branch @ observed HEAD | FSA fork branch @ observed HEAD | Relationship / license metadata |
|---|---|---|---|
| wland | `pithings/wland:main` @ `9fb5cfc66893e1b58bd9d329e79a0e9cdf6664f1` | `Interested-Deving-1896/wland:main` @ same SHA | Fork matches upstream at snapshot. GitHub API reports `NOASSERTION`; upstream README states MPL-2.0 and MIT. Preserve both license texts and verify per-file notices. |
| Greenfield | `udevbe/greenfield:master` @ `e5995757c99ac2cd110a0c7beebb6ba54a11a0d9` | `Interested-Deving-1896/greenfield:master` @ same SHA | Fork matches upstream at snapshot. GitHub metadata: AGPL-3.0. |
| Domicile | `cprussin/domicile:main` @ `bca4a65683519ef1ee4e8cc3fdcffe1671fdc295` | `Interested-Deving-1896/domicile:main` @ same SHA | Fork matches upstream at snapshot. GitHub metadata: MIT; Chromium-derived files retain their separate notices/licenses. |
| QtWayland | `qt/qtwayland:dev` @ `6a33316c200bb5982bad7d06d40fe8b9bd092fac` | `Interested-Deving-1896/qtwayland:dev` @ `3921df5b4c556b61f459aab9963dc8f45479f9cb` | Fork is not at the observed upstream HEAD; review and synchronize intentionally before adoption. GitHub metadata reports `NOASSERTION`; inspect the Qt repository's applicable licensing files and per-file notices. |
| KWayland | `KDE/kwayland:master` @ `b3edad055cb3afbd8ba323b6048d23efa7441c80` | `Interested-Deving-1896/kwayland:master` @ `fe88d160a9b3d6edc86138acfd17d998da3d7ac8` | Fork is not at the observed upstream HEAD; review and synchronize intentionally before adoption. GitHub API did not return an SPDX license value; inspect the exact checkout's license and source headers. |

Snapshot notes:
- These SHAs were read from repository refs during this work. Re-query before any build or update because default branches can move.
- The three browser/desktop forks (wland, Greenfield and Domicile) matched their upstream default branch heads at this snapshot.
- QtWayland and KWayland forks have distinct older heads; do not treat them as current upstream mirrors or base new integration on them without a reviewed sync.
- Build requirements and feature claims vary by commit and host. wland documents Zig 0.16, Bun and Node 22.18+; Greenfield documents Node 20+, Yarn 4+ and native build dependencies. Domicile requires its patched Chromium/desktop build path. QtWayland requires Wayland and xkbcommon dependencies. Validate exact versions and reproducibility in a disposable builder before pinning.
- The upstream sources document distinct maturity levels: wland is a small browser compositor with an explicit no-authentication limitation; Greenfield is a browser compositor library/runtime; Domicile is an experimental patched-Chromium desktop; QtWayland/KWayland are native Qt/KDE libraries, not drop-in dashboard services.

