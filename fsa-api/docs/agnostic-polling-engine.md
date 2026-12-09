# Agnostic Polling Engine (APE)

## Responsibility

FSA owns the canonical provider-neutral polling policy and evidence contract.
The engine is a planner/orchestrator boundary; provider adapters own transport
and must pass through the existing authorization, quota, and credential gates.

## Contract

- A poll target has a stable opaque ID, provider/adapter ID, resource kind,
  requested interval, and an explicit read-only capability declaration.
- A poll observation records target ID, observation time (UTC), result status,
  source/provider, schema version, and a content digest or normalized payload.
- State distinguishes never-polled, due, in-progress, succeeded, failed,
  paused, and exhausted. Failures use bounded exponential backoff.
- Polling is read-only by default. Mutations, remediation, dispatch, provisioning,
  and credential creation are not polling operations.
- Secrets are references to an existing protected store; never serialize them
  into target definitions, events, logs, or evidence.
- Consumers deduplicate by target ID + observation timestamp + digest and retain
  provenance. Adapters must set request timeouts and response-size limits.

## Initial implementation

`core/polling/engine.py` provides deterministic, side-effect-free interval,
backoff, deadline, pause, and due calculations. It performs no I/O and makes
no provider assumptions. Run its tests with:

```sh
python3 -m unittest discover -s fsa-api/tests/polling -v
```

Live schedulers and provider adapters remain separately gated. Do not enable
network polling merely by importing this module.
