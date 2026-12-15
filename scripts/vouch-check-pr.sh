#!/usr/bin/env bash
# FSA #1011 fail-closed compatibility entrypoint.
# This script intentionally does not inspect credentials, source helpers,
# contact providers, or mutate PR state.
printf '%s\n' '[FSA #1011] vouch-check-pr is disabled; no provider operations were performed.' >&2
if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
  printf '%s\n' 'status=disabled' >> "$GITHUB_OUTPUT"
fi
exit 0
