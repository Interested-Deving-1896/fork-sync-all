#!/usr/bin/env bash
# POST /api/github/releases/create
# Body: {"repo":"owner/name","tag":"v1.0.0","title":"...","body":"...","dry_run":true}
#
# Release creation is contained at this adapter's writer boundary. The shared
# #1011 gate currently permits plan-only responses and denies every live write.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
source "$REPO_ROOT/lib/adapter.sh"

auth_check

body="$(request_body)"
[[ -z "$body" ]] && { respond_error 400 "empty request body"; exit 0; }

uaa_1011_writer_gate_json "uaa.github.releases.create" "$body"
exit 0
