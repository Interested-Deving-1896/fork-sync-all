# Priority-Tier and Capacity-Governor Contracts

## Ownership

This is a validation and evidence layer, not another scheduler or resource
authority. It reuses:

- `config/workflow-priority-tiers.yml` for workflow-name classification;
- `scripts/forge-capacity-manager.py` and `config/forge-capacity.yml`
  for runner-capacity normalization and admission;
- `scripts/queue-manager.sh` for queue deduplication and stale-run handling;
- `scripts/quota-reserve.sh` for provider API quota protection;
- the existing dispatcher for child workflow dispatch;
- the Global Authorization Gate (#1011) for consequential authorization.

## Two defaults, two paths

The defaults are intentionally not merged:

- Workflow-name classification reads `default_tier: 3` from
  `config/workflow-priority-tiers.yml`. This is the queue/quota classification
  path for names not explicitly listed.
- `dispatch-and-wait.sh` defaults `DISPATCH_PRIORITY` to `2`. This is the
  child-dispatch capacity-admission path when the caller does not supply a
  priority.

A caller may explicitly propagate a workflow tier to dispatch priority, but
that mapping must be visible in the caller contract. The validator does not
silently rewrite either existing default.

## Contract inputs

Resource requests use contract version 1 and require:

- stable `work_id`, priority and assignment source;
- runner slot count as a positive integer;
- API quota calls as a separate optional dimension;
- trust class, side-effect mode, and explicit retry idempotency/max attempts.

Capacity observations identify platform, scope, source, observation time,
confidence, coverage, and dimension-specific measurements. Missing dimensions
remain unknown. This first implementation evaluates runner slots only; other
resource dimensions defer until a provider-neutral evidence adapter exists.

## Decisions and safety

The offline simulator emits `admit`, `defer`, `reject`, or
`require-review`, stable reason codes, evidence, a runner-placement proposal,
and an explicit authorization status. It is advisory only and performs no
provider mutation.

The contract layer is deliberately stricter than the legacy governor's
critical-only fallback: stale, unknown, or below-policy-confidence evidence
cannot auto-admit work, including critical work. Critical work can be surfaced
for review, but priority does not create capacity or authorization. API quota
requests defer until separately evidenced by the quota authority. Unknown GPU,
memory, disk, or other dimensions are not inferred from runner slots.

## Offline use

```sh
python3 scripts/priority-capacity-contracts.py classify-workflow "PR Gate"
python3 scripts/priority-capacity-contracts.py classify-workflow "unlisted workflow"
python3 scripts/priority-capacity-contracts.py dispatch-priority
python3 scripts/priority-capacity-contracts.py simulate --request request.json --observation capacity.json --authorization not-evaluated
python3 -m pytest -q tests/test_priority_capacity_contracts.py tests/test_forge_capacity_manager.py
```

The simulator API is exercised by the pytest suite with fake observations and
authorization fixtures. It does not call a forge API, dispatch a workflow,
reserve a lease, cancel a run, alter quotas, or change runner routing.

## Lifecycle and registration

The implementation is not yet registered as production-ready in the canonical
domain-engine manifest. Issue #1168 remains the authority for that manifest;
registration must wait until its authoritative path and discovery contract are
available and exact-revision CI evidence passes. Until then this capability is
implementation-pending and advisory-only.
