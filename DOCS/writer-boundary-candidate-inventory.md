# Writer-boundary candidate inventory

`scripts/audit-writer-boundaries.py` is a read-only lexical discovery tool introduced for #1352.

## Run

```sh
python3 scripts/audit-writer-boundaries.py --format json > writer-candidate-inventory.json
python3 scripts/audit-writer-boundaries.py --format text
```

The JSON report records the checked-out repository revision when Git metadata is available, the number of scanned source files, candidate path/line/rule/provider hints, and a content digest for each source file. It intentionally omits source-line excerpts so a report artifact cannot accidentally disclose a token or credential embedded on a matching line.

## Interpretation

- A finding is a review lead, not proof that a writer is reachable or performs a mutation.
- A missing finding is not proof that no writer exists.
- The report always sets `inventory_complete: false` and `authorization_conclusion: none`.
- `authorization_coverage` and `readback_verification` remain `unverified`; the scanner cannot prove either.
- The scan is not an authorization gate and must never be used to permit a write.
- The scanner does not invoke provider APIs, Git transports, workflows, or any mutating command.

The current lexical scope covers selected shell, Python, Go, JavaScript/TypeScript, YAML, JSON, TOML, INI, CFG, Dockerfile, and Makefile sources. It excludes Git metadata, virtual environments, vendored dependencies, Node modules, build outputs, distribution outputs, and Python caches. It does not build a call graph or resolve dynamic code, generated commands, aliases, indirect SDK methods, remote reusable workflows, or runtime reachability.

## Ownership

This tool supplies candidate evidence to #1352 and #1340. It does not create a parallel writer registry. Final writer descriptors and authorization-boundary coverage must be reconciled with #1011, while execution identity/plans remain with #1240 and lifecycle verification remains with #962. Provider adapters remain responsible for enforcing the verified decision at their actual mutation boundary.

## Maturity

This is the first offline discovery slice. It is not a complete inventory, a negative-bypass proof, provider-sandbox evidence, or live end-to-end verification. Findings require source/caller/target tracing and independent review before any coverage claim.
