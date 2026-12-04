# Ageless Source Engine

**Stable ID:** `ageless-source`  
**Lifecycle:** pending / partial offline evaluator  
**Safety class:** read-only, caller-supplied evidence  
**Issue:** [#1338](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1338)

## Purpose

The Ageless Source Engine provides a governed FSA integration for:

- [agelesslinux.org](https://github.com/Interested-Deving-1896/agelesslinux.org)
- [agelesslinux.github.io](https://github.com/Interested-Deving-1896/agelesslinux.github.io)
- [agelesslinux](https://github.com/Interested-Deving-1896/agelesslinux)
- [store.agelesslinux.org](https://github.com/Interested-Deving-1896/store.agelesslinux.org)

It is a specialist capability, not a new orchestrator, package authority, legal authority, source-of-truth authority, or release system. It must eventually consume the canonical engine manifest under #1168 and workflow-binding contract under #1175. This implementation slice creates neither a parallel registry nor an operational workflow binding.

## Source-family reconnaissance (observed 2026-12-02)

The following are the default-branch heads observed during this review. They are useful audit pins, not a guarantee that the branches will remain at these revisions:

| Repository | Default branch | Observed commit | GitHub fork parent |
|---|---|---|---|
| `agelesslinux.org` | `main` | `89ccc18b841e6880a8383054ce52fac33d789d73` | `agelesslinux/agelesslinux.org` |
| `agelesslinux.github.io` | `main` | `7cef6dc5fb71a1015bdd3becd268fe8074ce7f15` | `agelesslinux/agelesslinux.github.io` |
| `agelesslinux` | `main` | `1e1b00f45d494a41412403e9e909b0cc737bc2ae` | `agelesslinux/agelesslinux` |
| `store.agelesslinux.org` | `master` | `ab16d1793a91f9e916ea564bcf61e9eb0eea35a6` | `agelesslinux/store.agelesslinux.org` |

GitHub repository metadata reports all four user-owned repositories as forks of the listed organization repositories. This is provider metadata observed at review time; the engine still needs an authenticated, revision-bound lineage evidence adapter before treating it as a durable proof record.

No root `LICENSE`, `LICENCE`, or `COPYING` file was found in the four inspected repository trees, and GitHub's repository metadata did not identify a license. The implementation's `become-ageless.sh` header declares `SPDX-License-Identifier: Unlicense`, but that file header does not establish licensing for the entire multi-repository family. Treat the family license state as unresolved pending explicit per-repository review; do not infer a license from the fork relationship.

Observed source/build details:

- `agelesslinux` contains `build.sh`, `lib/`, `data/`, and `test/`. Its `build.sh` concatenates `lib/*.sh` into `become-ageless.sh` and marks the generated file executable. The tree includes `test/test-distros.sh`, `test/run-in-container.sh`, `test/stubs.sh`, and `data/test_lookup.py`. These are candidate test/build entrypoints, not executed or validated by this review.
- The current `become-ageless.sh` contains operations that rewrite `/etc/os-release` and `/etc/lsb-release`, manage backups, inspect user-database state and install/configure system components. It is privileged, potentially destructive OS-conversion code and must never be executed by the read-only source adapter or generic CI.
- `store.agelesslinux.org` has `ageless_publish.py`, `store.json`, `packages/`, and `ROADMAP.md`. The roadmap describes a signed catalog and package SHA-256 verification with minisign/Ed25519. The publisher exposes build, sign, verify, add and revoke commands and reads the signing-key path from `AGELESS_STORE_KEY`. Signing, package mutation and publication must remain outside this engine's current execution scope.
- The observed Store `store.json` is signer/configuration metadata; the roadmap describes a catalog document separately. The adapter must not confuse the two formats.
- The two website repositories expose static HTML/CSS and content directories; no root license file or obvious automated build/test manifest was found in the inspected trees.

These findings strengthen the need for separate safe source inspection and isolated test contracts. They do not authorize running any of the scripts or interpreting the site's legal statements as independently established law.

## Current implementation slice

`scripts/ageless-source.py` validates and analyzes a caller-captured JSON snapshot offline. The versioned input contract is `schema/ageless-source.schema.json`; focused tests are in `tests/test_ageless_source.py`.

The evaluator requires full commit SHAs, explicit fork-lineage states, license/build-contract evidence objects, SHA-256 package digests, and explicit store signature state. It can report distro evidence, hardware profiles, and sourced policy claims without promoting those records into compatibility or legal conclusions.

Run locally:

```sh
python3 scripts/ageless-source.py path/to/ageless-source-snapshot.json
pytest -q tests/test_ageless_source.py
```

This is structural validation only. It does not fetch repositories, verify fork parents, inspect licenses, execute builds/tests, hash downloaded artifacts, verify minisign/Ed25519 signatures, or authenticate evidence references.

## Required future specialist capabilities

1. **Source lineage and inventory:** pin exact revisions and verify parent/upstream lineage from authenticated repository metadata; record inaccessible and unknown facts separately.
2. **Build and distro evidence:** inspect build/install/test entrypoints and consume isolated, reproducible test evidence. No host package installation or privileged build.
3. **Policy and documentation evidence:** preserve source, revision, date and jurisdiction for claims; require human review for legal/policy interpretation. No automatic legal conclusion or silent site rewrite.
4. **Hardware profiles:** distinguish declared device support from tested hardware and verified driver functionality; consume BDFS/KPort/hardware contracts rather than creating new device registries.
5. **Ageless Store:** validate catalog/package manifests and digests; cryptographically verify signatures against externally configured trusted public keys using an approved verifier; fail closed on missing, invalid, revoked, or untrusted keys. Signing keys must never enter source, snapshots, logs, or build steps.
6. **Site/docs synchronization:** produce deterministic reviewable diffs only; publishing and deployment remain separate authorized operations.

## Safety and evidence rules

- No age, birth-date, identity, account, or other personal eligibility data is collected, inferred, stored, or transmitted.
- A repository URL or branch name is not a revision pin; use full commit SHAs.
- A declared fork parent is not independently verified until supported by authenticated repository metadata.
- A caller-supplied `signature.status: verified` field is not proof. The evaluator always reports `signature_cryptographically_verified: false` and `signature_trust: not_established`.
- Package hashes are claims in the snapshot until compared with actual artifact bytes.
- Distro statements and policy text are attributed source claims, not legal advice or independently verified facts.
- A hardware profile marked `declared` is not evidence that a board or driver works.
- No source checkout, network access, build, install, signing, publishing, mirror write, release, deployment, device flashing, OTA, or privileged OS mutation is performed.

## Promotion path

Keep the engine pending until source revisions and fork lineage are pinned, license/build/test contracts are audited, catalog signature verification is implemented and tested against trusted-key fixtures, offline evidence tests pass, and real #1168/#1175 registry/workflow bindings are verified. Promotion remains subject to #1237 evidence rules, #1310/#1311 promotion rules, and the sole authorization gate #1011.

## Registry and workflow-binding handoff

The canonical registry contract is being developed separately under #1168; PR #1250 supplies a versioned engine/capability schema and validator but does not populate the canonical inventory. Do not create a second registry in this engine PR. Once that contract is accepted into the canonical path, register this engine as:

- ID: `ageless-source`; owner: Ageless Source / FSA Source Integration; lifecycle: `partial`; contract version: `1.0.0`; safety class: `read_only`.
- Implementation entrypoint: `scripts/ageless-source.py` (offline evaluator only).
- Capabilities: source-family snapshot validation and structural evidence reporting. Cryptographic verification, authenticated lineage collection, builds, distro qualification, hardware qualification and Store publication are not implemented by this slice.
- Workflow binding: `partial` to the shared `.github/workflows/validate-config.yml` workflow through its `pytest` job, which invokes `python3 -m pytest tests/ -v --tb=short`. This validates the engine's offline contract tests on PRs; it does **not** invoke the evaluator against a live snapshot or make the engine operator-manageable.
- Verification: exact-head PR CI run #46790638773 completed successfully, including the `Validator unit tests` job; PR Gate #46790638914 and PR Automation #46790638740 also succeeded. Build x86-64 and ARM64 jobs were skipped, not passed.

Keep lifecycle `partial` and workflow binding `partial` until the canonical registry is populated, a real typed evidence-input path exists, and the required operator controls/postconditions are implemented and verified under #1175. No Full Pipeline membership is proposed. Dispatch remains owned by #1136 and authorization by #1011.
