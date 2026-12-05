# FSA Git Repository Ad-Hoc Hub

FSA owns the operational profile and repository fleet for Fork-Sync-All. This capability extends the existing FSA Ad-Hoc Operations Engine; it does not introduce another repository registry, mirror scheduler, provider adapter framework, or authorization authority.

## Capabilities

- Git Repo Ad-Hoc Profile: a logical FSA repository independent of its hosting provider.
- Git Repo Ad-Hoc Node/Mirror Profile: a hosted repository copy, mirror, replica, runtime checkout, deployment target, or execution node.
- Git Repo Ad-Hoc Hub: a read model relating profiles and nodes through explicit, evidence-bearing graph edges.

The shared versioned contracts are vendored under fsa-api/schema and originate in UAAPI. FSA retains fleet ownership and routes every future action through its existing Global Authorization Gate (#1011), Mutations Engine (#1240), Ad-Hoc Operations Engine (#1131), and owning writer.

## Current implementation state

The initial FSA integration exposes a read-only capability declaration at GET /api/fsa/repos/hub/capabilities. It reports inventory completeness as unknown and the activation gate as disabled. It does not claim a completed fleet inventory.

Provider discovery, full pagination, immutable provider IDs, mirror edges, deployment/runtime observations, and evidence completeness are not yet implemented. The current FSA deployment registry is not treated as proof that every repository/node has been discovered.

## Mandatory activation gate

No provider reads, repository writes, workflow dispatch, mirror synchronization, deployment, or propagation are enabled by this capability declaration. Activation remains disabled until canonical GitHub/GitLab parity, explicit counterpart identity mapping, sync direction, and FSA-API/UAAPI communication are independently verified. A UI, profile, config edit, or successful discovery cannot enable the gate.

The API remains loopback-contained. The endpoint is read-only and does not accept operation requests.
