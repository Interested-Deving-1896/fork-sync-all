# Vendor Layout Evidence Resolution

**Status:** implemented as a local, read-only validation utility; no live
relationship evidence is registered and no provider execution is enabled.

## Purpose

`scripts/vendor-layout-resolve.py` closes the structural gap between a
Vendor operation's `layout_binding` and the canonical FSA Layout manifest.
It validates the operation against a specific manifest version and a separate
reviewed-evidence registry.

The resolver checks:

- vendor, layout, schema, and layout-version identity;
- relationship type, operation direction, and authority compatibility;
- each requested component ID or exact repository-relative component path
  against the manifest (no glob or prefix matching);
- an exact, unique `evidence_ref` match;
- verified evidence status, reviewer identity/timestamp, relationship,
  authority, and complete component-scope coverage;
- duplicate JSON keys, duplicate YAML mapping keys, unsafe component paths,
  and unsupported YAML merge keys.

Run it locally with:

```sh
python3 scripts/vendor-layout-resolve.py operation.json \
  --layout-manifest config/fsa-layout.yml \
  --evidence-registry config/vendor-layout-evidence.json
```

A successful result proves only that the supplied files are internally
consistent. It does not authenticate the reviewer, validate an external
evidence URI, grant #1011 authorization, register a provider, prove provider
capabilities, or authorize network access or mutation.

## Evidence registry

`schema/vendor-layout-evidence.schema.json` defines the registry contract.
The checked-in `config/vendor-layout-evidence.json` is intentionally empty.
No production relationship is asserted as reviewed or verified by this PR.
Records must be added only after independent evidence review and must be
pinned to the same Layout version. Evidence must identify its relationship,
authority, complete component-ID scope, reviewer, and review timestamp.

Tests use synthetic `fixture://` evidence and a fixture-only reviewer. Those
fixtures are not production records and must never be copied into the live
registry.

## Integration boundary

The resolver is a mandatory stage in `vendor-plan.py`: every plan invocation
must supply `--layout-manifest` and `--evidence-registry`. The planner
withholds all plan output unless the resolver succeeds. Example:

```sh
python3 scripts/vendor-plan.py operation.json \
  --layout-manifest config/fsa-layout.yml \
  --evidence-registry config/vendor-layout-evidence.json
```

Both paths are explicit while the canonical Layout manifest lives on the
stacked Layout Engine branch (`feature/fsa-layout-engine`, PR #1382); this avoids
duplicating or shadowing that manifest. Until #1382 is merged, run the planner
from a worktree that contains that branch's manifest and pass its path explicitly.
The resolver reads only the supplied local files; it does not fetch branches or
access the network. CI tests successful resolution, unverified-evidence rejection,
and missing-input rejection.

The operation planner remains non-executable (`dry_run: true` and
`execution_enabled: false`). No network access, provider adapter, credential
lookup, transport, import/export, mirror, or consumer write is added here.
