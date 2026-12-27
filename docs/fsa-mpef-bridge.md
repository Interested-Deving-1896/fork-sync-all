# FSA-MPEF offline bridge

**Contract:** FSA-MPEF invocation v1.0  
**Status:** fixture-backed FSA consumer validation implemented; runtime orchestration and provider collection are not enabled.

## Boundary

FSA remains the orchestration and authorization authority. FSA-MPEF consumes inline snapshots and emits analysis reports and review-only reconciliation plans. The FSA bridge validates a handoff bundle containing exactly:

- `request`: the v1.0 FSA invocation request;
- `response`: the correlated FSA-MPEF response envelope;
- `plan`: the offline reconciliation plan.

The bridge checks the caller, operation, offline mode, all-false authorization flags, response correlation, producer identity, response safety flags, empty executable action list, approval requirement, null provider selection, source-report provenance links, and canonical SHA-256 plan digest. Every recommendation must point to an existing source report and repeat its report ID, type, and digest exactly. It fails closed on malformed or unsafe input.

## Local validation

```bash
python3 scripts/fsa_mpef_bridge.py tests/fixtures/mpef-bridge-v1.json
python3 -m pytest tests/test_fsa_mpef_bridge.py -q
```

The bridge does not invoke MPEF, access GitHub/GitLab, load credentials, dispatch workflows, write refs, propagate mirrors, select a canonical source, or apply a plan. The fixture is synthetic and does not prove live provider state or current mirror parity.

## Next gated stages

1. Add the bridge to a separately reviewed FSA runtime caller only after the offline contract is accepted.
2. Design a bounded GitLab read-only collector with explicit opt-in, credential minimization, pagination/rate-limit/freshness evidence, and no write scopes.
3. Require independent security review and a separate operation-bound authorization before any live provider access.
4. Keep all write, mirror-propagation, conflict-resolution, workflow-dispatch, release, and deployment paths outside this bridge.
