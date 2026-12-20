# Poll lifecycle, checkpoints, and deduplication

The lifecycle layer extends the Agnostic Polling Engine without starting a
scheduler or persisting state. FSA remains the canonical owner.

- `PollCheckpoint` is a serializable state contract: target ID, failure count,
  last attempt, optional lease expiry, opaque cursor, and pause flag.
- `plan_poll` returns paused, in-progress, exhausted, due, or waiting.
- A future lease prevents duplicate work; an expired lease is eligible for
  replanning. This planner does not acquire/renew leases.
- Provider cursors are opaque references only. Credentials and sensitive
  response data must never be placed in a checkpoint.
- Observation idempotency keys are SHA-256 over target ID, UTC observation
  timestamp, and normalized content digest. The key is not authorization.

Checkpoint persistence, distributed lease acquisition, scheduler execution,
provider requests, and event delivery remain separate gated responsibilities.
