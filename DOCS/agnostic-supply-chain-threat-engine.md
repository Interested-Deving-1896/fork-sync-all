# Agnostic Supply-Chain Threat Detection & Response Engine

## Purpose

This FSA engine converts the December 22, 2026 PyMilvus/PyPI compromise into a
reusable supply-chain defense capability. The incident demonstrates that a
trusted publishing workflow and valid OIDC provenance can still publish
attacker-controlled source when a compromised maintainer or automation identity
can bypass review and push to the release branch. Provenance must therefore be
combined with source-change authorization, branch protection, release
environment approvals, artifact inspection, and consumer-side dependency
controls.

The first implementation is deliberately an offline, read-only indicator
scanner. It detects known PyMilvus incident references in dependency manifests,
lockfiles, logs, source snapshots, and artifact metadata without installing,
importing, building, or executing any inspected package.

## Incident profile currently encoded

- PyPI package: `pymilvus`
- Compromised versions: `3.0.6` and TestPyPI `3.1.0rc122`
- Advisory: `SNYK-PYTHON-PYMILVUS-24652750`
- Known malicious source marker: `Supply chain injection: pymilvus`
- Reported C2 address: `131.162.125.176` (port 8080 in incident reporting)
- Reported source and distribution SHA-256 values are encoded in the scanner.
- The last clean release reported by Snyk is `3.0.5`; verify current maintainer
  guidance before changing any production pin.

These are incident indicators, not a claim that every observed string proves
execution or exfiltration. A hash match to a known malicious artifact is
stronger evidence than a package/version string in a historical document.

## Controls the engine should ultimately compose

1. **Identity and authorization:** inventory human, bot, GitHub App, deploy-key,
   and CI identities; detect anomalous direct pushes, unexpected release actors,
   permission/bypass changes, and cross-repository blast radius.
2. **Protected release path:** require reviewed PRs for every default-branch
   change, including bot changes; verify required checks cannot be bypassed;
   protect release tags and publishing environments with designated human
   approval.
3. **Workflow parity:** ensure the same security, lint, test, and policy gates
   apply to PR, direct-push, tag, release, and dispatch paths. Alert on a
   release without a reviewed source commit and an approved release record.
4. **Artifact integrity:** inspect wheels, sdists, containers, archives, and
   generated binaries without executing them; compare hashes, attestations,
   provenance subjects, source commit, and build inputs.
5. **Dependency resolution:** detect compromised direct and transitive
   versions, enforce lockfiles and hashes, use dependency age/cooldown policy,
   and preserve mirror/cache purge evidence.
6. **Runtime exposure:** correlate install/import windows, CI jobs, notebooks,
   developer workstations, egress telemetry, and secret-access scope. A
   suspected credential exposure triggers a human-directed incident workflow.
7. **Containment and recovery:** produce an evidence-backed affected-asset
   register, recommended isolation and clean rebuild steps, and a credential
   rotation plan. Do not rotate credentials or mutate production systems
   automatically.

## Current implementation

`scripts/agnostic-supply-chain-threat-audit.py` scans explicitly supplied files
or directories and emits a JSON report validated against
`schemas/agnostic-supply-chain-threat-report.schema.json`. It is offline and
read-only. It does not contact GitHub, PyPI, Snyk, package registries, mirrors,
or hosts. It does not inspect private CI logs unless the operator supplies
exported text files.

Example:

```bash
python3 scripts/agnostic-supply-chain-threat-audit.py \
  requirements.txt poetry.lock uv.lock ./reports ./logs \
  --output supply-chain-threat-report.json
```

Exit status is 1 when indicators are found and 0 when no encoded indicators are
found. A zero result means only that this scanner did not find its current
indicators; it is not proof of safety. Avoid scanning secret-bearing files
unless the output path and handling process are appropriately protected.

## Planned integration sequence

- Reuse the existing dependency-risk audit, cryptographic reference inventory,
  hardening/safeguards evaluator, PR/MR containment, pipeline evidence, and
  reviewer engines rather than creating duplicate policy engines.
- Add read-only GitHub and GitLab collectors for default-branch protection,
  ruleset bypass actors, release environment reviewers, workflow path parity,
  bot permissions, release-to-PR linkage, and anomalous tag/release activity.
- Add PyPI and other registry collectors for package metadata, release age,
  yanked/delisted versions, direct and transitive dependency resolution,
  artifact hashes, and provenance/attestation verification.
- Add artifact inspection adapters for Python wheels/sdists and other package
  formats. Treat archives as untrusted input; never execute package setup,
  build hooks, import modules, or install dependencies during scanning.
- Add shadow-mode correlation across GitHub/GitLab pipelines, mirrors, caches,
  SBOMs, and asset inventories. Missing permissions or incomplete coverage
  must produce `unknown`/coverage gaps, never a clean verdict.
- Add a human-reviewed incident report publisher on its own branch only after
  the evidence contract and approval flow are independently reviewed.

## Safety and authorization boundary

This engine is default-deny and read-only. Findings are advisory evidence, not
permission to block, close, approve, merge, dispatch, revoke, rotate, purge,
quarantine, or deploy. It must not change repository settings, secrets,
credentials, dependency pins, package registries, mirrors, caches, or
production hosts. Any such action requires a separate explicit authorization
and the applicable #1011 Global Authorization Gate. Independent review is
mandatory before enabling scheduled collectors or any write-capable response.

## Source

- Snyk, *pymilvus 3.0.6: A Hijacked sre-ci-robot Account Shipped a Credential
  Stealer Through Trusted Publishing*, December 22, 2026:
  https://snyk.io/blog/pymilvus-pypi-compromise-credential-stealer/
