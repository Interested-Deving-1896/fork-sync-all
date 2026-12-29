# Vouch Manage workflow hardening

Date: 2026-12-29

## Scope

This change hardens `.github/workflows/vouch-manage.yml` without changing the trust policy for comment-driven commands. It also makes the already-declared manual dispatch path reachable.

## Changes

- The job condition explicitly accepts either an `issue_comment` event containing a supported command or a `workflow_dispatch` event.
- Manual dispatch uses the same collaborator-permission check as comment commands; the requester falls back to `github.actor`.
- Command and username inputs are validated before use. Usernames are limited to the GitHub username character set and 1–39 characters. Reasons are single-line printable text capped at 500 characters.
- The declared `dry_run` input prevents the registry edit and PR-creation steps.
- The automatic `GITHUB_TOKEN` is limited to `contents: read`. Existing write operations continue to use the separately configured `SYNC_TOKEN`; this change does not alter that credential or its scopes.
- Comment reactions run only for `issue_comment` events, not manual dispatches.
- The concurrency key falls back to the workflow run ID when there is no issue number.

## Security boundary

Comment bodies and dispatch inputs are untrusted data. They are read through environment variables, validated in Python, and are not interpolated into shell source. The reason is restricted to a single line so it cannot create additional GitHub Actions output records or registry lines.

The existing collaborator permission check remains the authorization gate. This change does not broaden the set of authorized roles, change registry semantics, rotate credentials, or grant a new class of users write access.

## Validation

The companion test `tests/test_vouch_manage_workflow_safety.py` checks dispatch reachability, requester permission fallback, read-only automatic token permissions, input bounds, dry-run gating, event-specific reaction handling, and the pinned checkout action.

These are static regression checks. They do not prove the live `SYNC_TOKEN` scope, collaborator API behavior, remote branch/PR creation, or successful execution of the workflow. Exact-head workflow validation and independent review remain required before merge.

## Operational status

This is a dedicated review branch only. No workflow has been dispatched, no registry entry has been changed, and no credential, repository setting, protected branch, or mirror has been modified. The draft PR is for review and validation only; it must not be merged under this scope.
