# Git platform presentation compatibility

FSA's existing Rendering Engine remains the owner of Markdown/content analysis,
preview and accessibility checks. This registry describes the provider, content
surface and client against which an observation was made. It is not a second
Git-hosting connector: provider identity and API capabilities belong to the
Agnostic Git Platform Connector Engine (#1149).

## Evidence model

- unknown: no reproducible observation is recorded; this is the default.
- verified: behavior was reproduced for the exact target and version.
- partially-verified: only a subset of features or environments was tested.
- unsupported: a feature was tested and shown not to work for that target.
- stale: prior evidence no longer describes the tested version/environment.

A static fixture proves only that the fixture exists and can be supplied to a
test. It does not prove how a hosted renderer or native mobile app displays it.
Browser/device observations should record provider instance, surface, client,
app/browser version, OS, viewport/device, fixture revision, date, and evidence
location. Never promote a target from unknown based on parser support, a
user-agent guess, or a test against a different client.

## Registry and fixtures

- config/rendering/presentation-targets.json contains versioned target profiles.
- config/rendering/presentation-target.schema.json defines the JSON Schema.
- config/rendering/fixtures.json is the shared fixture inventory.
- scripts/validate-rendering-profiles.py checks structure and fixture references.
  It intentionally does not claim visual compatibility.

Run locally:

    python3 scripts/validate-rendering-profiles.py
    bash scripts/tests/test-check-readme-render-mobile.sh
    bash scripts/check-readme-render.sh README.md

## Existing mobile heuristics

The legacy README checker remains in place. Its mobile rules are static-analysis
heuristics, not verified claims about every GitHub Android release or WebKit
version. Assertions about parser crashes, memory pressure, CSP allowlists, image
extension case sensitivity, and table scrolling require versioned reproduction.
Do not convert these warnings into hard errors solely because a pattern matched.
Do not expand an image-host allowlist as a substitute for checking redirects,
response content type, asset availability, and the actual client policy.

## Safe rollout

The initial delivery is registry, fixture inventory, and structural validation.
No README content, repository settings, badges, mirror configuration, or
production rendering behavior is changed. Browser screenshot automation and
physical/emulated Android/iOS coverage are follow-on work and must record their
actual tested environments. Any content remediation remains reviewable and
subject to existing README ownership and Global Authorization Gate.
