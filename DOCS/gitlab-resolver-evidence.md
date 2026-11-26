# GitLab CI resolver evidence contract

The GitLab branch of `scripts/resolve-ci.sh` must distinguish a verified empty
pipeline list from an API failure or an incomplete observation.

## Required observations

- A configured repository inventory must parse successfully and contain at
  least one repository. An absent, malformed, or empty inventory blocks the
  scan; it is not replaced with an unverified API-enumeration fallback.
- Project lookup must return HTTP 200 and a JSON object with a positive numeric
  project ID, a non-empty `path_with_namespace`, and a non-empty
  `default_branch`. A missing branch is not guessed to be `main`.
- Pipeline lookup must return HTTP 200 and a JSON array. An empty array is a
  verified `no_pipeline`; malformed JSON, a non-array response, or a malformed
  latest pipeline is incomplete evidence.
- Transport failures, non-200 responses, malformed payloads, and budget
  exhaustion increment the incomplete count. Those repositories are never
  considered retry candidates.
- The summary exposes `scan_complete`, `incomplete`, and `errors`. The
  resolver exits non-zero when any target is unverified or the requested
  repository filter matches nothing.

## Mutation boundary

This contract is an observation-integrity fix, not an authorization system.
It does not grant permission to retry pipelines. Existing live retry behavior
remains subject to the repository's separate global execution/mutation
deferral. No live GitLab API request or retry is part of the offline tests.

## Offline tests

```sh
python3 -m pytest tests/test_gitlab_resolver_evidence.py -v
```
