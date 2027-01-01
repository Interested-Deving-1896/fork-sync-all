# Vouch Onboard input containment

**Status:** source remediation merged to `main` by PR #1783 on 2026-12-29. Exact-head PR checks completed successfully for the applicable validation jobs; build jobs were skipped. This is not a complete redesign or approval of the remaining privileged registry writer.

## Finding

The former public `issues` event path invoked `vouch-onboard.yml` with repository write permission and the `SYNC_TOKEN` / `GITLAB_SYNC_TOKEN` credentials. Issue-body text was interpolated into shell source, then profile and cross-platform values were interpolated into a Python heredoc in `scripts/vouch-onboard.sh`. This created an untrusted-input-to-privileged-writer code-injection path. No evidence of exploitation was established by the review.

## Changes merged in PR #1783

- Removed the public `issues` trigger and issue-body parser from the privileged onboarding workflow. Public issue submissions no longer invoke this writer.
- Kept the existing maintainer-controlled `workflow_dispatch` and scheduled modes; their input values are passed through environment variables rather than inserted into shell program text.
- Scoped workflow credentials to the onboarding job and reduced the GitHub workflow token's issue permission from write to read.
- Replaced the interpolated Python heredoc with `scripts/vouch_entry_builder.py`. Each field is passed as a distinct process argument and serialized with `yaml.safe_dump`.
- Added strict checks for tier, entry type, dispatch scope, and dispatch-workflow JSON shape.
- Added offline regression tests for issue-trigger removal, environment-based input passing, hostile quote/Python-looking payloads, invalid schema values, and dispatch JSON validation.

## Verification and limitations

- PR #1783 head: `ef4fb8ea1beeb5e41d9e024c8a94d35ad68265f7`.
- Merge commit: `97d2071bddd33d142c4ecb13be2debebdfdb87a3`.
- GitHub reported successful exact-head results for Validate Config, PR Gate, PR Automation, Vouch Check PR, xnulinux Evidence Gate, and Sync to Bugzilla.
- Build x86-64 and Build ARM64 were skipped; skipped jobs are not passes.
- The repository pytest module, YAML/actionlint checks, and full workflow CI were not run locally as part of the original PR work.

## Explicit remaining boundaries

- The existing manual-dispatch and scheduled modes still contain a privileged registry commit/push path. PR #1783 did not redesign or authorize that operational writer, alter its credentials, or enable new live workflow behavior. Its authorization and protected-branch behavior still require separate #1011 review.
- Public issue-form self-service onboarding remains paused. Re-enabling it requires a read-only intake workflow and a separately gated, approved writer boundary.
- The PR merged even though its original authorization scope excluded merge/default-branch writes. The available PR metadata did not identify the actor responsible for the merge. This discrepancy is recorded, not treated as retrospective authorization.
- No workflow dispatch or rerun, credential change, repository-settings change, registry-data write, mirror propagation, release, or deployment was performed by this remediation.
- This source change narrows the exposed input path; it is not evidence that the remaining writer is production-safe. Do not treat successful PR checks as authorization to activate or propagate it.
