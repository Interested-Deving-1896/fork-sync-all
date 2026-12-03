# Fleet migration registry assessment (read-only)

The first implementation slice for FSA issue #1315 is a registry-derived
inventory, not a live fleet scan or propagation engine.

## Run

```bash
python3 scripts/fleet_migration_assessment.py --source-revision "$(git rev-parse HEAD)"
python3 scripts/fleet_migration_assessment.py --output /tmp/fsa-fleet-assessment.json
```

The command reuses `scripts/validate-template-config.py` as the canonical
validator and reads only:

- `config/template-consumers.yml` (consumer identities, tiers, profiles and
  allowlisted non-secret overrides);
- `config/template-manifest.yml` (profile definitions).

## Interpretation

Managed, enabled consumers are `assessment_pending`; this does **not** mean
they are eligible or reachable. Protected and delegated entries retain those
ownership states. Disabled entries are excluded. Invalid registry/profile data
fails closed and produces no report.

Every target-level field remains `not_checked` or `not_assessed`. The report
does not contact GitHub/GitLab, inspect branches, inspect credentials, enumerate
workflow paths, or compare consumer revisions. The report's assessment state is
therefore always `partial`, even when the local registries validate.

The output is revision-pinned to the supplied source revision, records its
observation time and coverage limits, and deliberately projects only
allowlisted metadata. Unknown consumer fields are warnings from the canonical
validator and are not copied into the report, preventing accidental secret
value disclosure.

## Next slices

1. Add provider-neutral, read-only repository metadata adapters with pagination
   and permission-state evidence.
2. Compare target revisions and local customizations against the pinned
   template/profile plan.
3. Inventory workflow execution paths and credential *references/metadata*
   only; never retrieve secret values.
4. Bind the resulting per-target evidence to the existing operation/evidence
   model, #1011 authorization boundary and #1285 fan-out plans.
5. Add branch/PR preparation only after a separate, explicit authorization.

No consumer writes, workflow dispatches, credential changes, merges, deletion,
or cleanup are part of this implementation.
