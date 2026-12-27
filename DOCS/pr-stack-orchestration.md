# PR/MR Stack & Chain Orchestration

This contract extends the existing PR Stack & Dependency Integration ownership in
[#971](https://github.com/Interested-Deving-1896/fork-sync-all/issues/971) and is
coordinated by [#1051](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1051).
It is not a separate merge writer or authorization engine.

## Two plans, one immutable inventory

The offline planner consumes a complete normalized inventory with exact provider,
repository, PR/MR identity, source branch, target branch, source head SHA, target
base SHA, dependency declarations, and readiness evidence. It produces:

- **Sequential component plan:** deterministic topological order. Each component
  requires fresh exact-revision checks, review/CODEOWNERS/policy validation and
  independent postflight after every preceding merge.
- **Umbrella integration plan:** a candidate manifest of exact source heads in
  dependency order. The combined result must receive its own checks on the exact
  umbrella head. Component PRs/MRs remain open and unchanged by default.

The planner does not discover remote state, create branches or commits, call a
provider, merge, close, retarget, rebase, force-push, or dispatch workflows.

## Fail-closed rules

- Incomplete inventory, discovery, or topology blocks both plans.
- Missing dependencies, cycles, base SHA drift, conflicts, unsupported provider
  merge semantics, or incomplete check/review/CODEOWNERS/branch-protection
  evidence block readiness.
- Inferred edges require explicit review and evidence; unreviewed inference blocks.
- A skipped, pending, missing, stale, or unknown check is not a pass.
- Each actual component or umbrella merge is a distinct operation requiring fresh
  operation-bound #1011 authorization at the #1240 writer boundary.
- A successful merge API response is not independent proof of target state.

## Input and output

Input schema: schema/pr-stack-orchestration-input.schema.json.

Run locally with JSON on stdin:

    python3 scripts/pr_stack_orchestrator.py < stack-inventory.json

Output includes both plans, a SHA-256 plan identity, read_only=true, and
execution_performed=false. This is an offline contract foundation, not a live
GitHub/GitLab integration or registered/activated engine. #1168 remains the sole
registry and #1175 remains the workflow-binding owner.
