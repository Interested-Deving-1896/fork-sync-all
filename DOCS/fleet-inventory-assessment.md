# FSA fleet inventory and migration assessment

This offline evaluator is the provider-neutral assessment core for FSA #1379.
It complements (rather than replaces) the template-registry-only assessment
in PR #1374. BDFS and provider adapters remain authoritative for their own
facts; this command only evaluates supplied, revision-pinned observations.

## Input and execution

Input JSON follows `schema/fleet-inventory-assessment.schema.json`.
Every source identifies its kind, immutable revision, observation timestamp
and completeness. Resources carry typed capability states and evidence
references. A migration requirement is satisfied only by fresh
`verified` evidence from a complete source. Declared, observed or probed
states are informative but do not qualify. Unsupported evidence blocks;
contradictory verified/unsupported evidence is inconclusive.

```sh
python3 scripts/fleet-inventory-assessment.py --input inventory.json
```

The output is deterministic apart from its generated timestamp and always
reports zero external calls, credential-value reads, dispatches, runner
allocations and repository mutations. Partial pagination, inaccessible
sources, stale observations, unknown capabilities and missing evidence
remain inconclusive. The report is not authorization to migrate or execute.

## Ownership

FSA owns fleet correlation, migration policy and assessment. BDFS supplies
BDFS runtime/filesystem/kernel/boot/artifact observations; GitHub/GitLab and
runner adapters supply provider/runner observations. Reuse #1011 for
authorization, #1136 for dispatch, #1163 for runner capacity and #1248 for
evidence; this evaluator is not a second registry or execution authority.
