#!/usr/bin/env bash
# merge-ready-prs.sh — disabled compatibility entrypoint.
#
# Batch PR merging is deliberately unavailable until a separately scoped
# FSA #1011 authorization is implemented and independently verified.
# Keep this entrypoint credential-free so old local/workflow callers fail safe.

set -euo pipefail
echo "[merge-ready-prs] disabled: PR merges require separate FSA #1011 authorization; no provider API requests were made." >&2
exit 0
