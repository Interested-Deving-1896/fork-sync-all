# FSA Agnostic Validation Engine Family

## Purpose

This family separates reusable component testing, cross-component integration
testing, and evidence-based visibility into remaining work. These are three
candidate engines with separate responsibilities and outputs.

| Candidate engine | Responsibility | Input | Output |
|---|---|---|---|
| Agnostic Harness Engine (AHE-Harness) | Reusable, provider-neutral harness contracts, fixtures, assertions, and bounded test execution | Versioned harness manifest and disposable fixtures | Per-check results and evidence references |
| Agnostic Integration-Harness Engine (AIE-Harness) | Compose component harnesses across repository boundaries and verify their pinned interfaces | Integration manifest, immutable component revisions, fixture set | Ordered integration result with exact revision pins |
| Agnostic Outstanding-Work Engine (AOWE) | Normalize explicitly supplied work items, expose blockers, and report evidence-backed completion | Versioned work-item records and evidence references | Deterministic read-only outstanding-work report |

These names are intentionally distinct from the existing Agnostic HandOff Engine
(AHE), which plans artifact handoffs. The Harness Engine should use a distinct
identifier such as `agnostic-harness` to avoid acronym collision.

## Separation of responsibilities

1. Harness Engine tests one component or contract in isolation. Harness steps
   are declarative argument arrays, never shell-evaluated strings. Execution
   must be bounded by timeout, output limits, and an explicit workspace root.
2. Integration-Harness Engine composes the harness contracts in dependency
   order. Every external component must be pinned to an immutable revision;
   mutable branch names are not acceptable evidence of a reproducible run.
3. Outstanding-Work Engine reports only supplied, attributable work records.
   It must not infer completion from absence of failures, auto-close issues,
   dispatch workflows, alter priorities, or bypass authorization gates.

## Initial implementation slice

`scripts/agnostic_outstanding_work.py` implements the read-only inventory
contract. It validates unique IDs and supported states, preserves blockers and
evidence references, and downgrades a claimed completion when evidence is
missing or blockers remain. It does not query GitHub/GitLab or mutate provider
state. Its tests are in `tests/test_agnostic_outstanding_work.py`.

`scripts/agnostic_harness.py` implements a declarative argv runner. It accepts
only `python3` and `pytest` executables, rejects shell-evaluated command strings,
requires a 40-character immutable component commit SHA, confines the workspace
under an explicit root, caps each step timeout at 300 seconds, and truncates
reported output. Plan-only is the default; `--execute` is an explicit opt-in for
trusted manifests. It performs no provider reads/writes or workflow dispatch.
Its tests are in `tests/test_agnostic_harness.py`.

`scripts/agnostic_integration_harness.py` composes local harness manifests in
declared dependency order, verifies each harness component pin against the
integration manifest, and emits per-harness evidence with exact commit SHAs.
It does not fetch or check out components; callers must provide already-present
trusted fixtures. Plan-only is the default; `--execute` is explicit. Its tests
are in `tests/test_agnostic_integration_harness.py`.

These are executable local validation slices, not registered or operational
provider engines. Manifests and test programs are trusted inputs; the runner's
allowlist and no-shell mode are not a sandbox for hostile code.

## Engine registration and governance

These are proposed candidates only. Do not add them to a canonical engine
registry, mark them operational, or make them dispatchable until FSA issue
#1168 accepts the canonical manifest and registration contract. The existing
global authorization gate #1011 remains authoritative. No record, harness
manifest, integration result, or envelope field grants provider-write
authorization.

All three engines default to read-only behavior. Provider reads, provider
writes, workflow dispatch, branch/PR updates, merges, publication, deployment,
mirror propagation, and privileged system operations remain independently
gated. Evidence must identify exact source revisions, test commands, result
status, and relevant run URLs or immutable artifact digests.
