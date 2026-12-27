# FSA research and evaluation project family

## Scope

This intake catalog brings nine existing repositories under FSA's source-governance and validation model. It does **not** vendor their code into FSA, transfer ownership, change upstream forks, or authorize execution. Each repository remains independently maintained and is represented as a separately versioned source.

The family is divided into:

- **Emergent misalignment and safety framing:** `model-organisms-for-EM`, `safety-framing-eval`.
- **Mechanistic interpretability, memorisation and tokenization:** `Memorisation-GPT2`, `Retokenization-Probing`, `Neuroscope`, `Crosscoders`.
- **Model evaluation and benchmarking:** `measuring-performance-of-OR-models`, `nocot-bench`.
- **Developer productivity:** `productivity_guard`.

The machine-readable catalog is `config/research-project-catalog.json`; its closed JSON Schema is `schemas/research-project-catalog.schema.json`.

## FSA integration path

1. **Discover and register.** Treat each repository as a separate project node. #1168 remains the only engine-registry authority; this catalog is intake metadata, not engine activation.
2. **Resolve immutable source.** Resolve the configured branch to a full commit SHA at intake time. Record upstream fork lineage, repository identity, license, submodules, LFS objects, release assets and dataset/model artifact references.
3. **Verify source.** Consume only a verified Git-Source release with exact revision and integrity evidence. Require the successful live Full Chain Flush attestation where the shared source pipeline requires it.
4. **Assemble snapshots.** Use the BDFS source/snapshot contract and independently verify each snapshot receipt before any namespace ingestion. The catalog alone is not snapshot evidence.
5. **Validate per project.** Run static metadata, dependency, license, workflow, secret-scanning and reproducibility checks in isolated, network-disabled CI. Add project-specific test adapters only after review.
6. **Bind workflows.** #1175 owns workflow membership and bindings. Do not infer operational workflow bindings from this catalog.
7. **Release or publish.** Require project-specific reproducible-build evidence, artifact digests, SBOM/license results, independent review and a fresh #1011 authorization for any side effect.

## Safety and execution boundaries

All nine entries are `review_required`; default execution and automatic import are disabled.

- No untrusted project code runs in privileged FSA jobs.
- No repository receives FSA platform credentials, GitHub App tokens, GitLab tokens or inherited secrets.
- No model loading, fine-tuning, inference, screen capture, dataset unprotection, benchmark execution, external model API call, package publication or deployment is performed by this intake.
- Long-context benchmarking can incur material external API costs; it requires explicit cost limits and approval.
- `productivity_guard` is especially sensitive because it describes periodic screen capture. Any future local integration must be opt-in, visibly indicated, locally controllable and excluded from shared/CI execution.
- `safety-framing-eval` and `nocot-bench` require protection of prompts, sealed evaluation banks, hidden labels and episode/result provenance.
- `model-organisms-for-EM` and related mechanistic projects may contain model adapters, steering vectors, checkpoints or activation data. Treat all such artifacts as untrusted and separately licensed.

## Known intake gaps

The initial repository survey did not establish project-specific README/usage contracts for `Memorisation-GPT2` or `Retokenization-Probing`; both remain metadata-only until their source trees are inspected. License metadata is missing or non-standard for several repositories and must be resolved from the actual source files and upstream provenance before redistribution. Branch names in the catalog are discovery references, not immutable source pins.

## Validation

Run:

```bash
python3 -m unittest tests.test_research_project_catalog
```

This test checks catalog shape, exact repository membership, family membership, governance defaults and high-risk execution controls. It does not execute any of the research projects or validate their scientific claims.
