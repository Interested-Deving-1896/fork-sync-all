# Penguins-Eggs identity and migration impact inventory

**Status:** planning snapshot; no provider mutation or documentation write is authorized by these files.

## Canonical identity mapping

| Immutable GitHub repository ID | Current locator | Proposed locator | Role |
|---:|---|---|---|
| 943612934 | Interested-Deving-1896/penguins-eggs | Interested-Deving-1896/penguins-eggs-legacy | Legacy All-features generation |
| 1209721977 | Interested-Deving-1896/oa-tools | Interested-Deving-1896/penguins-eggs | Next-generation backend |
| 1482823378 | Interested-Deving-1896/Penguins-Eggs-Suite | unchanged | Suite control plane |

The target slug is currently occupied by repository ID 943612934. The only collision-safe order is to rename ID 943612934 to `penguins-eggs-legacy` first, verify that the old slug is released and that all old-identity consumers still resolve, and only then consider renaming ID 1209721977 to `penguins-eggs`. Repository IDs and Git histories must remain unchanged.

## Additional Suite portfolio identities

The registry records these code sources separately from the generation backends:
- `penguins-eggs-integrations` (ID 1169663441; master)
- `eggs-gui` (ID 1167034536; master)
- `penguins-gui` (ID 1482790865; main)

It records distribution feeds as a distinct operational class, not application source:
- `penguins-eggs-repo` (ID 1087372028; main)
- `penguins-eggs-ppa` (ID 1087372355; master)

## Verified snapshot drift

The Suite source manifest pins `penguins-eggs-integrations` at `7a3a35757c9c18ddd23465b13735cf55ac8431a2`; the latest observed source head at registry preparation time was `74159a47450cfa6ba15d08c29fa5115525b08423`. This is a pin/head drift finding, not permission to advance the Suite pin. Review the source changes and update the Suite pin in a separate reviewed change if appropriate.

Other Suite code-source pins matched the observed heads recorded in the registry at preparation time. All observations are snapshots and must be refreshed immediately before any execution.

## FSA integration impact requiring follow-up

- `config/gitlab-subgroups.yml` and `config/template-consumers.yml`: classify old/new generation names and add Suite as a first-class consumer where its schema permits.
- `config/live-chain-manifest.json`: register the Suite and generation backends only after deciding the correct source/mirror chain semantics; do not add distribution feeds as source code projects.
- `registered-imports.json`: keep external upstream imports separate from first-party repository identity records.
- LTS rebase workflow/script: bind to immutable legacy repository ID 943612934 and verify branch model before rename; never let the old literal slug silently retarget to the next-generation repository.
- Documentation sync workflows/scripts: retarget only after the sender/receiver PR-based workflow is active and validated. Current direct-push paths are not safe to dispatch as part of this plan.
- GitLab project paths, webhooks, deploy keys, Actions secrets, branch protections, rulesets, packages, releases, badges, clone URLs, submodules, forks, issue/PR references, and external consumers need fresh provider-side inventory before either rename.
- External upstream identities such as `pieroproietti/penguins-eggs` and `pieroproietti/oa-tools`, npm package identity `penguins-eggs`, and CLI command `eggs` are not internal GitHub repository slugs. Do not globally replace them.

## Ordered gates

1. Refresh immutable IDs, current locators, default branches and full source heads.
2. Resolve Suite source-pin drift and complete license/submodule/dependency provenance review.
3. Complete FSA/GitLab/workflow/webhook/package/consumer impact inventory, including the LTS force-push fallback and docs direct-push paths.
4. Validate both offline rename manifests and both README-only documentation manifests against the checked-out exact source revisions.
5. Obtain independent review and a separate exact-scope authorization for the first provider-side rename.
6. Rename only repository ID 943612934; verify ID, locator, branch tips, protections, workflows, clone redirects and downstream integrations.
7. Reconcile all consumers and repeat preflight for repository ID 1209721977; obtain a separate authorization before its rename.
8. Re-run identity alignment and full pipeline checks. Do not enable default-backend selection or release/deployment automation merely because slugs changed.

## Explicit non-actions

This PR must not rename repositories, alter Suite source pins, rewrite README files, mutate GitLab, propagate mirrors, force-push branches, publish packages, create releases, dispatch workflows, or modify credentials.
