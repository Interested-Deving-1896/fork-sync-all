# FSA Agnostic Repository Engine Family

These four candidate engines are separate, offline-capable tools. They complement the Harness, Integration-Harness, Outstanding-Work, and FSA-as-Harness candidates; they do not replace FSA's canonical registry, authorization, or lifecycle owners.

| Engine | Responsibility | Output |
|---|---|---|
| Agnostic Checkout Engine | Verify a caller-supplied local checkout path and exact immutable Git HEAD. | Read-only checkout identity report. |
| Agnostic Manifest Engine | Validate versioned JSON manifests, unique entry identities, canonical digest, and deterministic differences. | Validation and manifest-diff report. |
| Agnostic Enhancement Engine | Evaluate explicit enhancement proposals for evidence, blockers, and declared risk. | Sorted proposal assessment; never applies patches. |
| Agnostic Component Engine | Validate component identities, repository coordinates, immutable revisions, and dependency DAG. | Deterministic dependency order or fail-closed error. |

## Implemented interfaces

- `scripts/agnostic_checkout.py`: `inspect_checkout(root, checkout, expected_revision)`; verifies with read-only `git rev-parse`. It rejects absolute, missing, symlinked, escaping, non-Git, and mismatched checkouts. No fetch, clone, checkout, reset, or filesystem writes.
- `scripts/agnostic_manifest.py`: `validate_manifest(doc)` and `compare_manifests(left, right)`; schema version 1.0.0, required identity fields, unique entry IDs, canonical SHA-256 digest, sorted added/removed/changed IDs. It does not register or activate manifests.
- `scripts/agnostic_enhancement.py`: `evaluate_enhancements(doc)`; requires unique IDs, title, supported risk, evidence and blocker arrays. Missing evidence remains `needs_evidence`; blockers remain `blocked`. It does not edit source or authorize changes.
- `scripts/agnostic_component.py`: `validate_components(doc)`; requires owner/name repository coordinates and full 40-character SHA pins, validates dependency references, detects cycles, and returns deterministic topological order. No remote fetch or activation.

Run the contract tests:

```bash
python3 -m unittest discover -s tests -p 'test_agnostic_repository_engines.py' -v
```

The dedicated `.github/workflows/agnostic-repository-engines.yml` runs only this offline test suite with `contents: read`.

## Ownership and governance

- FSA #1168 remains the sole authority for canonical engine manifest and registration. These implementations are candidates only; this work does not create a parallel registry or mark them operational.
- FSA #1011 remains the sole global authorization authority. A validated manifest, checkout, component graph, evidence reference, or enhancement proposal is not authorization.
- Existing issue owners remain authoritative for provider identity, evidence, dependency graphs, workflow binding, lifecycle, and execution.
- No provider API reads/writes, network fetch, workflow dispatch, branch mutation, merge, mirror propagation, publication, deployment, installation, activation, or credential operation is performed.
- Checkout verification uses the local Git executable on a caller-supplied trusted workspace. It is not a sandbox and does not prove remote branch freshness.
- Manifest validation is a deliberately bounded structural contract, not a substitute for the eventual #1168 canonical schema.
- Enhancement ranking is a deterministic sorting aid, not an automatic priority decision or implementation order.
- Component ordering validates declared dependencies only; it does not prove runtime compatibility or authorize composition.

All four engines remain pending/unregistered until their ownership and manifest contracts are accepted through the existing FSA governance path.
