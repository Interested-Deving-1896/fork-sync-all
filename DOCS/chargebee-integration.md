# Chargebee integration in FSA

**Status:** initial provider qualification and offline contract. The adapter is
not yet connected to a Chargebee account, no credentials have been configured,
and no billing or checkout operations are enabled.

## Why Chargebee belongs behind an FSA provider contract

Chargebee provides subscription billing capabilities spanning customers,
catalog/prices, subscriptions, invoices, payments, usage, hosted checkout and
events. Its REST API uses HTTPS, HTTP Basic authentication (API key as username,
empty password), form-encoded requests and JSON responses. API keys differ
between test and live sites. FSA therefore treats Chargebee as an optional
external billing provider, not as part of the FSA synchronization control
plane.

The provider integration must be reusable by FSA-managed applications and
approved downstream consumers without making FSA itself depend on a Chargebee
account. Provider-specific objects are normalized into FSA billing contracts;
Chargebee remains the source of truth for its own billing records.

## Upstream references and selected assets

- [Chargebee GitHub organization](https://github.com/chargebee)
- [API quickstart](https://www.chargebee.com/tutorials/quickstart/)
- [API getting started](https://apidocs.chargebee.com/docs/api/getting-started)
- [API Explorer](https://api-explorer.chargebee.com/)
- [Startup program](https://www.chargebee.com/startups/)
- [Chargebee.js documentation](https://www.chargebee.com/docs/js)
- [Official OpenAPI specifications](https://github.com/chargebee/openapi)
- [Official SDK catalogue](https://apidocs.chargebee.com/docs/sdks)

Chargebee publishes OpenAPI specifications for API v1 and API v2 with Product
Catalog v1/v2, plus a specification used for SDK generation. Official SDKs are
available for Node.js, Python, PHP, Java, Ruby, .NET and Go. The initial FSA client is a small standard-library, GET-only transport with
injected I/O, site-bound HTTPS host validation, redirect refusal, bounded
timeouts, Basic Auth construction, error classification, and complete
next_offset pagination. It intentionally does not expose mutation methods.
A production SDK choice should be made only after the target FSA execution
environment is confirmed. Pin the SDK version and OpenAPI source revision
before generating or vendoring code.

## Integration layers

1. **Provider registry:** the Chargebee manifest schema and example describe
   provider identity, test/live environment, region, API/catalog version, SDK
   pin, secret reference and disabled capabilities.
2. **Server-side API adapter:** a transport abstraction for customers,
   catalog items/prices, subscriptions, invoices, payments, events and usage.
   It must expose bounded list/retrieve operations first, with complete
   next_offset pagination and exact API/catalog version binding.
3. **Checkout:** server-created hosted-page sessions and Chargebee.js for
   supported embedded checkout. Return URLs are not proof of payment; the
   server must retrieve and verify the hosted-page result and reconcile it with
   subsequent provider events.
4. **Webhook event pipeline:** durable inbox, event-ID deduplication,
   out-of-order handling using resource versions, API-version compatibility,
   replay/retrieval and redacted audit evidence.
5. **Entitlement projection:** deterministic translation of verified
   subscription/item state into provider-neutral FSA entitlements. Unknown,
   stale, disputed or incomplete states must not grant access by default.
6. **Reconciliation and observability:** compare local projections with
   provider state, surface drift, preserve correlation/provenance and redact
   personal/payment information.

## Important Chargebee protocol details

- API requests use HTTP Basic Auth; test and live API keys are distinct.
  Never expose server API keys in Chargebee.js/browser code or repository files.
- List APIs return a next_offset cursor. Continue until the cursor is absent
  and record whether collection completed.
- State-changing POST requests should use the documented
  chargebee-idempotency-key header for safe retries.
- Webhooks may be retried and delivered out of order. Event IDs are unique;
  resource versions can be used to reject stale snapshots. Persist deduplication
  state durably and retrieve current resource/event state when necessary.
- Hosted Pages provide customer checkout and payment-source flows. Use the
  documented hosted-page flow or Chargebee.js embedding; do not embed a hosted
  page URL in an arbitrary iframe or handle raw card details in FSA.
- Webhook source IP ranges are region-specific and may change. IP filtering is
  defense in depth, not a substitute for endpoint authentication and event
  integrity checks.

## FSA safety boundary

The first runnable adapter milestone is read-only and fixture-backed. No
Chargebee account has been connected and no credentials are requested by this
change. The following remain disabled:

- customer or subscription creation/update/cancellation;
- invoice collection, payment capture, refunds, credits or other financial
  operations;
- hosted checkout session creation and customer payment-source management;
- webhook endpoint creation/configuration or public listener activation;
- live customer data retrieval, entitlement enforcement and production rollout.

Test and live environments must be isolated. CI must use mocked HTTP responses
and synthetic fixtures only. A read-only API key, when later authorized, must
be stored outside GitHub source and supplied only to a bounded, read-only
collector. Any write-capable operation requires a separate exact-scope
authorization, idempotency/reconciliation design, audit evidence and sandbox
validation.

## Startup program treatment

The Chargebee startup program is recorded as an optional commercial/resource
consideration, not an engineering dependency or assumed entitlement. Eligibility,
terms, credits and availability must be checked directly with Chargebee before
FSA or any downstream project relies on them.

## Validation and next implementation gate

Run the offline manifest tests:

    python3 -m unittest discover -s integrations/chargebee -v
    python3 integrations/chargebee/validate_manifest.py integrations/chargebee/manifest.example.json

The GET-only adapter is covered by mocked tests for Basic Auth construction,
credential redaction, pagination, repeated cursors, page bounds, rate limits,
HTTP errors, and host restrictions. The event milestone now includes fixture-
backed envelope validation and a SQLite inbox with durable event-ID
deduplication, stale resource-version classification, and deterministic event
ordering. This inbox is not a webhook listener and does not authenticate event
sources or apply billing/entitlement projections. A real test-site connection
requires an approved read-only secret reference and explicit environment
authorization. Checkout, public webhooks, financial mutations and production
activation remain separate gates.
