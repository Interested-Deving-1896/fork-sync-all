# GitHub App & Token Management Engine

## Purpose

The first implementation is a **read-only, offline permission and credential-metadata planner**. It supports scriptable comparison of an observed GitHub App installation snapshot with a desired policy, including both permission reductions and expansions. It emits deterministic JSON change plans for review.

It does not assume that the ChatGPT connector's GitHub App installation is the same as the user's `Fork-Sync-All Control Plane` App. The snapshot must identify the exact App ID, installation ID and account. Never copy a credential or private key into a snapshot.

## Safety contract

- No provider network client or API mutation exists in this version.
- No PAT, installation token, OAuth token, private-key, webhook-secret, or other credential value is accepted or emitted. Only validated opaque references and status metadata are accepted.
- Current-snapshot permission fields omitted by the provider are treated as `unknown`; permission fields omitted from the desired policy mean `none` (no grant requested). Explicit `none` is also supported.
- Repository selection, selected repositories, webhook events, OAuth/device-flow flags, and credential-reference metadata are included in the plan.
- Every proposed operation requires owner approval and has `execution_enabled: false`.
- `--apply` is intentionally rejected. There is no token mint, revoke, rotate, permission update, App update, installation update, or repository-access writer.
- Snapshot provenance, collection timestamp, API pagination, and live-state verification are responsibilities of a future read-only collector. This offline planner does not claim the supplied snapshot is live or current.

## Permission authority boundaries

GitHub App *configuration permissions* and an installation's *repository selection* are separate control surfaces and can require different authority. App permission changes are App-owner operations; installation repository selection is managed through the installation owner context. An installation access token is not a universal credential for changing App configuration. Future apply support must be a separately reviewed capability with operation-specific authorization, immutable plan binding, re-read/precondition checks, least privilege, and explicit confirmation. It must not be enabled by this planner.

## Run

Create two JSON files conforming to `schema/github-app-token-management.schema.json`:

- current observed snapshot
- desired policy snapshot

Then run:

```bash
python3 scripts/github-app-token-management.py \
  --current current-app.json \
  --desired desired-app-policy.json \
  --output permission-plan.json
pytest -q tests/test_github_app_token_management.py
```

The supplied `config/github-app-token-management-readonly.json` is an illustrative least-privilege target for the canonical FSA repository. Its installation ID is a placeholder and must be replaced with the real non-secret installation identifier before comparison. It is not a live inventory and must not be applied blindly.

## Initial recommended profile

For an observation-only FSA integration, begin with repository selection limited to the canonical `fork-sync-all` repository and read-only access only to the minimum required categories: Metadata, Contents, Actions, Checks, and Pull requests. Add other read permissions only when a concrete collector requires them. Do not grant write permissions, user permissions, secrets/variables, administration, workflow writes, repository creation, or broad account access for this phase. Disable OAuth, Device Flow and webhooks unless a separately documented use case requires them and a verified receiver is configured.

The actual minimum permission set must be validated against the exact read endpoints and workflows the engine needs. A least-privilege profile is a target for review, not a guarantee that every feature will work with those permissions.
