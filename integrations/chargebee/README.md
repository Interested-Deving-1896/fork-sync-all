# FSA Chargebee provider integration

**Status:** provider qualification and offline contract only. No Chargebee credentials, API calls, checkout sessions, webhook listener, customer records, subscriptions, invoices, payment operations, or production activation are implemented here.

Chargebee is an optional billing-provider adapter behind FSA provider-neutral contracts. It must not become a mandatory dependency of FSA or alter repository synchronization, mirror authority, release, or deployment workflows.

## Official upstreams

- Chargebee organization: https://github.com/chargebee
- Quickstart: https://www.chargebee.com/tutorials/quickstart/
- API getting started: https://apidocs.chargebee.com/docs/api/getting-started
- API Explorer: https://api-explorer.chargebee.com/
- Startup program: https://www.chargebee.com/startups/
- JavaScript integration docs: https://www.chargebee.com/docs/js
- OpenAPI specifications: https://github.com/chargebee/openapi
- Official SDKs: Node.js, Python, PHP, Java, Ruby, .NET, and Go.

## Proposed FSA components

| Component | Responsibility | Initial posture |
|---|---|---|
| Provider registry | Identity, API/catalog version, environment, capabilities, SDK pin and policy | Offline manifest only |
| Server-side API adapter | Bounded customer/catalog/subscription/invoice reads | GET-only transport implemented; resource coverage pending |
| Checkout adapter | Hosted Pages / Chargebee.js hand-off and completion reconciliation | No live checkout |
| Webhook ingress | Event authentication, deduplication, ordering, replay and reconciliation | No listener |
| Entitlement projection | Map verified subscription/item state to FSA consumer entitlements | Read-only projection design |
| Reconciliation engine | Compare local projection with provider state and surface drift | Fixture-only |
| Observability | Redacted audit events, correlation IDs, metrics and traces | Schema/design only |

The initial client is server-side and GET-only, with injected transport for offline tests, HTTPS Chargebee host validation bound to the configured site, redirects disabled, bounded timeouts, redacted credential representation, HTTP error classification, and bounded next_offset pagination. It is not yet connected to a live site.

The event milestone now includes strict event-envelope normalization and a SQLite-backed inbox. Event IDs are unique, duplicate deliveries return `duplicate`, lower resource versions are retained but marked `stale`, and accepted events can be read in deterministic resource-version order. This is an offline storage primitive, not a webhook endpoint or authenticity check. It does not apply entitlement or billing projections. Before any production use, event authenticity, encrypted storage, retention, privacy, and transactional projection semantics must be separately designed and authorized.

Mutations such as customer creation, checkout, subscription changes/cancellation, refunds, payment collection, credit notes, and webhook endpoint management require separate capability approvals.

## Security and correctness requirements

1. **Secret isolation:** API keys are environment-specific HTTP Basic Auth usernames with an empty password. Keep keys in an approved secret manager; never place them in browser JavaScript, manifests, fixtures, logs, URLs, or repository contents. Test and live keys must be separate.
2. **Least privilege:** use read-only keys for discovery/reconciliation. Mutating capabilities are disabled unless separately authorized. Do not use Full-Access keys for routine reads.
3. **HTTPS and host binding:** derive the API host only from a validated site and approved Chargebee region; reject arbitrary URLs, redirects to other hosts, and caller-controlled base URLs.
4. **Idempotency:** every retried state-changing POST must carry a unique chargebee-idempotency-key; never retry an ambiguous mutation without a stable key and reconciliation.
5. **Pagination:** follow next_offset until absent; preserve page counts and completion status. Never label a truncated result complete.
6. **Rate limits/retries:** honor provider rate-limit responses and retry guidance; use bounded backoff, jitter, deadlines, and retry budgets. Avoid retrying non-idempotent requests without idempotency.
7. **Webhook delivery:** acknowledge only after durable acceptance. Deduplicate by event ID, handle retries and out-of-order delivery, and compare resource_version before applying snapshots. Retrieve current provider state when necessary.
8. **Webhook trust:** the inbox accepts untrusted fixtures only. A future ingress must authenticate the source and validate event integrity, including authenticated API retrieval where required. Source-IP allowlists are supplementary, not sole authentication.
9. **Checkout/PCI boundary:** use Chargebee-hosted checkout or supported Chargebee.js embedding; do not create a home-grown card-data form or embed hosted-page URLs in arbitrary iframes. Never collect or store PAN/CVV in FSA.
10. **Data minimization:** persist only fields needed for billing state and entitlements; redact customer/payment personal data from logs and audit artifacts. Define retention and deletion handling before live use.
11. **Environment separation:** test and live sites, keys, webhook endpoints, callback URLs, and data stores must be isolated and explicitly labeled.
12. **No financial side effects in CI:** tests use mocks/fixtures only; no CI workflow may create customers, subscriptions, invoices, payment intents, refunds, or checkout sessions.

## Normalized FSA domain model

The adapter should map provider objects into provider-neutral records without pretending that Chargebee IDs are FSA identities:

- BillingAccount: provider/site identity and external customer ID.
- CatalogItem / CatalogPrice: external item and price IDs, currency, interval, tax flags, and effective dates.
- Subscription: external ID, status, items, quantities, current term, trial/cancellation state, and resource version.
- Invoice / CreditNote: external ID, status, amount/currency, timestamps, and redacted line-item summary.
- PaymentObservation: status and external transaction reference only; never card data or payment credentials.
- Entitlement: FSA product/feature key, source subscription/item, effective interval, and evidence reference.
- ProviderEvent: event ID/type/API version, occurrence time, resource version, and deduplication disposition.

Keep money as integer minor units plus ISO currency; do not use binary floating point. Preserve provider timestamps and resource versions with documented units. Unknown provider states map to unknown, not to assumed active/paid states.

## Phased implementation

1. Contract: provider manifest, schema, offline validation and documentation.
2. Read-only adapter: mockable transport, test-site configuration contract, customer/catalog/subscription/invoice retrieval and pagination completeness.
3. Event pipeline: fixture-backed envelope validation, durable inbox, event-ID deduplication, resource-version ordering and stale-event classification implemented; authenticated ingress and replay policy remain gated.
4. Checkout: hosted-page/Chargebee.js integration with server-created sessions and post-return server-side verification.
5. Entitlements: deterministic normalized projection and consumer contract.
6. Mutations: separately gated idempotent operations with explicit authorization, audit, sandbox test evidence and rollback/reconciliation plan.
7. Production: separate approval after security, privacy, financial-control, legal/tax and operational review.

## Validation

Run `python3 -m unittest discover -s integrations/chargebee -v` and `python3 integrations/chargebee/validate_manifest.py integrations/chargebee/manifest.example.json`.

A valid manifest establishes only internal configuration consistency. It does not prove account ownership, credential validity, API availability, compliance, or authorization to transact.
