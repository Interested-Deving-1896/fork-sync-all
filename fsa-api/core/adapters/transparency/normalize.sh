#!/usr/bin/env bash
# Offline CLI entrypoint for the Auditable Open Public Transparency Engine.
# Reads one JSON event from stdin; writes a normalized record to stdout.
# Intentionally not registered as an HTTP route while route-level auth is unverified.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../../.." && pwd)"
exec python3 "${ROOT}/fsa-api/core/engines/transparency/normalize.py" "$@"
