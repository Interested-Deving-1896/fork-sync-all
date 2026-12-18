"""Offline deterministic FSA self-review analyzer.

The engine consumes caller-supplied immutable file snapshots and existing
review evidence. It performs no provider I/O and has no mutation capability.
Its report is advisory only; it cannot approve, authorize, dispatch, or merge.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

try:
    from scripts.reviewer_evidence import review_readiness, validate_policy
except ImportError:  # pragma: no cover - direct script execution
    from reviewer_evidence import review_readiness, validate_policy


ENGINE = "fsa-reviewer"
SEVERITY_ORDER = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}


def _finding(rule_id: str, severity: str, path: str, summary: str,
             evidence_ref: str, uncertainty: str = "") -> dict[str, Any]:
    return {
        "rule_id": rule_id, "severity": severity, "confidence": 1.0,
        "path": path, "summary": summary, "evidence_refs": [evidence_ref],
        "uncertainty": uncertainty,
    }


def _validate_request(request: Any) -> list[str]:
    if not isinstance(request, dict):
        return ["invalid_request"]
    errors: list[str] = []
    required = {"schema_version", "repository", "change", "policy",
                "contributor_ids", "files", "review_evidence", "upstream_reports"}
    if set(request) != required:
        errors.append("request_fields_mismatch")
    if request.get("schema_version") != "1.0":
        errors.append("unsupported_request_schema")
    repository = request.get("repository")
    if not isinstance(repository, dict) or set(repository) != {"provider", "host", "owner", "name"}:
        errors.append("invalid_repository_binding")
    elif any(not isinstance(repository[k], str) or not repository[k].strip()
             for k in ("provider", "host", "owner", "name")):
        errors.append("invalid_repository_binding")
    change = request.get("change")
    if not isinstance(change, dict) or set(change) != {"kind", "id", "base_sha", "head_sha"}:
        errors.append("invalid_change_binding")
    elif (not isinstance(change.get("kind"), str)
          or change.get("kind") not in {"pull_request", "merge_request"}
          or not isinstance(change.get("id"), str) or not change["id"].strip()
          or any(not isinstance(change.get(k), str)
                 or len(change[k]) not in (40, 64)
                 or any(c not in "0123456789abcdefABCDEF" for c in change[k])
                 for k in ("base_sha", "head_sha"))):
        errors.append("invalid_change_binding")
    if validate_policy(request.get("policy")):
        errors.append("invalid_review_policy")
    if not isinstance(request.get("contributor_ids"), list) or any(
        not isinstance(x, str) or not x.strip() for x in request.get("contributor_ids", [])
    ):
        errors.append("invalid_contributor_identities")
    if not isinstance(request.get("files"), list):
        errors.append("invalid_file_inventory")
    if not isinstance(request.get("review_evidence"), list):
        errors.append("invalid_review_evidence_collection")
    if not isinstance(request.get("upstream_reports"), list):
        errors.append("invalid_upstream_report_collection")
    return sorted(set(errors))


def analyze(request: Any) -> dict[str, Any]:
    """Return a stable report for a revision-bound, caller-supplied snapshot."""
    errors = _validate_request(request)
    if errors:
        return {
            "schema_version": "1.0", "engine": ENGINE, "mode": "report_only",
            "revision": {"provider": "", "host": "", "owner": "", "repository": "",
                         "change_kind": "", "change_id": "", "base_sha": "", "head_sha": ""},
            "result": "incomplete_input", "findings": [],
            "evidence_readiness": {"readiness": "incomplete",
                                   "missing_obligations": errors,
                                   "authorization": "not_evaluated",
                                   "approval_granted": False, "merge_permitted": False},
            "uncertainties": errors,
            "recommendations": ["Supply a complete, schema-valid, revision-bound request and rerun offline review."],
            "authorization": "not_evaluated", "approval_granted": False,
            "merge_permitted": False,
        }

    repo, change = request["repository"], request["change"]
    expected = {
        "repository": repo, "change": change,
        "policy_version": request["policy"]["policy_version"],
        "base_sha": change["base_sha"], "head_sha": change["head_sha"],
        "contributor_ids": request["contributor_ids"],
    }
    evidence_report = review_readiness(
        request["review_evidence"], expected, request["policy"]
    )
    findings: list[dict[str, Any]] = []
    uncertainties: list[str] = []
    seen_paths: set[str] = set()

    for upstream in request["upstream_reports"]:
        required_upstream = {"schema_version", "source_engine", "report_id",
                             "repository", "change", "status", "findings"}
        if not isinstance(upstream, dict) or set(upstream) != required_upstream:
            uncertainties.append("malformed_upstream_report")
            continue
        if (upstream.get("schema_version") != "1.0"
                or not isinstance(upstream.get("source_engine"), str)
                or upstream.get("source_engine") not in {
                    "ai-agent-reviewer", "workflow-reviews", "pr-event-safety"
                }
                or not isinstance(upstream.get("report_id"), str)
                or not upstream["report_id"].strip()):
            uncertainties.append("invalid_upstream_report_identity")
            continue
        if upstream.get("repository") != repo or upstream.get("change") != change:
            uncertainties.append("stale_or_unbound_upstream_report:" + upstream["report_id"])
            continue
        if upstream.get("status") != "completed":
            uncertainties.append("incomplete_upstream_report:" + upstream["report_id"])
            continue
        upstream_findings = upstream.get("findings")
        if not isinstance(upstream_findings, list):
            uncertainties.append("invalid_upstream_findings:" + upstream["report_id"])
            continue
        for upstream_finding in upstream_findings:
            if (not isinstance(upstream_finding, dict)
                    or not isinstance(upstream_finding.get("rule_id"), str)
                    or not upstream_finding["rule_id"].strip()
                    or not isinstance(upstream_finding.get("severity"), str)
                    or upstream_finding.get("severity") not in SEVERITY_ORDER
                    or not isinstance(upstream_finding.get("confidence"), (int, float))
                    or isinstance(upstream_finding.get("confidence"), bool)
                    or not 0 <= upstream_finding["confidence"] <= 1
                    or not isinstance(upstream_finding.get("summary"), str)
                    or not upstream_finding["summary"].strip()
                    or ("path" in upstream_finding and not isinstance(upstream_finding["path"], str))
                    or ("uncertainty" in upstream_finding and not isinstance(upstream_finding["uncertainty"], str))):
                uncertainties.append("invalid_upstream_finding:" + upstream["report_id"])
                continue
            findings.append({
                "rule_id": upstream["source_engine"] + ":" + upstream_finding["rule_id"],
                "severity": upstream_finding["severity"],
                "confidence": upstream_finding["confidence"],
                "path": upstream_finding.get("path", ""),
                "summary": upstream_finding["summary"],
                "evidence_refs": ["upstream:" + upstream["report_id"]],
                "uncertainty": upstream_finding.get("uncertainty", ""),
            })

    for item in request["files"]:
        if not isinstance(item, dict) or set(item) != {"path", "content", "sha256"}:
            uncertainties.append("malformed_file_snapshot")
            continue
        path, content, digest = item["path"], item["content"], item["sha256"]
        if (not isinstance(path, str) or not path.strip()
                or not isinstance(content, str)
                or not isinstance(digest, str) or len(digest) != 64):
            uncertainties.append("malformed_file_snapshot")
            continue
        if path in seen_paths:
            uncertainties.append("duplicate_file_path:" + path)
            continue
        seen_paths.add(path)
        actual = hashlib.sha256(content.encode("utf-8")).hexdigest()
        if actual.lower() != digest.lower():
            findings.append(_finding(
                "SNAPSHOT_DIGEST_MISMATCH", "critical", path,
                "Supplied file content does not match its declared SHA-256 digest.",
                "sha256:" + actual,
                "The supplied snapshot is not internally integrity-consistent.",
            ))
            continue
        lowered = content.lower()
        workflow = path.startswith(".github/workflows/") and path.endswith((".yml", ".yaml"))
        pr_event = any(token in lowered for token in (
            "pull_request:", "pull_request_target:", "pull_request_review:",
            "issue_comment:",
        ))
        if workflow and "pull_request_target:" in lowered and (
            "contents: write" in lowered or "pull-requests: write" in lowered
            or "issues: write" in lowered
        ):
            findings.append(_finding(
                "PR_TARGET_WRITE_PERMISSION", "critical", path,
                "A pull_request_target workflow combines an untrusted PR event with write-capable permissions.",
                "path:" + path,
                "Static text matching cannot establish the effective permissions of every job or reusable workflow.",
            ))
        if workflow and pr_event and any(token in lowered for token in (
            "contents: write", "pull-requests: write", "issues: write",
        )):
            findings.append(_finding(
                "PR_EVENT_WRITE_PERMISSION", "high", path,
                "A pull-request-related workflow declares write-capable repository permissions.",
                "path:" + path,
                "Review job-level overrides, inherited permissions, and the complete workflow call graph.",
            ))
        if workflow and "pull_request_target:" in lowered and "secrets." in lowered:
            findings.append(_finding(
                "PR_TARGET_SECRET_REFERENCE", "critical", path,
                "A pull_request_target workflow references a GitHub Actions secret.",
                "path:" + path,
                "Secret use may be legitimate in tightly isolated jobs; inspect the full trust boundary manually.",
            ))
        if workflow and pr_event and "actions/checkout@" in lowered:
            findings.append(_finding(
                "PR_EVENT_CHECKOUT_REQUIRES_REVIEW", "medium", path,
                "A PR-event workflow checks out repository content; verify the exact ref and whether untrusted code is executed.",
                "path:" + path,
                "Checkout alone is not proof of exploitation; inspect checkout ref, subsequent commands, and permissions.",
            ))
        if any(marker in lowered for marker in (
            "gh pr merge", "enablepullrequestautomerge", "/pulls/",
        )) and ("merge" in lowered or "automerge" in lowered):
            findings.append(_finding(
                "MERGE_WRITER_PATTERN", "high", path,
                "A supplied file contains a potential pull-request merge or auto-merge writer pattern.",
                "path:" + path,
                "Text matching may produce false positives; confirm call reachability and runtime guards.",
            ))

    if not request["files"]:
        uncertainties.append("empty_file_inventory")
    if evidence_report.get("rejected_evidence"):
        uncertainties.append("one_or_more_review_evidence_records_rejected")
    if evidence_report.get("missing_obligations"):
        uncertainties.extend("review_evidence:" + x for x in evidence_report["missing_obligations"])

    findings.sort(key=lambda f: (
        -SEVERITY_ORDER[f["severity"]], f["path"], f["rule_id"], f["summary"]
    ))
    recommendations = [
        "Have an independent human reviewer assess the exact base/head revisions and all high-risk findings.",
        "Re-run against a complete immutable file inventory after any revision or policy change.",
        "Treat unavailable, rejected, stale, or incomplete evidence as unknown; do not infer approval.",
    ]
    if findings:
        recommendations.insert(0, "Triage every finding and record disposition with revision-bound evidence.")
    return {
        "schema_version": "1.0", "engine": ENGINE, "mode": "report_only",
        "revision": {
            "provider": repo["provider"], "host": repo["host"], "owner": repo["owner"],
            "repository": repo["name"], "change_kind": change["kind"],
            "change_id": change["id"], "base_sha": change["base_sha"],
            "head_sha": change["head_sha"],
        },
        "result": ("incomplete_input" if uncertainties else
                   "findings_present" if findings else "no_findings_in_supplied_scope"),
        "findings": findings, "evidence_readiness": evidence_report,
        "uncertainties": sorted(set(uncertainties)),
        "recommendations": recommendations,
        "authorization": "not_evaluated", "approval_granted": False,
        "merge_permitted": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path, help="JSON request file")
    args = parser.parse_args()
    try:
        request = json.loads(args.request.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": "request_unreadable", "detail": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps(analyze(request), sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
