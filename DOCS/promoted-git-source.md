# Successful Full-Pipeline Git-Source Promotion

**Status:** initial contract and offline structural evaluator; not connected to live promotion, KPort builds, BDFS assembly, package publication, or OTA delivery.

## Purpose

A release candidate may be considered for downstream processing only when it is tied to one complete, successful, current Full Pipeline cycle and one immutable Git source identity. The release pipeline must not independently resolve a moving branch or substitute a source revision at any later stage.

This is distinct from the generated **Full Pipeline** workflow group (a functional documentation grouping) and from **Full Chain Flush** (the existing mirror/README/CI/documentation/package workflow sequence). The future release DAG must be explicitly registered and integrated with the self-build/self-operation lifecycle; it must not be inferred from either name.

## Eight-stage target architecture

1. Resolve Git-Source from the completed Full Pipeline cycle and create a source-provenance envelope.
2. Carry the same immutable source identity through FSA's registered source/integration stages.
3. Hand the pinned source envelope to KPort.
4. Build per declared CPU, GPU and NPU target; report native, cross, emulated, unsupported and untested states separately.
5. Use typed Rust build/FFI/binding integration where the source contract supports it. This is not arbitrary source-code translation into Rust.
6. Assemble the declared Rust/source outputs into a BDFS blended namespace in isolated staging.
7. Package through separate format adapters: Debian `.deb`, Gentoo `.ebuild`, RPM `.rpm`, Alpine `.apk`, and Android/AOSP `.apk`. Alpine APK and Android APK are distinct package ecosystems and must never share an assumed adapter contract.
8. Produce a versioned BDFS OTA payload. Delivery, signing, publishing, mirror propagation and deployment remain separately authorized mutations.

## Source promotion envelope

The JSON contract is in `schema/promoted-git-source.schema.json`. It binds:
- promotion and pipeline-cycle IDs;
- the workflow run and canonical manifest revision;
- required stage IDs and per-stage evidence;
- exact source repository identity, commit SHA, tree SHA and archive SHA-256;
- submodule and Git LFS closure;
- provenance and license-review states;
- evidence freshness and completeness.

Every required stage must conclude `success`, belong to the same cycle, report the same commit and tree, and carry verified evidence references. Missing, skipped, failed, stale, mismatched or incomplete evidence blocks eligibility.

## Evaluator

Run:

```bash
python3 scripts/promoted-git-source.py --input path/to/candidate.json
python3 -m unittest discover -s tests -p 'test_promoted_git_source.py' -v
```

The evaluator is deliberately offline and read-only. It emits an eligibility decision and explicit reasons. It does **not** fetch or authenticate provider evidence, dispatch workflows, promote a Git ref, copy source to KPort, compile, assemble BDFS, package, sign, publish, or deliver OTA. A trusted cycle/evidence collector must authenticate the supplied evidence before a future production integration can rely on it. Structural validity alone is not proof of source authenticity.

## Shared provider-evidence integration (required before live eligibility)

The promotion path must reuse FSA's shared vendor-evidence and adapter work rather than define a parallel provider collector or evidence store:

- #1237 defines the read-only Operation ID, Warning Signal, Conclusive Proof, Distinction and Adapter engines; PR #1238 introduced the versioned `schema/vendor-evidence.schema.json` contract.
- `schema/vendor-evidence.schema.json` describes a captured, non-secret evidence record. Its execution metadata is explicitly offline (`network_accessed: false`, `mutation_enabled: false`); it is not itself a live GitHub/GitLab collector or a cryptographic trust root.
- The current `scripts/vendor_evidence.py` runtime normalizes and evaluates captured envelopes offline. It does not query provider APIs or authenticate a remote workflow run/artifact.
- Therefore a promotion candidate's `evidence_status: verified` string and evidence references are not sufficient on their own. A future read-only provider adapter must resolve each reference to provider-native run/job/artifact identities, prove pagination completeness and freshness, bind the exact repository/commit/tree and artifact digest, apply redaction, and preserve raw-evidence digests plus verifier identity/version.
- The promotion proof policy must return `proven` only for the narrowly scoped claim supported by those verified observations; missing, stale, partial, unsupported, conflicting or unauthenticated evidence remains `inconclusive`/blocked. A successful run conclusion alone does not prove all required Full Pipeline stages or source provenance.

The next implementation dependency is the provider-specific read-only collector and adapter conformance work tracked by #1237. Do not create a second collector in this promotion feature, and do not mark live promotion operational until that dependency can independently verify the required workflow-group coverage and source lineage.

## Safety and integration boundaries

- #1179 owns FSA self-build/self-operation lifecycle integration; #1143 owns Self-Building specialist composition.
- #1168/#1175 own the single canonical engine/workflow manifest.
- #1136 owns provider-neutral workflow discovery/dispatch.
- #1011 remains the sole authorization authority; priority and pipeline success do not grant permission.
- #1015 owns runner lifecycle/capacity.
- KPort owns hardware-specific build logic; BDFS owns namespace assembly and format-specific integrations.
- Existing artifact, SBOM, provenance, postflight, checkpoint and OTA systems remain authoritative for their respective domains.

No second scheduler, dispatcher, source registry, artifact/package/OTA registry, runner manager, authorization gate or lifecycle journal is introduced.

## Next integration gates

1. Bind a real, versioned Full Pipeline cycle manifest and trusted evidence collector.
2. Add canonical engine/workflow manifest bindings and plan/rehearsal integration.
3. Connect KPort in isolated build mode using exact promoted source; test CPU/GPU/NPU separately.
4. Define typed Rust integration and reproducibility/ABI evidence.
5. Define and verify the BDFS blended-namespace artifact contract in isolated staging.
6. Add and test distinct package adapters, including the separate Alpine and Android APK ecosystems.
7. Connect OTA only after independent artifact verification; keep signing, publication, delivery, mirror propagation and deployment separately gated.

Until these gates are implemented and evidenced, the downstream stages are planned/blocked rather than operational.
