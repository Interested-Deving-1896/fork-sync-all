import hashlib
import json
from pathlib import Path
import unittest

from scripts.fsa_reviewer import analyze


REPO = {"provider": "github", "host": "github.com", "owner": "acme", "name": "demo"}
CHANGE = {"kind": "pull_request", "id": "42", "base_sha": "a" * 40, "head_sha": "b" * 40}
POLICY = {"schema_version": "1.0", "policy_version": "policy-1",
          "required_independent_human_reviews": 1, "required_ai_reviews": 0,
          "required_self_review": True, "waiver_policy": "disabled"}


def file(path, content):
    return {"path": path, "content": content,
            "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest()}


def request(files=None, evidence=None):
    return {"schema_version": "1.0", "repository": REPO, "change": CHANGE,
            "policy": POLICY, "contributor_ids": ["author"],
            "files": files or [], "review_evidence": evidence or []}


class FsaReviewerTests(unittest.TestCase):
    def test_empty_inventory_is_unknown_not_clean(self):
        report = analyze(request())
        self.assertEqual(report["result"], "incomplete_input")
        self.assertIn("empty_file_inventory", report["uncertainties"])
        self.assertFalse(report["approval_granted"])
        self.assertFalse(report["merge_permitted"])

    def test_detects_pull_request_target_with_write_permissions(self):
        content = """on:\n  pull_request_target:\npermissions:\n  contents: write\n"""
        report = analyze(request([file(".github/workflows/unsafe.yml", content)]))
        ids = {f["rule_id"] for f in report["findings"]}
        self.assertIn("PR_TARGET_WRITE_PERMISSION", ids)
        self.assertIn("PR_EVENT_WRITE_PERMISSION", ids)

    def test_detects_secret_reference_in_pull_request_target(self):
        content = "on:\n  pull_request_target:\nenv:\n  TOKEN: ${{ secrets.TOKEN }}\n"
        report = analyze(request([file(".github/workflows/target.yml", content)]))
        self.assertIn("PR_TARGET_SECRET_REFERENCE", {f["rule_id"] for f in report["findings"]})

    def test_checkout_and_merge_writer_patterns_are_reported(self):
        content = "on:\n  pull_request:\nuses: actions/checkout@v4\nrun: gh pr merge 42\n"
        report = analyze(request([file(".github/workflows/merge.yml", content)]))
        ids = {f["rule_id"] for f in report["findings"]}
        self.assertIn("PR_EVENT_CHECKOUT_REQUIRES_REVIEW", ids)
        self.assertIn("MERGE_WRITER_PATTERN", ids)

    def test_digest_mismatch_is_critical_and_stops_file_analysis(self):
        item = file("scripts/do.py", "print('safe')")
        item["sha256"] = "0" * 64
        report = analyze(request([item]))
        self.assertEqual(report["findings"][0]["rule_id"], "SNAPSHOT_DIGEST_MISMATCH")
        self.assertEqual(len(report["findings"]), 1)

    def test_duplicate_paths_are_unknown(self):
        item = file("README.md", "safe")
        report = analyze(request([item, item]))
        self.assertIn("duplicate_file_path:README.md", report["uncertainties"])

    def test_malformed_request_fails_closed(self):
        report = analyze({"schema_version": "0"})
        self.assertEqual(report["result"], "incomplete_input")
        self.assertIn("request_fields_mismatch", report["uncertainties"])
        self.assertFalse(report["approval_granted"])

    def test_all_reports_are_non_authorizing(self):
        report = analyze(request([file("README.md", "hello")]))
        self.assertEqual(report["authorization"], "not_evaluated")
        self.assertFalse(report["approval_granted"])
        self.assertFalse(report["merge_permitted"])
        self.assertEqual(report["mode"], "report_only")

    def test_malformed_unhashable_change_kind_fails_closed(self):\n        bad = request([file("README.md", "hello")])\n        bad["change"]["kind"] = []\n        report = analyze(bad)\n        self.assertEqual(report["result"], "incomplete_input")\n        self.assertIn("invalid_change_binding", report["uncertainties"])\n\n    def test_committed_adversarial_fixture_is_detected(self):\n        fixture = Path(__file__).parent / "fixtures" / "fsa_reviewer_pull_request_target_write.json"\n        item = json.loads(fixture.read_text(encoding="utf-8"))\n        report = analyze(request([item]))\n        self.assertIn("PR_TARGET_WRITE_PERMISSION", {f["rule_id"] for f in report["findings"]})\n\n    def test_revision_is_bound_to_supplied_change(self):
        report = analyze(request([file("README.md", "hello")]))
        self.assertEqual(report["revision"]["head_sha"], CHANGE["head_sha"])
        self.assertEqual(report["revision"]["base_sha"], CHANGE["base_sha"])


if __name__ == "__main__":
    unittest.main()
