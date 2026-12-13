# Workflow-dispatch writer-boundary audit (read-only snapshot)

**Reviewed:** 2026-12-12  
**FSA default-branch snapshot:** \`3d048707aa8a663e244201564f51e31a7d610344\`  
**Related work:** #1011, #1136, #1142, AWDAE PR #1473, exposure PR #1541

## Finding

The repository has several independent workflow/pipeline dispatch entrypoints. The FSA route manifest declares route-level authentication for the principal API routes, but the inspected transport helpers and adapters do not themselves demonstrate a fresh, exact-plan-digest-bound #1011 decision at the final provider writer boundary.

Route authentication, allowlists, toggles, quota checks, and provider token scopes are useful controls; none is interchangeable with the global mutation authorization required by #1011.

**Result: final-writer #1011 coverage is not established. Live dispatch must remain separately gated.** This document is an audit snapshot, not a certification that every script or execution path has been exhaustively reviewed.

## Confirmed FSA API entrypoints

| Route | Route-manifest controls | Observed transport behavior | #1011 status |
|---|---|---|---|
| \`POST /api/fsa/workflows/:name/run\` | \`auth: true\` | Provider-specific GitHub, GitLab, Gitea/Forgejo and Codeberg branches in \`core/adapters/workflows/run.sh\` | No final-writer plan-bound gate observed in the candidate adapter. PR #1473 adds preflight but still reconstructs provider requests from original inputs. |
| \`POST /api/fsa/docs/dispatch\` | \`auth: true\`, docs toggle | Docs workflow allowlist and quota check, then generic \`fsa_api_post\` | No #1011 decision check observed before POST. |
| \`POST /api/fsa/deployments/:id/dispatch\` | \`auth: true\`, deployments toggle | Reads deployment configuration and sends provider-native GitHub/GitLab requests through Python \`urllib\` | No #1011 decision check observed before provider request. |
| \`POST /api/fsa/chain/flush\` | \`auth: true\`, flush toggle | Quota check then \`fsa_api_post\` to \`full-chain-flush.yml\` | No #1011 decision check observed before POST. |

The shared \`fsa_api_post\` helper in \`fsa-api/core/lib/fsa-adapter.sh\` is a credentialed HTTP POST wrapper. The inspected implementation adds an Authorization header but does not itself bind a request to an immutable plan, evaluate #1011, or revalidate a decision before sending.

## Additional direct-dispatch search hits

A default-branch code search also identified direct provider-dispatch implementations or dispatch-oriented scripts at:

- \`scripts/dispatch-and-wait.sh\`
- \`scripts/quota-monitor.sh\`
- \`scripts/local-quota-watch.sh\`
- \`scripts/import-repo.sh\`
- \`scripts/bootstrap-org.sh\`
- \`scripts/critical-deploy-github.sh\`
- \`scripts/trigger-readme-update.sh\`
- \`scripts/rerun-after-rate-limit.sh\`
- \`scripts/includes/pr-lifecycle.sh\`
- \`scripts/merge-to-monorepo.sh\`

These are inventory leads from repository search. Their complete call graphs, invocation permissions, and #1011 coverage have **not** been individually certified in this pass. They must be included in a complete writer-boundary audit before any global claim of enforcement.

## Required convergence

1. Route every API, CLI, script, and provider adapter through one normalized operation-plan contract.
2. Bind the plan to provider/host, canonical repository or project, workflow/pipeline identity, ref, normalized typed inputs and digest, principal, credential-class reference (never secret values), mutation class, expected preconditions, idempotency identity, expiry, and operation ID.
3. Obtain a fresh #1011 decision bound to that exact plan.
4. Revalidate the decision and all target/precondition bindings immediately before the final provider transport call.
5. Reject missing, stale, expired, replayed, mismatched, unsupported, or incomplete decisions; do not fall back to legacy direct dispatch.
6. Add offline negative tests for each API/CLI/provider writer path and ensure read-only catalog/preview code has no transport capability.

PR #1541 implements only the read-only catalog and preview contract. It deliberately does not modify these existing writers. PR #1473 remains incomplete until transport adapters consume the normalized plan and the final writer boundary is enforced. The overlap between #1136 and #1142 must be reconciled; #1168 registration and #1175 workflow binding remain dependencies.

## Scope and limitations

No live provider API calls, workflow dispatches, pipeline creation, credentials, or execution tests were used for this audit. No route was activated, no workflow was manually dispatched, and no repository settings or permissions were changed.