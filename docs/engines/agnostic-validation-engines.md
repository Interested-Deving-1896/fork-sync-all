# FSA Agnostic Validation Engine Family

## Purpose
This family separates reusable component testing, cross-component integration
testing, and evidence-based visibility into remaining work. These are distinct
candidate engines with separate responsibilities and outputs.

| Candidate engine | Responsibility | Input | Output |
|---|---|---|---|
| Agnostic Harness Engine | Reusable, provider-neutral harness contracts, fixtures, assertions, and bounded test execution | Versioned harness manifest and disposable fixtures | Per-check results and evidence references |
| Agnostic Integration-Harness Engine | Compose component harnesses across repository boundaries and verify their pinned interfaces | Integration manifest, immutable component revisions, fixture set and local checkout paths | Ordered integration result with exact revision pins and verified checkout HEADs |
| Agnostic FSA As Harness Engine | Make FSA itself a revision-pinned harness host/consumer for its own validation contracts | FSA-as-Harness manifest embedding a generic harness | FSA-targeted validation report with verified checkout HEAD and safety declarations |
| Agnostic Outstanding-Work Engine | Normalize explicitly supplied work items, expose blockers, and report evidence-backed completion | Versioned work-item records and evidence references | Deterministic read-only outstanding-work report |

## Separation of responsibilities

1. Harness Engine tests one component or contract in isolation. Harness steps
   are declarative argument arrays, never shell-evaluated strings. Execution
   must be bounded by timeout, output limits, and an explicit workspace root.
2. Integration-Harness Engine composes the harness contracts in dependency
   order. Every external component must be pinned to an immutable revision and
   identify its local checkout with a relative `checkout` path in the component
   record. Before any harness is planned or executed, the engine resolves each
   checkout beneath the supplied root and runs read-only
   `git -C <checkout> rev-parse --verify HEAD^{commit}`. Every checkout must
   exist, be a Git worktree, and have a HEAD exactly equal to its declared SHA.
   Missing, non-Git, symlink, escaping, or mismatched checkouts fail closed.
   The engine does not fetch, clone, or check out remote components.
3. FSA As Harness Engine applies the generic harness contract to the canonical
   FSA repository. It requires an immutable `fsa_revision`, requires the
   embedded harness repository to be exactly
   `Interested-Deving-1896/fork-sync-all`, and requires the embedded component
   revision to match the FSA revision. Before planning or execution it runs
   read-only `git rev-parse --verify HEAD^{commit}` in the supplied root and
   fails closed unless the actual local checkout HEAD exactly matches the
   manifest SHA. It reuses the generic runner rather than creating another
   executor, workflow dispatcher, registry, or policy authority. Plan-only is
   the default; explicit execution is for trusted local validation code only.
4. Outstanding-Work Engine reports only supplied, attributable work records.
   It must not infer completion from absence of failures, auto-close issues,
   dispatch workflows, alter priorities, or bypass authorization gates.

## Initial implementation

`scripts/agnostic_outstanding_work.py` implements the read-only inventory
contract. It validates unique IDs and supported states, preserves blockers and
evidence references, and downgrades a claimed completion when evidence is
missing or blockers remain. It does not query GitHub/GitLab or mutate provider
state. Its tests are in `tests/test_agnostic_outstanding_work.py`.

`scripts/agnostic_harness.py` implements a declarative argv runner. It accepts
only `python3` and `pytest` executables, rejects shell-evaluated command
strings, requires a 40-character immutable component commit SHA, confines the
workspace under an explicit root, caps each step timeout at 300 seconds, and
truncates reported output. Plan-only is the default; `--execute` is an explicit
opt-in for trusted manifests. It performs no provider reads/writes or workflow
dispatch. Its tests are in `tests/test_agnostic_harness.py`.

`scripts/agnostic_integration_harness.py` composes local harness manifests in
declared dependency order, verifies each harness component pin against the
integration manifest, and verifies every component checkout HEAD against its
declared immutable SHA. The report includes the verified SHA per harness.
It does not fetch or check out components; callers must provide already-present
trusted fixtures. Plan-only is the default; `--execute` is explicit. Its tests
cover matching and mismatching HEADs, missing/non-Git checkouts, manifest pin
consistency, and dependency order in
`tests/test_agnostic_integration_harness.py`.

`scripts/agnostic_fsa_as_harness.py` validates an FSA-specific wrapper
manifest, pins the target to the canonical FSA repository and exact commit SHA,
verifies the current local Git checkout HEAD against that SHA, then delegates
execution to `agnostic_harness.py`. It reports plan/execute status, the
verified checkout SHA, and explicit no-provider-read/write, no-dispatch,
no-registration, no-authorization-bypass, no-self-mutation, and no-network-fetch
declarations. It does not discover remote state or check out revisions. Its
tests cover matching and mismatching checkout heads, non-Git roots, plan-only,
and explicit local execution; see
`tests/test_agnostic_fsa_as_harness.py`.

All executable harnesses operate on trusted local manifests and test programs.
The allowlist and no-shell mode are not a sandbox for hostile code.

## Engine registration and governance

These are proposed candidates only. Do not add them to a canonical engine
registry, mark them operational, or make them dispatchable until FSA issue
#1168 accepts the canonical manifest and registration contract. The existing
global authorization gate #1011 remains authoritative. No record, harness
manifest, integration result, or envelope grants provider-write
authorization.

All engines default to read-only behavior. Provider reads, provider writes,
workflow dispatch, branch/PR updates, merges, publication, deployment, mirror
propagation, and privileged system operations remain independently gated.
Evidence must identify exact source revisions, test commands, result status,
and relevant run URLs or immutable artifact digests.
