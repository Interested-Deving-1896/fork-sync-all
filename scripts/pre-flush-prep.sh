#!/usr/bin/env bash
# TEMPORARY FAIL-CLOSED CONTAINMENT:
# Provider mutations are disabled pending independent review and an operation-bound
# authorization decision under FSA #1011. This guard intentionally precedes all
# environment checks, token handling, helper sourcing, and provider/API calls.
printf '%s\n' '[FSA #1011] This writer entrypoint is disabled; no provider operations were performed.' >&2
exit 0
