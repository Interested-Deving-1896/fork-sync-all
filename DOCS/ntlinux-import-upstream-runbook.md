# NTLinux repository import and upstream synchronization runbook

## Goal

Create `Interested-Deving-1896/ntlinux` as an independently initialized GitHub repository seeded from the complete history of the existing `Interested-Deving-1896/reactos` repository.

The existing `reactos` repository must remain untouched. NTLinux must not be created as a second GitHub fork of `reactos/reactos`: the account already has a ReactOS fork, and GitHub fork-network rules can prevent a second fork in the same account. The import must create a normal, independent repository and preserve Git history.

## Source and authority

There are two distinct source relationships:

1. **Historical seed:** `https://github.com/Interested-Deving-1896/reactos`
   - This is the source used for the one-time mirror import.
   - Preserve its commit graph, branches and tags where GitHub permits them to be pushed.
   - Do not rename, delete, rewrite or otherwise mutate this source repository.
2. **Project upstream:** `https://github.com/reactos/reactos`
   - This is the upstream project NTLinux tracks for future ReactOS changes.
   - After the import, configure an explicit `upstream` remote and an upstream reconciliation workflow.
   - Upstream changes must be reviewed and proposed to NTLinux through a branch/pull request. Do not force-push upstream state over NTLinux development.

The historical seed and the future upstream are intentionally not the same thing. Do not configure the registered-import mirror to continuously overwrite NTLinux from the historical seed: that would create a second, competing authority and can conflict with independent NTLinux development.

## FSA import workflow

Use the existing **Import Repository** workflow in `Interested-Deving-1896/fork-sync-all`:

| Input | Value |
|---|---|
| `repo_url` | `https://github.com/Interested-Deving-1896/reactos` |
| `repo_name` | `ntlinux` |
| `mirror_to_osp_ooc` | `false` |
| `ongoing_sync` | `false` |

The importer creates the target repository when absent, performs a mirror clone, and pushes the mirrored refs. The initial import should be run once, then verified before any NTLinux-specific commits are added.

Do not enable the importer's `ongoing_sync` option for this seed source. Ongoing synchronization from the old personal fork is not the intended long-term upstream policy.

## Post-import verification

Before declaring the repository initialized:

- Confirm `Interested-Deving-1896/ntlinux` exists and is an independent repository, not a GitHub fork-network child.
- Compare the imported default branch and source default branch commit IDs.
- Compare branch and tag inventories; record any refs GitHub refused to accept.
- Confirm the imported commit history is reachable and the existing `reactos` repository is unchanged.
- Preserve upstream license, copyright, NOTICE, contribution and legal-policy files.
- Record the source repository URL, import timestamp, source default branch, imported commit, and any excluded refs in an auditable provenance document.

## Explicit upstream synchronization

After import verification, establish `https://github.com/reactos/reactos` as the `upstream` remote in the NTLinux automation:

- Fetch upstream branches and tags on a schedule and on manual dispatch.
- Detect divergence from NTLinux's corresponding branch.
- Create a uniquely named reconciliation branch and open a pull request into NTLinux.
- Keep conflict resolution and integration review visible; never force-push over NTLinux development branches.
- Record upstream commit range, merge base, CI status and conflict outcome in the PR.
- Make the default branch and sync policy configurable rather than assuming branch names never change.
- Avoid automatically merging upstream changes until NTLinux's build and regression checks are established.

FSA should own orchestration, provenance, CI observation and reconciliation reporting. NTLinux remains the canonical repository for NTLinux-specific development.

## Mirror-chain policy

Keep the first import canonical in `Interested-Deving-1896`. Do not publish to OSP/OOC/GitLab until the repository exists, provenance is verified, and the project is ready for mirror-chain onboarding. Mirrors must remain downstream of the canonical NTLinux repository.

## Completion gates

The repository-creation task is complete only when the target exists, the history/ref comparison has been recorded, the original source remains unchanged, and the explicit `reactos/reactos` upstream reconciliation mechanism is installed and validated. A successful workflow dispatch alone is not proof of completion.
