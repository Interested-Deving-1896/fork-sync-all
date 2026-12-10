# FSA Agnostic HandOff Engine

## Purpose and ownership

FSA orchestrates cross-repository and cross-provider handoff plans. UAAPI owns the canonical versioned envelope; FSA consumes it and coordinates eligible producer/consumer adapters. Provider transport remains behind existing GitHub/GitLab API adapters.

## Canonical schema pin

UAAPI schema revision: `f65b1fa817ed1caf7f11d2d39d697bc16f626b8d`; schema blob SHA-1: `169b61162e462c17b7e38dd52462bb395c0d775b`. This is a proposed revision on UAAPI's open draft PR, not a released or merged dependency. Do not consume an unpinned `main` copy.

## Implemented safe slice

`python3 scripts/agnostic_handoff_plan.py --envelope handoff.json --allowed-recipient BDFS/quarantine` emits a deterministic plan, evidence summary, and idempotency key. It is strictly dry-run: it does not call a provider, write a branch, dispatch a workflow, transfer an artifact, or mutate a repository.

The planner enforces an exact destination allowlist, validates the envelope identity/version and artifact digest/size metadata, rejects denied authorization, and marks FSA Global Authorization Gate #1011 as `not_resolved`. An envelope's `approved` field is not trusted as a substitute for the live #1011 resolver.

## Authorization and action boundaries

Every mutation must independently pass #1011 with the precise operation scope. Branch Updater, PR/MR, Issue, workflow, repository-creation, deployment, publication, merge, and delete operations remain separate authorized actions. A handoff plan never grants those permissions. Default behavior is deny-by-default and dry-run.

## Remaining work

Connect the planner to the actual #1011 resolver and FSA engine registry; add authenticated producer/consumer adapters; bind provider transport through gh-api.sh/gl-api.sh; implement bounded transfer, replay protection, durable lifecycle/evidence records, and disposable cross-provider integration tests. No operational provider execution is claimed by this slice.
