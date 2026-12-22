# Operation identity and evidence engines

## Purpose

This layer extends the read-only integrity foundation introduced in PR #1233. It gives FSA a disciplined way to identify operations, classify warnings, evaluate claims, preserve semantic distinctions, and consume provider observations through bounded adapters.

The five capabilities are logical engines with shared contracts. They should be independently testable but produce one linked evidence record rather than competing status stores.

## Engine responsibilities

### 1. Operation ID engine

- Assign a stable identifier before the first attempt and preserve it across retries and provider hand-offs.
- Keep operation identity separate from idempotency keys, provider-native IDs, commit SHAs, run IDs, and artifact digests.
- Model parent/child operations and retry relationships explicitly.
- Reject malformed identifiers and flag collisions; never silently rewrite an existing identity.
- Define the namespace and uniqueness scope so identical strings from unrelated systems are not assumed to identify the same operation.

### 2. Warning signal engine

- Normalize observations into typed signals with severity, confidence, evidence references, freshness, and optional expiry.
- Deduplicate repeated reports without discarding their source observations.
- Treat incomplete pagination, stale data, clock skew, missing fields, provider disagreement, and repeated operation IDs as distinct signal classes.
- A warning is an investigative lead, not a failed operation and not proof of a loop.

### 3. Conclusive proof engine

Evaluate a named claim against an explicit evidence policy. Results are exactly:

- `proven`: every mandatory evidence requirement is present, fresh, integrity-checked, and verified by an accepted verifier.
- `disproven`: verified evidence directly contradicts the claim under the same declared scope.
- `inconclusive`: evidence is missing, stale, partial, untrusted, conflicting, or outside the verifier's capability.

Every result must cite evidence IDs, evaluator/version, evaluation time, scope, and limitations. A green workflow, API response, matching digest, or repeated identifier alone cannot prove a broader claim such as end-to-end synchronization or causal loop behavior.

### 4. Distinction engine

Apply explicit semantic rules before aggregating statuses or drawing conclusions. At minimum preserve these pairs:

| Concept A | Concept B | Required distinction |
|---|---|---|
| warning | failure | Signal vs. verified failed outcome |
| correlation | causation | Co-occurrence does not establish cause |
| observation | verification | Retrieved data is not independently authenticated |
| identity | authority | An ID does not grant source-of-truth status |
| attempted | completed | Invocation does not prove completion |
| accepted | applied | Provider acceptance does not prove downstream effect |
| digest equality | provenance authenticity | Equal bytes do not prove origin or chain of custody |
| adapter capability | provider support | Declared capability must be confirmed for this provider/version |

The engine should return `distinct`, `equivalent_for_claim`, or `undetermined` with a rule ID and rationale. It must not erase distinctions merely to simplify dashboards.

### 5. Adapter engine

Define a provider-neutral, read-only contract. An adapter declares provider, version, supported read capabilities, endpoint allowlist, pagination behavior, freshness semantics, rate-limit behavior, and redaction policy. Each observation preserves provider-native identifiers and raw-evidence digests alongside normalized fields.

Adapters must report partial/unsupported results explicitly. They must not imply complete enumeration when pagination is incomplete. Initial providers may include GitHub, GitLab, local Git, runner metadata, and artifact stores. No write, merge, sync, deletion, credential export, or conflict-resolution method belongs in this initial adapter contract.

## Shared evidence envelope

See `schema/vendor-evidence.schema.json`. The envelope links one operation identity, one adapter observation, evidence references, optional warning signals, a proof evaluation, and semantic distinction outcomes.

- All timestamps are timezone-aware RFC 3339 date-times.
- Digests are SHA-256 hex strings; a digest proves byte equality only when the compared bytes and scope are defined.
- Evidence references must resolve within the report or its declared evidence store.
- Secrets and raw credentials are prohibited. Redactions must be recorded.
- `execution.network_accessed` and `execution.mutation_enabled` are false for offline core evaluation.

## Trust and safety model

1. Observe before interpreting.
2. Preserve raw provider facts and normalized interpretations separately.
3. Treat missing, stale, partial, or unverifiable data as inconclusive.
4. Never infer authority from recency, popularity, or successful access.
5. Never equate a warning with a failure or a repeated ID with a proven echo loop.
6. Keep provider adapters read-only until separately reviewed and explicitly authorized.
7. Make every conclusion reproducible from versioned schemas, evidence references, and evaluator versions.

## Delivery order

1. Validate the shared vocabulary and schema.
2. Implement deterministic Operation ID and Distinction core logic.
3. Implement Warning Signal classification and Proof evaluation.
4. Add adapter contract conformance tests and offline fixtures.
5. Integrate the resulting evidence into #1233 integrity reports and status checks.
6. Add provider-specific read-only collectors only after pagination, freshness, redaction, and failure-mode tests pass.

## Required adversarial tests

- Reused identifiers across namespaces and legitimate retries.
- Conflicting parent/retry relationships and ancestry cycles.
- Duplicate warning delivery, expiry, stale observations, and clock skew.
- Forged or malformed evidence digests and missing verifier metadata.
- Partial pagination and provider rate limits.
- Conflicting provider observations and scope mismatch.
- Attempted/accepted/completed state confusion.
- Redaction of tokens, authorization headers, and secret-bearing URLs.

## Explicit non-goals

This phase does not prove the live mirror chain is synchronized, does not implement live provider collectors, does not select a canonical winner, and does not perform any provider mutation. Those require separate evidence and staged verification.
