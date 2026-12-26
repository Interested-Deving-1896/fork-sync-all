# Accessibility, Rendering and Visual Evidence Integration

FSA reuses the existing Accessibility Workflow group as orchestrator. It consumes
specialist capabilities rather than duplicating the Rendering Engine, Visual
Capture service, Git platform connector or status-check system.

## Ownership

| Capability | Owner | Responsibility |
|---|---|---|
| Policy and orchestration | Accessibility Workflow group | Select checks, apply severity policy and aggregate results |
| Source/static checks | Accessibility engines | README structure, CODEOWNERS, alt text, links, tables and source findings |
| Rendered semantics | Accessibility engines + Rendering Engine | DOM checks on supported rendered targets |
| Presentation profiles and fixtures | Rendering Engine (#1160) | Provider/client profiles, fixtures, comparisons and compatibility findings |
| Screenshot/recording acquisition | Visual Capture (#1174) | Permissioned adapters, media lifecycle, redaction, integrity and retention |
| Provider identity | Connector (#1149) | Provider and instance identity |
| Status aggregation | Existing status-check system | Map unified findings to existing status contracts |

## Pipeline

1. Discover changed content and configured presentation targets.
2. Run source/static checks (README, CODEOWNERS, metadata, links and structure).
3. Render supported fixtures and run axe-core/pa11y only where target DOM is available.
4. Run keyboard/focus, zoom/reflow and assistive-technology checks only when runner
   capability is positively discovered; otherwise report unknown or skipped with reason.
5. Request a screenshot only for an explicitly selected checkpoint and verified,
   authorized capture backend. Bounded recording is a separate opt-in request.
6. Correlate findings with commit SHA, workflow run, target profile, fixture and test step.
7. Aggregate deterministic reports and use existing status checks. Visual diffs
   are diagnostic evidence, not substitutes for accessibility assertions.

## Evidence and safety

Findings distinguish static, rendered-DOM, visual, assistive-technology and human
observations. Automated scans do not establish complete WCAG conformance. Unknown
target or runner coverage is not a pass.

The machine-readable contract at
`config/accessibility/integration-contract.json` is read-only. Capture is disabled
by default; no hidden capture, permission bypass, public upload, unbounded recording
or silent baseline update is permitted. Live viewing requires explicit consent,
authenticated access, a visible indicator, expiry, revocation and audit events.

The existing `check-accessibility.yml` still has repository-write permissions and
a generated-artifact commit path. This first integration slice does not silently
change that legacy behavior. A separate least-privilege migration is required
before treating it as a strictly read-only audit workflow.

## Validation

Run `python3 scripts/validate-accessibility-integration.py` and
`python3 -m pytest tests/test_accessibility_integration.py -q`.

The validator checks configuration and ownership boundaries only. It does not
claim that browser, OS, device, screen-reader, screenshot or recording backends
have been tested.


The Rendering Engine (#1160) is represented as a pending consumer contract only. Its target-profile and fixture registry is not present on the current `main` lineage, so this integration does not run or claim rendered-DOM or target-render checks. Those actions remain disabled until the registry and backend are implemented and validated.

## Indigenous rights and legal-framework references

The Accessibility Workflow also validates the offline DRIPA policy-reference
catalogue at `fixtures/dripa/bc-policy-catalog.json`. DRIPA is a provincial
Indigenous-rights and reconciliation framework, **not a disability-accessibility
statute and not a WCAG conformance standard**. Its inclusion supports accurate,
accessible discovery of authoritative legal and implementation information.

The catalogue keeps the statute, provincial implementation material, the
Tŝilhqot’in National Government's attributed explanation, and later government
policy statements as distinct records. It does not infer Indigenous identity,
Nation membership, title, consent, consultation outcomes or legal compliance.
It does not replace consultation or cooperation with Indigenous Peoples or
Indigenous governing bodies, and it is not legal advice.

The statute source records its consolidation date. The December 2, 2026
announcement of intended spring 2027 repeal legislation is recorded separately
as a proposal, not as an enacted repeal. Always verify the current B.C. Laws
consolidation and legislative history before relying on the Act.

Validate locally with:

```bash
python3 scripts/dripa_policy_catalog.py fixtures/dripa/bc-policy-catalog.json
python3 -m pytest tests/test_dripa_policy_catalog.py -q
```
