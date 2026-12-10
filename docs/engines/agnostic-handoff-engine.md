# FSA Agnostic HandOff Engine

## Purpose and ownership

FSA orchestrates cross-repository and cross-provider handoff plans. UAAPI owns the canonical versioned envelope; FSA consumes it and coordinates eligible producer/consumer adapters. Provider transport remains behind existing GitHub/GitLab API adapters.

## Implemented safe slice

`python3 scripts/agnostic_handoff_plan.py --envelope handoff.json --allowed-recipient BDFS/quarantine` emits a deterministic plan, evidence summary, and idempotency key. It is strictly dry-run: it does not call a provider, write a branch, dispatch a workflow, transfer an artifact, or mutate a repository.

The planner enforces an exact destination allowlist, validates the envelope identity/version and artifact digest/size metadata, rejects denied authorization, and marks FSA Global Authorization Gate #1011 as `not_resolved`. An envelope's `approved` field is not trusted as a substitute for the live #1011 resolver.

## Authorization and action boundaries

Every mutation must independently pass #1011 with the precise operation scope. Branch Updater, PR/MR, Issue, workflow, repository-creation, deployment, publication, merge, and delete operations remain separate authorized actions. A handoff plan never grants those permissions. Default behavior is deny-by-default and dry-run.

## Remaining work

Connect the planner to the actual #1011 resolver and FSA engine registry; add authenticated producer/consumer adapters; bind provider transport through gh-api.sh/gl-api.sh; implement bounded transfer, replay protection, durable lifecycle/evidence records, and disposable cross-provider integration tests. No operational provider execution is claimed by this slice.
