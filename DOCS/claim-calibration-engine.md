# Claim Calibration Engine

The deterministic, read-only evaluator is implemented in `scripts/claim_calibration.py`. It consumes structured claims and revision/scope-bearing evidence; it does not rewrite reports, update lifecycle state, approve operations, or replace domain verifiers.

## Input model

Each claim supplies `claim_id`, exact `text`, `scope`, `kind`, and (for lifecycle claims) `asserted_state`. Evidence supplies `evidence_id`, matching `scope`, `state`, `verification=verified`, `fresh=true`, and `coverage`, plus source identity, exact source revision, observation timestamp, verifier identity, and policy version.

Supported findings are `supported`, `overstated`, `understated`, and `inconclusive`. Missing, stale, unverified, cross-scope, or partial evidence cannot establish a complete claim. Negative/absence claims require complete coverage. Non-success states such as `blocked`, `failed`, `stale`, `inaccessible`, `unsupported`, and `unknown` require exact evidence matches. `mergeable` is explicitly treated as an earlier state than `merged`; integration is not treated as proof of merge, and merge is not treated as proof of release or deployment. Unsupported claim kinds remain inconclusive rather than triggering generic natural-language guesses.

The evaluator deliberately uses structured claim kinds and lifecycle vocabulary rather than trying to infer every assertion from arbitrary prose. It preserves the exact supplied claim text and evidence IDs and emits suggested review findings only.

## Connected evidence producer

The existing `.github/workflows/xnulinux-evidence-gate.yml` is the first producer binding. On its existing explicitly requested collection path, `scripts/xnulinux/collect-github-evidence.py` emits:
- One structured completion claim per required GitHub check-run, scoped to the exact repository and full commit SHA.
- One verification claim for the KPort source-bundle artifact, scoped to its exact workflow run.
- Evidence IDs, provider source IDs, exact source revisions, completion timestamps, check-app/verifier identity, artifact/profile digests, and versioned policy identifiers.
- A freshness decision based on the source completion timestamp and a 24-hour maximum age. Missing, malformed, or timezone-less timestamps fail collection. Future and older-than-24-hour timestamps are marked `fresh=false` and therefore produce inconclusive calibration findings.

The evidence-gate job passes only the bounded claims/evidence JSON to this repository's reusable `.github/workflows/claim-calibration.yml` workflow. The job-output payload is capped at 900 KiB, below the evaluator's 1 MiB input limit. The reusable workflow remains read-only, uses `contents: read`, has no provider API or secret access, and retains its report artifact for seven days.

This binding does not make the evidence gate run automatically as part of the Full Pipeline, does not dispatch either workflow, and does not establish canonical registry or operational acceptance. The collector's existing authenticated GitHub GET reads remain its only provider access. It does not prove kernel compilation, boot, runtime qualification, merge, release, or deployment beyond the exact checks and artifact provenance it actually validates.

## Existing ownership

This extends the read-only evidence/proof foundation in `scripts/vendor_evidence.py` and the ownership described by #1237, #1255, and #1290. It does not create a new evidence store or reporting system. Registry and workflow binding acceptance remain subject to #1168 and #1175.

Run:

```sh
python3 -m pytest -q tests/test_claim_calibration.py
python3 -m unittest discover -s tests -p 'test_xnulinux_*.py' -v
```


## Canonical registration and workflow-binding status

The #1314 engine and `reporting.claim-calibration` capability are declared in the existing `config/domain-engine-manifest.json` on the candidate branch. The engine record points to `scripts/claim_calibration.py` and records two real but **partial** workflow bindings:

- `.github/workflows/xnulinux-evidence-gate.yml` is the existing producer/caller. Its explicitly requested collection path prepares bounded structured evidence and invokes the reusable evaluator.
- `.github/workflows/claim-calibration.yml` is the reusable read-only evaluator. It accepts `workflow_call`, runs the evaluator, and retains a seven-day report artifact. Its separately defined `workflow_dispatch` input is not authorization to dispatch it.

Both the engine and capability remain `pending`; neither binding is marked operational. The PR-event path validates offline contracts while the authenticated collection/calibration jobs are skipped. A real producer-to-calibrator report artifact, independent #1168 registry acceptance, #1175 binding acceptance, independent review, and any disposable-VM qualification remain outstanding. No Full Pipeline membership or production activation is claimed.
