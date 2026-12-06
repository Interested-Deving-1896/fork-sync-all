# Agnostic Test Suite Engine

## Status

Initial offline implementation slice. It inventories declared suites and conservative path-based candidates, builds deterministic non-executing plans, normalizes supplied result fixtures, and validates exact-revision evidence. It is not a test runner and does not execute repository content.

## Ownership

- #1168 remains the sole canonical engine registry.
- #1175 owns engine-to-workflow bindings and operator workflow management.
- #1136 owns provider-neutral workflow dispatch.
- #1011 is the sole authorization authority.
- #962 owns end-to-end lifecycle orchestration.
- #1208 owns broader regression evaluation; #1287 owns coverage analysis.
- #1158 owns fixture generation/catalogue.
- #1318 and #1248/#1250 own shared regression/evidence and capability contracts.

This implementation intentionally does not create a runner, scheduler, dispatcher, fixture store, results database, evidence journal, or dashboard.

## Manifest

A repository may declare suites in .fsa-test-suites.json:

    {
      "schema_version": 1,
      "suites": [{
        "id": "unit.python",
        "owner": "core",
        "path": "tests",
        "framework": "pytest",
        "invocation": {"executable": "python", "arguments": ["-m", "pytest"]},
        "side_effect_class": "isolated",
        "target_matrix": ["linux/amd64"],
        "prerequisites": [],
        "timeout_seconds": 300
      }]
    }

The invocation is descriptive data only. Discovery and planning never execute it. A declaration is not proof that the command is safe, available, or currently valid. side_effect_class must be reviewed by the owning component; mutating and unknown suites are blocked from the initial plan.

## Discovery

Run discover with a root path and immutable 40- or 64-character hexadecimal commit ID to read manifests and report conservative path candidates. Mutable branch/tag names are rejected. Candidates are explicitly inferred and are not eligible for selection as authoritative suites. The inventory always reports partial coverage because path heuristics cannot prove completeness, nested build configuration relationships, workflow reachability, or suite side effects. Symlinks and common generated/dependency directories are not traversed.

## Planning

Run plan with an inventory and immutable 40- or 64-character hexadecimal head commit ID, optionally an immutable base commit ID and repeated suite IDs. Mutable refs such as `main` are rejected. The output contains a deterministic selection and SHA-256 plan digest. Missing owner/invocation/side-effect declarations, disabled suites, unknown IDs, and mutating/unknown side effects are blocked. Planning does not launch commands.

## Result normalization and evidence

The normalize operation accepts a supplied result fixture and preserves the native status. Unknown provider statuses remain unknown; skipped, flaky, cancelled, partial, stale, unavailable, and other non-passed states are never promoted to success.

The validate-evidence operation requires exact revision, SHA-256 plan and suite binding; a consistent native/normalized passed status; identified runner, environment and target; a positive attempt; timezone-aware ISO-8601 start/end timestamps in chronological order; SHA-256 artifact digests; verified provenance; and verified redaction. Missing or unknown execution context is not promoted to valid evidence. This is a structural data-quality check only: it does not independently authenticate provider claims, authorize execution, or decide product/release readiness.

## Safety boundary

- No imports of discovered test modules, shell-outs, subprocesses, command invocation, workflow dispatch, provider API calls, credentials, or live writes.
- No hosted or local test execution is performed by this tool.
- Treat manifests, result files, logs, and artifact metadata as untrusted input.
- A plan never authorizes execution. Any future runner integration must delegate to the existing runner/workflow owner and pass through #1011/#962/#1136 controls.
- Exact head SHA and plan digest mismatches fail closed.
- This first slice does not claim full repository suite coverage or operational registration.

## Validation

The focused unit tests in tests/test_agnostic_test_suite_engine.py are authored as offline contract tests. They have not been executed as part of this implementation phase. Hosted CI and repository-controlled test execution remain separately authorized operations.
