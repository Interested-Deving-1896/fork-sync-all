# Vouch Onboard input containment

**Status:** feature-branch containment prepared; independent review and exact-head validation pending.

## Finding

The former public `issues` event path ran `vouch-onboard.yml` with repository write permission and the `SYNC_TOKEN` / `GITLAB_SYNC_TOKEN` secrets. Issue-body fields were interpolated into a shell assignment, then user-controlled profile and cross-platform values were interpolated directly into a Python heredoc in `scripts/vouch-onboard.sh`. A crafted issue-form value could therefore alter Python source in a privileged workflow.

This is a code-injection risk, not merely malformed registry data.

## Containment on this branch

- Removed the public `issues` trigger from the privileged onboarding workflow. Public issue forms no longer launch the privileged writer.
- Kept onboarding limited to explicit `workflow_dispatch` and the existing scheduled scan.
- Moved workflow secrets and write permissions into the onboarding job rather than workflow-wide scope.
- Replaced interpolated Python source with `scripts/vouch_entry_builder.py`, which receives each field as a separate process argument and serializes it with `yaml.safe_dump`.
- Validated tier, entry type, dispatch scope, and dispatch-workflow JSON shape before serialization.
- Added adversarial tests for quote-breaking and Python-looking payloads in registry fields.
- Hardened the separate comment-driven vouch manager: its permission lookup is prefiltered to GitHub-classified owners, members, or collaborators; the PAT is scoped to that lookup and the authorized PR-opening step, while the reaction uses the workflow token. The job's repository permissions are read-only except for issue reactions. Checkout does not persist the read-only token; Git authentication is configured from the PAT only inside the authorized writer step.
- Normalized and bounded denouncement reasons before writing them to workflow outputs and the trust registry.

## Remaining gates

- The manual-dispatch and scheduled onboarding paths still perform privileged registry writes. Their authorization, token scope, protected-branch behavior, and #1011 enforcement require independent review before production use.
- The comment-driven vouch manager still uses a PAT to push a dedicated branch and open a PR after a successful maintainer permission check. The default-branch ruleset and independent review path must be verified before that writer is enabled operationally.
- The public issue intake is intentionally paused. Re-enabling it requires a read-only intake path plus a separately authorized writer boundary; parsing untrusted input safely is not itself authorization.
- No workflow was dispatched, no credentials or settings were changed, no registry or default-branch write was performed, and no mirror propagation was attempted.
- This branch has not been independently reviewed or merged. Do not treat the changes as deployed containment until an independent reviewer and safe integration path confirm them.
