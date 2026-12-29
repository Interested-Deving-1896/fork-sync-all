# FSA writer-containment remediation

This branch applies a fail-closed containment layer to the revision-pinned findings recorded under #1011.

## Implemented on this branch

- Vouch Onboard no longer accepts public issue events. Its workflow token is read-only and its former direct commit/push step is removed. Scheduled onboarding is report-only.
- Vouch Manage no longer accepts issue comments. It is manually invoked, validates bounded command fields, uses read-only repository permissions, and no longer pushes branches or opens PRs. Dry-run suppresses even the runner-local edit.
- FSA API codebase sync defaults to dry-run, rejects force requests, and remains plan-only because no verified immutable #1011 decision is yet integrated at this writer boundary.
- Generic workflow and deployment API adapters return plan-only responses by default and deny live dispatch while the canonical authorization contract is absent.
- GitLab Critical Deploy defaults to dry-run, refuses every live mode until the #1011 one-time authorization contract is enforced at the script boundary, and no longer falls back from failed force-with-lease to an unconditional push.
- Workflow Completion Router is disabled and its Actions permission reduced to read-only because it dispatches workflows and writes a repository variable.
- GitHub Critical Deploy is disabled; its script defaults to dry-run and rejects live mode.
- Queue Manager and Flush Sentinel clear operations are report-only; Queue Manager uses the read-only Actions token.
- Quota Monitor uses a read-only token and cannot dispatch after quota recovery.
- Fork synchronization and OSP mirror scripts default to dry-run, reject live writes, and reject force mode.
- Token rotation and post-rotation cleanup jobs are disabled; the workflow no longer accepts token values as dispatch inputs.
- Repository onboarding, OSP mirror setup, and repository import workflows are disabled; their scripts also hard-deny live onboarding, secret/ref writes, repository creation, import pushes, and registration.
- The shared dispatch-and-wait helper denies live workflow dispatch; Flush Lifecycle, Full Chain Flush, and the FLUSH_ACTIVE watchdog are disabled pending the verified authorization and completion-evidence contract.

## Intentionally not solved here

- This is containment, not the completed Global Authorization Gate. The adapters remain unavailable for live execution until they consume a verified, immutable, one-time decision bound to the exact plan, target, ref, inputs, credential class, mutation class, expected prior IDs, expiry, and operation identity.
- GitLab queue/schedule inventory pagination is still incomplete. Live operations are denied, so incomplete inventory cannot lead to cancellation or schedule mutation.
- The full workflow → caller → script → provider writer graph remains incomplete. This branch must not be described as a repository-wide proof that every writer is contained.
- No live provider calls, workflow dispatches, cancellations, schedule/variable/secret changes, token rotations, mirror writes, merges, releases, or deployments are authorized by this branch.

## Validation

Run the focused offline suite with:

```bash
python3 -m pytest tests/test_writer_containment.py -q
bash -n scripts/critical-deploy-gitlab.sh
bash -n scripts/critical-deploy-github.sh
bash -n scripts/queue-manager.sh
bash -n scripts/flush-sentinel.sh
bash -n scripts/sync-all-forks.sh
bash -n scripts/mirror-to-osp.sh
bash -n scripts/quota-monitor.sh
bash -n scripts/git-platform-sync.sh
bash -n scripts/onboard-repo.sh
bash -n scripts/setup-osp-mirrors.sh
bash -n scripts/import-repo.sh
bash -n scripts/dispatch-and-wait.sh
bash -n fsa-api/core/adapters/codebase/sync.sh
bash -n fsa-api/core/adapters/workflows/run.sh
bash -n fsa-api/core/adapters/deployments/dispatch.sh
```

The tests assert source-level invariants; they do not substitute for GitHub Actions CI, independent review, provider-side verification, or the full #1011 graph audit.
