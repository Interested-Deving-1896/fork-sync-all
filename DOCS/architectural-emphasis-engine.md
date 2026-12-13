# Agnostic Architectural Points Worth Emphasizing Engine — offline foundation

Tracking issue: #1551. Candidate stable ID: `architectural-emphasis` (provisional; #1168 is the sole registry owner).

## Ownership and sources of truth

This is a read-only projection over existing authoritative sources. #1157 owns requirement identity, provenance and acceptance/traceability; #1192 owns architecture foundations and component boundaries; #1050 owns stack wiring/linkage; #1137 owns repository intelligence; #1314 calibrates narrative claims; #1319 ranks next-step recommendations; #1237/#1248 own evidence and lifecycle semantics. ADRs, issue decisions, specifications, manifests, code and tests remain authoritative. This engine does not create a parallel ADR, requirement, evidence, or recommendation registry.

## Contract

`scripts/architectural_emphasis.py` validates supplied point records and emits a deterministic read-only report. It distinguishes authoritative claims, proposals, inferences and recommendations. Evidence references are pinned to revisions and typed as verified source, supplied source, inferred, or unverified. An authoritative claim without verified/supplied source evidence is marked `evidence_incomplete`. Conflicting source-supported statements for the same subject/category are reported without resolution. Missing rationale is left absent, not invented.

The schema is a versioned input contract, not a crawler. This slice does not discover ADRs, parse repositories, infer trade-offs, determine owner correctness, or prove that supplied evidence is authentic/current. Those remain limitations until connected to authoritative owners and independent evidence collection.

## Safety

Offline/read-only. No architecture decisions, approvals, requirements changes, issue edits, recommendation ranking, authorization, provider writes, registry activation, or workflow bindings. Decision authority, requirement mutation, and provider-write flags are always false.

## Test

Run `python -m pytest -q tests/test_architectural_emphasis.py`. Tests cover source-backed claims, missing evidence, proposal/inference separation, conflicts, absent rationale, invalid categories, and deterministic output.
