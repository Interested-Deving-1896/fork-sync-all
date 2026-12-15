"""Offline, deterministic contracts for FSA workflow review and compute planning.

This module deliberately has no network, provider, credential, dispatch, or writer
adapters. It evaluates caller-supplied snapshots and fake resource inventories only.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from typing import Any, Iterable, Mapping


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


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
    for job_name, job in sorted(jobs.items()):
        if not isinstance(job, Mapping):
            continue
        steps = job.get("steps", [])
        if not isinstance(steps, list):
            continue
        for index, step in enumerate(steps):
            if isinstance(step, Mapping):
                yield f"jobs.{job_name}.steps[{index}]", step


def _event_names(on_value: Any) -> set[str]:
    if isinstance(on_value, str):
        return {on_value}
    if isinstance(on_value, list):
        return {str(item) for item in on_value}
    if isinstance(on_value, Mapping):
        return {str(item) for item in on_value}
    return set()


def review_workflow(workflow: Mapping[str, Any], *, source_revision: str,
                    graph_complete: bool = True) -> ReviewResult:
    """Review a normalized workflow mapping; never executes or fetches workflow code."""
    events = _event_names(workflow.get("on"))
    findings: list[Finding] = []
    coverage: list[str] = []
    workflow_name = str(workflow.get("name", "<unnamed>"))

    if not source_revision.strip():
        graph_complete = False
        coverage.append("source revision is missing")
    if not isinstance(workflow.get("jobs"), Mapping):
        graph_complete = False
        coverage.append("jobs graph is missing or malformed")

    permissions = workflow.get("permissions", {})
    if permissions == "write-all":
        findings.append(Finding("WF-PERM-001", "high", workflow_name,
                                "Workflow grants write-all permissions.",
                                digest(permissions)))
    elif isinstance(permissions, Mapping):
        write_scopes = sorted(k for k, v in permissions.items()
                              if str(v).lower() == "write")
        if write_scopes:
            findings.append(Finding("WF-PERM-002", "medium", workflow_name,
                                    "Workflow declares write permissions: " + ", ".join(write_scopes),
                                    digest(permissions)))
    elif permissions not in ({}, None):
        graph_complete = False
        coverage.append("permissions declaration is not understood")

    if "pull_request_target" in events:
        findings.append(Finding("PR-EVENT-001", "high", workflow_name,
                                "Privileged pull_request_target trigger requires a complete trust-boundary review.",
                                digest(sorted(events))))

    for subject, step in _flatten_steps(workflow):
        uses = str(step.get("uses", ""))
        run = str(step.get("run", ""))
        ref = str((step.get("with") or {}).get("ref", "")) if isinstance(step.get("with"), Mapping) else ""
        env = step.get("env", {}) if isinstance(step.get("env"), Mapping) else {}
        combined = "\n".join((uses, run, ref, canonical_json(env)))
        if "pull_request.head.sha" in combined or "github.event.pull_request.head.ref" in combined:
            findings.append(Finding("PR-TRUST-001", "high", subject,
                                    "Step references untrusted pull-request head content; verify checkout and privilege ordering.",
                                    digest(combined)))
        if re.search(r"\$\{\{\s*github\.event\.[^}]+\}\}", run):
            findings.append(Finding("PR-INJECT-001", "high", subject,
                                    "Untrusted event data is interpolated directly into a shell script.",
                                    digest(run)))
        if re.search(r"secrets\.[A-Za-z0-9_]+", combined):
            findings.append(Finding("WF-SECRET-REF-001", "medium", subject,
                                    "Step references a secret; review exposure and least privilege without reading its value.",
                                    digest(combined)))
        if "actions/cache" in uses or "upload-artifact" in uses or "download-artifact" in uses:
            findings.append(Finding("WF-ARTIFACT-001", "medium", subject,
                                    "Artifact/cache boundary requires provenance and untrusted-input review.",
                                    digest(combined)))
        if not uses and not run and not step:
            graph_complete = False
            coverage.append(f"{subject} is empty and cannot be classified")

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
    results = [review_workflow(item, source_revision=source_revision,
                               graph_complete=graph_complete) for item in workflows]
    findings = sorted((finding for result in results for finding in result.findings),
                      key=lambda item: (item.rule_id, item.subject, item.evidence_digest))
    complete = graph_complete and all(result.coverage_complete for result in results)
    notes = tuple(sorted({note for result in results for note in result.coverage_notes}))
    high = any(item.severity == "high" for item in findings)
    verdict = "unknown" if not complete else ("unsafe" if high else
              ("review-required" if findings else "no-findings"))
    return ReviewResult(digest({"revision": source_revision,
                                "workflows": [asdict(item) for item in results]}),
                        tuple(findings), complete, verdict, notes)


def plan_compute(workload: Mapping[str, Any], resources: Iterable[Mapping[str, Any]]) -> ComputePlan:
    """Select a deterministic compatible resource from an offline inventory."""
    requirements = workload.get("requirements", {})
    if not isinstance(requirements, Mapping):
        requirements = {}
    workload_digest = digest(workload)
    candidates: list[tuple[str, str]] = []
    reasons: list[str] = []
    for resource in resources:
        resource_id = str(resource.get("id", ""))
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
        for key in ("architecture", "runtime"):
            required = requirements.get(key)
            actual = capabilities.get(key)
            if required and actual != required:
                compatible = False
        memory = requirements.get("memory_bytes", 0)
        capacity = capabilities.get("memory_bytes")
        if memory and (not isinstance(capacity, int) or capacity < memory):
            compatible = False
        if compatible:
            candidates.append((resource_id, digest(capabilities)))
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
