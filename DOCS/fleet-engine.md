# Fleet Engine

The Fleet Engine is Fork-Sync-All's provider-neutral portfolio control plane. It
reconciles repository identity and evidence, evaluates policy, plans work across
domain engines, and verifies that intended postconditions were reached.

It does **not** replace or absorb README, template synchronization, fork/sync,
mirror, import, project-creation, CI, build, release, Production-Ready, or
Verification engines. Those remain domain capabilities. Provider adapters
handle forge-specific transport; the Fleet Engine coordinates them through a
common contract.

## Current delivery state

The checked-in contract is deliberately configured as `audit-only`. The
repository inventory is empty until Phase 1 reconciliation has deterministic
source mappings and tests. This is intentional: an incomplete inventory must
not be mistaken for a complete or authorized target list.

| Phase | Scope | Gate |
|---|---|---|
| 0 — contract | Identity, evidence, source semantics, dispositions, ownership and deny-by-default policy | Schema and policy tests pass |
| 1 — inventory | Read-only reconciliation of declared registries and dynamic targets | Every record is resolved or explicitly unresolved with evidence |
| 2 — planning | Deterministic per-repository plans and operation capability decisions | No implicit write permission; stable dry-run output |
| 3 — controlled execution | Provider adapters, approvals, bounded retries, idempotency and recovery | Explicitly authorized plan plus pre/postcondition verification |
| 4 — fleet operations | Scheduled drift detection, dashboards, alerts and lifecycle management | Provenance and audit history retained |

## Source registry semantics

The initial source map is in `config/fleet-engine.json`. Each source has a
narrow meaning and an explicit set of facts it may establish. A source may
provide evidence for one dimension without deciding another.

| Source | Establishes | Does not establish |
|---|---|---|
| `config/template-consumers.yml` | Template membership and template sync tier/profile | README ownership or general write authority |
| `registered-imports.json` | Upstream URL, import platform and declared target name | Destination namespace when not explicitly present |
| `config/live-chain-manifest.json` | Mirror-chain membership and README audit policy | Permission to write mirror contents |
| `config/readme-subsystem.json` | Profile project roles and artifact ownership/direction | General fleet write permission |
| `config/gitlab-subgroups.yml` | GitLab subgroup placement; unlisted repositories fall back to `ops` | README ownership, lifecycle or write permission |
| Runtime workflow discovery | Dynamic targets observed in workflow configuration/execution | Static completeness or authorization without resolution |
| `config/project-engines.json` | Project-specific domain profiles and specialized audit capabilities | Repository identity, fleet disposition or write authority |

The five concepts below must remain separate:

1. **Identity** — provider, namespace, project and default branch.
2. **Placement** — where a project resides on a forge, including GitLab subgroup
   fallback. Placement is not ownership.
3. **Provenance and role** — import origin, fork/mirror relationship, template
   membership and generated-consumer role.
4. **Content ownership** — who owns README content, template-managed files and
   other generated artifacts.
5. **Operation authority** — the specific actions permitted for this project.

An import's `target_name` is not sufficient to infer its destination namespace.
An unlisted GitLab project may be placed in `ops`, but that fallback must not
be interpreted as content ownership. A dynamic workflow target must retain
its discovery source and be marked unresolved until verified.


### Project-domain engine integration

`config/project-engines.json` is a domain-profile source consumed by the Fleet Engine's inventory and planning phases. It supplies project-specific audit capabilities and known unknowns for each registered project. The Fleet Engine remains authoritative for identity reconciliation, disposition, evidence conflict handling and operation policy. A project profile cannot grant write authority, override protected/unresolved dispositions, or cause a build/test command to execute. The eight initial profiles remain audit-only until read-only discovery produces repository evidence and a separately reviewed plan.

## Dispositions and policy

Each repository receives one explicit disposition:

- `managed` — eligible for operations that are separately authorized.
- `protected` — writes are denied.
- `delegated` — another named publisher/owner controls the operation.
- `external` / `upstream-owned` — preserve upstream ownership.
- `disabled`, `archived`, `opt-out` — do not schedule normal work.
- `exception` — follow a documented, scoped exception.
- `unresolved` — identity, ownership or policy evidence is incomplete.

Unknown facts default to `unresolved`; unknown operations are denied. Conflicts
must be recorded, not silently resolved by source precedence. Registry
membership is evidence of a relationship, never a grant of write access.
Protected, delegated, external, upstream-owned, disabled, archived, opt-out,
exception and unresolved records are non-writable unless a narrowly scoped
policy explicitly defines otherwise.

For the README profile chain, the dedicated profile subsystem remains the
content owner: Fork-Sync-All owns reusable engines, the Interested-Deving-1896
profile repository is the content source, and OSP/OOC profile repositories are
generated consumers. No generic fleet operation may become a competing README
writer.

## Execution and verification boundary

A plan must record the target identity, operation, owning subsystem, evidence,
policy decision, dependencies, expected preconditions and postconditions, and
approval requirement. Execution must be idempotent, bounded by rate/concurrency
budgets, cancellable, resumable, and safe under concurrent repository changes.

A dispatch accepted by a provider is not proof of completion. Verification must
inspect the resulting commit, pull request, artifact, workflow result or other
operation-specific postcondition at the intended repository and ref. Partial
failure must remain visible and recoverable; never convert an unknown result
into success.

- **Production-Ready Engine:** evaluates whether a component/workflow meets its
  release-readiness criteria.
- **Verification Engine:** checks evidence and actual postconditions.
- **Fleet Engine:** chooses and coordinates work under portfolio policy, then
  consumes verification results.

The Fleet Engine must use the existing status/dashboard surfaces rather than
creating a competing dashboard.

## Safety constraints for the initial implementation

- Phase 0 and Phase 1 are read-only.
- No bulk README rewrite, forced template overwrite, protected-mirror write,
  or broad workflow dispatch is implied by this contract.
- A mutation requires resolved identity and ownership, explicit operation
  permission, a reviewable plan, required approval, and pre/postcondition
  checks.
- Fleet-wide or destructive actions require separate approval.
- Preserve human-owned README sections and existing downstream mirror write
  restrictions.
- Inventory completeness must be reported with unresolved counts and source
  coverage; do not present partial registries as a complete repository fleet.

## Validation

The contract is stored in `config/fleet-engine.json` and described by
`schema/fleet-engine.schema.json`. Tests assert the deny-by-default policy,
the separation of registry dimensions, and the absence of pre-authorized
repository entries. Phase 1 will add deterministic reconciliation and fixture
coverage before any operational target is considered.
