# Global Authorization Gate and Writer-Boundary Coverage

The Global Authorization Gate tracked by [#1011](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1011) remains the sole authorization decision authority. The writer-boundary coverage work tracked by [#1352](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1352) discovers mutation candidates and gathers evidence that each supported writer enforces the canonical decision at the final mutation boundary. It must not create a second gate, policy store, registry, journal, scheduler, or universal writer.

## Initial offline tool

Run from a checkout:

\`\`\`sh
python3 scripts/writer-boundary-audit.py --revision "$(git rev-parse HEAD)"
\`\`\`

The tool scans these first-party roots:

- \`.github/workflows/\`
- \`.github/actions/\`
- \`scripts/\`
- \`fsa-api/\`

It emits deterministic JSON containing the source revision, examined-file count, candidate source locations and class counts, separately recorded workflow-trigger hints, missing roots, and explicit limitations. Trigger declarations are not counted as writer candidates: a trigger is an entry point to trace, not proof of a provider mutation. It does not include source-line contents, inspect credential values, execute repository code, access the network, call providers, or perform writes.

## Interpretation

Every result is an **unreviewed candidate**, not proof of a live mutation. The scan is intentionally marked \`inventory_complete: false\` and \`coverage_status: candidate_discovery_only\`. Pattern matching can miss aliases, helper indirection, dynamic dispatch, generated code, external reusable workflows/actions, reflection, and provider SDK calls. A clean scan is not evidence that all writers were found.

A candidate must be followed through callers, wrappers, dispatch routes, reusable workflows, provider adapters, and the actual final writer. Its record must eventually be bound to an exact source revision/blob, operation identity, provider, target/scope, credential reference (never secret material), mutation class, dry-run behavior, authorization decision, and independent read-back verifier.

## Required next stages

1. Reconcile this candidate output with the source-level writer leads already recorded in #1011 and the dispatch/provider inventory in #1340.
2. Define versioned writer, decision, coverage, exception, and verification contracts by reusing existing #1011/#962/#1136/#1237/#1168/#1175 ownership.
3. Add language-aware call-graph and workflow-expression analysis; document unsupported syntax and external dependency boundaries.
4. Add negative tests proving zero writes for denied, unknown, stale, mismatched, expired, replayed, dry-run, and gate-unavailable operations.
5. Integrate the same #1011 decision at each supported final writer boundary and prove the decision cannot be bypassed through force flags, alternate helpers, inline workflow commands, schedules, or provider fallbacks.
6. Add provider-sandbox tests only after the inventory and negative tests are reviewed. Any live E2E requires a separate exact-scope, plan-digest-bound approval and independent provider read-back.

## Status vocabulary

Keep these dimensions separate:

- **discovered** — static candidate located;
- **classified** — caller, target, operation and provider understood;
- **gate-integrated** — final writer verifies the canonical #1011 decision;
- **negative-tested** — denied/bypass cases prove zero writes;
- **sandbox-tested** — disposable provider environment exercised and independently read back;
- **live-E2E-verified** — separately authorized exact-scope test completed with evidence.

CI success or a candidate count must never be promoted into a stronger status. Unknown, unreachable, dynamically generated, or unreviewed paths remain visible gaps.
