# Demonstration & Distinction Engine

Issue: [#1317](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1317)

## Current implementation slice

The initial offline assessor validates supplied demonstration records against an
immutable source commit, declared environment/procedure, expected and observed
outputs, evidence references/digests, and explicit limitations. It reports
observation matches, mismatches, or inconclusive records.

It keeps four dimensions separate: declared intent, implementation state,
observed behavior, and independently verified outcome. Matching observations
never establish independent verification. A caller-supplied `verification:
"verified"` value is retained only as an untrusted claim and is ignored.

## Boundaries

- This assessor does not execute procedures, run benchmarks, create fixtures,
  retrieve artifacts, or access providers.
- It does not replace existing test runners, artifact stores, capability
  contracts, the #1248 evidence model, or #1318 regression profiles.
- Evidence references are checked for presence only; digest authenticity,
  artifact retrieval, provenance, freshness, and verifier trust require
  downstream conformance integration.
- No input field can establish trusted verification; a separately trusted
  verifier integration is required.
- No mutation, dispatch, merge, deployment, credentials, or authorization.
- #1168 remains the canonical engine registration authority.

## Run

```sh
python3 scripts/demonstration_engine.py demonstration.json --output report.json
pytest -q tests/test_demonstration_engine.py
```
