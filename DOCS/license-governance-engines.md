# Agnostic License Governance Engines

FSA's license-governance subsystem is a read-only, evidence-oriented control-plane capability. It consists of six cooperating engines registered in `config/license-governance-engines.json`.

## Engine responsibilities

| Engine | Responsibility |
|---|---|
| Agnostic Common Licenses | Identify and normalize common license evidence using canonical identifiers where possible. |
| Agnostic Dual & Multi Licenses | Parse SPDX expressions and preserve the distinction between alternatives (`OR`) and cumulative terms (`AND`), including `WITH` exceptions. |
| Agnostic Compatible Licenses | Assess compatibility only against an explicit combination/distribution context; produce explainable conditional, unknown, or manual-review outcomes. |
| Agnostic LGPL | Apply version-aware LGPL obligation prompts and collect evidence about modified libraries, notices, combined works, and relinking. |
| Agnostic GPLv3 | Assess GPL version 3 obligations, including corresponding-source, conveyance, installation-information, patent, and additional-terms questions where applicable. |
| Agnostic GPL-3.0-only | Enforce the exact SPDX version-scope distinction for `GPL-3.0-only`; do not infer an option to use later versions. |

## Shared pipeline

1. Collect license files, source headers, manifests, package metadata, and commit provenance.
2. Identify evidence without trusting filenames alone; preserve the original text and calculate a content digest.
3. Parse SPDX expressions while preserving their logical structure.
4. Evaluate compatibility only after the caller supplies the combination, linking, and distribution context.
5. Run specialized LGPL/GPL profiles against the relevant component and version evidence.
6. Emit machine-readable findings, confidence, source paths, commit identity, and unresolved questions.
7. Require human/legal review for ambiguous, custom, conflicting, or consequential distribution decisions.

## Expression parser

`scripts/license-governance.py` provides a small dependency-free parser for the SPDX expression operators `AND`, `OR`, `WITH`, and parentheses. Its output is explicitly marked `syntax_parsed_only`. It does not verify that an identifier is in the SPDX License List, identify a license from arbitrary text, or decide compatibility.

Examples:

- `MIT OR GPL-3.0-only`: alternative grants.
- `MIT AND Apache-2.0`: cumulative licensing terms.
- `GPL-2.0-only WITH Classpath-exception-2.0`: license plus exception.

## Critical policy boundaries

- Compatibility is not a universal property of two names. It depends on direction, the way works are combined, linking, distribution, exceptions, additional permissions, and applicable facts.
- `GPL-3.0-only` and `GPL-3.0-or-later` are not interchangeable.
- LGPL obligations vary by version and circumstances. Dynamic linking by itself is not a compliance determination.
- A detected license is evidence, not proof of ownership or authority to relicense.
- No engine may automatically relicense code, replace notices, rewrite license files, modify dependencies, publish artifacts, or make provider-side changes.
- Unknown, conflicting, or custom licensing is escalated rather than guessed.
- Results are technical compliance aids, not legal advice or a substitute for qualified legal review.

## Integration and rollout

The initial implementation is offline and read-only. It does not add a workflow dispatch, modify repository licensing, change dependency policy, or enable automated enforcement. A later phase may add CI reporting after schema validation, test coverage, false-positive review, and explicit policy approval. Distribution-blocking enforcement and provider writes remain separately authorized operations.
