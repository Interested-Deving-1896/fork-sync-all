# Full Pipeline workflow-role registry

The machine-readable source of truth is `config/full-pipeline-workflow-roles.yml`.
It classifies workflows by responsibility and records the dispatch edges that
form the canonical lifecycle and Full Chain Flush operation.

## Role semantics

- `lifecycle_coordinator`: owns the normal coordinated lifecycle, quota/lease
  handling, and top-level stage handoffs.
- `required_stage`: a normal lifecycle stage; standalone handoff behavior is
  documented separately from lifecycle-managed execution.
- `conditional_stage`: dispatched only on the documented condition or omitted
  by an explicit partial-run input.
- `main_operation`: the substantial Full Chain Flush workload.
- `emergency_entrypoint`: independently dispatched recovery path, not a
  normal lifecycle stage.
- `recovery_support`: lease-repair support, not a flush stage.
- `observability`: telemetry that observes runs but does not define workload
  success.
- `template`: non-executable scaffolding; never count it as a runnable stage.

## Runtime relationships

The canonical lifecycle coordinator dispatches preparation, its separately
managed CI-resolution handoff, and Full Chain Flush. Full Chain Flush owns its
internal ordered dispatch graph, including post-flush verification. The
verification stage is conditional only when the explicit `skip_post_flush`
input is enabled. A directly dispatched Full Chain Flush does not prove that
the coordinator lifecycle completed.

The registry is a classification and topology contract, not permission to
dispatch workflows or execute live operations. Runtime YAML remains the
implementation source. Run:

```bash
python3 scripts/validate-full-pipeline-contract.py
```

The validator checks workflow-file existence, role vocabulary, and that each
registered dispatch edge is present in its source workflow. It deliberately
does not dispatch workflows or infer that every catalog member runs per
lifecycle.
