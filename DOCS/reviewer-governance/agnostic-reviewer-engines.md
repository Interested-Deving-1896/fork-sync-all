# Agnostic Human Reviewer and AI Agent Reviewer Engines

Status: offline contract foundation; both capabilities are pending/unregistered and report-only.

## Ownership and integration

This subsystem implements review evidence and a deterministic readiness projection for #1031. It reuses #1011 as the sole authorization authority, #962 for lifecycle, #1168 for the canonical engine registry, #1175 for workflow bindings, #1136 for dispatch, #1237/#1248 for identity/provenance/evidence, and #1272 for engineering assurance. It does not create a second registry, dispatcher, authorization gate, lifecycle journal, or evidence store.

The **Agnostic Human Reviewer Engine** models eligible independent human reviewers and their revision-bound review evidence. The **Agnostic AI Agent Reviewer Engine** models bounded agent analysis and structured findings. They share the evidence envelope but remain distinct evidence classes and never substitute for one another.

## Contributor self-review

Every contributor should provide a substantive self-review attestation describing purpose, files/behavior changed, rationale, assumptions, risks, tests/evidence, limitations, and follow-ups. A contributor's own attestation is not an independent review and cannot satisfy a policy requiring a reviewer independent of the author/contributor. GitHub's API restriction on requesting the PR author as their own reviewer remains applicable.

## Revision binding and freshness

Evidence binds provider/host/repository identity, PR/MR identity, base and head immutable SHAs, reviewer identity, declared scope, policy version, and observation time. AI evidence additionally records provider/model/adapter and prompt versions plus input/output digests. A changed relevant SHA, policy, context, or adapter version requires revalidation; stale or unbound evidence is rejected.

## Human review

Human evidence records a human identity and a review decision. Policy may require one or more independent reviewers and may later express ownership/team/expertise constraints, waivers, and explicit missing/conflicting/stale states. A self-review record is kept distinct from independent human review.

## AI agent review

AI evidence records structured findings with severity, confidence, location, rationale, evidence references, suggested tests/remediation, and uncertainty. Provider/model identity and versioning are mandatory. AI output is analysis, not authority: it cannot approve on behalf of a human, meet a human approval obligation, authorize protected writes, merge, enable auto-merge, or bypass protections. Agreement between agents is not proof.

## Readiness projection

`schemas/reviewer-evidence.schema.json` defines the evidence envelope; `schemas/reviewer-readiness-policy.schema.json` defines conservative policy inputs. `scripts/reviewer_evidence.py` validates evidence and emits a deterministic report-only readiness object. The caller supplies known contributor identities so a contributor cannot be counted as independent even when a self-review record is absent. When `required_self_review` is enabled and contributor identities are supplied, missing contributor attestations are reported explicitly. Team/CODEOWNERS eligibility, waivers, and provider-native review lifecycle operations remain unimplemented and out of scope for this initial offline slice. Policy inputs are versioned, reject unknown fields, enforce strict boolean/integer types, and keep waivers disabled. Evidence validation enforces the supported field set, unique non-empty scope entries, timezone-qualified observation timestamps, SHA/digest formats, and structured finding/attestation constraints. Malformed collections, bindings, iterator failures, and unhashable input values fail closed. Missing, malformed, stale, or incomplete evidence is visible and fails closed. The projection explicitly returns `authorization: not_evaluated`, `approval_granted: false`, and `merge_permitted: false`. It makes no provider calls or writes.

## Validation

Run offline with:

```sh
python -m unittest tests.test_reviewer_evidence
```

The focused tests cover valid human evidence, missing identity, stale head binding, AI approval prohibition, incomplete contributor attestation, self-review independence, strict/versioned policy validation, disabled waivers, unknown fields, malformed inputs, duplicate scope, timestamp/digest validation, unhashable values, and non-authorizing report output.

## Deferred integration

Do not register or activate either capability until #1168 defines the canonical manifest/schema and registration criteria. Do not claim workflow binding until #1175 is resolved and the binding is implemented and verified. Provider reviewer requests/submissions/comments, workflow dispatch, hosted PR validation, enforcement, settings/protection changes, merges, deployments, and mirror propagation are outside this implementation authorization.
