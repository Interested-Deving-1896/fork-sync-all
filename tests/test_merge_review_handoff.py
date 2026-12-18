import copy
import hashlib
import json
import unittest

from scripts.merge_review_handoff import HandoffError, build_human_packet, consolidate_ai_reports

SHA = "a" * 40
BASE = "b" * 40
DIFF = "c" * 64


def _seal_amrve(data):
    report = data["amrve_report"]
    canonical = json.dumps({k: v for k, v in report.items() if k != "sha256"},
                           sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    report["sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return data


def human_input():
    data = {
        "amrve_report": {
            "assessment_id": "batch-1", "sha256": "",
            "read_only": True, "authorization_granted": False, "merge_performed": False,
            "pull_requests": [{
                "repository": "owner/repo", "number": 12, "base_sha": BASE, "head_sha": SHA,
                "verdict": "ready_for_merge_review", "blockers": [], "missing_evidence": []
            }]
        },
        "pull_request": {
            "repository": "owner/repo", "number": 12, "url": "https://github.com/owner/repo/pull/12",
            "base_sha": BASE, "head_sha": SHA, "changed_files": ["src/a.py", "README.md", "src/a.py"]
        },
        "evidence": {"checks": [{"name": "CI", "status": "success"}],
                     "reviews": {"approvals": 1}, "policy": {"status": "satisfied"}},
        "provenance": {"source": "fixture"}
    }
    report = data["amrve_report"]
    canonical = json.dumps({k: v for k, v in report.items() if k != "sha256"},
                           sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    report["sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return data


def agent_report(role="security", severity="high"):
    return {
        "repository": "owner/repo", "pull_request": 12, "base_sha": BASE, "head_sha": SHA,
        "diff_sha256": DIFF, "role": role, "model_version": "fixture-model-1",
        "prompt_version": "review-v1", "status": "complete",
        "coverage": {"complete": True, "limitations": []}, "limitations": [],
        "findings": [{
            "id": "F-1", "severity": severity, "confidence": "high", "path": "src/a.py",
            "line": 42, "description": "Unsafe input handling", "evidence": "diff line 42"
        }]
    }


class ReviewHandoffTests(unittest.TestCase):
    def test_human_packet_is_revision_pinned_and_non_authorizing(self):
        packet = build_human_packet(human_input())
        self.assertEqual(packet["head_sha"], SHA)
        self.assertEqual(packet["changed_files"], ["README.md", "src/a.py"])
        self.assertIsNone(packet["decision"])
        self.assertFalse(packet["approval_submitted"])
        self.assertFalse(packet["merge_performed"])
        self.assertEqual(packet["decision_options"], ["approve", "request_changes", "comment", "defer", "decline"])

    def test_human_packet_rejects_changed_head(self):
        data = human_input()
        data["pull_request"]["head_sha"] = "d" * 40
        with self.assertRaises(HandoffError):
            build_human_packet(data)

    def test_human_packet_rejects_authorizing_amrve(self):
        data = human_input()
        data["amrve_report"]["authorization_granted"] = True
        _seal_amrve(data)
        with self.assertRaises(HandoffError):
            build_human_packet(data)

    def test_human_packet_rejects_tampered_amrve_report(self):
        data = human_input()
        data["amrve_report"]["pull_requests"][0]["verdict"] = "blocked"
        with self.assertRaises(HandoffError):
            build_human_packet(data)

    def test_human_packet_rejects_malformed_nested_evidence(self):
        data = human_input()
        data["evidence"]["checks"] = "CI passed"
        with self.assertRaises(HandoffError):
            build_human_packet(data)

    def test_human_packet_requires_complete_changed_file_list(self):
        data = human_input()
        data["pull_request"]["changed_files"] = None
        with self.assertRaises(HandoffError):
            build_human_packet(data)

    def test_human_packet_requires_matching_pr_in_verdict(self):
        data = human_input()
        data["amrve_report"]["pull_requests"][0]["number"] = 13
        _seal_amrve(data)
        with self.assertRaises(HandoffError):
            build_human_packet(data)

    def test_ai_report_consolidates_findings(self):
        report = consolidate_ai_reports({"repository": "owner/repo", "pull_request": 12,
            "base_sha": BASE, "head_sha": SHA, "diff_sha256": DIFF, "files_inspected": ["src/a.py"],
            "agent_reports": [agent_report("security"), agent_report("correctness", "medium")]})
        self.assertEqual(report["verdict"], "findings_present")
        self.assertEqual(len(report["findings"]), 1)
        self.assertEqual(report["findings"][0]["agents"], ["security", "correctness"])
        self.assertTrue(report["findings"][0]["severity_disagreement"])
        self.assertFalse(report["approval_granted"])
        self.assertFalse(report["github_review_submitted"])
        self.assertFalse(report["merge_performed"])

    def test_ai_critical_finding_blocks(self):
        report = consolidate_ai_reports({"repository": "owner/repo", "pull_request": 12,
            "base_sha": BASE, "head_sha": SHA, "diff_sha256": DIFF, "files_inspected": ["src/a.py"],
            "agent_reports": [agent_report(severity="critical")]})
        self.assertEqual(report["verdict"], "blocked")

    def test_ai_no_findings_requires_complete_coverage(self):
        clean = agent_report()
        clean["findings"] = []
        report = consolidate_ai_reports({"repository": "owner/repo", "pull_request": 12,
            "base_sha": BASE, "head_sha": SHA, "diff_sha256": DIFF, "files_inspected": ["src/a.py"], "agent_reports": [clean]})
        self.assertEqual(report["verdict"], "no_findings_within_scope")

    def test_ai_partial_coverage_is_indeterminate(self):
        partial = agent_report()
        partial["status"] = "partial"
        partial["coverage"]["complete"] = False
        partial["findings"] = []
        report = consolidate_ai_reports({"repository": "owner/repo", "pull_request": 12,
            "base_sha": BASE, "head_sha": SHA, "diff_sha256": DIFF, "files_inspected": ["src/a.py"], "agent_reports": [partial]})
        self.assertEqual(report["verdict"], "indeterminate")

    def test_ai_stale_head_is_rejected(self):
        stale = agent_report()
        stale["head_sha"] = "d" * 40
        with self.assertRaises(HandoffError):
            consolidate_ai_reports({"repository": "owner/repo", "pull_request": 12,
                "base_sha": BASE, "head_sha": SHA, "diff_sha256": DIFF, "agent_reports": [stale]})

    def test_ai_diff_mismatch_is_rejected(self):
        stale = agent_report()
        stale["diff_sha256"] = "e" * 64
        with self.assertRaises(HandoffError):
            consolidate_ai_reports({"repository": "owner/repo", "pull_request": 12,
                "base_sha": BASE, "head_sha": SHA, "diff_sha256": DIFF, "agent_reports": [stale]})

    def test_ai_pr_identity_mismatch_is_rejected(self):
        stale = agent_report()
        stale["pull_request"] = 13
        with self.assertRaises(HandoffError):
            consolidate_ai_reports({"repository": "owner/repo", "pull_request": 12,
                "base_sha": BASE, "head_sha": SHA, "diff_sha256": DIFF, "agent_reports": [stale]})

    def test_ai_requires_agent_reports(self):
        with self.assertRaises(HandoffError):
            consolidate_ai_reports({"repository": "owner/repo", "pull_request": 12,
                "base_sha": BASE, "head_sha": SHA, "diff_sha256": DIFF, "agent_reports": []})

    def test_ai_finding_must_belong_to_inspected_file_inventory(self):
        outside = agent_report()
        outside["findings"][0]["path"] = "src/not-inspected.py"
        with self.assertRaises(HandoffError):
            consolidate_ai_reports({"repository": "owner/repo", "pull_request": 12,
                "base_sha": BASE, "head_sha": SHA, "diff_sha256": DIFF,
                "files_inspected": ["src/a.py"], "agent_reports": [outside]})

    def test_ai_rejects_non_object_agent_report(self):
        with self.assertRaises(HandoffError):
            consolidate_ai_reports({"repository": "owner/repo", "pull_request": 12,
                "base_sha": BASE, "head_sha": SHA, "diff_sha256": DIFF, "agent_reports": ["untrusted"]})

    def test_ai_rejects_string_coverage_limitations(self):
        malformed = agent_report()
        malformed["coverage"]["limitations"] = "not an array"
        with self.assertRaises(HandoffError):
            consolidate_ai_reports({"repository": "owner/repo", "pull_request": 12,
                "base_sha": BASE, "head_sha": SHA, "diff_sha256": DIFF, "agent_reports": [malformed]})

    def test_ai_uninspected_files_force_indeterminate(self):
        clean = agent_report()
        clean["findings"] = []
        report = consolidate_ai_reports({"repository": "owner/repo", "pull_request": 12,
            "base_sha": BASE, "head_sha": SHA, "diff_sha256": DIFF,
            "files_inspected": ["src/a.py"], "files_uninspected": ["src/secret.py"], "agent_reports": [clean]})
        self.assertEqual(report["verdict"], "indeterminate")
        self.assertFalse(report["coverage"]["complete"])

    def test_ai_malformed_digest_is_rejected(self):
        with self.assertRaises(HandoffError):
            consolidate_ai_reports({"repository": "owner/repo", "pull_request": 12,
                "base_sha": "not-a-sha", "head_sha": SHA, "diff_sha256": DIFF, "files_inspected": ["src/a.py"],
                "agent_reports": [agent_report()]})


if __name__ == "__main__":
    unittest.main()
