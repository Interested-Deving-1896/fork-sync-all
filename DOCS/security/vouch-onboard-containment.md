# Vouch Onboard input containment

**Status:** bounded source remediation on a dedicated branch; independent review and exact-head CI remain pending.

## Finding

The former public `issues` event path invoked `vouch-onboard.yml` with repository write permission and the `SYNC_TOKEN` / `GITLAB_SYNC_TOKEN` credentials. Issue-body text was interpolated into shell source, then profile and cross-platform values were interpolated into a Python heredoc in `scripts/vouch-onboard.sh`. This created an untrusted-input-to-privileged-writer code-injection path. No evidence of exploitation was established by this review.

## Changes in this tranche

- Removed the public `issues` trigger and issue-body parser from the privileged onboarding workflow. Public issue submissions no longer invoke this writer.
- Kept the existing maintainer-controlled `workflow_dispatch` and scheduled modes; their input values are passed through environment variables rather than inserted into shell program text.
- Scoped workflow credentials to the onboarding job and reduced the GitHub workflow token's issue permission from write to read.
- Replaced the interpolated Python heredoc with `scripts/vouch_entry_builder.py`. Each field is passed as a distinct process argument and serialized with `yaml.safe_dump`.
- Added strict checks for tier, entry type, dispatch scope, and dispatch-workflow JSON shape.
- Added offline regression tests for issue-trigger removal, environment-based input passing, hostile quote/Python-looking payloads, invalid schema values, and dispatch JSON validation.

## Explicit remaining boundaries

- The existing manual-dispatch and scheduled modes still contain a privileged registry commit/push path. This PR does not authorize or redesign that operational writer, alter its credentials, or enable any new live workflow behavior. Its authorization and protected-branch behavior still require separate #1011 review.
- Public issue-form self-service onboarding is paused. Re-enabling it requires a read-only intake workflow and a separately gated, approved writer boundary.
- No workflow was dispatched or rerun. No registry entries, credentials, repository settings, default-branch refs, mirrors, releases, or deployments were changed by this remediation.
- This draft is not deployed containment. Independent review, exact-head validation, and separately authorized integration remain required.
