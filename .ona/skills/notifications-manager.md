---
name: notifications-manager
description: >
  Manage GitHub notifications for the Interested-Deving-1896 org. Use when
  asked to check notifications, triage CI failures, mark notifications as read,
  snooze notifications, open notifications in browser, or run the notifications
  web UI. Triggers on "notifications", "check notifications", "triage",
  "mark read", "notification noise", "CI noise", "notification manager",
  "notify", "unread".
---

# Notifications Manager Skill

## Overview

The notifications tool currently supports read-only CLI listing/filtering/opening
and report-only GitHub Actions workflows. TUI, web UI, acknowledgement, snooze,
and automatic triage are disabled pending canonical #1011 authorization.

**Components:**
- `scripts/notifications.sh` — read-only CLI interface (TUI/write modes blocked)
- `vendor/notifications-ui/index.html` — legacy web UI assets (serving blocked)
- `.github/workflows/notify-manager.yml` — post-resolver triage + manual dispatch

**Token:** Uses `GH_TOKEN` or `SYNC_TOKEN`. Do not infer that token scopes
replace the canonical #1011 authorization gate.

---

## Common tasks

### Check current unread notifications

```bash
GH_TOKEN=$SYNC_TOKEN bash scripts/notifications.sh --list
```

For JSON output (useful for piping to jq or further processing):

```bash
GH_TOKEN=$SYNC_TOKEN bash scripts/notifications.sh --list --json
```

### Auto-triage and acknowledgement (currently blocked)

Automatic triage, mark-read, snooze, the TUI, and the web UI are disabled until
all notification writers are routed through the canonical Global Authorization
Gate (#1011). Do not run these commands or describe them as available:

- `--auto-triage`
- `--mark-read`
- `--snooze`
- `--tui`
- `--serve`

Read-only listing, JSON output, filtering, and opening a notification remain
available.

### Filter by type or repo

```bash
# Only CI activity
GH_TOKEN=$SYNC_TOKEN bash scripts/notifications.sh --filter ci_activity

# Only notifications from a specific repo
GH_TOKEN=$SYNC_TOKEN bash scripts/notifications.sh --filter-repo eggs-gui

# Combine
GH_TOKEN=$SYNC_TOKEN bash scripts/notifications.sh --filter ci_activity --filter-repo fork-sync-all
```

### Trigger the workflow manually

The workflow is report-only. Manual dispatch defaults to listing; auto-triage
and mark-all-read are contained and must not be used as live operations.

---

## Historical triage patterns (reference only)

The former title patterns are retained only as historical classification
examples. They are not eligible for automatic acknowledgement while #1011
authorization is absent.

## Workflow: notify-manager.yml

**Trigger:** manual dispatch or workflow completion; all acknowledgement paths are contained
**Quota cost:** read-only listing; acknowledgement PATCH paths are disabled
**Priority tier:** 4 (LOW) — cancelled first under quota pressure

**Manual dispatch inputs:**
- `action`: `auto-triage` | `list` | `mark-all-read`
- `scope`: `unread` | `all` | `participating`
- `filter_type`: notification reason to filter (blank = all)
- `filter_repo`: repo name substring (blank = all)
- `dry_run`: report without marking read (manual default: `true`)
- `confirm_all`: legacy input retained for compatibility; it does not authorize a live operation

---

## Relationship to existing notification workflows

| Workflow | Current behavior |
|---|---|
| `notify-poller.yml` | Read-only polling; no resolver dispatch. Fails closed if another page exists. |
| `resolve-failures.yml` | Forced dry-run; no repository, workflow, issue, or notification remediation. |
| `clear-notifications.yml` | Forced dry-run; cannot clear live notifications. |
| `notify-manager.yml` | Auto-triage forced dry-run; global mark-all-read disabled. |

All state changes require exact-plan authorization through #1011. A successful
resolver workflow run is not evidence that a notification should be acknowledged.

## Quota impact

Read-only listing costs one notifications API request per scan (ETag caching is
used by the poller). No notification PATCH/PUT should occur in this contained
phase.

---

## Anti-patterns

- Do NOT call `--mark-read`, `--snooze`, `--auto-triage`, `--tui`, or `--serve`;
  these paths are intentionally blocked until #1011 authorization exists.
- Do NOT treat a successful resolver run as permission to acknowledge a thread.
- Do NOT add generic auto-triage patterns. Classification is informational only.
- Do NOT expose the web proxy; the interface is disabled and has no auth layer.
