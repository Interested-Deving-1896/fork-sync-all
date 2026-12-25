# Agnostic Evidence-Based Treatment and Latest-State Engines

## Status and purpose

This proposal establishes four complementary, provider-neutral FSA engines:

1. **Agnostic Evidence-Based Treatment Engine (AEBTE)** — turns verified findings into traceable, proportionate treatment recommendations and verifies their outcomes.
2. **Agnostic Latest Commit Engine (ALCE)** — identifies the latest relevant commit within an explicitly declared scope.
3. **Agnostic Latest Head Engine (ALHE)** — identifies the observed head of an explicitly named branch or ref.
4. **Agnostic Latest Merge Engine (ALME)** — identifies the latest completed merge event within an explicitly declared scope.

The first implementation tranche is a versioned evidence contract, documentation, synthetic fixture, and offline schema tests. It is not a live provider collector, remediation executor, merge executor, or workflow activation.

## Shared principles

- Every result is scoped to an explicit provider-qualified repository/object identity and a declared query boundary.
- Preserve exact full commit SHAs, immutable provider object IDs, branch/ref names, event IDs, and provider timestamps where available.
- Record collection time separately from provider-authored/committed/merged time.
- Preserve evidence provenance, pagination/completeness, freshness, and limitations.
- Never infer missing evidence as success, absence, deletion, or a completed operation.
- Never infer authority from recency alone.
- Deterministic selection requires a declared ordering and tie policy. If candidates cannot be ordered reliably, return `ambiguous` or `incomplete`, not a guessed winner.
- Every engine is read-only in this tranche. Every contract sets `execution_enabled: false`.
- FSA Global Authorization Gate #1011 remains authoritative. A recommendation, latest-state result, or green-looking report is not an authorization.

## Engine 1 — Agnostic Evidence-Based Treatment Engine (AEBTE)

### Meaning of treatment

“Treatment” means the evidence-based disposition or remediation of an engineering finding (for example, a failed validation, stale reference, integrity mismatch, policy violation, or synchronization conflict). It does not mean automatic mutation.

### Responsibilities

- Ingest findings from authoritative specialist engines and normalized evidence collectors.
- Validate that every finding has supporting evidence references, a scope, an observed time, and a stated confidence.
- Distinguish confirmed, probable, inconclusive, contradicted, and stale findings.
- Classify severity, impact, urgency, recurrence, and affected scope without overstating certainty.
- Recommend no action, gather more evidence, monitor, request human decision, or prepare a bounded remediation proposal.
- Explain why a proposed treatment is proportionate, which evidence supports it, what assumptions remain, and how success would be independently verified.
- Record accepted/rejected/deferred treatment decisions and outcome evidence as separate events.

### Boundaries

AEBTE does not overwrite the authority of the source engine, suppress findings because another source disagrees, self-approve its recommendation, or execute repository/provider writes. Destructive, security-sensitive, protected, or externally visible treatments require a separate operation-specific authorization and domain executor.

## Engine 2 — Agnostic Latest Commit Engine (ALCE)

### Responsibilities

- Select the latest relevant commit from a complete, explicitly bounded candidate set (for example, a branch history window, a PR head, or a provider-returned commit collection).
- Preserve full SHA, repository identity, parent SHAs, author/committer timestamps, provider observation time, and source evidence.
- State the selection basis: branch ancestry, provider ordering, timestamp, or caller-specified scope.
- Distinguish “latest observed commit” from “latest commit on a branch” and “latest commit in repository history.”
- Return incomplete/ambiguous when history is shallow, paginated incompletely, cross-fork identity is unresolved, or ordering cannot be proven.

### Reuse

ALCE consumes the Commit Lifecycle Engine, Commit Checks & Status collectors (#1113, #1114, #1120, #1482), and their normalized evidence. It does not recollect checks or statuses, replace commit lifecycle classification, or create a competing commit writer.

## Engine 3 — Agnostic Latest Head Engine (ALHE)

### Responsibilities

- Resolve the observed head of an explicitly named provider-qualified branch/ref.
- Preserve the exact ref name, full head SHA, object type, repository identity, observation time, and ref-read evidence.
- Distinguish branch head from a PR/MR head, tag target, default-branch designation, and a commit merely observed in history.
- Detect ref movement between related observations and report stale/mismatched pins.
- Return unknown/incomplete when the ref cannot be read, permissions are insufficient, or the provider cannot establish the exact object identity.

### Reuse

ALHE composes existing branch/ref and topology observations, including Branch Topology Engine (#903), layered PR/MR/Branch/Head Gates (#1607), and provider-native ref evidence. It does not update refs, refresh PR branches, rebase, rebuild branches, or decide which branch ought to be authoritative.

## Engine 4 — Agnostic Latest Merge Engine (ALME)

### Responsibilities

- Identify the latest *completed merge event* in a declared repository, target-branch, PR/MR, or time-window scope.
- Preserve merge event identity, source PR/MR identity, target branch, merge method where supplied, merged timestamp, resulting merge/squash commit SHA, and provider evidence.
- Distinguish completed merge events from merge candidates, mergeability, readiness, auto-merge requests, queued merges, closed-without-merge items, and branch updates.
- Treat a non-null merge commit reference alone as insufficient proof that a PR/MR was merged; require an authoritative completed state/event and consistent identity.
- Return incomplete/ambiguous when event enumeration or ordering is incomplete or provider evidence conflicts.

### Reuse

ALME consumes provider merge-event/PR/MR lifecycle evidence and composes with Agnostic Ready-to-Merge Engine (#1649). ARTM evaluates readiness; ALME observes completed historical outcomes. ALME never approves, queues, auto-merges, or merges anything.

## Shared result contract

Each result records:

- schema version, engine ID, request ID, provider, repository identity, and query scope;
- selection/evaluation status: `selected`, `none`, `ambiguous`, `incomplete`, or `unsupported`;
- selected object identity, when proven;
- candidate count and candidate evidence references;
- observation timestamp, source timestamps, and freshness policy/result;
- evidence completeness, pagination status, provenance, and limitations;
- deterministic ordering/tie policy and explanation;
- execution-disabled invariant.

AEBTE adds finding, confidence, severity, rationale, recommended treatment, approval requirements, and verification criteria. ALCE, ALHE, and ALME use typed selected-object details and must not conflate their object classes.

## Cross-engine coordination

AEBTE may consume findings from ALCE, ALHE, ALME, ASE, Commit Lifecycle, Commit Checks & Status, Branch Topology, PR/MR gates, and ARTM. The latest-state engines provide evidence and selection; they do not decide treatment authority.

ASE (#1668) may consume all four engines as evidence producers. It remains the synchronization coordinator and does not replace their domain-specific selection rules.

## Delivery stages

1. **Contract** — this document, JSON Schema, synthetic fixture, and offline tests.
2. **Offline selectors** — deterministic selectors over normalized synthetic candidate sets, with ambiguity, stale evidence, incomplete pagination, and tie cases tested.
3. **Provider adapters** — read-only GitHub/GitLab evidence adapters reusing existing collectors and preserving provider IDs.
4. **Integration** — register through the canonical engine registry (#1168) and workflow bindings (#1175); do not create a parallel registry or dispatcher.
5. **Treatment recommendations** — AEBTE consumes authoritative findings and produces reviewable, non-executable treatment proposals.
6. **Independent verification** — exact-head CI, specialist contract tests, independent review, and staged shadow-mode comparison before any operational adoption.

## Safety and authorization

- No provider writes, remediation, branch/ref updates, approvals, merges, dispatches, releases, deployments, credential/settings changes, or mirror propagation are part of this tranche.
- A latest-state result is an observation, not a mutation request.
- AEBTE recommendations are not permission to execute them.
- Missing, stale, contradictory, or incomplete evidence fails closed.
- Independent review and exact-head validation are required before merge consideration.
- #1011 remains authoritative for all future operations.


## Offline selector implementation

The second tranche adds `scripts/agnostic_evidence_latest_state.py`, a pure-Python offline module:

- `select_latest_commit` requires complete history, full SHAs, and a unique ancestry-proven descendant. It does not choose by timestamps; divergent or duplicate candidates are ambiguous.
- `select_latest_head` requires an exact ref and a consistent full SHA across observations of that ref. Conflicts and incomplete reads fail closed.
- `select_latest_merge` considers only authoritative `merged`/`completed` events with event identity, source change, target ref, and valid completion time. Queued/open/mergeable candidates are ignored; tied latest events are ambiguous.
- `recommend_treatment` requires evidence and completeness, routes uncertain or contradictory findings to evidence gathering/human decision, and always marks approval as required and execution disabled.

These functions accept normalized caller-supplied evidence only. They do not call GitHub/GitLab, infer provider completeness, execute treatments, or authorize actions. The selector tests are isolated from provider credentials and network access.
