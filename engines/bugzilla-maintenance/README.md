# Bugzilla Maintenance Engine

FSA's provider-neutral, policy-driven maintenance planner, informed by KDE's
Bugzilla maintenance bot (https://invent.kde.org/niccolove/bugzilla-bot) and
the inspectable KDE sysadmin implementation
(https://gitlab.com/openos-project/kde-ecosystem-deving/kde-groups/sysadmin/bugzilla-bot).

This milestone is offline and proposal-only. It normalizes Bugzilla reports
and models KDE-style NEEDSINFO as a two-stage review: consider a reminder
after 15 days, then consider closure only after a further 15 unanswered days
following a bot-authored reminder. A 365-day legacy guard prevents disturbing
very old reports. Conservative crash/wishlist and duplicate-pressure signals
are recommendations only.

## Read-only REST adapter

`adapter.py` provides GET-only access to Bugzilla's REST API. It supports
search, individual report retrieval, history, and comments. It deliberately
has no create, update, delete, comment, assignment, status, severity, or
priority methods.

- HTTPS is mandatory; hosts must be explicitly allowlisted by the caller.
- Non-standard ports, URL credentials, query strings in the base URL, and
  redirects are rejected.
- The optional API key is read from `BUGZILLA_API_KEY` and sent only in the
  `X-BUGZILLA-API-KEY` header. Never commit credentials.
- Requests have a bounded timeout. Errors are sanitized and response bodies
  are not included in exception messages.
- The planner never makes live requests; CI exercises the adapter only with a mocked transport.

Example (explicit host allowlist; no live request is made by this example):

```python
from adapter import BugzillaReadOnlyClient

client = BugzillaReadOnlyClient(
    "https://bugs.example.org",
    allowed_hosts={"bugs.example.org"},
)
# client.search_bugs({"status": "UNCONFIRMED", "limit": 50, "offset": 0})
```

## Safety and operating boundary

- Disabled by default; example policy is dry-run.
- No credentials, API calls, scheduler, webhook listener, or mutation adapter
  are enabled by this change.
- Every planner recommendation requires human review.
- Project-owned support matrices are required; do not globally infer support
  policy from KDE Plasma's lifecycle.
- Preserve issue IDs, timestamps, rule version, evidence, and reviewer
  disposition in future audit records.
- Live access requires a separately approved instance allowlist, least-
  privilege credential provisioning, and a verified provider sandbox.

The upstream project is a behavioral reference, not a runtime dependency.
No upstream Ruby implementation is copied or executed.
