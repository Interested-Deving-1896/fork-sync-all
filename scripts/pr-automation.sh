#!/usr/bin/env bash
#
# Deprecated compatibility entrypoint.
#
# The former implementation performed PR writes and could enable auto-merge.
# It is intentionally disabled: callers must migrate to the provider-neutral,
# read-only PR event intake and the #1011 authorization-gated writer contract.
#
set -euo pipefail
printf '%s\n' \
  '[pr-automation] disabled: legacy privileged PR automation is contained.' \
  '[pr-automation] no API requests, labels, comments, reviewer requests, or merges were performed.'
exit 0
