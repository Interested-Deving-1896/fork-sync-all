# AVCARF isolated merge-tree prototype

This page describes the first local candidate-tree computation prototype for
[Agnostic Verified Conflict-Aware Reconciliation Facility (AVCARF)](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1794).

## Scope

`scripts/avcarf_merge_tree.py` accepts exact base, source, and target commit
object IDs from a non-bare local Git working tree. It rejects shallow history,
replacement refs, alternate object stores, object-format mismatches, missing
commit objects, and a base that is not the unique merge base of the two tips.

The implementation exports only objects reachable from the three pinned
commits into a temporary pack stream, imports that pack into a temporary bare
object database, and runs Git's built-in `merge-tree --write-tree` there.
A candidate tree ID is returned only when Git reports a clean merge and the
object is independently confirmed to be a tree. A conflicted merge returns
structured non-success with no candidate.

The input repository is checked for unchanged refs, detached/symbolic HEAD
identity, worktree status, and a SHA-256 digest of its local Git configuration
after the operation. The digest is compared internally and configuration values
are not emitted in the result. The temporary object database is removed when the operation
ends. No source refs are created, updated, or deleted, and no provider API is
called.

## Safety boundary

- This is a local prototype, not a production reconciler or provider adapter.
- A returned candidate is labelled `candidate_tree_computed_unqualified`.
- Conflict diagnostics are evidence only; the prototype does not resolve
  conflicts or claim a complete conflict taxonomy.
- The selected strategy is Git's built-in merge-tree behavior. Git version,
  platform, resource policy, and configuration fingerprints are not yet
  included in a signed provenance attestation.
- The prototype does not independently authenticate expected ref snapshots,
  tags, protected refs, or a qualification attestation.
- Temporary-repository unit tests do not satisfy the verified disposable-VM
  requirement and do not qualify this implementation for operational use.
- There is no provider write, branch update, PR/MR mutation, merge, dispatch,
  mirror propagation, release, deployment, credential operation, or activation.

## Local test

Run:

```sh
python -m unittest discover -s tests -p 'test_avcarf_merge_tree.py' -v
```

The tests cover a clean divergent merge, a content conflict with no candidate,
an invalid pinned base, rejection of bare repositories, and detection of local
configuration/HEAD snapshot drift. They are regression
tests only; hosted CI success is not environment qualification.

## Remaining acceptance work

1. Add adversarial tests for configuration injection, external merge drivers,
   attributes/filters, symlink and path races, interrupted cleanup, corrupted
   objects, resource limits, and SHA-256 repositories.
2. Extend conflict evidence to the full required conflict taxonomy and ensure
   no candidate is emitted for every unresolved class.
3. Add deterministic provenance and independently verifiable ref/object
   invariants, including expected-old ref snapshots.
4. Qualify on a verified disposable environment and supported Git versions.
5. Obtain independent review before any operational registration.
6. Register through #1168 and bind workflows through #1175 only after the
   preceding gates pass; #1011 remains the authorization authority.
