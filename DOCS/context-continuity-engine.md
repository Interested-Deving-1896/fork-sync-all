# FSA Context Window / Context Continuity Engine

Tracking: [FSA issue #1330](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1330)

## Purpose

The **Context Window Engine** (canonical capability name: **Context Continuity Engine**) preserves the working state needed to resume long-running, multi-agent and multi-repository tasks after a context-window boundary, process restart, or agent handoff. It is provider- and model-neutral.

This is a portable engineering capability, not a mechanism for enlarging a model's actual context window and not a replacement for a chat product's private memory system.

## Current implementation slice

\`scripts/context-continuity.py\` provides an offline, standard-library-only local tool:

- validates versioned JSON context bundles;
- validates task/work-state labels and stable record IDs;
- computes a canonical SHA-256 content digest (integrity check only, not a signature or proof of authorship);
- rejects credential-bearing field names and common token/private-key/credential-bearing URL patterns;
- compacts optional records under a serialized character budget, retaining all \`critical\` records;
- deterministically orders retained records and records omitted IDs, the budget, and lossy status;
- supports canonical JSON import/export by ordinary file input/output.

Run:

\`\`\`sh
python3 scripts/context-continuity.py examples/context-bundle.example.json --print-digest
python3 scripts/context-continuity.py examples/context-bundle.example.json --max-chars 4096 --output /tmp/context-bundle.compact.json
pytest -q tests/test_context_continuity.py
\`\`\`

## Bundle semantics

The schema is \`schema/context-bundle.schema.json\`. A bundle carries:

- stable context and task identifiers, scope, owner and source timestamp;
- the original task goal, constraints, approvals/denials, decisions and unresolved questions;
- records with explicit lifecycle state, priority, criticality, provenance class and source references;
- optional extension fields, which are preserved rather than silently discarded;
- an optional digest and compaction report.

The engine must preserve the difference between user instruction, provider observation, tool result, model-generated summary, inference and unverified claim. A source reference is a pointer, not proof that the source is authentic or current.

## Compaction and fidelity

Compaction never silently drops critical records. If critical content alone exceeds the requested budget, the command fails without emitting a compacted result. Omitted non-critical record IDs and the lossy flag are explicit. The compaction algorithm and ordering are deterministic for the same input and budget.

The current budget is a serialized character budget, **not a model-token budget**. Tokenizer-specific estimates belong in optional adapters and must declare their tokenizer/version and estimation limits.

## Security and privacy

- Never place passwords, PATs, OAuth tokens, session cookies, private keys, authorization headers, or credential-bearing URLs in bundles.
- The local scanner is defense in depth, not a complete DLP system. It cannot guarantee detection of every secret format or obfuscated value.
- Do not treat the SHA-256 digest as authentication, a digital signature, encryption, or proof of provenance.
- This initial tool has no remote store, synchronization, agent API, encryption-at-rest, key management, retention scheduler, or deletion workflow.
- Context bundles can contain sensitive project or user information. Store them only in an approved access-controlled location; apply the owning system's retention and deletion policy.
- Do not place bundles in public repositories, public workflow artifacts, issue comments, or untrusted agent prompts.

## Ownership and integration boundaries

- #1168 remains the sole engine registry; registration and workflow binding are pending.
- #1237 remains the operation identity, authenticated evidence and proof boundary.
- #1324 remains the requested-capability and implementation-sequencing owner.
- #1029 remains the dependency graph owner.
- #1011 remains the sole authorization authority.
- #962 remains the lifecycle owner.

The engine does not create tasks, decide approvals, authorize operations, schedule agents, dispatch workflows, execute provider operations, merge PRs, or declare work verified. It carries references to canonical records; it does not replace them.

## Not yet implemented

- agent/runtime adapters and declared capability negotiation;
- token-counting adapters and context-slice selection;
- encrypted local persistence and secure key lifecycle;
- authenticated remote stores and access-control enforcement;
- signed provenance/attestation and trust-root management;
- semantic round-trip fidelity reports across real agent adapters;
- canonical engine-manifest registration and workflow binding;
- integration with FSA dashboard, UAAPI, BDFS, or chat providers.

These capabilities must be implemented and independently tested before the engine can be described as operational end-to-end.
