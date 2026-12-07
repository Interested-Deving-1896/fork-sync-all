# Non-destructive namespaced upstream imports

The namespaced importer is a separate path from scripts/import-repo.sh. It does
not change the legacy importer's mirror semantics.

## Contract

- The source must be an HTTPS GitHub repository and one explicit source branch.
- The target repository must already exist and must not be archived.
- The destination must be a new namespaced branch, such as
  reactos-upstream/main; the upstream source branch may retain its original
  name (ReactOS master maps to reactos-upstream/main).
- The importer snapshots every target branch and tag before pushing.
- It refuses an existing destination ref, pushes one explicit branch refspec,
  then verifies that every pre-existing ref still has the same object ID and
  that no unexpected refs appeared.
- It never pushes tags, uses --mirror, --all, --force, deletes refs, creates
  repositories, or registers ongoing sync.
- OSP/OOC mirroring and ongoing sync are incompatible with this first mode.
- The importer does not rewrite source commit history.

## Enablement and execution hold

The workflow is inert unless the repository variable
FSA_NAMESPACED_IMPORTS_ENABLED is explicitly set to true. The ReactOS workflow
is additionally constrained to the approved tuple:

- Source: Interested-Deving-1896/reactos, branch master
- Target: existing Interested-Deving-1896/ntlinux
- Destination: refs/heads/reactos-upstream/main

Do not enable or dispatch this workflow until the FSA credential/token workflow
facelift is complete and the existing SYNC_TOKEN has been validated and
corrected through GitHub repository settings. Never pass credentials as
workflow inputs. No token changes are made by this workflow.

## Size and runtime

ReactOS is a large upstream repository. The workflow allows up to 180 minutes
for clone, transfer, and verification. GitHub-hosted runner disk, network,
GitHub push limits, or upstream growth may still prevent completion. A failed
transfer must be diagnosed before retrying; do not switch to mirror or force
semantics as a workaround.

## Verification failure behavior

If the post-push snapshot detects an unexpected concurrent ref change, the
workflow fails and reports the mismatch. It deliberately does not attempt an
automatic rollback, because deleting or moving refs could compound a concurrent
change; investigate and reconcile manually before any retry.
