# Bottleneck Engine

**Status:** draft contract plus offline read-only MVP; provider collection and cross-engine telemetry integration are not implemented.

## Purpose

The Bottleneck Engine identifies the constraints that most limit delivery throughput, reliability, or resource availability across FSA-managed work. It turns observations from existing engines and workflow telemetry into an evidence-backed, ranked explanation of *what is limiting progress, how much it matters, and what safe next step is justified*.

A bottleneck is not necessarily a hard blocker. A blocker prevents a task from proceeding; a bottleneck constrains the rate, scale, or reliability at which a set of tasks can proceed. The engine must preserve this distinction.

## Responsibilities

1. Collect and normalize evidence from CI/workflow runs, queues, runner capacity, quota limits, dependency graphs, test results, issue/PR state, mirror operations, and declared project milestones.
2. Detect candidate constraints, including:
   - queue and runner-capacity saturation;
   - shared compute/API quota exhaustion or rate limiting;
   - slow or repeatedly failing workflow stages;
   - serial dependencies and critical-path waits;
   - external service, credential, approval, or human-review waits;
   - repeated retries, rework, flaky tests, and recurring failure clusters;
   - artifact/build/test resource pressure;
   - mirror-chain lag and provider-specific capacity limits.
3. Measure impact using observed duration, queue wait, failure/retry rate, affected work count, critical-path delay, throughput loss, and resource consumption where available.
4. Rank candidates with transparent factors and confidence, not an unexplained opaque score.
5. Explain the evidence window, affected scope, missing telemetry, alternative explanations, and why a candidate is or is not considered the current limiting constraint.
6. Recommend bounded, reversible, policy-compliant interventions and identify the owner/engine best placed to act.
7. Re-measure after an approved intervention and report whether the bottleneck moved, diminished, or persisted.

## Boundaries and relationships

| Related engine/capability | Boundary |
|---|---|
| Remaining Blockers Engine | Finds discrete unresolved conditions preventing a specific task or workflow from proceeding. Bottleneck Engine finds capacity or flow constraints that limit throughput, even when work is still progressing. |
| CI Failure Audit and Resolver Engine | Diagnoses individual CI failures and proposes/fixes causes. Bottleneck Engine aggregates recurring CI evidence to determine whether CI is a systemic throughput constraint. |
| Queue / Quota / Runner engines | Provide authoritative queue, quota, and capacity observations. Bottleneck Engine correlates and prioritizes them; it must not invent telemetry or duplicate resource-control logic. |
| Dependency / Critical Path analysis | Supplies dependency and wait relationships. Bottleneck Engine determines which dependencies materially constrain delivery. |
| Tests and Integration Evidence Engine | Supplies verification evidence. Bottleneck Engine uses it to distinguish real improvements from apparent speedups that reduce coverage or correctness. |
| Work Initiated / Pending / Completed engines | Supply work-state counts and transitions. Bottleneck Engine measures flow and aging across those states without becoming another task tracker. |

## Input contract

The initial executable MVP is `scripts/bottleneck_engine.py`. It consumes a captured JSON envelope with `scope`, `evidence_window`, and `observations`. Each observation must declare a supported `type`, `source`, `reference`, timezone-aware `observed_at`, `freshness`, `completeness`, numeric `impact_score` (0–100), and explicit `confidence`. Only fresh, complete, non-future observations are eligible for ranking. Confidence weights are transparent and conservative: low=0.50, medium=0.75, high=1.00. The tool reads a local input file and writes a report to stdout or an optional output file. It does not call GitHub/GitLab APIs, collect telemetry, load credentials, or mutate provider state. Its CLI is a fixture/replay interface, not yet a production collector.


Every observation should carry, where available:

- source engine/provider and source record identifier;
- project/repository/workflow/job/resource identity;
- observation and collection timestamps;
- measurement window and aggregation method;
- raw value, unit, sample count, and baseline/comparison window;
- scope and affected work items;
- provenance and freshness;
- completeness/coverage indicators and redaction status.

Missing, stale, sampled, or incomparable measurements must be marked explicitly. Absence of telemetry is not evidence that a resource is healthy.

## Candidate classification

Each candidate must use a stable type such as `queue_saturation`, `runner_capacity`, `compute_quota`, `api_rate_limit`, `critical_path_wait`, `external_dependency`, `approval_wait`, `failure_rework`, `flaky_validation`, `build_resource_pressure`, or `mirror_lag`.

The report must separate:

- **severity:** consequence if the constraint persists;
- **impact:** observed work/delivery affected;
- **confidence:** strength and completeness of supporting evidence;
- **urgency:** how soon intervention is warranted;
- **remediation effort/risk:** estimated cost and operational risk, when known.

Do not collapse these into one score unless the component values, weights, normalization, and missing-data behavior are exposed. Do not rank a candidate highly solely because its raw duration is large; compare it to an appropriate baseline and its effect on the critical path or throughput.

## Output contract

A report contains:

- schema version, report ID, generated-at time, scope, and evidence window;
- ranked bottleneck candidates and their stable IDs/types;
- measurements, baselines, impact, confidence, and source evidence references;
- affected projects/workflows/work items;
- alternative explanations and telemetry gaps;
- recommended next action, responsible engine/owner, expected benefit, risk, and approval requirement;
- before/after comparison when evaluating an intervention;
- explicit `no_material_bottleneck_detected` or `insufficient_evidence` outcome when appropriate.

The JSON Schema at `schema/bottleneck-report.schema.json` validates the report envelope. It does not claim that every data source or detector is implemented.

## Safety and operating rules

- Read-only discovery and reporting are the default.
- Never cancel, reprioritize, dispatch, scale, purchase, change schedules, alter quotas, modify branch protections, change credentials, or mutate repositories based only on a bottleneck report.
- Recommendations that affect shared infrastructure, spending, production workflows, or repository state require the applicable explicit approval and existing policy gates.
- Never weaken tests, required checks, review, security controls, or provenance to improve a throughput metric.
- Redact secrets and sensitive values; retain references and classifications, not credential contents.
- Avoid feedback loops: an intervention must not cause the engine to dispatch itself or recursively trigger more analysis without bounded correlation IDs and rate limits.
- Deduplicate repeated observations and detect stale data before comparing reports.
- If sources disagree, report the disagreement; do not silently select the most convenient source.

## Phased implementation

1. **Contract:** schema, stable candidate taxonomy, fixture data, and deterministic validation.
2. **Offline read-only MVP (started):** analyze explicitly captured provider-neutral observations; no live collection.
3. **Provider collectors:** add least-privilege, read-only GitHub/GitLab collectors with pagination, freshness, and redaction evidence.
4. **Cross-engine correlation:** add dependency critical path, recurring CI failures, work-state aging, and mirror-lag evidence.
5. **Evaluation: replay historical incidents and compare rankings against known limiting constraints; measure false positives, missed bottlenecks, and confidence calibration.
6. **Recommendation layer:** propose bounded interventions with expected benefit, risk, owner, and approval requirement.
7. **Controlled execution:** only delegate approved actions to existing engines with their own authorization, dry-run, exact-head/expected-state, and verification safeguards.

## Acceptance criteria

- Distinguishes hard blockers from throughput bottlenecks.
- Every reported candidate is traceable to timestamped source evidence.
- Reports expose measurement windows, units, baselines, sample counts, confidence, and telemetry gaps.
- Ranking is deterministic for identical inputs and explains its factors.
- Handles missing, stale, contradictory, and low-volume data without false certainty.
- Detects shared-resource constraints across multiple projects without attributing group-level usage to an individual project without evidence.
- Historical replay tests cover quota exhaustion, runner saturation, critical-path waits, recurring CI rework, mirror lag, and false-positive candidates.
- Read-only mode cannot perform operational mutations.
- An intervention is considered successful only after independent post-change evidence shows improvement without regression in correctness, security, or required validation.

## Initial relationship to the GitHub/GitLab recovery work

The observed GitLab shared-runner quota exhaustion is a useful fixture for this engine: the group-level quota is exhausted before runner allocation, affecting multiple projects. The engine should classify this as a shared compute-quota bottleneck, identify the namespace-level scope, and explicitly avoid assigning consumption to a particular repository without usage attribution. It should recommend quota review, a trusted private/group/project runner, or waiting for reset—never silently retry jobs or purchase capacity.

This example is an architecture fixture, not a claim that the Bottleneck Engine currently detects or resolves the incident automatically.
