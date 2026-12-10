# Safe token rotation workflow

The `.github/workflows/rotate-token.yml` workflow accepts only non-secret
rotation metadata as dispatch inputs. **Never add a credential value to a
`workflow_dispatch` input.** GitHub run metadata can retain dispatch inputs;
runner log masking or editing the local event file does not remove service-side
run metadata.

## One-shot staging setup

Before using the workflow, a repository administrator must:

1. Create the GitHub Actions environment named `token-rotation`.
2. Configure at least one required reviewer for that environment. Do not allow
   self-review if the repository's separation-of-duties policy forbids it.
3. Add an environment secret named `TOKEN_ROTATION_CANDIDATE`. This is the
   candidate credential for one rotation attempt; it is not a dispatch input.
4. Ensure the existing `SYNC_TOKEN` repository secret has the minimum
   permissions required to update the selected destination secret and delete
   the one-shot environment secret. For organization-level OSP secrets, the
   configured GitHub App or dedicated OSP admin credential must also have the
   required organization secret permissions.

The workflow binds its rotation job to the protected environment, so GitHub's
environment reviewer gate is applied before the job can access the staged
candidate. Dispatch only the destination `secret_name`, validation preference,
and optional expiry metadata.

## One-shot behavior and failure handling

- The candidate is read only from the protected environment secret store.
- The existing rotation script validates supported token types before writing
  the destination secret.
- A cleanup step attempts to delete `TOKEN_ROTATION_CANDIDATE` from the
  environment after the rotation attempt, including failed attempts.
- If a run is forcibly cancelled, the runner is lost, or the cleanup step
  cannot authenticate, an administrator must delete the candidate secret
  manually in **Settings → Environments → token-rotation** before another
  attempt. Treat the candidate as still sensitive until deletion is confirmed.
- Do not reuse the same candidate across multiple rotations. Stage a fresh
  candidate for each approved operation.
- This workflow does not create, rotate, revoke, or validate any credential
  merely by being merged. A human must stage the candidate and dispatch it.

## Operational constraints

- Never paste secrets into issues, pull requests, comments, chat, or workflow
  dispatch forms.
- Do not rotate `SYNC_TOKEN` as part of an unrelated import or deployment.
- Do not use the workflow until the environment reviewer gate and secret
  permissions have been independently verified.
- Keep token values out of logs, artifacts, summaries, job outputs, and
  generated documentation.
