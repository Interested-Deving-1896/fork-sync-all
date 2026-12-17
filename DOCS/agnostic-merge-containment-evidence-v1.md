# Agnostic Merge-Containment Engine — implementation evidence v1

## Revision scope

This evidence document accompanies the initial offline implementation. It records the contract and deterministic behavior added by the feature branch; it is not a live provider audit and does not certify FSA as contained.

## Included artifacts

- `schemas/merge-containment-v1.schema.json`: versioned route, assessment, and inert-plan contracts.
- `schemas/merge-containment-report-v1.schema.json`: aggregate report contract with hard-coded disabled/inactive/no-write invariants.
- `fsa_engines/merge_containment/engine.py`: deterministic route classification, fail-closed assessment, inert planner, and aggregate reporting.
- `tests/fixtures/merge-containment/`: synthetic GitHub, GitLab, normalized workflow-AST, and adversarial fixtures.
- `tests/test_merge_containment_engine.py` and `tests/test_merge_containment_structure.py`: offline deterministic, adversarial, and normalized workflow-structure tests.
- `DOCS/agnostic-merge-containment-engine-v1.md` and `DOCS/agnostic-merge-containment-threat-model-v1.md`: operator contract and threat model.

## Validation status

The tests are designed for Python's standard-library unittest runner and require no provider credentials or network. Exact-commit Python execution and external JSON Schema validator execution remain outstanding. Draft PR exposure is blocked until the known unsafe default-branch PR-event path is safely contained. This initial contract does not yet perform full YAML AST parsing or recursive workflow/script/API call-graph discovery.

## Explicit non-claims

- No complete FSA route inventory.
- No live GitHub/GitLab setting or ruleset observation.
- No claim that native auto-merge is disabled in repository settings.
- No #1168 registration or #1175 binding.
- No provider-write capability, workflow dispatch, merge, or branch/ref mutation.
- No approval or acceptance of PR #1526.

Automatic merging remains disabled as policy. The repository-level `allow_auto_merge` capability observed in prior audit remains an unresolved configuration fact, not a setting changed by this implementation.
