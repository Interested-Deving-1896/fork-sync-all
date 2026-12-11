# Branch Updater intent contract

## Purpose and ownership

This is the domain-specific input boundary for the Branch Updater capability requested in #1011. It builds on the read-only Branch Synchronization planner in #983 and the Git reference semantics proposed by #987.

It is not a second mutation planner, mutation executor, authorization service, provider registry, workflow dispatcher, or evidence journal:

- #1011 remains the sole authorization decision authority.
- #1240 owns immutable mutation plans, idempotency, execution coordination, and mutation lifecycle.
- #987 owns normalized Git reference identity and expected-old-object semantics.
- #983 owns branch synchronization policy and deterministic parent-first planning.
- #962 owns lifecycle acceptance and final reconciliation.
- #1046/#1149 own provider adapter contracts.
- #1237 owns operation identity and conclusive-proof semantics.
- #1136 owns workflow dispatch; #1175 owns workflow bindings.

## Contract

The versioned provider-neutral domain intent binds provider/instance, repository, fully qualified source/target branch refs, exact source object ID, observed/expected target object ID, revision-pinned snapshot, observation timestamp, and completeness/ancestry/protection evidence.

The current contract is conservative and same-repository only. A provider merge-update intent is valid only when the target is behind the source, the source has commits the target lacks, the target has no commits the source lacks, inventory/comparison/ref evidence is complete, and the target is positively known to be unprotected. Identical refs produce a no-op. Diverged, unrelated, source-behind, or unknown ancestry can only produce manual review.

## Validator

Run the offline validator with --input intent.json. It rejects unknown fields, missing evidence, target-SHA drift, unsupported providers/refs/operations, protected or unknown target protection, and inconsistent ancestry counts.

## Hard boundary

A successful validation means only plan_input_only. The validator does not create a #1240 immutable mutation plan, authenticate a #1011 decision, inspect live provider state, check replay/nonce storage, call Git or provider APIs, dispatch workflows, or update refs. It always reports execution_permitted=false and provider_io_performed=false.

The schema intentionally has no force, rebase, delete, prune, PR-merge, credential, token, permission, or approval field. Those operation classes remain outside this contract and require separate policy/plan treatment under their existing owners.

This is an offline contract foundation only. It does not prove final writer-boundary enforcement, complete writer coverage, provider conformance, independent post-write readback, or production readiness. No live branch updates are enabled.
