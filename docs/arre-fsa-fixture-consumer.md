# FSA ARRE fixture consumer

This is a read-only FSA-side consumer prototype for the UAAPI ARRE contract.
It demonstrates exact-scope recall of project decisions, proposals, outcomes
and provenance-bearing context. It does not register an engine, add workflow
bindings, create a registry, or dispatch workflows.

## Evidence and claim calibration

Record kind is preserved as supplied: fact, decision, proposal, inference,
outcome or unresolved. Stale records are marked, not promoted to current facts.
An `outcome` is **not** considered a verified execution result merely because
its kind or confidence says so. The caller must supply a separate
`verification_evidence` fixture containing verifier identity, evidence
reference and a timezone-aware verification timestamp. Verification cannot
predate the record observation. This is fixture evidence only, not a live
GitHub/GitLab attestation or trusted identity assertion.

The consumer preserves the source, observed timestamp, commit and evidence
references. Exact `scope` equality is mandatory. Versioned
`arre.record.v1` records additionally require revision, owner, typed scope,
retention consent and lifecycle metadata; non-active records are withheld.

## Safety boundary

- No provider API requests, workflow dispatch, branch writes, issue/PR writes,
  merges, deployments, credential access or filesystem mutation.
- No automatic ingestion of logs, shell history, workflow output or user content.
- No implicit cross-repository or cross-tenant recall.
- No registry or workflow binding is added; FSA #1168 and #1175 remain the
  canonical owners of those contracts.
- This adapter does not implement persistent storage, reconciliation,
  expiry mutation, deletion/tombstone propagation or trusted authorization.

## Verification

Run `python3 -m unittest discover -s tests/arre -p 'test_*.py' -v`.
