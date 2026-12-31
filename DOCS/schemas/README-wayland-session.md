# Wayland provider contract (offline v1)

This directory defines a provider-neutral data contract for the FSA Dashboard Wayland-session proposal.

## Files

- `wayland-session-v1.schema.json`: JSON Schema Draft 2020-12 for request, session and event envelopes.
- `fixtures/session-request-minimal.json`: minimal safe request fixture; clipboard, file transfer, audio and capture are disabled.
- `test_wayland_session_contract.py`: dependency-free Python smoke checks for schema/fixture structure and security invariants.

## Security semantics

- The schema is validation, not authorization. A valid request is not permission to launch a process or expose a stream.
- The broker must independently authenticate the actor, authorize the workspace and application allowlist, enforce quotas and expiry, and mint a short-lived single-session endpoint capability.
- Never place raw sockets, host paths, credentials, stream URLs or bearer tokens in these objects.
- Unknown capabilities are unavailable. Capability defaults are deny/false.
- Clipboard and file transfer remain disabled unless separately granted by an explicit policy decision.
- Session IDs and correlation IDs are opaque identifiers, not secrets.
- The provider cannot override broker policy. A provider-reported capability is intersected with the broker's allowed capability set.
- Events and audit metadata must not include keystrokes, clipboard payloads, file contents, environment secrets or raw tokens.

## State machine

`requested -> authorized -> allocating -> starting -> ready -> stopping -> stopped`

`denied` and `failed` are terminal outcomes. Disconnect/reconnect are events and do not themselves extend expiry. The broker remains authoritative for revocation and cleanup.

## Offline validation

Run the dependency-free smoke checks from the repository root:

```sh
python3 DOCS/schemas/test_wayland_session_contract.py
```

These checks assert the schema draft/envelope structure, safe fixture defaults, strict object properties, display bounds, deny-by-default capability declarations and absence of endpoint/token fields. **They are not a complete JSON Schema Draft 2020-12 validator** and do not prove that every possible instance conforms. A full standards-compliant validator should be wired into CI once the repository's supported dependency/toolchain is selected.

No provider process, socket, container, VM, package installation or network listener is started by this contract.
