"""Offline, deterministic contracts for FSA workflow review and compute planning.

This module deliberately has no network, provider, credential, dispatch, or writer
adapters. It evaluates caller-supplied snapshots and fake resource inventories only.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import asdict, dataclass
from typing import Any, Iterable, Mapping


def _canonical_value(value: Any) -> Any:
    """Normalize malformed/non-JSON snapshots without losing determinism."""
    if isinstance(value, Mapping):
        if all(isinstance(key, str) for key in value):
            return {key: _canonical_value(value[key]) for key in sorted(value)}
        pairs = [(_canonical_value(key), _canonical_value(item))
                 for key, item in value.items()]
        pairs.sort(key=lambda pair: json.dumps(
            pair[0], sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ))
        return {"$mapping_entries": pairs}
    if isinstance(value, (list, tuple)):
        return [_canonical_value(item) for item in value]
    if isinstance(value, (set, frozenset)):
        items = [_canonical_value(item) for item in value]
        return sorted(items, key=lambda item: json.dumps(
            item, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ))
    if isinstance(value, float) and not math.isfinite(value):
        return {"$non_finite_float": repr(value)}
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    return {"$unsupported_type": type(value).__name__}


def canonical_json(value: Any) -> str:
    return json.dumps(_canonical_value(value), sort_keys=True,
                      separators=(",", ":"), ensure_ascii=False)


def digest(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: str
    subject: str
    message: str
    evidence_digest: str


@dataclass(frozen=True)
class ReviewResult:
    subject_digest: str
    findings: tuple[Finding, ...]
    coverage_complete: bool
    verdict: str
    coverage_notes: tuple[str, ...]


@dataclass(frozen=True)
class ComputePlan:
    workload_digest: str
    resource_id: str
    capability_digest: str
    requirements_digest: str
    plan_digest: str
    status: str
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class RecomputeAssessment:
    prior_result_digest: str
    current_input_digest: str
    stale: bool
    reasons: tuple[str, ...]
    recompute_plan_digest: str | None


def _flatten_steps(workflow: Mapping[str, Any]) -> Iterable[tuple[str, Mapping[str, Any]]]:
    jobs = workflow.get("jobs")
    if not isinstance(jobs, Mapping):
        return
    for job_name, job in sorted(jobs.items(), key=lambda item: str(item[0])):
        if not isinstance(job, Mapping):
            continue
        steps = job.get("steps", [])
        if not isinstance(steps, list):
            continue
        for index, step in enumerate(steps):
            if isinstance(step, Mapping):
                yield f"jobs.{job_name}.steps[{index}]", step


def _event_declaration_is_valid(on_value: Any) -> bool:
    if isinstance(on_value, str):
        return bool(on_value) and on_value.strip() == on_value
    if isinstance(on_value, list):
        return bool(on_value) and all(
            isinstance(item, str) and bool(item) and item.strip() == item
            for item in on_value
        )
    if isinstance(on_value, Mapping):
        return bool(on_value) and all(
            isinstance(event, str) and bool(event) and event.strip() == event
            for event in on_value
        )
    return False


def _event_names(on_value: Any) -> set[str]:
    if isinstance(on_value, str):
        return {on_value} if on_value else set()
    if isinstance(on_value, list):
        return {item for item in on_value if isinstance(item, str) and item}
    if isinstance(on_value, Mapping):
        return {item for item in on_value if isinstance(item, str) and item}
    return set()



def _walk_values(value: Any, path: str = "$") -> Iterable[tuple[str, Any]]:
    """Yield nested values without resolving secret references."""
    yield path, value
    if isinstance(value, Mapping):
        for key in sorted(value, key=str):
            yield from _walk_values(value[key], f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _walk_values(item, f"{path}[{index}]")


_GITHUB_PERMISSION_SCOPES = {
    "actions", "attestations", "checks", "contents", "deployments",
    "discussions", "id-token", "issues", "models", "packages", "pages",
    "pull-requests", "repository-projects", "security-events", "statuses",
}


def _permissions_are_understood(permissions: Any) -> bool:
    """Accept only documented GitHub token permission shapes and scope names."""
    if isinstance(permissions, str):
        return permissions in {"read-all", "write-all"}
    if not isinstance(permissions, Mapping):
        return False
    return all(
        isinstance(scope, str)
        and scope in _GITHUB_PERMISSION_SCOPES
        and isinstance(value, str)
        and value in {"read", "write", "none"}
        for scope, value in permissions.items()
    )


def _write_permission_scopes(permissions: Any) -> list[str]:
    if permissions == "write-all":
        return ["write-all"]
    if not isinstance(permissions, Mapping):
        return []
    return sorted(str(key) for key, value in permissions.items()
                  if str(value).lower() == "write")


def _is_finite_number(value: Any) -> bool:
    """Accept finite JSON-style numbers without overflowing on large integers."""
    return (not isinstance(value, bool)
            and isinstance(value, (int, float))
            and (not isinstance(value, float) or math.isfinite(value)))


def _is_immutable_revision(revision: str) -> bool:
    return isinstance(revision, str) and bool(
        re.fullmatch(r"(?:[a-fA-F0-9]{40}|[a-fA-F0-9]{64})", revision)
    )


def review_workflow(workflow: Mapping[str, Any], *, source_revision: str,
                    graph_complete: bool = True) -> ReviewResult:
    """Review a normalized workflow mapping; never executes or fetches workflow code."""
    if not isinstance(workflow, Mapping):
        subject = digest({"source_revision": source_revision if isinstance(source_revision, str) else None,
                          "malformed_workflow_type": type(workflow).__name__})
        return ReviewResult(subject, (), False, "unknown",
                            ("workflow snapshot is not a mapping",))
    on_value = workflow.get("on")
    events = _event_names(on_value)
    findings: list[Finding] = []
    coverage: list[str] = []
    workflow_name = str(workflow.get("name", "<unnamed>"))
    if not events or not _event_declaration_is_valid(on_value):
        graph_complete = False
        coverage.append("workflow trigger declaration is missing, empty, or malformed")

    if not _is_immutable_revision(source_revision):
        graph_complete = False
        coverage.append("source revision is not an exact 40- or 64-character hexadecimal object ID")
    if not isinstance(workflow.get("jobs"), Mapping) or not workflow.get("jobs"):
        graph_complete = False
        coverage.append("jobs graph is missing, empty, or malformed")
    elif any(not isinstance(name, str) or not name.strip() for name in workflow["jobs"]):
        graph_complete = False
        coverage.append("jobs graph contains a non-string or blank job identifier")

    permissions = workflow.get("permissions", {})
    if not _permissions_are_understood(permissions):
        graph_complete = False
        coverage.append("workflow permissions declaration contains an unsupported scope or shape")
    write_scopes = _write_permission_scopes(permissions)
    if "write-all" in write_scopes:
        findings.append(Finding("WF-PERM-001", "high", workflow_name,
                                "Workflow grants write-all permissions.",
                                digest(permissions)))
    elif write_scopes:
        findings.append(Finding("WF-PERM-002", "medium", workflow_name,
                                "Workflow declares write permissions: " + ", ".join(write_scopes),
                                digest(permissions)))

    jobs = workflow.get("jobs", {})
    if isinstance(jobs, Mapping):
        if "permissions" not in workflow and any(
                isinstance(job, Mapping) and "permissions" not in job
                for job in jobs.values()):
            graph_complete = False
            coverage.append("effective token permissions inherit repository defaults and cannot be established from this snapshot")
        for job_name, job in sorted(jobs.items(), key=lambda item: str(item[0])):
            if not isinstance(job, Mapping):
                graph_complete = False
                coverage.append(f"jobs.{job_name} is not a mapping")
                continue
            job_permissions = job.get("permissions")
            if ("permissions" in job
                    and not _permissions_are_understood(job_permissions)):
                graph_complete = False
                coverage.append(f"jobs.{job_name}.permissions declaration contains an unsupported scope or shape")
            job_writes = _write_permission_scopes(job_permissions)
            if "write-all" in job_writes:
                findings.append(Finding("WF-JOB-PERM-001", "high", f"jobs.{job_name}",
                                        "Job overrides permissions with write-all.",
                                        digest(job.get("permissions"))))
            elif job_writes:
                findings.append(Finding("WF-JOB-PERM-002", "medium", f"jobs.{job_name}",
                                        "Job declares write permissions: " + ", ".join(job_writes),
                                        digest(job.get("permissions"))))
            steps_value = job.get("steps")
            if not job.get("uses") and "steps" not in job:
                graph_complete = False
                coverage.append(
                    f"jobs.{job_name} has neither steps nor a reusable workflow call"
                )
            elif "steps" in job and not isinstance(steps_value, list):
                graph_complete = False
                coverage.append(f"jobs.{job_name}.steps is not a list")
            elif isinstance(steps_value, list) and any(
                    not isinstance(step, Mapping) for step in steps_value):
                graph_complete = False
                coverage.append(f"jobs.{job_name}.steps contains a malformed non-mapping entry")
            if job.get("environment") is not None:
                graph_complete = False
                coverage.append(f"jobs.{job_name} targets an environment; protection evidence is external to this snapshot")
            if job.get("uses"):
                graph_complete = False
                coverage.append(f"jobs.{job_name} calls a reusable workflow whose transitive graph was not supplied")

    if "pull_request_target" in events:
        findings.append(Finding("PR-EVENT-001", "high", workflow_name,
                                "Privileged pull_request_target trigger requires a complete trust-boundary review.",
                                digest(sorted(events))))

    # Scan every configuration field for references only; never resolve secret values.
    for path, value in _walk_values(workflow):
        if isinstance(value, str) and re.search(r"\$\{\{\s*secrets\.[A-Za-z0-9_]+", value):
            findings.append(Finding("WF-SECRET-REF-001", "medium", path,
                                    "A secret reference exists; review exposure without reading its value.",
                                    digest(value)))

    for subject, step in _flatten_steps(workflow):
        uses = str(step.get("uses", ""))
        run = str(step.get("run", ""))
        ref = str((step.get("with") or {}).get("ref", "")) if isinstance(step.get("with"), Mapping) else ""
        env = step.get("env", {}) if isinstance(step.get("env"), Mapping) else {}
        combined = "\n".join((uses, run, ref, canonical_json(env), canonical_json(step.get("with", {}))))
        if "pull_request.head.sha" in combined or "github.event.pull_request.head.ref" in combined:
            findings.append(Finding("PR-TRUST-001", "high", subject,
                                    "Step references untrusted pull-request head content; verify checkout and privilege ordering.",
                                    digest(combined)))
        if re.search(r"\$\{\{\s*github\.event\.[^}]+\}\}", run):
            findings.append(Finding("PR-INJECT-001", "high", subject,
                                    "Untrusted event data is interpolated directly into a shell script.",
                                    digest(run)))
        if "actions/cache" in uses or "upload-artifact" in uses or "download-artifact" in uses:
            findings.append(Finding("WF-ARTIFACT-001", "medium", subject,
                                    "Artifact/cache boundary requires provenance and untrusted-input review.",
                                    digest(combined)))
        if not uses and not run and not step:
            graph_complete = False
            coverage.append(f"{subject} is empty and cannot be classified")

    if events.intersection({"pull_request", "pull_request_target", "pull_request_review",
                            "issue_comment", "pull_request_review_comment"}):
        for job_name, job in sorted(jobs.items(), key=lambda item: str(item[0])) if isinstance(jobs, Mapping) else []:
            if not isinstance(job, Mapping):
                continue
            steps = job.get("steps", [])
            if not isinstance(steps, list):
                graph_complete = False
                coverage.append(f"jobs.{job_name}.steps is not a list")
                continue
            checkout_seen = False
            for index, step in enumerate(steps):
                if not isinstance(step, Mapping):
                    continue
                uses = str(step.get("uses", ""))
                run = str(step.get("run", ""))
                args = step.get("with", {}) if isinstance(step.get("with"), Mapping) else {}
                if "actions/checkout@" in uses:
                    checkout_seen = True
                    checkout_ref = str(args.get("ref", ""))
                    if "github.event.pull_request" in checkout_ref or "github.event.issue" in checkout_ref:
                        findings.append(Finding("PR-CHECKOUT-001", "high",
                                                f"jobs.{job_name}.steps[{index}]",
                                                "Checkout selects event-controlled content in a PR-related workflow.",
                                                digest(checkout_ref)))
                elif run and not checkout_seen and re.search(r"\$\{\{\s*github\.event\.", run):
                    findings.append(Finding("PR-ORDER-001", "high",
                                            f"jobs.{job_name}.steps[{index}]",
                                            "Event-controlled shell interpolation occurs before checkout.",
                                            digest(run)))
                if re.search(r"(gh\s+workflow\s+run|workflow_dispatch|/actions/workflows/.*/dispatches)", run):
                    graph_complete = False
                    coverage.append(f"jobs.{job_name}.steps[{index}] contains a dispatch path requiring transitive reachability analysis")

    findings.sort(key=lambda item: (item.rule_id, item.subject, item.evidence_digest))
    high = any(item.severity == "high" for item in findings)
    if not graph_complete:
        verdict = "unknown"
    elif high:
        verdict = "unsafe"
    elif findings:
        verdict = "review-required"
    else:
        verdict = "no-findings"
    return ReviewResult(digest({"revision": source_revision, "workflow": workflow}),
                        tuple(findings), graph_complete, verdict, tuple(sorted(set(coverage))))


def review_pr_event_paths(workflows: Iterable[Mapping[str, Any]], *,
                          source_revision: str, graph_complete: bool) -> ReviewResult:
    """Specialized PR-event review over the same workflow inputs/graph."""
    try:
        supplied_workflows = list(workflows)
    except Exception as error:
        reason = "PR-event workflow inventory could not be fully iterated"
        return ReviewResult(
            digest({"revision": source_revision,
                    "workflow_inventory_error_type": type(error).__name__}),
            (), False, "unknown", (reason,)
        )
    results = [review_workflow(item, source_revision=source_revision,
                               graph_complete=graph_complete)
               for item in supplied_workflows if isinstance(item, Mapping)]
    malformed_count = len(supplied_workflows) - len(results)
    findings = sorted((finding for result in results for finding in result.findings),
                      key=lambda item: (item.rule_id, item.subject, item.evidence_digest))
    complete = (graph_complete and bool(supplied_workflows) and malformed_count == 0
                and all(result.coverage_complete for result in results))
    notes_set = {note for result in results for note in result.coverage_notes}
    if not supplied_workflows:
        notes_set.add("PR-event workflow graph is empty; no safe verdict can be established")
    if malformed_count:
        notes_set.add(f"{malformed_count} supplied workflow graph entries are malformed and were not reviewed")
    notes = tuple(sorted(notes_set))
    high = any(item.severity == "high" for item in findings)
    verdict = "unknown" if not complete else ("unsafe" if high else
              ("review-required" if findings else "no-findings"))
    return ReviewResult(digest({"revision": source_revision,
                                "workflows": [asdict(item) for item in results]}),
                        tuple(findings), complete, verdict, notes)


def plan_compute(workload: Mapping[str, Any], resources: Iterable[Mapping[str, Any]]) -> ComputePlan:
    """Select a deterministic compatible resource from an offline inventory."""
    if not isinstance(workload, Mapping):
        workload_digest = digest({"malformed_workload_type": type(workload).__name__})
        reason = "workload snapshot is not a mapping"
        return ComputePlan(workload_digest, "", "", digest({}),
                           digest({"workload": workload_digest, "status": "deferred",
                                   "reasons": [reason]}),
                           "deferred", (reason,))
    requirements = workload.get("requirements")
    workload_digest = digest(workload)
    if not isinstance(requirements, Mapping):
        reason = "workload requirements are missing or malformed"
        return ComputePlan(workload_digest, "", "", digest({}),
                           digest({"workload": workload_digest, "status": "deferred",
                                   "reasons": [reason]}),
                           "deferred", (reason,))
    allowed_requirement_keys = {
        "architecture", "runtime", "provider", "region", "placement",
        "cpu_cores", "gpu_count", "npu_count", "tpu_count",
        "memory_bytes", "storage_bytes", "network_mbps",
        "max_cost", "accelerator", "accelerators",
    }
    unsupported_keys = [
        key for key in requirements
        if not isinstance(key, str) or key not in allowed_requirement_keys
    ]
    if unsupported_keys:
        labels = sorted(repr(key) for key in unsupported_keys)
        reason = "unsupported workload requirement keys: " + ", ".join(labels)
        return ComputePlan(workload_digest, "", "", digest(requirements),
                           digest({"workload": workload_digest, "status": "deferred",
                                   "reasons": [reason]}),
                           "deferred", (reason,))
    candidates: list[tuple[str, str]] = []
    reasons: list[str] = []
    try:
        resource_iterator = iter(resources)
    except TypeError:
        reason = "resource inventory is not iterable"
        return ComputePlan(workload_digest, "", "", digest(requirements),
                           digest({"workload": workload_digest, "status": "deferred",
                                   "reasons": [reason]}),
                           "deferred", (reason,))
    try:
        for index, resource in enumerate(resource_iterator):
            if not isinstance(resource, Mapping):
                reasons.append(f"resource[{index}] is not a mapping; capability evidence is unusable")
                continue
            raw_resource_id = resource.get("id")
            resource_id = raw_resource_id.strip() if isinstance(raw_resource_id, str) else ""
            capabilities = resource.get("capabilities", {})
            if not resource_id or not isinstance(capabilities, Mapping):
                reasons.append("resource identity or capability snapshot is incomplete")
                continue
            if resource.get("fresh") is not True:
                reasons.append(f"{resource_id}: capability evidence is stale or unverified")
                continue
            if resource.get("available") is not True:
                continue
            supported = capabilities.get("accelerators", [])
            requested = requirements.get("accelerator")
            if requested and (not isinstance(supported, list) or requested not in supported):
                continue
            compatible = True
            for key in ("architecture", "runtime", "provider", "region", "placement"):
                required = requirements.get(key)
                actual = capabilities.get(key)
                if required is not None and actual != required:
                    compatible = False

            numeric_constraints = (
                "cpu_cores", "gpu_count", "npu_count", "tpu_count",
                "memory_bytes", "storage_bytes", "network_mbps",
            )
            for key in numeric_constraints:
                if key not in requirements:
                    continue
                required = requirements[key]
                capacity = capabilities.get(key)
                if (not _is_finite_number(required) or required < 0):
                    compatible = False
                elif required > 0 and (
                        not _is_finite_number(capacity) or capacity < required):
                    compatible = False

            max_cost = requirements.get("max_cost")
            estimated_cost = capabilities.get("estimated_cost")
            if max_cost is not None:
                if (isinstance(max_cost, bool) or not isinstance(max_cost, (int, float))
                        or not _is_finite_number(max_cost) or max_cost < 0
                        or isinstance(estimated_cost, bool) or not isinstance(estimated_cost, (int, float))
                        or not _is_finite_number(estimated_cost) or estimated_cost < 0
                        or estimated_cost > max_cost):
                    compatible = False

            required_accelerators = requirements.get("accelerators", [])
            supported_accelerators = capabilities.get("accelerators", [])
            if required_accelerators:
                if (not isinstance(required_accelerators, list)
                        or not all(isinstance(item, str) for item in required_accelerators)
                        or not isinstance(supported_accelerators, list)
                        or not all(isinstance(item, str) for item in supported_accelerators)
                        or not set(required_accelerators).issubset(set(supported_accelerators))):
                    compatible = False
            if compatible:
                candidates.append((resource_id, digest(capabilities)))
    except Exception as error:
        reason = "resource inventory could not be fully iterated (" + type(error).__name__ + ")"
        return ComputePlan(workload_digest, "", "", digest(requirements),
                           digest({"workload": workload_digest, "status": "deferred",
                                   "reasons": [reason]}),
                           "deferred", (reason,))
    if candidates:
        resource_id, capability_digest = sorted(candidates)[0]
        plan_body = {"workload": workload_digest, "resource": resource_id,
                     "capabilities": capability_digest, "requirements": digest(requirements)}
        return ComputePlan(workload_digest, resource_id, capability_digest,
                           digest(requirements), digest(plan_body), "planned", ())
    reasons.append("no fresh, explicitly available resource satisfies all requirements")
    return ComputePlan(workload_digest, "", "", digest(requirements),
                       digest({"workload": workload_digest, "status": "deferred",
                               "reasons": sorted(set(reasons))}),
                       "deferred", tuple(sorted(set(reasons))))


def assess_recompute(prior_result: Mapping[str, Any], current_inputs: Mapping[str, Any]) -> RecomputeAssessment:
    """Compare canonical provenance snapshots; never starts a recomputation."""
    if not isinstance(prior_result, Mapping) or not isinstance(current_inputs, Mapping):
        prior_snapshot = prior_result if isinstance(prior_result, Mapping) else {"malformed_prior_result_type": type(prior_result).__name__}
        current_snapshot = current_inputs if isinstance(current_inputs, Mapping) else {"malformed_current_inputs_type": type(current_inputs).__name__}
        prior_digest = digest(prior_snapshot)
        current_digest = digest(current_snapshot)
        reasons = ["prior result or current input snapshot is not a mapping"]
        return RecomputeAssessment(prior_digest, current_digest, True, tuple(reasons),
                                   digest({"prior": prior_digest, "current": current_digest, "reasons": reasons}))
    prior_digest = str(prior_result.get("input_digest", ""))
    current_digest = digest(current_inputs)
    reasons: list[str] = []
    if not prior_digest:
        reasons.append("prior result has no input digest")
    elif prior_digest != current_digest:
        reasons.append("input, source, dependency, toolchain, policy, or environment digest changed")
    if prior_result.get("verified") is not True:
        reasons.append("prior result is not independently verified")
    stale = bool(reasons)
    plan_digest = digest({"prior": digest(prior_result), "current": current_digest,
                          "reasons": sorted(reasons)}) if stale else None
    return RecomputeAssessment(digest(prior_result), current_digest, stale,
                               tuple(sorted(reasons)), plan_digest)
