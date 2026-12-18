# Agnostic Environment Engine

**Status:** offline-first implementation; pending independent review; unregistered and unbound.

## Purpose and ownership

The Agnostic Environment Engine models execution environments independently of Git providers, runner implementations, compute hosts, workflows, and agents. A provider identifies where a service or resource is exposed; an environment identifies the execution context and its capabilities.

This implementation consumes supplied, revision-pinned snapshots. It has no provider adapter, network client, credential access, runner client, scheduler, provisioning logic, or writer.

- FSA #1011 remains the sole global authorization gate. An eligible compatibility result or ready lifecycle state never authorizes execution.
- FSA #1168 remains the sole engine registry. This engine is not registered.
- FSA #1175 owns workflow bindings. This engine is not bound to workflows.
- #905 owns provider-neutral credential and runner adapters.
- #1171 owns AI harness and per-agent execution profiles.
- #1192 owns bootstrap/runtime/component/hardware capability foundations.
- #1199 owns BDFS vendor/userspace/environment materialization.
- #1573 owns compute/recompute lifecycle and execution.
- Existing workflow dispatch/execution engines retain dispatch and execution.

## Identity and evidence

Identity is derived from normalized provider kind, hostname, stable provider ID, object kind, stable provider object ID, execution class, and explicit scope. Display names, mutable labels, runner labels, and hostnames are excluded. Provider IDs and source references must be stable identifiers supplied by an adapter; this offline implementation does not discover them.

Supported providers: GitHub, GitLab, other. Supported execution classes: hosted runner, self-hosted runner, container, VM, bare metal, remote execution, other.

Each observation binds schema version, normalized identity, timezone-aware timestamp, source kind/reference/revision, explicit coverage and gaps, and capabilities with evidence class, source reference, and timestamp. Evidence classes remain distinct: declared, observed, verified, inferred. Inferred evidence cannot satisfy mandatory compatibility. Synthetic fixtures use source kind synthetic_fixture and are not live observations.

Secret-bearing field names are rejected recursively. Credentials, tokens, passwords, authorization headers, and private keys must never be supplied.

## Compatibility and lifecycle

Requirements are deterministic exact-value or numeric-minimum predicates. Outcomes include eligible, ineligible, unknown, partial, and stale. Missing evidence, inferred-only evidence, incomplete coverage, stale or future timestamps, malformed identity, and unsupported types fail closed.

Results bind the exact environment identity and evidence digest and explicitly set execution_authorized, dispatch_permitted, and writer_invoked to false. Compatibility is not a scheduling instruction and cannot enqueue work, select a runner, dispatch a workflow, or mutate a provider.

Lifecycle states are unknown, discovered, validating, ready, degraded, blocked, draining, offline, and retired. A ready transition requires a fresh, complete observation containing independently verified capability evidence; otherwise the state remains validating. Readiness is scoped to the supplied snapshot and freshness policy, not a guarantee of future availability, job success, security posture, or authorization.

## Drift

Drift compares two observations for the same normalized environment identity and reports added, removed, or changed capabilities. It does not repair, reconcile, configure, or provision the environment.

## Offline use

Run scripts/agnostic_environment_engine.py with --observation pointing to a fixture. Add --requirements with a version-1 requirements JSON document to evaluate compatibility. The implementation uses only the Python standard library; tests are in tests/test_agnostic_environment_engine.py.

## Non-goals and rollout gates

No live provider probes, authentication, secret access, runner registration/configuration, package installation, container/VM creation/deletion, host configuration, compute provisioning, scheduling, queue manipulation, workflow dispatch, pipeline/job execution, merge, release, deployment, or mirror write is included.

The engine remains pending/unregistered until the canonical #1168 manifest path/schema and registration criteria are established. No #1175 workflow binding is included. Any provider adapter, live probe, writer, scheduling, provisioning, activation, or other mutation requires a new scoped #1011 authorization at the actual operation boundary. PR creation remains withheld until default-branch PR-event handling is independently established as safe and independent review is available.


## Evidence-bound outputs

Every normalized observation carries a verifier version, an explicit evidence-reference set, exact source revision, and SHA-256 evidence digest. Each capability reference must resolve to the observation's evidence-reference set; capability timestamps cannot postdate the containing snapshot. Compatibility and drift reports retain the verifier version and observation digests. Lifecycle results include the environment identity and evidence digest whenever an observation is supplied, so readiness decisions remain auditable and revision-bound.


## Meaning of verified evidence

The offline core does not independently probe a provider, runner, host, or device and does not cryptographically attest capability claims. The verified evidence class is a provenance-bearing assertion supplied by an upstream verifier/adapter; this implementation checks that the assertion is explicit, referenced, revision-bound, and fresh. Synthetic fixtures are test data only. A future read-only adapter must define the actual verification method and trust source before any live observation can be called verified.
