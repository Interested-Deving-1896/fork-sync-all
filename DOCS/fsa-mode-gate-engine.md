# FSA-Mode Gate Engine

## Status

Initial offline evaluator for issue #1299. This is not yet registered as an operational engine and is not yet wired into production workflows. It consumes caller-supplied evidence; it does not discover identity or collect provider observations.

## Purpose

The FSA-Mode Gate Engine evaluates whether a requested capability is compatible with a verified FSA node role, execution mode and versioned policy. It returns `allow`, `deny` or `hold`, with reason codes and digests binding the result to the operation and policy.

Mode classification is not authorization. The Global Authorization Gate (#1011) remains the sole mutation authorization authority. For mutating capabilities, this evaluator requires a verified, exact-operation authorization decision from that authority.

## Independent dimensions

- Node role: `source`, `managed_consumer`, `mirror`, `downstream_fork`, `autonomous_repository`.
- Execution mode: `audit`, `plan`, `offline_rehearsal`, `live_operation`.
- Capability: `read_only`, `local_execution`, `provider_read`, `repository_write`, `workflow_dispatch`, `ref_mutation`, `mirror_propagation`, `release`, `deployment`.

The role and execution mode are deliberately separate. A canonical source role does not imply live-operation permission.

## Request contract

The JSON request has `schema_version: 1` and three sections:

- `operation`: immutable operation ID, exact repository, capability, and optional target ref.
- `context`: repository identity, node role and execution mode, each with `value`, `trust` and `source`; mutating operations additionally require an authorization object from #1011.
- `policy`: versioned, provenance-bearing `rules` mapping execution mode to capability decisions and `role_rules` mapping node role to capability decisions. Both the execution-mode rule and node-role rule must explicitly allow a capability; a missing rule denies.

All context dimensions and the policy must be marked `verified`. Unknown, missing, conflicting, stale or unverified values hold. A missing mode or role rule denies. Policy can constrain a request but cannot override #1011.

For mutation authorization, the authorization object must identify authority `global-authorization-gate`, be verified, state `allow`, and match operation ID, repository, capability and target ref exactly. A denial from #1011 is never overridden.

## Usage

```sh
python3 scripts/fsa_mode_gate.py request.json
cat request.json | python3 scripts/fsa_mode_gate.py
```

Exit code 0 means the evaluator returned `allow`; non-zero means `deny` or `hold`. The tool performs no network access or writes.

## Deliberate limitations / next integration steps

- Does not infer source/mirror/autonomous identity from environment variables or token presence.
- Does not validate the authenticity or freshness of supplied provider observations; a future adapter must supply independently verified provenance and freshness evidence.
- Does not collect GitHub/GitLab data, dispatch workflows, or mutate repositories.
- Does not replace `fsa_is_managed()` or `fsa_node_detect()`; compatibility migration requires call-site inventory and parity tests.
- Does not register itself in #1168 or create bindings in #1175.
- The initial policy is supplied as input; authoritative policy ownership and storage must be reconciled before workflow integration.

## Tests

Run:

```sh
python3 -m unittest tests.test_fsa_mode_gate -v
```

The fixtures cover verified read-only decisions, unknown/untrusted context, repository scope mismatch, missing and mismatched authorization, authorization denial, policy provenance and digest changes.
