#!/usr/bin/env bash
# SECURITY HOLD: direct credential rotation is intentionally disabled.
#
# This entry point previously accepted raw token values through environment
# variables and wrote them to GitHub Actions secrets. It is unsafe without an
# independently authenticated secret-manager broker and consumer cutover
# verification. Do not restore token inputs or direct secret writes here.
#
# This guard deliberately does not read, inspect, print, transmit, or mutate any
# credential environment variable. Use the approved secret-manager interface
# only after its implementation and authorization tests are reviewed.

set -euo pipefail

printf '%s\n' \
  "Credential rotation is disabled: secure broker handoff is not implemented." \
  "No credential was read, transmitted, stored, changed, or revoked." >&2
exit 1
