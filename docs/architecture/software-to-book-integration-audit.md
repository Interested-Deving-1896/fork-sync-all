# Software-to-book integration audit

**Audit basis:** FSA `main` at `9b8c615e898e0ec68ab6a83ae9742d54c4318e1b` (2026-11-29).

This is an ownership and gap assessment, not a claim that the live pipeline is end-to-end verified.

## Capability ownership and evidence

| Capability | Existing owner / implementation | Current evidence | Gap / required next step |
|---|---|---|---|
| AgentShield | `.github/workflows/validate-config.yml`, job `scan-agent-configs` | Runs `ecc-agentshield scan`, requires a non-empty parseable JSON report with a `findings` list, fails on critical findings, and uploads an artifact outside dry-run mode | Bind report to exact repository SHA, scanner version, policy revision, coverage, and durable redacted evidence metadata; do not treat skipped/not-run as clean |
| Ratchet | `.github/workflows/pin-workflows.yml`, `ratchet-lint` job in `validate-config.yml` | Ratchet installation and lint/pin/update/upgrade paths exist | Current validation job is warning-only (`|| true`); make policy/coverage/result explicit and fail closed only after repository-wide pin coverage is measured |
| CI orchestration and evidence | `scripts/check-ci.sh`, `.github/workflows/check-ci.yml`, `config/ci-check-targets.yml`, issue #1156 | Enumerates target repositories and checks default-branch commit check-runs/statuses (GitHub) or latest pipeline (GitLab) | Current output focuses on failures, assumes one-page check/status results, and can treat API failures as empty data; add exact-SHA evidence envelope, pagination/completeness, inaccessible/unknown states, skipped states, and native IDs before calling it conclusive |
| Rendered link validation | `scripts/check_rendered_links.py` | Validates local rendered targets/fragments; optional external URL checks | Keep distinct from source-ref link resolution; wire it into the book build and preserve per-link evidence |
| Source-ref-aware resolution | Book preflight resolver in penguins-eggs-book PR #11; mapping contract in FSA issue #1026 | Resolver tests in the book PR cover marker replacement, branch names containing slashes, marker-free content, invalid repo and empty ref | Extend fixtures for blob/tree/raw/release/assets, tags and immutable SHAs; verify path traversal and ambiguous marker rejection; connect resolver to source manifest and rendered output |
| Software-to-book sync | Software sender PR #32; book receiver PR #11; FSA legacy workflow `.github/workflows/sync-eggs-docs-to-book.yml` | Sender PR dispatches `eggs-docs-updated`; receiver PR proposes a branch/PR; book preflight build is non-publishing | FSA legacy workflow currently commits and pushes directly to the book default branch. It is a second, unsafe route and must remain disabled. Sender/receiver PRs are still unmerged; no live end-to-end sync is verified |

## Required shared evidence envelope

Every scan, action-integrity check, CI observation, resolver run, and book sync should preserve:

- stable operation/correlation ID, provider-native run/job/check IDs, and attempt;
- repository identity, exact immutable source SHA, ref, target generation, and exact target paths;
- tool/scanner/adapter version and policy/manifest revision;
- start, completion, and observation timestamps with freshness;
- coverage, pagination completeness, skipped/unsupported/inaccessible/unknown states;
- redacted report/log/artifact references and content digests;
- a separate outcome per capability (security, action integrity, CI, resolution, build, navigation/assets).

A dispatch is not proof of start; a completed workflow is not proof that all required checks passed; a successful build is not proof that publication or sync occurred.

## Safe delivery gates

1. Keep the FSA legacy direct-push receiver disabled.
2. Complete the read-only audit and versioned contracts before implementing shared evidence aggregation.
3. Keep PR #11 (book receiver/preflight) and PR #32 (software sender) unmerged until each has current checks and the cross-repository contract is reviewed.
4. Run non-publishing build, navigation, anchor, asset/PDF, and source-link checks on the exact source SHA.
5. Verify the receiver creates only a dedicated branch and reviewable PR; verify least-privilege token configuration without reading or exposing the secret.
6. Run a simulated event-to-PR test. Only then request separate authorization for a narrowly scoped live dispatch.
7. Never write to `pieroproietti` upstreams; never write directly to a book default branch; keep publication, automatic merge, and repo renames disabled until separately approved.

## Status vocabulary

Use only these distinct states in reports: `implemented`, `partially_wired`, `tested_offline`, `workflow_integrated`, `end_to_end_verified`, `blocked`, and `unknown`. A missing or skipped observation is not a pass.
