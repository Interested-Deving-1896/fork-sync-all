# FSA Mirror Parity Engine pipeline integration

## Purpose

FSA-MPEF is the shared, provider-neutral mirror-parity analysis component. FSA remains the orchestration and authorization authority. The integration uses one immutable MPEF source pin and one reusable validation workflow so the Full Chain Flush and release pipelines cannot drift into separate contract implementations.

## Current integration

The reusable workflow `.github/workflows/mirror-parity-contract.yml` is called by:

- **Full Chain Flush:** after mirror/reconciliation stages and before documentation publication and deployment.
- **OTA Release:** after the PR lifecycle guard and before SBOM generation and OTA delivery.
- **Release:** before release artifact creation and GitHub Release publication.

The reusable workflow checks out the calling FSA repository, runs a regression test for the pipeline wiring, downloads MPEF from an immutable commit SHA, runs its unit/schema/invocation-contract tests, and compares its deterministic offline fixture.

The MPEF source pin is:

`Interested-Deving-1896/FSA-Mirror-Parity-Engine-Framework@4643960da05855836cdd20abfc48263916c9aca6bf56b1f86bf49a43192d2607`

Updating this pin requires a reviewed source change and corresponding regression evidence.

## Important limitation: contract gate is not live parity

The current MPEF implementation consumes captured JSON evidence. It does not contact GitHub or GitLab, enumerate live repositories, fetch credentials, or establish the current state of any mirror. Therefore the reusable workflow is explicitly a **contract-validation gate**, not a live mirror-parity verdict. Its successful result means the pinned engine and FSA invocation/report contracts pass their offline tests; it must never be interpreted as proof that live mirrors are equal.

A genuine live parity gate remains blocked on the separately reviewed, bounded, read-only collector and FSA report-consumption integration. That work must establish endpoint/project allowlists, pagination completeness, rate limits/timeouts, redaction, evidence freshness, exact source/ref binding, report provenance, and cross-platform authorization handling. Missing, stale, incomplete, malformed, divergent, or mismatched evidence must block readiness once live report consumption is implemented.

## Ordering and safety

- Full Chain Flush runs the contract gate after the mirror chain and post-reconciliation stage, before publication/deployment jobs.
- OTA Release runs the contract gate before the SBOM and delivery jobs.
- The generic Release workflow runs the contract gate before creating a release artifact or publishing a GitHub Release.
- The reusable workflow has `contents: read` permission only and receives no secrets.
- The gate does not invoke adapter scripts or workflows, contact providers, dispatch workflows, update refs, mutate settings, write repositories, resolve conflicts, merge, release, or deploy.
- FSA #1011 remains authoritative. Passing an offline parity analysis or contract test is never an authorization decision.

## Validation

Run the FSA wiring regression:

```sh
python3 -m unittest discover -s tests -p 'test_mpef_pipeline_wiring.py' -v
```

The reusable workflow also runs the pinned MPEF repository's complete unit/schema/invocation suite and its deterministic equal-parity fixture. These checks do not replace independent review or live-collector qualification.
