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

## Read-only GitHub/GitLab reconciliation

`reconciliation.py` extracts explicit `BUG:` and `CCBUG:` markers and
Bugzilla URLs from normalized GitHub PR / GitLab MR title, description, and
commit-message snapshots. It requires the caller to provide an HTTPS hostname
allowlist for Bugzilla URLs. Each result preserves the source field, exact
reference text, and text offsets so reviewers can inspect provenance.

The parser is deliberately conservative:
- No semantic/fuzzy matching, inferred issue relationships, or provider API calls.
- No PR/MR comments, labels, statuses, Bugzilla changes, or other remote writes.
- Matches are explicit-reference candidates, not proof of resolution or closure.
- Unknown providers, invalid change-request IDs, and malformed commit collections
  fail closed.

Example (offline only):

```python
from reconciliation import reconcile_change_request

result = reconcile_change_request(
    {
        "provider": "github",
        "repository": "org/project",
        "number": 42,
        "title": "Fix BUG:12345",
        "body": "Context and validation details",
        "commits": [{"message": "CCBUG:67890"}],
    },
    allowed_bugzilla_hosts={"bugs.kde.org"},
)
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
