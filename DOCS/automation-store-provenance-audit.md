# Automation asset provenance audit

The provenance audit records what the available Git history can demonstrate about automation asset files. It deliberately does **not** infer authorship, ownership, upstream lineage, or FSA origin from repository presence or commit metadata.

## Run locally

From a checkout of this repository:

```sh
cat > /tmp/automation-assets.json <<'JSON'
{
  "assets": [
    {"path": ".github/workflows/ci.yml"},
    {"path": ".github/actions/example/action.yml"}
  ]
}
JSON

python3 scripts/automation-provenance-audit.py \
  --root . \
  --inventory /tmp/automation-assets.json \
  --output /tmp/automation-provenance-report.json
```

The input is an inventory JSON object with an `assets` array. Each item may contain a repository-relative `path`. Paths that are absolute, contain traversal components, contain backslashes, are duplicated, are missing, or resolve to symlinks are not scanned.

## Interpreting results

- `earliest_observed_commit` is the earliest commit available in the current clone for that path, not proof of original creation.
- `latest_observed_commit` and `available_commit_count` describe the available path history.
- `history_complete` is false for shallow clones and unavailable/missing history.
- `origin_classification` is always `unknown-or-unverified`; `origin_claimed` is always false.
- Overall coverage is partial if the clone is shallow or any asset history is incomplete.
- Exit status is 0 for complete supplied-asset history, 1 for partial coverage, and 2 for invalid input or Git/runtime errors.

A full history scan requires a complete local clone. Even then, commit author identity and the first commit visible in the clone are not sufficient to prove that an action/workflow was created by FSA rather than imported, forked, copied, or generated. Establishing those claims requires independent source/attestation evidence.

The tool is read-only with respect to the repository: it invokes Git history queries and does not change tracked files, refs, or remotes. It does not contact providers, collect secret values, execute workflows, or write to GitHub/GitLab.

## Contract

Output is validated against `schema/automation-provenance-audit.schema.json`. Reports are deterministic for the same repository snapshot and supplied inventory.
