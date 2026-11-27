# FSA integration: shared Architecture & Hardware evidence

FSA participates in the shared three-project capability framework with BDFS and KPort. The versioned interchange schema is published by KPort:

- [KPort schema](https://github.com/Interested-Deving-1896/KPort/blob/main/schema/architecture-hardware-capability.schema.json)
- [KPort contract guide](https://github.com/Interested-Deving-1896/KPort/blob/main/docs/shared-architecture-hardware-contract.md)
- [BDFS consumer boundary](https://github.com/Interested-Deving-1896/btrfs-dwarfs-framework/blob/main/docs/shared-architecture-hardware-contract.md)

Tracking: [FSA #1192](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1192), [BDFS #148](https://github.com/Interested-Deving-1896/btrfs-dwarfs-framework/issues/148), [KPort #63](https://github.com/Interested-Deving-1896/KPort/issues/63).

## FSA's role

FSA provides cross-repository discovery, evidence provenance aggregation, compatibility-plan orchestration, schema-revision pinning, controlled propagation and reconciliation. It does not own or override BDFS system qualification or KPort hardware/toolchain/package facts.

Existing governance remains authoritative:

- #962 owns the top-level self-operation lifecycle.
- #1011 owns authorization.
- #1015 owns runner lifecycle and capacity.
- #1136 owns workflow dispatch.
- #1137 owns read-only repository intelligence and workspace search.
- #1143 owns self-build planning/integration.
- #1168 owns the canonical FSA engine registry.
- #968 and #966 provide existing CPU/GPU/NPU and host/guest/device capability foundations.

This integration adds no competing lifecycle, authorization, runner, dispatch, discovery or registry authority.

## FSA evidence handling

1. Discover the KPort schema revision and record its immutable commit SHA.
2. Validate incoming records against that pinned schema before aggregation.
3. Preserve source project, source revision, collection time, method, confidence, constraints and coverage gaps.
4. Keep observed, detected, declared build-target support, cross-build validation, native runtime testing, driver validation and verified support as separate states.
5. Reject or quarantine malformed, stale, contradictory or provenance-free evidence; do not silently upgrade its qualification state.
6. Build compatibility plans from evidence without treating a plan as authorization to run builds, dispatch workflows, publish artifacts or deploy.
7. Propagate schema updates through reviewed consumer PRs; do not overwrite project-local domain facts.

## Initial boundaries

FSA's current KPort propagation scripts and the BDFS detector shim already distribute/use KPort's hardware detection scripts. Those scripts provide useful detection/build-environment signals, but they are not a complete cross-project evidence qualification service. The schema contract and BDFS mapping docs establish the first shared boundary; automated schema pinning, validation, aggregation and workflow bindings remain implementation work.

No hardware/driver support is implied by architecture labels, model/vendor matching, detector tier, QEMU availability, or successful compilation alone.
