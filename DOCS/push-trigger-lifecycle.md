# Agnostic Push-Trigger lifecycle — offline foundation

Tracking issue: #1550. The requested **Agnostic Push-Trigger**, **Agnostic Push-Triggering**, and **Agnostic Push-Triggered** names describe three lifecycle responsibilities. This implementation keeps them as coordinated sub-capabilities, not independent dispatchers or authorization authorities.

## Lifecycle responsibilities

1. **Definition and evaluation** reuse `scripts/workflow_trigger.py` and its revision-pinned snapshot contract. Push branch/tag/path conditions are evaluated only from supplied evidence. The evaluator's conservative unsupported/incomplete states remain authoritative.
2. **Initiation planning** is implemented by `build_initiation_plan`. It distinguishes a Git ref update, native push-event delivery, and workflow dispatch. It emits a deterministic plan digest but does not perform any of these operations.
3. **Triggered-event handling** is implemented by `normalize_push_event` and `classify_push_batch`. It validates provider/repository/ref/before-SHA/after-SHA/delivery identity, actor/timestamp and provenance. Duplicate detection is batch-local; ordering remains unverified.

## Event evidence and trigger evaluation

The event envelope preserves provider-native delivery identity and exact before/after object IDs. SHA-1 and SHA-256 object IDs are accepted, but each before/after pair must use the same object-ID length. Event identities, provenance evidence digests, and supplied initiation input digests are required to be SHA-256. Branch and tag refs are checked for common invalid Git ref syntax as well as their fully qualified namespace, and branches and tags remain distinct. A zero object ID denotes a ref creation/deletion boundary. Changed paths are optional: absent path evidence remains unavailable and must not be interpreted as an empty path set.

`as_trigger_event` projects a normalized push event into the existing #1550 evaluator's input shape. It does not choose a workflow or infer a dispatch target.

## Ownership

- #1550 owns trigger-source semantics and deterministic condition evaluation.
- #1549 is the event-envelope precedent; this push envelope is a sibling contract and does not alter PR/MR handling.
- #987 and the applicable final writer controls own Git ref mutation.
- #1136 alone owns workflow catalog, dispatch adapters and run correlation.
- #1011 is the sole authorization authority.
- #1168 owns canonical engine registration; #1175 owns workflow bindings and Full Pipeline membership; #962 owns lifecycle acceptance.

## Safety

Offline/read-only only. No webhook listener, event emitter, Git ref push, workflow dispatch, provider API call, credential/secret access, schedule/permission/settings change, merge, registry activation, workflow binding, Full Pipeline activation, or mirror propagation. Every result explicitly records non-authorization and non-execution. An initiation plan is not an authorization request or execution permit.

The envelope schema requires the normalized actor and changed-path fields (the actor may be null; changed paths may be null only when unavailable) and checks consistency between ref kind/ref namespace and path-evidence state. Duplicate detection covers only the supplied batch; it does not establish durable replay protection. Arrival order and timestamps do not prove causal ordering. Missing provenance, malformed revisions, unknown providers, invalid refs, and incomplete path evidence remain explicit or fail closed.

## Validation

Run:

```sh
python -m pytest -q tests/test_workflow_trigger.py tests/test_push_trigger_lifecycle.py
```

The test suite uses fake payloads and local deterministic logic only. Do not invoke live provider paths or manual workflow dispatch as part of validation.
