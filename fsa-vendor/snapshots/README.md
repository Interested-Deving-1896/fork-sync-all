# Three-way repository snapshot and comparison protocol

**Mode:** read-only. Snapshot collection and comparison must not mutate any target repository.

## Required snapshots per historically affected repository

Each target is identified by platform and immutable repository/project ID. Owner/name is retained as a time-qualified alias, not used as the sole identity.

| Snapshot | Meaning | Required reference |
|---|---|---|
| `pre_template` | Exact repository tree immediately before the first template-engine write to that repository. | Immutable commit/tree SHA, or a clearly marked reconstructed historical ref with evidence. |
| `post_first_template_run` | Exact repository tree after the last write attributable to the first template-engine run. | Immutable commit/tree SHA plus workflow/run evidence linking all writes in that run. |
| `current_live` | Repository tree observed at a declared audit cutoff. | Immutable commit/tree SHA, provider repository ID, branch/ref, and observation timestamp. |

The post-run snapshot is not necessarily the first commit in the run: the current sync implementation may create multiple per-file commits. The audit must identify the complete run boundary and select the final tree produced by that run. If run-to-commit attribution cannot be proven, mark the post-run snapshot `unknown`.

## Capture record

For each snapshot record:

- platform/host and immutable repository or project ID;
- canonical identity and observed owner/name;
- snapshot role, commit SHA, tree SHA, ref, and observation timestamp;
- source of evidence (provider API, workflow run, audit log, or Git object);
- workflow/run ID and actor where applicable;
- completeness, shallow-history, rewrite, and retrieval flags;
- digest algorithm and manifest digest;
- confidence and explicit unknown reasons.

Do not store credentials, access tokens, or private content in the manifest. Store only approved metadata and content digests unless the audit's access policy explicitly permits a secure private evidence store.

## Three-way comparison

Compute three pairwise comparisons, not just one net diff:

1. `pre_template → post_first_template_run`: identifies changes attributable to the initial template event only when supported by run evidence.
2. `post_first_template_run → current_live`: identifies subsequent evolution, including consumer edits, later template runs, upstream/mirror changes, renames, and deletions.
3. `pre_template → current_live`: shows net present-day difference and prevents a reverted path from disappearing from the historical account.

For every path, record presence/absence in all three trees, blob SHA-256 (and Git blob ID), mode/type, rename candidates, commit ancestry, and any attributable operation/run. A Git tree comparison is the structural basis; commit history and workflow evidence establish attribution.

## Path disposition

Every path receives one of:

- `preexisting_consumer_owned`
- `introduced_by_first_template_run`
- `introduced_by_later_template_run`
- `changed_by_consumer_after_template`
- `deleted_after_template`
- `renamed_or_moved`
- `shared_or_conflicted_ownership`
- `not_template_related`
- `unknown_insufficient_evidence`

A path introduced in the first run is not automatically safe to remove. A later consumer modification, local override, delegated publisher, mirror policy, legal/operational dependency, or uncertain ownership blocks automated remediation.

## Historical reconstruction rules

- Prefer provider-retained commit/tree objects and workflow-run evidence.
- Where the exact snapshot was not retained, reconstruct only if immutable Git objects and run boundaries prove the tree state; label it `reconstructed`, cite the evidence, and preserve confidence.
- Do not substitute the current default branch for a missing historical snapshot.
- Do not infer the first run from a current registry entry; registries may have changed.
- Shallow clones, force-pushes, missing commits, deleted repositories, transferred ownership, inaccessible projects, and ambiguous run boundaries are explicit gaps.
- A missing baseline is `unknown`, not an empty tree.
- If a provider has no Git commit/tree equivalent, use its immutable export/version snapshot and document the weaker semantics.

## Fleet report

The report must include all discovered candidates, including renamed, transferred, archived, deleted, protected, delegated, and unregistered historical targets. Deduplicate by immutable provider ID. Include registry source(s), historical discovery evidence, relationship classification, three snapshot references/statuses, path counts by disposition, unresolved evidence gaps, and recommended next action.

No deletion, overwrite, branch creation, PR creation in consumer repositories, template propagation, or mirror write is part of snapshot collection. Any subsequent remediation must be a separate, target-scoped, reviewed change with its own authorization.
