# Startup and Shutdown Failure Analysis Engines

## Architecture

FSA exposes two independently testable, read-only analyzers over one shared
Failure Lifecycle Contract:

- **Startup Failure Analysis Engine** (scripts/startup_failure_analysis.py)
  classifies failures that prevent a workflow, pipeline, job, runner, service,
  or supported runtime from starting.
- **Shutdown Failure Analysis Engine** (scripts/shutdown_failure_analysis.py)
  classifies stop, cancellation, termination, drain, teardown, and finalization
  failures.
- **Shared contract and primitives** (schemas/failure-lifecycle.schema.json,
  scripts/failure_lifecycle.py) validate normalized observations and produce
  common evidence-bearing reports.

The shared contract is a data contract, not a third engine or control-plane
authority. Both analyzers preserve provider-native status and identifiers.

## Input contract

Each observation is versioned (1.0.0) and carries a stable failure ID,
operation ID, lifecycle boundary, stage, exact subject identity, provider,
native status/code, normalized signal, offset-aware timestamps, freshness,
completeness, collector provenance, and evidence references.

The core intentionally accepts evidence references rather than raw log
excerpts. This avoids copying potentially sensitive diagnostic payloads into
reports. Collectors must apply the existing shared redaction boundary before
persisting or transferring diagnostic material; this analyzer does not claim
to verify that redaction.

## Classification

Startup signals:
- initialization_failed
- dependency_unavailable
- configuration_invalid
- dispatch_rejected
- runner_unavailable

Shutdown signals:
- stop_timeout
- cancel_failed
- cleanup_failed
- resource_drain_failed
- termination_unconfirmed

execution_started, termination_confirmed, and cleanup_verified are progress
observations, not failures. A cancellation request is not proof of termination;
termination is not proof of cleanup.

Stale, partial, unknown, invalid, or inaccessible evidence remains
inconclusive. A missing failure signal is not proof of health. Correlation
identities are preserved, but temporal association is never reported as
causation.

## Use

    python3 scripts/startup_failure_analysis.py observations.json
    python3 scripts/shutdown_failure_analysis.py observations.json
    python3 scripts/failure_lifecycle.py observations.json --boundary startup

Input is a JSON array of normalized observations. Reports are deterministic
JSON on stdout unless --output is supplied. Exit status is 0 for a completed
analysis, 1 when evidence is inconclusive, and 2 for invalid or unreadable input.

## Ownership and safety

- #1015/#1163 own runner lifecycle and capacity observations.
- #1208 owns system/engine evidence and recorded lifecycle evidence semantics.
- #1237 owns operation identity, proof/evidence semantics, and adapter contracts.
- #1248 owns operation evidence, blockers, and completion reconciliation.
- #1168 owns the canonical engine registry; #1175 owns workflow bindings.
- #1136 owns workflow discovery/dispatch; #1011 remains the sole mutation
  authorization authority; #962 owns FSA self-operation lifecycle.

The analyzers do not call provider APIs, dispatch workflows, restart, retry,
cancel, terminate, clean up, delete resources, roll back, or mutate hosts.
They do not inspect BDFS/KPort hosts directly. Runtime-specific facts must be
produced by their owning subsystem and passed through a versioned adapter.

No operational registry entry or workflow binding is claimed by this change.
