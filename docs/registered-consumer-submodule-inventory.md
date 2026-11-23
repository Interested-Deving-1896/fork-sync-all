# Registered consumer submodule and directory inventory

The scripts/audit-registered-consumers.py tool extends the local inventory with
a read-only scan of GitHub repositories listed in config/template-consumers.yml.

## Run locally

Install PyYAML and provide a GitHub token with read-only repository contents
access for private repositories in the registry:

    python3 -m pip install PyYAML
    export GITHUB_TOKEN=...
    python3 scripts/audit-registered-consumers.py \
      --registry config/template-consumers.yml \
      --json-out inventory.json \
      --markdown-out inventory.md

Unqualified repository names resolve under Interested-Deving-1896.
Explicit owner/repository entries preserve their owner. Disabled entries
remain visible in the report but are not queried. The scanner reads each
repository's actual default branch, records the branch commit and tree SHA,
then inventories mode-160000 gitlinks and the .gitmodules blob.

## Evidence and status

Each successful record includes the default branch, immutable HEAD commit SHA,
tree SHA, gitlink paths and target commit SHAs, and .gitmodules presence and
content. not_found_or_inaccessible intentionally does not claim a repository
is absent: GitHub can return 404 for resources the token cannot access.
forbidden_or_rate_limited, unavailable, api_error, and partial remain separate
outcomes. A truncated tree is not accepted as complete evidence.

The JSON report includes coverage counts and preserves registry metadata such
as tier, profile, disabled, and delegated_to. Registry membership is discovery
metadata only; it does not establish ownership, provenance, or authorization.

## Safety

The scanner uses GitHub GET requests only. It never clones repositories,
initializes or fetches submodules, executes source content, changes directories,
updates pins, or writes to any scanned repository. The workflow has
contents: read permissions and runs weekly plus on relevant changes.
It uploads JSON and Markdown evidence as a workflow artifact.


## Tracked directory evidence

The remote scan also derives directory paths from the immutable recursive Git
tree returned for each repository's default-branch commit. It records tracked
entry, blob, and gitlink counts per directory and applies coarse path-only
classifications such as documentation, tests, configuration, generated/cache
candidate, vendored/imported candidate, and source candidate.

These labels are **heuristics only**. They do not inspect or execute file
contents and do not establish ownership, provenance, license, source identity,
or whether a directory is safe to synchronize. Ownership remains
`unassigned`, provenance remains `unknown`, and unclassified paths remain
visible. Content-level and manifest reconciliation is a later review phase.


## Remote manifest reconciliation

When a consumer's immutable recursive tree contains
`config/subtree-manifest.yml`, the scanner fetches that blob through the
GitHub Git Data API (GET only) and compares its declared submodule paths with
`.gitmodules` paths and mode-160000 gitlink paths. Enabled umbrella children
are evaluated under the declared umbrella prefix. Declared subtree prefixes
are checked against tracked directory paths.

The JSON record preserves the manifest blob SHA, parse/fetch errors, declared
counts, and explicit path-level findings. Divergence is a warning; inaccessible
or malformed manifest evidence remains partial. Absence of the manifest is
reported as absence, not as a clean reconciliation. URL/name similarity is
not treated as proof of source identity, and subtree paths are not content-
or history-verified. This stage produces evidence only: it does not repair,
initialize, fetch, move, pin, execute, or write anything.
