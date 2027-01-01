# FSA → BDFS → AIE job-intent boundary

The FSA webhook adapter may normalize a verified GitHub `workflow_job` event
into an immutable, side-effect-free job intent. The reference implementation
is `aie_job_intent.py`.

## Trust and ownership

1. The HTTP ingress must verify `X-Hub-Signature-256` with the configured
   webhook secret before invoking the normalizer. The normalizer accepts an
   explicit `signature_verified=True` assertion; it does not verify HMAC.
2. FSA owns source repository identity, workflow/job identity, immutable
   source commit and event admission.
3. Workflow labels are untrusted scheduling hints. They must never select an
   Incus project, profile, image, instance type, host path, device, or resource
   limit.
4. BDFS must resolve the requested OS/ABI/userspace/environment/namespace and
   return an immutable descriptor plus digest and verification evidence.
5. IES/AIE must validate that descriptor and independently apply the
   fail-closed disposable admission policy before any provider operation.

## Current behavior

The normalizer accepts only authenticated `workflow_job.queued` events with
complete repository, job, run-attempt and full source-commit identity. It
returns `accepted_for_target_planning`, not a runner allocation. Non-queued
actions are ignored. Invalid or unauthenticated events are rejected.

The output explicitly records `side_effects: false`, has no target descriptor,
and marks provisioning `not_requested`. No Incus connection, workflow
dispatch, queue mutation, credential lookup, or runner creation occurs.

## Required next integration

A later FSA queue adapter must bind this intent to a BDFS target-resolution
result and an AIE admission decision using the shared versioned schemas. It
must preserve idempotency across webhook redelivery, cancellation and
controller restart, and must not enqueue/provision until the target descriptor
is verified and AIE returns an authorized admission decision. Live execution
remains disabled until the operator-designated disposable Incus project,
scoped credentials, allowlists, quotas, cleanup authority and security review
are all in place.
