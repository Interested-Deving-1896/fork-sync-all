#!/usr/bin/env bash
# POST /api/github/org/permissions
# Body: {"org":"...","team":"...","permission":"push|pull|admin|maintain|triage","dry_run":true}
#
# Organization/team permission mutation is contained at this adapter's writer
# boundary. The shared #1011 gate currently permits plan-only and denies live.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
source "$REPO_ROOT/lib/adapter.sh"

auth_check

body="$(request_body)"
[[ -z "$body" ]] && { respond_error 400 "empty request body"; exit 0; }

uaa_1011_writer_gate_json "uaa.github.org.permissions" "$body"
exit 0
