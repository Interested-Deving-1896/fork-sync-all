# Template trigger / manifest contract audit

`scripts/audit-template-trigger.py` compares literal source paths declared by
`config/template-manifest.yml` with the push path filters in
`.github/workflows/sync-template.yml`.

Run locally:

```sh
python3 scripts/audit-template-trigger.py
pytest -q tests/test_audit_template_trigger.py
```

The report is deliberately offline and read-only. It identifies literal manifest
sources that cannot activate the automatic push workflow and profiles with no
finite include list. Manifest source paths in `source:destination` mappings are
compared using the source side because changes to the destination path do not
trigger a source-repository push event.

Limitations are explicit: glob-to-glob containment is not inferred, and this
audit does not resolve consumer identities, prove that a file was written, or
establish historical provenance. A clean report is not authorization to widen
the trigger. The propagation workflow currently performs live Contents API
writes with `DRY_RUN=false`; any trigger expansion requires a separate reviewed
change and verified consumer safeguards.
