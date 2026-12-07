# FSA Loop Detection & Prevention Engine

## v1 implementation slice

The provider-neutral detector in `scripts/loop-detection-engine.py` is an
**observe-only** primitive. It accepts one normalized operation event as JSON
on stdin, compares it with a bounded local JSONL journal, emits a structured
classification, and records only normalized metadata.

```sh
printf '%s\n' '{"operation_id":"op-1","actor":"agent:ci","engine":"audit","provider":"github","action":"fetch-file","target":"owner/repo/path","request_fingerprint":"sha256:0123456789abcdef0123456789abcdef","timestamp":"2026-12-07T12:00:00Z"}' \
  | python3 scripts/loop-detection-engine.py --state "$RUNNER_TEMP/fsa-loop-events.jsonl"
```

### Safety and semantics

- Default threshold: three identical scoped operations within 15 minutes.
- A scope includes actor, engine, provider, action, target, and a precomputed
  request fingerprint. Similar operations by another actor or against another
  target do not combine.
- A changing cursor, progress marker, response fingerprint, or resulting state
  resets the no-progress sequence. This protects advancing pagination and
  genuinely progressing work.
- Only digests and bounded correlation metadata are accepted. Raw payload,
  request-body, response-body, token, and secret fields are rejected.
- Journal writes are atomic and bounded by `--max-events`.
- Malformed input or journal state fails closed with exit code 2.
- Detection is advisory: output is always `record-and-continue`. No run,
  queue, workflow, API operation, repository, or mirror is cancelled or changed.

### Integration status

This is the first deterministic detector slice, not the complete #1035
acceptance scope. It does not yet classify dispatch ancestry, retry storms,
polling stalls, mirror-origin cycles, or external agent tool-call streams unless
an adapter emits normalized events. Adapters and shared operation-contract
adoption must be added incrementally after this primitive's offline tests pass.
