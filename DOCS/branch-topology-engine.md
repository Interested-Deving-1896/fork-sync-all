# Branch Topology Engine

## Current implementation

The read-only analyzer is present at `scripts/branch-topology.py` on the current default branch. It normalizes provider observations into a snapshot, infers PR stack edges only from unique repository/ref matches, and emits JSON/Markdown with explicit incomplete, unknown, and blocked outcomes. The analyzer is advisory only: it does not update branches, merge PRs, post comments, dispatch workflows, or perform repairs.

## Evidence rules

- Preserve repository metadata, pagination, comparison, and ref uncertainty as incomplete or unknown evidence.
- A unique matching base repository/ref may infer a stack edge; ambiguous matches block ordering.
- Stale base SHAs, dependency cycles, missing refs, and inconsistent comparison SHAs are surfaced as findings.
- Unknown ref existence is not treated as proof that a ref exists.
- Cross-repository/fork comparisons remain incomplete until a fork-aware adapter is implemented.
- A topological order is an observation aid, never an execution or repair plan.

## Validation

This change restages offline unit coverage against the implementation already on the current default branch. Tests cover linear stacks, stale bases, diverged comparisons, unrelated PRs, ambiguous parents, cycles, incomplete snapshots, metadata/pagination/comparison failures, missing and unknown refs, cross-repository uncertainty, inconsistent comparison SHAs, and deterministic output.

The current implementation continues pagination until an empty page so a later-page API failure is preserved. No live discovery, workflow dispatch, branch update, or downstream write is required for the unit tests.

## Next integration gates

1. Require exact-head CI for the test-only restaging.
2. Add a provider-neutral report contract to the lifecycle/dashboard integration without creating a second lifecycle status authority.
3. Add fork-aware comparison and reliable ref-existence evidence as separate adapters with fixture tests.
4. Keep all repair operations in a separately authorized updater using the default-branch scope and expected-head compare-and-swap safeguards.
