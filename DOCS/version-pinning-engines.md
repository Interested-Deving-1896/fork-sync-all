# FSA Version Pinning Engines

FSA provides two complementary engines over one canonical pin-set contract.

- **Pinned Version Engine (PVE)** creates reviewable proposals from an explicitly supplied immutable Git commit. It does not resolve mutable tags itself, write directly into the canonical baseline, or approve its own proposals.
- **Version Pinned Engine (VPE)** validates the pin set and audits GitHub Actions workflow references. It can run in `audit`, `warn`, or `strict` mode.

## Initial support boundary

The first adapter supports `uses:` references in GitHub Actions workflow YAML, including action and reusable-workflow references. A matching approved pin must use the exact workflow/action target and a full 40-character Git commit SHA.

No package-manager ecosystem, transitive package dependency graph, OCI image, arbitrary Git source, release artifact, or deployment pin is claimed supported by this initial adapter. Those require separate adapters and conformance tests.

## Canonical files

- `config/version-pins.json` — canonical baseline; starts empty and in audit mode.
- `schema/version-pins.schema.json` — JSON Schema Draft 2020-12 contract.
- `scripts/version-pin-engine.py` — proposal authoring and verification CLI.

An approved pin includes approval metadata. A proposed pin is never used as an enforcement baseline. The validator enforces the contract's required fields, supported field sets, value types, identifier/version/reason bounds, full commit SHA format, unique IDs/targets, and approval metadata for approved pins. Workflow analysis uses PyYAML's safe node composer (pinned in the audit workflow) rather than constructing arbitrary YAML objects. CI additionally audits workflow references. The schema is provided for external JSON Schema tooling and contract consumers.

## Propose a pin

Supply a full commit SHA obtained from a trusted upstream review/resolution process:

```bash
python3 scripts/version-pin-engine.py propose \
  --uses actions/checkout \
  --version v4 \
  --commit 0123456789abcdef0123456789abcdef01234567 \
  --reason "Pin to the reviewed upstream commit" \
  --actor "your-github-login" \
  --output proposals/actions-checkout.json
```

The example SHA is illustrative and must not be used as a real upstream pin. The command writes a separate proposal file and does not mutate `config/version-pins.json`. A maintainer must independently verify the commit and approve a canonical change through normal review. Do not copy a proposal into the canonical file without review.

## Verify workflow references

```bash
python3 scripts/version-pin-engine.py validate
python3 scripts/version-pin-engine.py verify --mode audit
python3 scripts/version-pin-engine.py verify --mode strict
python3 -m unittest discover -s tests -p 'test_version_pin_engine.py' -v
```

- `audit`: emits machine-readable findings and never blocks.
- `warn`: emits findings and returns success.
- `strict`: exits non-zero for missing, mutable, or drifting action references.

Strict mode is opt-in until approved pins cover the workflows intended to be protected. The CI workflow currently runs audit mode; it does not claim enforcement. The workflow scanner parses YAML structure, including nested mappings/sequences, quoted scalar values, comments, and aliases. It rejects malformed YAML, duplicate mapping keys, recursive aliases, and non-scalar `uses` values. It reports source line/column for each discovered reference. It does not evaluate GitHub expressions, resolve dynamically generated workflow sources, or follow indirect references; those require explicit future adapter coverage.

## Safety properties and limitations

- The verifier performs no network resolution, workflow execution, or credential access. CI installs the pinned PyYAML parser dependency; the verifier itself does not install packages.
- No canonical pin is changed by the proposal command or verifier.
- Full commit SHAs are required for approved action pins.
- A proposal is not approval evidence; the PR review is the authorization boundary.
- The verifier checks textual workflow references against the approved baseline. It does not prove what a remote action repository served at build time; the runner must fetch the exact SHA and build provenance must bind to the consumed source.
- The current audit result is advisory because the canonical baseline is intentionally empty. Add verified pins incrementally before enabling strict enforcement for protected workflows.
