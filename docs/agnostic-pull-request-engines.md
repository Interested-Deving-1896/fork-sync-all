# Agnostic Pull Request Engines

## Capability split

FSA defines two execution capabilities over one provider-neutral event contract:

- **Agnostic Pull Request Engine**: ordinary `pull_request` / merge-request validation, normalization, CI evidence correlation, change analysis, and reporting. It is not a privileged writer.
- **Agnostic Pull Request Target Engine**: privileged base-context metadata operations only. It is a separate trust boundary, not a higher-permission mode of the ordinary engine.

Both consume the same immutable `PullRequestEvent` identity and exact source/target revisions. The implementation in `scripts/agnostic_pull_request_engine.py` is deliberately side-effect-free and provider-neutral. It normalizes GitHub and GitLab event payloads and validates external authorization evidence for target operations. GitLab merge-request webhooks do not consistently carry the target branch SHA, so the trusted read-only provider adapter must supply the exact observed target SHA through the explicit `target_sha` enrichment argument; normalization fails closed if it is absent. It does not dispatch workflows, call APIs, hold credentials, or perform writes.

## Authorization and evidence

#1011 remains the sole authorization authority. The target engine accepts only an already-issued decision bound to the normalized event fingerprint, operation, target repository, source SHA, target SHA, decision ID, and expiry. This helper validates binding only; expiry enforcement, one-time consumption, approval provenance, and writer-boundary enforcement remain responsibilities of the external Global Authorization Gate and provider adapter.

The engine is pending canonical registration. #1168 owns the sole engine registry; #1175 owns workflow bindings; #1136 owns dispatch integration. Do not add a second registry or activate either engine before those contracts are satisfied.

## Security rules

- Never checkout, build, source, interpret, or execute PR-head code in a privileged `pull_request_target` job.
- Never pass secrets or write-capable tokens to ordinary PR code.
- Do not trust PR title, body, branch names, labels, filenames, artifacts, caches, or generated content as shell commands, paths, workflow names, or authorization.
- Use pinned, reviewed actions only in privileged target workflows; keep permissions minimal and operations allowlisted.
- Bind every decision and evidence item to exact immutable SHAs and the event fingerprint.
- Reject malformed, incomplete, contradictory, stale, replayed, or unknown evidence.
- No merge, auto-merge, deployment, release, or downstream write capability is provided.

## Current workflow containment

The legacy write-capable PR automation script is replaced with a disabled compatibility stub. The ordinary PR intake and PR Gate workflows are read-only and perform no checkout. The accessibility gate is read-only and no longer posts comments. The vouch workflow's privileged mutation path is disabled pending integration with the canonical authorization gate. The labeler target workflow is contained and performs no writes until the canonical #1011 gate and writer-boundary integration are implemented. Secret-bearing README cross-port, xnulinux evidence, Bugzilla, and CodeQL workflows no longer subscribe to pull-request events; separate credential-free PR validation workflows cover the README and xnulinux offline test paths.

## Validation

Run the offline tests with:

```sh
python3 -m unittest tests.test_agnostic_pull_request_engine
python3 -m json.tool schemas/agnostic-pull-request-event.schema.json
```

Hosted workflows are not manually dispatched by this implementation.
