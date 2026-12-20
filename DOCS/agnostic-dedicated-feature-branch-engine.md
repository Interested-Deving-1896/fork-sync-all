# Agnostic Dedicated Feature Branch Engine (ADFB)

## Current implementation slice

ADFB provides a deterministic request validator, branch-name generator, read-only plan builder, and a guarded provider-neutral create/read-back interface.

The CLI is plan-only. It accepts a revision-pinned request and an independently observed base SHA:

```sh
python3 scripts/adfb_engine.py --request request.json --observed-base-sha <40-character-sha>
```

The request accepts only a full `refs/heads/*` base ref and a conservative short branch name. Names must use the lowercase Git-safe alphabet, be at most 240 characters, and cannot contain empty/dot components, `..`, `@{`, control/space characters, forbidden Git ref characters, trailing dots, or `.lock` components. Repository owner/name, operation ID, and purpose are checked for nonblank values; identity fields are normalized by trimming surrounding whitespace. The plan is blocked when the observed base SHA differs from the requested SHA or the target branch already exists. Collisions are never reused, reset, or silently renamed.

## Authorization and provider boundaries

- #1011 remains the sole authorization authority.
- The execution interface requires an injected verifier to validate a fresh decision bound to operation ID, provider, canonical repository, base ref/SHA, target ref, and mutation class `git.branch.create`.
- The provider adapter is injected through the existing Git Reference Management boundary; this slice does not ship a live GitHub/GitLab adapter or a second Git transport.
- Immediately before authorization verification and create, the engine re-reads the exact base ref and target ref. A moved base or newly appeared target blocks the write; this narrows the observation-to-write race but does not replace provider-side atomic create semantics.
- Provider acceptance is not success: the exact target ref is read back and compared with the requested SHA.
- A timeout is reconciled by one read-back. The engine never blindly retries.
- This slice does not implement live provider authorization resolution, live provider writes, workflow dispatch, commit pushes, merge, delete, force-update, settings changes, or mirror propagation.

## Lifecycle and evidence

The interface distinguishes planned, blocked, denied, verified, verification-failed, and ambiguous outcomes. An ambiguous timeout with the expected ref present is reported as `ambiguous_present`; the engine does not claim authorship or retry.

## Canonical registry

The sole registry remains #1168, using the proposed #1250 contract at `config/domain-engine-manifest.json` only after that contract is accepted into `main`. This PR does not register ADFB or claim operational status. Registry lifecycle stays pending until the canonical manifest is authoritative and exact-revision workflow/provider evidence satisfies the full acceptance criteria.

## Verification

```sh
python3 -m unittest discover -s tests -p 'test_adfb_engine.py' -v
```

The fake-provider tests validate contract behavior only; they are not live provider E2E evidence.
