# Zero-Trust Infrastructure Security and Audit Vault — FSA integration design

**Status:** architecture baseline; offline/contract-only  
**Issue:** [#1446](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1446)  
**Reference:** [End-to-End Security Hardening / Centralized Audit Vault](https://github.com/Interested-Deving-1896/End-to-End-Security-Hardening-Centralized-Audit-Vault-for-FinTech-infrastructure)

## Decision

FSA will consume UAAPI's provider-neutral security and audit contracts. FSA owns fleet/workload inventory, adapter orchestration, control-plane integration, collection coverage, operational health, and any future provider/storage writer boundaries. It will not fork UAAPI's event semantics or build a second evidence, identity, authorization, registry, or mutation authority.

The reference's Control Plane / Workload Node split is retained as a deployment topology, not as an assumption that all FSA installations are two RHEL servers. A control plane can coordinate many independently identified workloads (hosts, VMs, containers, runners, services and devices). Offline/air-gapped operation is a first-class deployment profile.

## Existing FSA capabilities to reuse

- schema/vendor-evidence.schema.json and scripts/vendor_evidence.py already provide an offline operation/observation/evidence envelope, warning classification, claim evaluation and explicit completeness semantics. The current branch extends redaction to omit secret-named fields and scrub common inline bearer tokens, GitHub token forms, credential-bearing URLs, secret query parameters and PEM private-key blocks before hashing. This is defense-in-depth, not a complete secret-detection guarantee; do not introduce a competing generic evidence record.
- The operation identity/evidence/verification work documented in DOCS/vendor-interoperability/operation-evidence-engines.md remains authoritative for operation IDs, proof claims, semantic distinctions and adapter observations.
- Existing machine/security/audit capabilities are inputs to the ownership audit, not assumed to be complete host-security collectors.
- #1011 remains the sole authorization authority; #1168 the sole engine registry; #1175 workflow binding; #962 lifecycle; #1237/#1248 identity/evidence/verification; #1240 mutation planning/execution; #1326/#1352 enforcement and writer-boundary assurance.

## Initial capability layers

1. **Workload identity and inventory references** — stable logical identity, provider-native identifiers, scope/tenant, machine class and declared adapter capabilities. Identity evidence is not authorization.
2. **Control evidence intake** — typed references for identity/access policy, boot/configuration integrity, storage encryption, transport protection, audit collection and vault health. Each control has independent scope, freshness, provenance, completeness and verification.
3. **Audit stream coordination** — source registration, cursor/checkpoint tracking, gap/replay/duplicate detection, bounded collection windows and explicit partial/unavailable states.
4. **Audit vault integration boundary** — future append/read/query/retention capability contracts and receipt validation. Encryption, append-only, tamper-evident, signed/verified and WORM claims remain distinct.
5. **Findings and incident correlation** — evidence-backed findings with confidence, limitations and remediation references. A finding is not a policy decision or a remediation grant.

## Delivery sequence

1. Complete code/contract ownership audit and map FSA fields to UAAPI's canonical contract.
2. Add only FSA consumer configuration and offline fixture integration required to exercise the UAAPI validator.
3. Add fake-adapter and adversarial tests for scope isolation, stale/partial evidence, replay, sequence gaps, redaction, integrity mismatch and missing vault/control-plane dependencies.
4. Add provider-specific read-only collectors only after independent adapter review, pagination/freshness/redaction tests and a separate authorization scope.
5. Consider live vault/storage integration only after a separate isolated pilot authorization and writer-boundary review.

## Security constraints

- No network or provider access in offline tests; no credentials, key material, disk unlock, remote commands or host writes.
- No live audit forwarding, vault persistence, retention changes, log-policy changes or deployment.
- Synthetic fixtures never count as observations of a real host or provider.
- Preserve event time separately from ingest time; preserve source revision, sequence/cursor, provenance, integrity status and collection completeness.
- Hashes establish byte equality only for the bytes and scope actually hashed. They do not establish origin, authenticity or non-repudiation.
- Encryption alone does not establish immutability or WORM behavior.
- Redact before persistence; never persist tokens, credentials, private keys, unlock material or secret-bearing URLs.
- Any eventual writer must obtain a fresh #1011 decision bound to its exact operation at the actual writer boundary.

## Review findings / limitations

- The existing FSA vendor-evidence envelope is a useful foundation. The branch adds common inline-secret scrubbing, but arbitrary or novel secret formats may still evade pattern-based detection; producers must minimize sensitive input and reviewers must not treat redaction as a guarantee.
- The existing fsa-api/core/adapters/security/scan.sh is a narrow development-environment scan wrapper around an optional external tool. It is not a general infrastructure posture collector, audit transport, or immutable vault.
- These components must not be described as a completed Zero-Trust or centralized audit-vault implementation.

## Source provenance

The linked reference's visible root currently contains a README and an architecture image describing a RHEL 9 offline lab using FreeIPA/SSSD/HBAC, LUKS2 with Tang/Clevis, Kerberized NFS, auditd and rsyslog. No reusable source package or license was established by this review. This design generalizes the architecture; it does not copy code or assets.
