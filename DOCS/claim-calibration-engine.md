# Claim Calibration Engine

The deterministic, read-only evaluator is implemented in \`scripts/claim_calibration.py\`. It consumes structured claims and revision/scope-bearing evidence; it does not rewrite reports, update lifecycle state, approve operations, or replace domain verifiers.

## Input model

Each claim supplies \`claim_id\`, exact \`text\`, \`scope\`, \`kind\`, and (for lifecycle claims) \`asserted_state\`. Evidence supplies \`evidence_id\`, matching \`scope\`, \`state\`, \`verification=verified\`, \`fresh=true\`, and \`coverage\`.

Supported findings are \`supported\`, \`overstated\`, \`understated\`, and \`inconclusive\`. Missing, stale, unverified, cross-scope, or partial evidence cannot establish a complete claim. Negative/absence claims require complete coverage. Non-success states such as `blocked`, `failed`, `stale`, `inaccessible`, `unsupported`, and `unknown` require exact evidence matches. `mergeable` is explicitly treated as an earlier state than `merged`; integration is not treated as proof of merge, and merge is not treated as proof of release or deployment. Unsupported claim kinds remain inconclusive rather than triggering generic natural-language guesses.

The initial implementation deliberately uses structured claim kinds and lifecycle vocabulary rather than trying to infer every assertion from arbitrary prose. It preserves the exact supplied claim text and evidence IDs and emits suggested review findings only.

## Existing ownership

This extends the read-only evidence/proof foundation in \`scripts/vendor_evidence.py\` and the ownership described by #1237, #1255, and #1290. It does not create a new evidence store or reporting system. Registry and workflow binding remain pending #1168/#1175.

Run:

\`\`\`sh
python3 -m pytest -q tests/test_claim_calibration.py
\`\`\`
