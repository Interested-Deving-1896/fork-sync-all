# FSA Repository-Wide Consumer Audit v2.1

## Purpose and status

`scripts/fsa_mode_consumer_audit.py` supplements the initial scoped inventory in
`scripts/fsa_mode_consumer_inventory.py`. It recursively scans eligible readable
text files in the repository, without network access or execution, for operating
mode, node role, dispatch, API-contract and authorization/enforcement signals.
It also records local/external reusable workflow references, GitLab include
files, shell source expressions and likely generated files.

The output status is deliberately
`repository_wide_source_scan_not_proof_of_completeness`. A text scan is not a
runtime call graph and must not be used alone to approve migration or enforcement.

## Usage

```sh
python3 scripts/fsa_mode_consumer_audit.py --root .
python3 scripts/fsa_mode_consumer_audit.py --root . --output /tmp/fsa-consumer-audit.json
python3 -m unittest discover -s tests -p 'test_fsa_mode_consumer_audit.py' -v
```

## Interpretation and exclusion accounting

Each matching line records its path, line number, signal categories, a bounded
excerpt and whether a dynamic expression appears. Workflow and shell reference
lists are separate to support manual graph construction.

The report explicitly lists:
- `unreadable_or_non_utf8_files` — paths that could not be read or decoded.
- `oversized_files_excluded` — files above the configured byte limit.
- `symlink_paths_excluded` — symlinked files/directories; targets are never followed.
- `excluded_directories` and `maximum_file_bytes` — the scanner's configured bounds.

These lists make known omissions visible; they do not make the inventory complete.
A hit is evidence of a possible consumer, not proof that the code executes. A
missing hit is not proof that no consumer exists. Resolve computed references,
external workflows, GitLab remote/project/component includes, generated files,
dynamic imports and provider-side behavior manually.

## Initial safety finding requiring reconciliation

The current `scripts/includes/fsa-mode.sh` implementation logs
`No GH_TOKEN — assuming autonomous mode` and returns the autonomous result
when the token is absent. It also treats an empty response from repository
lookup as evidence that no managed FSA exists, although an empty response can
also result from API failure, authorization failure, rate limiting or network
unavailability. Those paths conflate unknown evidence with autonomous
classification.

This is a high-priority audit finding, not an authorization to change the
runtime helper. Before changing it, inventory all consumers and design a
compatibility/migration path that preserves a distinct unknown/hold result.
The companion `fsa-node-identity.sh` currently falls through to
`downstream-fork` when managed-mode evidence is not established; its
operation capability predicates must be reviewed together with every caller.

## Authority reconciliation

Map every consumer to the existing owners; do not create replacements:

- #1011 — sole global authorization gate.
- #1168 — canonical engine/domain registry.
- #1175 — canonical engine-to-workflow bindings.
- #1136 — workflow dispatch authority.
- #1237 — operation identity, proof and adapter boundary.
- #1149 — provider integration boundary.
- #1306 — operating-mode policy, evidence and classification architecture.

Classification, policy eligibility, dispatch authority, authorization, enforcement
and execution outcome remain separate typed states. Unknown, stale, conflicting,
unavailable or incomplete evidence must remain unknown/hold.

## Limitations

The scan does not fetch remote workflows or includes, inspect other repositories,
interpret provider expressions fully, execute shell/Python code, resolve runtime
environment values, or inspect runner images and provider-side generated content.
Symlink targets are not followed. Oversized and unreadable files are listed but
not scanned. The report's limitations and manual reconciliation checklist are
part of the contract, not optional warnings.
