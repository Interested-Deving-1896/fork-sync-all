# FSA Platform API Credentials and GitHub App Authentication

**Status:** Proposed implementation contract  
**Scope:** Canonical Fork-Sync-All repository and its GitHub/GitLab automation  
**Security posture:** Default-deny; no credential values are stored in this document.

## 1. Target interface

FSA should expose two platform-level credential interfaces:

| Platform | Canonical secret / variable name | Platform |
|---|---|---|
| GitHub | `FSA_API_GITHUB` | GitHub REST/GraphQL, Git operations, and GitHub Actions integrations |
| GitLab | `FSA_API_GITLAB` | GitLab API and Git operations |

The human-readable credential labels may be **FSA-API-Github** and **FSA-API-Gitlab**. Use underscore-only identifiers in CI configuration because GitHub Actions secret names and shell environment variables are conventionally uppercase identifiers.

These are platform interfaces, not a requirement that every operation use one identical token type. Consumers should request a platform capability through a common FSA credential resolver and should not need to know which authentication mechanism supplied it.

## 2. GitHub App is the preferred GitHub authentication provider

The existing GitHub App installation should be integrated behind the `FSA_API_GITHUB` interface:

1. FSA identifies the target owner/repository and the operation's required permissions.
2. The credential broker checks whether the configured GitHub App is installed on that target and whether its installation grants the required permissions.
3. If so, the workflow mints a short-lived installation access token using the pinned `actions/create-github-app-token` action (or the equivalent supported App-token exchange in non-Actions execution).
4. The resulting token is passed to the existing GitHub adapter environment contract (for example `GH_TOKEN` or `SYNC_TOKEN`) only for the lifetime and scope of that job.
5. If the App is not installed on the target, lacks the required permission, or cannot perform the operation, the resolver may use the configured `FSA_API_GITHUB` PAT during the migration period, subject to the operation's explicit authorization and least-privilege checks.
6. The resolver reports the selected auth method, target, requested capability, and outcome without logging token material.

The App ID and private key are bootstrap material used to mint installation tokens; they are not themselves API bearer tokens and must never be passed to API clients. Installation access tokens are short-lived (normally one hour), installation-scoped, and limited to the permissions granted to the App installation and requested for that token. They must be minted close to use and never treated as permanent credentials.

### GitHub authentication precedence

For a GitHub operation, use this decision order:

- **GitHub App installation token** when the App is installed on the target and has the exact permissions needed. This is the preferred automation identity for cross-repository and organization operations supported by the installation.
- **Repository-provided `GITHUB_TOKEN`** for operations confined to the current workflow repository when its automatically granted permissions are sufficient. It is a GitHub-native job token, not a replacement for the platform-level PAT.
- **`FSA_API_GITHUB`** as the standardized PAT fallback for operations the App or repository token cannot perform, where the PAT has the required access.
- **Legacy names** (`SYNC_TOKEN`, PAT-sourced `GH_TOKEN`, and narrowly scoped aliases) only as temporary compatibility inputs during migration. Do not silently promote a missing credential to a more privileged credential.

The exact choice must be capability-aware: a credential that authenticates successfully may still lack permission for the requested operation.

## 3. GitLab authentication provider

`FSA_API_GITLAB` is the standardized GitLab PAT interface. FSA maps it into existing consumer variables such as `GITLAB_TOKEN` or `PRIVATE-TOKEN` headers at the adapter boundary.

Do not route GitLab operations through GitHub App credentials. Keep GitLab token scopes and target-group/project access independently validated. Existing GitLab CI variables and mirror-specific identities remain compatibility inputs until their distinct use and scope have been audited.

## 4. Adapter compatibility

The first migration should change credential injection, not every script's public environment contract:

- GitHub adapters may continue to consume `GH_TOKEN` and/or `SYNC_TOKEN`.
- GitLab adapters may continue to consume `GITLAB_TOKEN`.
- Workflows resolve the platform credential once and inject it into those established variables.
- A later adapter cleanup may standardize internal names, but it must not be coupled to the initial secret migration.

This minimizes simultaneous changes and allows deterministic tests with fake credentials.

## 5. Credentials that are not automatically consolidated

The two platform interfaces do not authorize indiscriminate replacement of every token-like secret. Keep these separate unless a dedicated scope and consumer audit proves they are redundant:

- GitHub's automatic `GITHUB_TOKEN`.
- GitHub App ID/private key and installation metadata (authentication bootstrap, not a PAT).
- Organization-administration or bootstrap credentials, including `OSP_ADMIN_TOKEN`, `BOOTSTRAP_*`, and secrets-management credentials.
- Profile-specific credentials such as `PROFILE_TOKEN`.
- Repo-creation or narrowly scoped credentials such as `ADD_MIRROR_REPO_SYNC`.
- GitLab mirror/maintenance aliases such as `GITLAB_SYNC_TOKEN` and `GITLAB_MAINTENANCE_TOKEN`.
- Credentials for Gitea, Forgejo, Codeberg, Bitbucket, or other providers.
- Any identity whose access boundary differs from the canonical FSA source repository.

In particular, do not use a general GitHub PAT as an automatic fallback for an organization secret write, token rotation, production mutation, or other privileged action. Those operations retain their own authorization gates and explicit credential requirements.

## 6. Installation and permission model

The GitHub App should be installed on each organization/repository that FSA is authorized to operate on. An installation on the canonical repository does not imply access to OSP, OOC, or unrelated repositories.

Grant only the permissions required by enabled FSA capabilities. Typical permissions must be evaluated per operation, rather than granted as a blanket list:

- Contents: read for inspection; write only for authorized branch/commit operations.
- Pull requests: read/write only where FSA creates or updates PRs.
- Actions: read for run/status inspection; write only for explicitly authorized workflow operations.
- Checks, commit statuses, metadata, issues, and organization permissions only when a documented engine requires them.

Organization administration, repository creation, secrets/variables management, installation management, and other high-impact capabilities must be separately reviewed. The App should not receive these permissions merely to make the credential migration easier.

For each installation, record the installation owner, selected repositories (or all-repositories policy), granted permissions, and the workflows/engines that consume it. A missing installation or missing permission is a diagnosable capability gap, not a reason to bypass the authorization gate.

## 7. Migration sequence

1. Inventory every workflow, script, CI variable, and documentation entry that consumes `SYNC_TOKEN`, `GH_TOKEN`, `GITLAB_TOKEN`, or related aliases. Classify by platform, operation, target scope, required permissions, and whether the identity is genuinely shared.
2. Add a tested credential resolver with explicit platform/capability inputs and safe diagnostics. It must never print or persist token values.
3. Prefer the GitHub App for supported GitHub operations; use `FSA_API_GITHUB` as the standardized PAT fallback. Use `FSA_API_GITLAB` for GitLab PAT-backed operations.
4. Add temporary legacy-name fallbacks only for audited equivalent consumers. Emit a deprecation diagnostic when a legacy alias is selected.
5. Update workflow injection, adapter tests, fake-provider fixtures, secret inventories, runbooks, and permission documentation.
6. Validate authentication and required permissions only after the user configures the new secrets/variables and the App installation is confirmed on each target.
7. Remove legacy fallbacks only after all required repository/org scopes and workflows have passed validation.

## 8. Authorization and operational boundaries

A valid token is not authorization to perform every operation. FSA's global authorization gate remains authoritative. This credential architecture does not itself authorize merges, live provider writes, live workflow dispatch, credential rotation, production activation, mirror propagation, releases, or deployments.

Never create, reveal, rotate, overwrite, or propagate credential values as part of this migration. Do not trigger privileged live workflows merely to test a credential. Use offline fixtures and pull-request CI first; conduct any live permission probe only under a separately authorized, narrowly scoped procedure.

## 9. Acceptance criteria

- Exactly two canonical platform-level credential interfaces are documented: `FSA_API_GITHUB` and `FSA_API_GITLAB`.
- GitHub App installation authentication is the preferred provider behind the GitHub interface, not a third platform.
- App tokens are short-lived, installation-scoped, permission-limited, and never logged.
- Repository `GITHUB_TOKEN`, PAT fallback, and special-purpose identities retain explicit, non-interchangeable semantics.
- GitHub and GitLab adapters receive their established environment variables during the compatibility phase.
- Tests cover App available/unavailable, target not installed, insufficient permissions, PAT fallback, missing credentials, GitLab selection, and prevention of privileged fallback.
- Documentation and diagnostics identify missing installation/permission/configuration without exposing secrets.
- No live secrets, installation settings, mirrors, releases, or production state are changed by the migration PR.
