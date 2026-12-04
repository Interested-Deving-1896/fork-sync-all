# Agnostic Git Platform Audit & Resolve Engine — initial read-only slice

Implements the first static inventory and remediation-planning foundation for FSA #1011. It integrates through #1149 (provider identity/capabilities), #985 (mirror topology/evidence), #1234 (credential-reference/health evidence), #1011 (authorization), and #1168 (sole engine-registration owner).

## Safety

- Reads source text only; does not import or execute repository code.
- Makes no provider requests and never reads credential values.
- Does not dispatch, invoke provider CLIs, mutate refs, change settings, or patch files.
- Reports dispatch/mutation candidates, not proven reachability.
- Always reports `complete: false` and `incomplete_static_inventory` until dynamic paths, external workflows, provider configuration, credential scopes, and writer boundaries are independently verified.
- Remediation records are proposals with unknown targets blocked; no authorization, patching, or execution is provided.

## Run

```sh
python3 scripts/agnostic-git-platform-audit.py --root . --output /tmp/fsa-platform-audit.json
```

In a Git checkout, the scanner reads tracked files only, records HEAD, and marks the revision verified only when the worktree is clean; an explicit `--revision` must match HEAD. In an exported tree, `--revision` is provenance supplied by the caller and is not independently verified. Untracked files are not included in Git-checkout scans. Tracked text files that are symlinks, missing from the worktree, unreadable, non-UTF-8, or larger than 2 MB are listed in `skipped_files` with explicit reasons. Report contract: `schemas/agnostic-git-platform-audit.schema.json`.

## Limitations and ownership

The initial scanner recognizes workflow event declarations, common static shell/Python/reusable-workflow references, dispatch-like lines, likely mutation primitives, and credential reference names. It does not establish complete control/data flow, shell expansion, generated code, remote reusable workflow contents, effective provider permissions, ruleset/environment settings, or live pipeline state. Git clean-state verification does not account for every possible Git content filter (for example, LFS smudge transformations); treat file digests as scanned working-tree bytes, not provider blob IDs. Regex hits are candidates only.

No provider adapter or registry entry is introduced. #1149 remains provider-contract owner; #985 owns mirror-chain topology; #1234 owns credential-reference evidence; #1011 owns authorization; #1168 remains the sole engine-registration authority. Registration and workflow binding stay pending until #1168/#1175 publish accepted contracts and exact-revision evidence.
