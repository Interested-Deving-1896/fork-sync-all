# Agnostic Full Pipeline Assembly Engine

## Purpose

The Agnostic Full Pipeline Assembly Engine (AFPAE) creates deterministic, provenance-bearing source bundles for individual workflows and explicitly declared workflow groups. The initial adapter reads a local FSA checkout. A verified bundle is intended to become the content of a dedicated Assembly Branch targeting the repository default branch (currently main) through normal PR/MR review.

An Assembly Branch is a proposal artifact, not an execution surface. Assembly does not imply dispatch, activation, merge, or mirror propagation.

## Ownership

- #1011 remains the sole authorization authority.
- #1168 remains the sole engine registry; this implementation does not register itself.
- #1175 remains workflow-binding authority; this implementation does not bind or activate workflows.
- #962 remains the top-level discover → plan → authorize → execute → verify → reconcile/report lifecycle owner.
- Existing workflow, chain, stage, dispatch-policy, and writer-boundary contracts are reused. AFPAE does not duplicate them.

## Lifecycle

1. Discover every regular .yml/.yaml file beneath the configured workflow root. Symlink workflow files are rejected and symlink directories are not traversed.
2. Inventory each source by repository-relative path, byte count, SHA-256, local reusable-workflow dependencies, and external uses references.
3. Select a declared group or the include-all group. Validate declared members against the complete discovered inventory.
4. Resolve transitive local reusable-workflow dependencies. Missing or unsafe local dependencies block verification.
5. Bind the plan to the caller-supplied source revision and hash canonical sorted JSON. Mutable or unresolved external uses references block verification under the initial policy.
6. Write a local bundle containing the selected source closure and assembly.json. Identical inputs produce the same assembly digest.
7. Emit a deterministic Assembly Branch plan for either one workflow or a declared group. The plan targets main and records created/pushed/merge-authorized as false. A later, separately authorized writer adapter may materialize the plan on the provider and open a draft PR/MR. That provider-side step is not implemented here.

## Evidence

assembly.json records a full 40-character source commit SHA, group identity, inventory and closure counts, per-file SHA-256/size, local dependencies, external references and pin status, blockers, and verified/blocked status. Its result contract is defined in schemas/full-pipeline-assembly-result.schema.json. It also records that no workflow content was executed, no network was accessed, no provider mutation or Git ref update occurred, no branch was pushed, no PR was created, no merge occurred, and no mirror propagation occurred.

The output includes a deterministic Assembly Branch name and main destination ref. This is a plan only: no Git ref is created or pushed, and merge authorization is always false. The assembly digest is an identity for the source bundle, not a signature or authorization receipt.

## Fail-closed rules

Incomplete inventory, missing group members, missing local reusable workflows, unsafe paths, non-UTF-8 sources, malformed manifests, missing or non-SHA source revision, or mutable/unresolved external references block verification. Workflow YAML is treated as untrusted text and is never evaluated or executed. A successful source hash does not prove that a workflow is safe to run.

## CLI

    python scripts/full_pipeline_assembly.py --source-root . --manifest config/full-pipeline-assembly.json --group full-chain-flush --source-revision "$(git rev-parse HEAD)" --output-dir /tmp/fsa-assemblies

    python scripts/full_pipeline_assembly.py --source-root . --manifest config/full-pipeline-assembly.json --workflow .github/workflows/full-chain-flush.yml --source-revision "$(git rev-parse HEAD)" --output-dir /tmp/fsa-assemblies

Exit status is 0 only for a verified assembly and 2 for blocked/error results. Output is written only beneath the chosen local output directory.

## Current limits

This is an offline inventory and bundle-building foundation. It does not semantically parse Actions YAML, prove effective permissions or triggers, discover dynamic dispatches or transitive script/API/provider writers, or prove a group is operationally complete merely because declared files exist. It does not create branches, push, open PRs/MRs, merge, dispatch, execute, deploy, or mirror. It does not connect to #1011 or issue authorization receipts.

A later phase must compose this source graph with existing read-only inspection, stage-contract, dispatch-policy, writer-boundary, and evidence systems. No parallel registry or authorization service is permitted. YAML syntax validation is performed separately by CI; the Python assembler is standard-library-only.

## Later acceptance criteria

1. Complete revision-pinned inventory and explicit coverage accounting, including dynamic-source limitations.
2. Semantic YAML and reusable-workflow validation, trigger/permission analysis, script/API/provider call graph, and exact stage contracts.
3. Content-addressed Assembly Branch generation with expected-base SHA and no force update.
4. Offline fake-provider tests for stale source, changed base, path collision, dependency drift, partial assembly, retry/idempotency, and zero writes on dry-run.
5. A writer adapter obtaining a fresh #1011 decision for the exact branch/PR operation at the final provider boundary.
6. Independent review and PR/MR checks before any merge. A green assembly never implies merge permission.
