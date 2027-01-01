# Agnostic Current Disposition Engine

**Engine ID:** `agnostic-current-disposition-engine`  
**Initial lifecycle:** `pending`  
**Safety class:** `read_only`  
**Contract:** `1.0.0`

## Purpose

Provide one provider-neutral, evidence-backed answer to: **what is the current disposition of this exact subject, based on the latest complete evidence available?**

Subjects may include repositories, branches, commits, pull requests, merge requests, workflows, builds, registrations, imports, mirror-chain links, and integration checkpoints. Provider adapters collect and normalize evidence; this engine evaluates only supplied snapshots.

## Disposition model

- `current`: every configured required dimension has fresh, exact-revision, affirmative evidence.
- `fail`: at least one required dimension has an authoritative failure.
- `blocked`: at least one required dimension is explicitly blocked.
- `stale`: the snapshot or required evidence is outside its freshness window or future-dated.
- `pending`: required work is actively pending.
- `unknown`: evidence is missing, malformed, unsupported, contradictory, or not bound to the exact subject revision.

The evaluator uses conservative precedence: fail, blocked, stale, pending, unknown, then current. Missing evidence is never interpreted as success.

## Dimensions

The first contract supports lifecycle, validation, review, policy, and synchronization as independent dimensions. Authorization is deliberately outside this evaluator: it is reported as `not_evaluated` and remains owned by #1011. Consumers choose the dimensions required for their subject type. A dimension record must include a status, exact subject revision, its own timezone-aware observation timestamp, and evidence references. Each dimension is freshness-checked independently. A successful status without evidence is downgraded to unknown.

## Boundary and composition

This engine is a read-only reconciler, not a provider collector, reviewer, policy authority, authorization authority, merge engine, branch updater, or workflow dispatcher. In particular:

- `current` does not mean `ready_to_merge`.
- `authorization` is reported as `not_evaluated` by this evaluator; #1011 remains authoritative.
- It never performs mutations or claims provider state changed.
- Agnostic Ready-to-Merge composes this engine with review, policy, exact-head check, mergeability, and authorization evidence.
- Mirror parity, registration, integration, and workflow engines may consume the same normalized disposition contract without duplicating provider semantics.

## Implementation status

The first implementation is an offline deterministic evaluator with negative tests for missing evidence, revision mismatch, stale/future timestamps, invalid statuses, duplicate dimensions, and evidence-free passes. Provider collectors, canonical #1168 registration, #1175 workflow binding, live audit scheduling, and report publication are not claimed by this initial implementation.
