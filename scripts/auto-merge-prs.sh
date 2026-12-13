#!/usr/bin/env bash
#
# Deprecated compatibility entrypoint.
#
# Automatic PR merging is disabled. This script remains only so existing
# references fail safely rather than invoking the historical merge engine.
# Any future merge must use a separately scoped, explicitly authorized path.
#
set -euo pipefail
printf '%s\n' \
  '[auto-merge-prs] disabled: no PRs were inspected, queued, updated, or merged.' \
  '[auto-merge-prs] no provider API requests were made.' >&2
exit 0
