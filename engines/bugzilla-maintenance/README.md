# Bugzilla Maintenance Engine

FSA's provider-neutral, policy-driven maintenance planner, informed by KDE's
Bugzilla maintenance bot (https://invent.kde.org/niccolove/bugzilla-bot) and
the inspectable KDE sysadmin implementation
(https://gitlab.com/openos-project/kde-ecosystem-deving/kde-groups/sysadmin/bugzilla-bot).

This milestone is offline and proposal-only. It models KDE-style NEEDSINFO
reminder/closure timing and conservative crash, wishlist, duplicate-pressure,
and version-lifecycle signals as human-review recommendations only.

## Read-only REST adapter

`adapter.py` provides GET-only Bugzilla REST access for search, report,
history, and comments. HTTPS and an explicit host allowlist are mandatory;
redirects, URL credentials, and non-standard ports are rejected. An optional
API key is read from `BUGZILLA_API_KEY` and sent in a header only. CI uses
mocked transport; the planner makes no live requests.

## Read-only GitHub/GitLab reconciliation

`reconciliation.py` extracts explicit `BUG:` / `CCBUG:` markers and
allowlisted HTTPS Bugzilla URLs from normalized PR/MR title, description, and
commit-message snapshots. Results preserve source field, exact text, and
offsets. There is no fuzzy matching, provider fetch, or remote write. A match
is a candidate, not proof of resolution.

## Human-review queue

`review_queue.py` deduplicates explicit candidates by provider, repository,
change-request number, and Bugzilla ID while retaining evidence provenance.
It initializes each item as `pending`. `record_disposition` returns a copied
entry with an appended reviewer, rationale, and disposition audit event
(`accepted`, `rejected`, or `needs_more_evidence`). This is an offline
in-memory contract only: it does not persist records, verify reviewer identity,
fetch current issue state, or write to GitHub, GitLab, or Bugzilla.

## Safety and operating boundary

- Disabled by default; example policy is dry-run.
- No credentials, scheduler, webhook listener, or mutation adapter is enabled.
- Every planner recommendation and correlation candidate requires human review.
- Project-owned support matrices are required; do not globally infer support
  policy from KDE Plasma's lifecycle.
- Live access requires a separately approved instance allowlist,
  least-privilege credential provisioning, and a verified provider sandbox.

The upstream project is a behavioral reference, not a runtime dependency.
No upstream Ruby implementation is copied or executed.
