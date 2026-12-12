# Gmail-derived workload scheduling, provider entitlement, and reviewer readiness

## Source basis and limits

This policy slice is derived from two Chromium-dev messages dated 30 November 2026:

- **“Be a Good Chrome Citizen: Schedule Your XS & Non-Urgent CLs Off-Peak!”** describes scheduling already-Ready to submit extra-small and non-urgent Chromium changes into the Mountain View 7:00–11:00 PM Pacific quiet window. It documents Gerrit UI and git cl commands, says the timer is same-day (a recurring nightly window was described as forthcoming), and limits the feature to Google-internal Gerrit instances and eligible Google-linked accounts.
- **“Request to join Google Gemini Enterprise”** reports an Antigravity error stating that no Gemini Enterprise license was found or auto-assignment was disabled. The reply says, with the qualification “AFAIK”, that the responder was not aware of Google sponsoring open-source Chromium for Gemini access; contributors generally bring their own agents, with different providers used by different contributors.

These messages do **not** establish that FSA has access to Chromium Gerrit's scheduling feature or a Gemini Enterprise license. FSA must not copy internal Gerrit commands, infer provider entitlement, or treat one respondent's qualified statement as universal proof about Google's licensing.

## Integration decision

This is a provider-neutral policy contract and offline reference implementation, not a new scheduler, provider registry, credential store, or authorization authority. Integrate it with the existing runner-capacity/admission controls, config/workflow-priority-tiers.yml, config/agent-budget.yml, the AI harness/agent profiles, the common authorization gate, and the Self-Operation lifecycle. The module in scripts/gmail_derived_policy.py has no network, dispatch, filesystem, credential-read, or workflow-schedule side effects.

## Adaptive workload scheduling contract

1. Map the canonical FSA priority tiers without duplicating the registry: tier 1 → critical, tier 2 → high, tier 3 → normal, and tier 4 → normal unless the caller separately marks the work explicitly deferrable.
2. Critical and high-priority work—including security, incident response, required CI, release blockers, and mandatory checks—must run immediately and must never be delayed by quiet-hours policy.
3. Low priority is not equivalent to deferrable. Only explicitly marked deferrable work may move to a configured quiet window. The policy helper does not replace the existing capacity governor or admission decision.
4. Quiet windows use an IANA timezone (including daylight-saving transitions), configurable local start/end, and eligible weekdays. The Chromium 7–11 PM America/Los_Angeles window is an example profile, not a global FSA default.
5. Before deferral, enforce a maximum deferral and deadline. If the next eligible window misses the deadline or exceeds the deferral bound, reject the deferral rather than silently queueing late work.
6. At execution time, the caller must revalidate capacity, queue admission, dependencies, source revision, policy/authorization, and idempotency. A scheduling decision is not permission to execute.
7. Capacity shortage uses bounded retry/backpressure; add fairness, deduplication, jitter, expiry, and explicit operator override in the integrating queue adapter. Do not duplicate existing runner capacity accounting.
8. The reference function only returns run_now, defer, or reject; it never creates a queue entry or changes a workflow schedule.

## Provider entitlement and access contract

Keep provider, product, model, harness, agent, runner, and entitlement owner distinct. A provider record should capture:

- provider/product/model/harness/agent/runner identity;
- owner class (individual, organization, sponsored, or unknown);
- entitlement state (available, unavailable, not_entitled, pending_verification);
- integration state (supported, documented_only, unsupported);
- credential **reference** only (never secret value), allowed data classification, auth method, region/network/retention constraints, and native spend unit in the owning registry;
- evidence timestamp, provenance, and freshness policy.

A provider is usable only with explicit available entitlement, supported integration, complete identity, fresh evidence, and a credential reference (never a secret value). Credential presence or a provider appearing in a model list does not prove license entitlement. The existing agent-budget registry governs spend/capacity observations in native units; it is not proof of product licensing or account entitlement. The policy's simple secret-value pattern check is only a guardrail, not a general-purpose secret scanner. Never silently fall back to another provider/model when access is missing; surface a blocked state and require an explicit authorized choice.

The Chromium Gemini email is evidence of a reported access failure for one user/project, not evidence that FSA should provision Gemini Enterprise or that every Google account is unlicensed. FSA does not provision licenses or change provider credentials under this implementation.

## Reviewer-readiness contract

Before an agent-authored change is presented as review-ready, require:

- bounded scope and rationale;
- source revision / commit provenance;
- reproducible test evidence (including explicit “not run” where applicable);
- compatibility impact;
- known risks;
- unresolved blockers (explicitly “none” when none remain);
- accountable human reviewer / CODEOWNER path.

The authoring agent should do the work needed to reduce reviewer effort: inspect relevant code and tests, run available offline checks, explain design trade-offs, keep diffs focused, and distinguish facts from assumptions. Readiness is a completeness gate, not an approval; it never replaces human review or required checks.

## Offline verification

Run from the repository root:

    python3 -m unittest tests.test_gmail_derived_policy -v

Tests cover canonical tier mapping and explicit deferral opt-in, priority non-deferral, weekday-aware overnight and local quiet windows, invalid window boundaries and naive timestamps, normal-vs-deferrable behavior, deadline and capacity outcomes, explicit/stale/missing entitlement, unsupported integration, secret-value guardrails, invalid evidence-age policy, and reviewer evidence completeness.

## Rollout boundary

This change does not activate scheduling, alter any cron, modify credentials or licenses, dispatch workflows, merge PRs, or write to downstream mirrors. Integrating runtime adapters and enabling live queue behavior require separate review and authorization under the global control-plane gate.
