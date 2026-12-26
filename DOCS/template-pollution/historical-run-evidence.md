# Historical Template Propagation Run Evidence

**Evidence snapshot:** 2026-12-26  
**Repository:** `Interested-Deving-1896/fork-sync-all`  
**Workflow:** `.github/workflows/sync-template.yml` (historically identified as workflow ID `278401867` in the workflow registry)

## Purpose and evidentiary standard

This ledger records only provider-returned workflow-run and job metadata that was recoverable during the audit. It is not a complete propagation history, a target-write manifest, or proof that a particular repository or path was modified.

A run is evidence of a workflow execution. A successful `propagate` job is evidence that the job completed successfully. Neither fact, without its complete logs or an immutable per-target/per-file operation record, proves which targets or paths were written.

## Known historical runs

| Run ID | Created (UTC) | Head commit | Propagate job | Conclusion | Evidentiary limit |
|---:|---|---|---|---|---|
| `26429123763` | 2026-05-26 02:39:22 | `6c406c6d1b71355fda7311d23b8e2f521731baa0` | `77798534918` | failure | Job metadata available; log download returned HTTP 410; no per-target write list recovered. |
| `26609126846` | 2026-05-28 23:49:24 | `4471c1a1d743996f4ad4d4a91d19a6ff834353e4` | `78416877056` | success | Job metadata available; log download returned HTTP 410; no per-target write list recovered. |
| `26671134925` | 2026-05-30 01:48:00 | `7068eeff2a0105f5a9bdc1391a5cb3e3d5b9e937` | not returned | cancelled | No job records were returned. |

The May 28 run is a known successful propagation job. It is **not established as the first successful propagation run**, nor is it a proven first-touch boundary for any consumer.

## Additional bounded history observed

A repository Actions query constrained to `event=push`, `branch=main`, and the date range `2026-05-19..2026-12-26` returned `total_count=2500`. The accessible pages in the audit exposed 1,000 records (pages 1–10); later pages in the requested range did not yield additional records through the same connector query. The query is therefore bounded and cannot establish a complete historical inventory.

Within the accessible records, the following November Sync Template runs were observed. All had a failed conclusion:

- `45421870348` — 2026-11-24 15:07:43 UTC — head `59f5b7d198554956f359955ddabbfadae22a50b6`
- `45420055556` — 2026-11-24 14:58:21 UTC — head `2c8af9d92b0e1dc08a5d507ad901ca135fdbdd44`
- `45138616094` — 2026-11-23 08:26:24 UTC — head `17e7b614d603f42a245f2fcaf427bd10d7fb4091`
- `42521683589`
- `41731737242`
- `41720618991`
- `41569438008`

The timestamps and head commits for the final four records are not restated here because they were not revalidated in this evidence pass; retain their run IDs as leads only.

## Retrieval limitations observed on 2026-12-26

1. The GitHub workflow-run list endpoint returned the same 2,500-run collection when queried with `workflow_id=278401867`; the connector response did not demonstrate that the workflow filter had been applied. Do not treat that response as a workflow-specific census.
2. Downloading job logs for the May 26 and May 28 propagation jobs returned HTTP 410. No artifacts or recoverable log payload supplied per-target/per-file operations.
3. The May 30 cancelled run returned no job records.
4. The accessible Actions history was capped at 2,500 total results, with only the first 1,000 records available through the paginated query used in this audit.
5. Commit messages that mention consumer counts, quota guards, or per-consumer loops are not operation manifests and do not prove which repositories or files were changed.

## Required next evidence

To establish a historical first-touch boundary and path provenance, obtain and retain:

- complete workflow-run history for the exact workflow ID, including all pages and attempts;
- durable logs or artifacts for each propagation run;
- a per-run operation manifest containing immutable provider target ID, canonical identity, branch/ref, path, action, source commit/blob digest, resulting commit/blob digest, and timestamp;
- per-file commits grouped by the actual workflow run/operation ID;
- immutable pre-propagation baseline commit/tree for each target; and
- independent verification that the target identity, relationship, and ownership policy match the registry entry.

Until these records are available, classify the target/path relationship as `unknown`. Do not infer a baseline, first successful run, first-touch boundary, or deletion eligibility from timestamps, commit messages, repository names, or matching path names.

## Safety disposition

This ledger is read-only evidence documentation. It does not authorize workflow dispatch, consumer writes, cleanup, deletion, mirror propagation, import/export, credential changes, or production activation. Keep cleanup dry-run/default-deny and preserve unknown cases.
