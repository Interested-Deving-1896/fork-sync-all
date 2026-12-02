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
