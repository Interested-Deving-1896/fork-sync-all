#!/usr/bin/env bash
# GET /api/fsa/layout/status
# Read-only inspection of this repository against the canonical FSA layout.
source "$(dirname "${BASH_SOURCE[0]}")/../../lib/fsa-adapter.sh"

role="$(query_param role "source")"
format="$(query_param format "json")"
case "$role" in source|mirror|consumer) ;; *) fsa_error "invalid layout role" 400; exit 0 ;; esac
case "$format" in text|json) ;; *) fsa_error "invalid output format" 400; exit 0 ;; esac

cd "$_FSA_ROOT" || { fsa_error "cannot cd to FSA root" 500; exit 0; }
python3 scripts/fsa-layout-engine.py inspect --root "$_FSA_ROOT" --role "$role" --format "$format"
