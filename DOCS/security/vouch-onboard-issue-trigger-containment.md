# Vouch onboarding issue-trigger containment

## Change

The privileged `Vouch Onboard` workflow no longer subscribes to the public `issues` event. Its registry writer remains available only through the existing maintainer-controlled `workflow_dispatch` path and scheduled automation.

The issue-form parser and issue-event-derived expressions have been removed. Dispatch values continue to enter the script through environment variables rather than being interpolated into shell source.

## Security boundary

The prior issue event reached a workflow with repository write permissions and `SYNC_TOKEN` / `GITLAB_SYNC_TOKEN` credentials in its job environment. Parsing public issue content inside that privileged writer created an unnecessary untrusted-input boundary. This change removes that event path rather than attempting to sanitize public issue text inside a privileged workflow.

## Deliberate limitation

Public issue-form self-service onboarding is temporarily unavailable. Reintroducing it requires a separate unprivileged intake workflow, validated structured output, a separately gated writer, exact-head CI, and eligible independent review under FSA #1011.

This branch does not merge, dispatch, alter repository settings or credentials, register identities, bind workflows, or propagate mirrors.
