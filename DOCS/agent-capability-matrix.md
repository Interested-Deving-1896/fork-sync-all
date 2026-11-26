# AI agent capability and engine-fit matrix

This is an evaluation layer, not a new agent runtime or authorization source.
It consumes three explicit inputs:

- `config/agent-capability-profiles.json`: declared product/provider type and
  advertised capability tags. These are claims to test, not measured results.
- An engine manifest supplied with `--engines`: stable engine IDs and labels.
- `config/agent-engine-evaluations.json`: explicit outcomes with evidence.

## Generate a matrix

```sh
python3 scripts/agent-capability-matrix.py \
  --profiles config/agent-capability-profiles.json \
  --engines /path/to/engine-manifest.json \
  --evaluations config/agent-engine-evaluations.json
```

The engine manifest is JSON with `schema_version: 1` and an `engines` array.
Every engine automatically receives one row per profile. Missing evaluations
are always `pending`; capability tags never imply suitability.

Statuses: `pending`, `not-applicable`, `unsupported`, `documented-only`,
`tested`, `passed`, `failed`, and `stale`. Tested/passed/failed/stale
records require an evidence reference. Keep correctness, task completion,
tool success, regressions, latency, and cost as separate metrics in evidence
rather than collapsing them into an opaque score.

## Current integration boundary

FSA's existing `config/fleet-engine.json` is a repository/source inventory,
not a complete catalogue of domain engines. The README subsystem has a
single-writer publication contract, and the infrastructure dashboard is not
an agent-evaluation dashboard. This implementation therefore accepts an
explicit engine manifest; it does not claim automatic discovery or dashboard
publication is already wired.

Next, designate a canonical domain-engine manifest with stable IDs and
ownership, then have engine discovery export it. README/Docs can publish a
generated view, and the existing dashboard can consume the same JSON artifact
through its supported integration. Neither becomes a competing source of truth
or README writer.

Live model calls, external tool access, repository mutations, and production
workflow dispatches are out of scope for this deterministic builder. They need
separate opt-in policy, budget limits, isolated fixtures, redaction, and
explicit authorization.
