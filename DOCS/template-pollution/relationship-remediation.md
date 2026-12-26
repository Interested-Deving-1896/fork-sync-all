# Template Pollution and FSA Relationship Remediation

**Status:** implementation contract proposal; inventory and remediation remain read-only until each target has verified provenance and an approved change path.

**Related work:** [#973](https://github.com/Interested-Deving-1896/fork-sync-all/issues/973) (template propagation and cleanup safety), [#1205](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1205) (vendor interoperability), and the canonical FSA Layout contract.

## 1. Objective

Correct the full impact of the original template-engine build, not merely remove a fixed list of suspicious paths. The project must:

1. stop FSA-only control-plane content from entering repositories that do not operate FSA;
2. identify every repository and path that may have been affected by historical template propagation;
3. distinguish injected template content from pre-existing or subsequently consumer-owned content;
4. restore each repository to the correct FSA relationship and capability profile;
5. expose FSA capabilities downstream through the FSA-as-Vendor contract without exporting FSA's internal operator control plane; and
6. verify that propagation, cleanup, and vendor distribution agree on one canonical layout and ownership policy.

This is a fleet-wide classification, containment, and evidence-based reconciliation project. It is not blanket deletion.

## 2. Relationship model

Every target must have one explicit primary relationship, with optional separately declared secondary roles where needed:

| Relationship | Authority | Permitted template behavior |
|---|---|---|
| `fsa_managed` | FSA canonical policy for explicitly FSA-managed paths | Receive only declared managed capabilities; preserve consumer-owned paths and local configuration. |
| `fsa_mirrored` | Declared canonical source and directional mirror policy | Receive canonical mirror content; do not acquire FSA operator workflows merely because it is in a mirror chain. |
| `fsa_imported` | External upstream remains authoritative unless a reviewed ownership transfer says otherwise | Preserve upstream identity/history; ingest only declared FSA integration metadata and owned paths. |
| `fsa_template_consumer` | Consumer owns its repository; FSA owns only the published template contract | Receive only profile-approved, path-scoped capabilities; never receive the FSA control plane by default. |
| `fsa_vendor_consumer` (capability/consumer role, not a replacement for the primary relationship) | FSA publishes the declared catalog/API/artifact contract | Consume catalogued outputs through provider interfaces; do not inherit internal workflows, credentials, or control-plane scripts. |

A mirror, imported repository, or template consumer must not be promoted to an FSA operator based solely on repository name, organization membership, fork ancestry, or presence of FSA files. Vendor identity is provenance, not authorization.

## 3. Separate the three directions

- **FSA to Vendor:** publish explicitly selected repositories, releases, artifacts, metadata, and template capabilities to an external provider. The outbound manifest is an export contract, not a copy of the FSA repository tree.
- **Vendor to FSA:** import or synchronize only registered upstream objects under an explicit source-of-truth, trust, and conflict policy. Imported content must retain origin and license/provenance.
- **FSA as Vendor:** expose a stable, authenticated, read-only catalog and delivery interface for approved downstream consumers. Consumers discover and request declared capabilities; they do not receive FSA's internal scheduler, mirror credentials, org-wide maintenance workflows, or privileged scripts.

These are separate operation directions over shared identity, ownership, provenance, policy, and audit contracts. They must not be represented as one bidirectional mirror toggle.

## 4. Fleet-wide scope discovery

Do not maintain a second hand-written cleanup target list. Build the candidate universe from validated sources and reconcile them:

1. the canonical template-consumer registry, including profile, explicit owner/platform, tier, delegated publisher, exclusions, and opt-in state;
2. the FSA Layout relationship registry and ownership map;
3. the GitHub OSP/OOC and GitLab mirror-chain registries, preserving the actual direction and upstream authority;
4. registered imports and upstream-source registries;
5. explicit FSA-as-Vendor consumer registrations and API/catalog access policy; and
6. historical template-sync workflow runs and commits, where available, to discover targets that were previously registered but are no longer current.

The result is a read-only fleet inventory keyed by immutable platform identity (GitHub repository ID or GitLab project ID), not only mutable owner/name strings. Record renamed, transferred, archived, missing, delegated, protected, and unregistered targets as distinct states. Never infer a target from a repository-name sweep across organizations.

Unknown or conflicting relationship data is a blocking condition, not a default profile.

## 5. Path-level provenance and ownership evidence

A path is eligible for cleanup only when all of the following are established:

- the target identity and relationship are verified and eligible for this remediation;
- a trustworthy pre-template baseline or first verified template-sync commit/tree is available;
- the path was absent from that baseline and was eligible for propagation under the manifest/profile that applied at the time;
- the exact introduction is attributable to a recorded FSA template operation, not merely a matching filename or commit-message string;
- the current content is still the injected content, or a reviewed policy explicitly establishes that subsequent changes are safe to remove; and
- the path is not protected by consumer ownership, a local override, a delegated publisher, a mirror contract, or a current exclusion/exception.

Capture at least: immutable target ID, canonical identity, relationship, profile and manifest version, baseline commit/tree, source template commit, propagation run/operation ID, path, introduced commit, injected blob digest, current blob digest, last-change evidence, ownership decision, policy version, and disposition.

**Fail closed:** if history is shallow, missing, rewritten, ambiguous, or cannot prove the baseline and introduction, classify the path as `unknown` and skip it. A path-name allowlist is useful for candidate discovery only; it is never proof of pollution.

## 6. Remediation state machine

Each target/path pair moves through explicit states:

`discovered → classified → evidence_complete → dry_run_reviewed → change_proposed → independently_verified → reconciled → post_verified`

Alternative terminal states include `preserved_consumer_owned`, `delegated`, `unknown_skipped`, `protected`, and `exception_expiring`.

- The first implementation phase is inventory and dry-run only.
- A confirmed correction should normally be proposed as a target-specific branch/PR so the consumer can review it and its CI can run.
- Direct deletion is not the default remediation mechanism.
- Bulk commits across unrelated repositories are prohibited; group only targets with identical ownership and policy evidence.
- Reconciliation must preserve unrelated files, local configuration, history, and unowned paths.
- Post-verification checks both that the pollution is gone and that the target's intended profile/capabilities remain intact.

No automatic workflow may convert a dry-run report into live deletion. A separate explicit approval and target-scoped execution policy is required after independent review.

## 7. Propagation prevention and template contract

The template engine must have one effective, versioned export manifest. The validator should prove that:

- every propagated path is included by an explicit capability/profile;
- every FSA-only control-plane path is excluded from consumer profiles;
- no delegated tier is propagated by FSA when its upstream publisher owns delivery;
- per-consumer exclusions and ownership boundaries are honored;
- force-update applies only to a small, explicitly owned set of guard files;
- the workflow trigger contract covers every automatically propagated path, while manual-only paths are documented; and
- the workflow allowlist, template manifest, layout ownership map, and vendor export catalog do not contradict one another.

Generate or validate the workflow trigger path set from the effective manifest rather than maintaining an unrelated hand-curated list. Changes to the manifest must run fixture-backed validation before any propagation job can execute.

A profile called `mirror` must never be assigned to a consumer merely because it is a downstream mirror target. Mirror-chain membership and template capability are different dimensions.

## 8. FSA-as-Vendor boundary

FSA should publish capabilities, not its whole implementation. The consumer-facing catalog may describe approved repositories, immutable refs, artifacts, checksums, signatures, SBOMs, licenses, documentation, and supported interfaces.

It must not expose or export by default:

- privileged workflow definitions or workflow-dispatch capability;
- organization-wide maintenance and mirror orchestration;
- PATs, app credentials, credential references with secret material, or privileged environment configuration;
- internal consumer registries, private repository inventories, or internal operational documentation;
- scripts that assume FSA organization ownership or write access; or
- write-back operations to canonical FSA repositories.

The initial provider surface remains authenticated and read-only. Each consumer has an explicit identity, allowed catalog scope, rate/resource limits, and audit trail. Network exposure remains disabled or loopback-contained until independent authentication, authorization, SSRF, and backend review is complete.

## 9. Required tests and evidence

Fixture-backed tests must cover at least:

- file existed before template sync → preserve;
- file introduced by template sync and unchanged → eligible for a proposed correction;
- file introduced by template sync but modified by consumer → preserve or require manual review;
- missing/shallow/rewritten history → skip;
- renamed/transferred/missing repository → resolve by immutable ID or skip;
- delegated/protected/archived/unregistered target → do not mutate;
- GitHub and GitLab identities/routes → correct provider-specific handling;
- profile tightening → no stale FSA operator workflows remain eligible for future propagation;
- trigger paths versus effective manifest → complete coverage or explicit manual-only declaration;
- mirror source and mirror target → preserve directional authority;
- imported upstream → preserve source identity and history;
- vendor consumer → catalog access only, no template/control-plane injection;
- idempotent repeated inventory/reconciliation → no duplicate changes; and
- dry-run report → includes evidence, baseline, digest, reason, and explicit skip/keep decisions.

The validation suite must also assert that the cleanup workflow cannot run live deletion from `workflow_run` and that no missing-evidence case can become a deletion candidate.

## 10. Delivery sequence and safety gates

1. **Contract alignment:** reconcile FSA Layout, template manifest/consumer registry, mirror/import registries, and Vendor Interoperability contracts.
2. **Read-only fleet census:** produce the immutable target inventory and relationship/profile conflict report.
3. **Historical evidence collection:** establish baselines and path-level provenance; report unknowns without guessing.
4. **Propagation containment:** correct profile assignment, export manifest, and trigger/allowlist validation in a dedicated reviewed change.
5. **Dry-run remediation:** produce target-specific reports and proposed diffs; no remote writes.
6. **Independent review:** review the policy, evidence, test results, and sample target diffs.
7. **Target-scoped proposals:** open consumer PRs only where ownership and permissions permit; otherwise provide a reviewable report.
8. **Post-merge verification:** verify the target's relationship, intended capability profile, local ownership, and absence of known pollution.
9. **Vendor publication:** expose only approved catalog capabilities after separate security approval.

This document does not authorize live cleanup, mirror propagation, import/export, workflow dispatch, credential changes, or production API activation. Those remain separately gated operations under the global authorization policy.

## 11. Completion criteria

The project is complete only when every discovered target has a recorded immutable identity, relationship, effective profile, evidence status, and disposition; every eligible template path is covered by the manifest/trigger contract; no unknown target is silently mutated; confirmed pollution is corrected through reviewed target-scoped changes; and FSA-as-Vendor consumers receive only the published capability contract rather than FSA's internal control plane.
