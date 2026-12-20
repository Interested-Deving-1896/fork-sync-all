#!/usr/bin/env python3
"""Offline regression tests for the default-branch validation remediation."""

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_WORKFLOW = ROOT / ".github/workflows/xnulinux-evidence-gate.yml"
SYNC_MANIFEST = ROOT / "config/workflow-sync.yml"

EXPECTED_GITHUB_ONLY = {
    "fsa-api-containment.yml",
    "readme-updater-validation.yml",
    "test-monorepo-import.yml",
    "xnulinux-evidence-gate.yml",
    "default-branch-validation-remediation.yml",
}
FULL_SHA = re.compile(r"^[0-9a-fA-F]{40}$")


class DefaultBranchValidationRemediationTests(unittest.TestCase):
    def test_evidence_workflow_external_actions_are_immutable(self):
        content = EVIDENCE_WORKFLOW.read_text(encoding="utf-8")
        uses = re.findall(r"^\s*-?\s*uses:\s*([^\s#]+)", content, re.MULTILINE)
        self.assertTrue(uses, "expected at least one action reference")
        expected = {
            "actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803",
            "actions/setup-python@ece7cb06caefa5fff74198d8649806c4678c61a1",
            "actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02",
        }
        self.assertEqual(set(uses), expected)
        for reference in uses:
            self.assertIn("@", reference, reference)
            self.assertRegex(reference.rsplit("@", 1)[-1], FULL_SHA, reference)

    def test_missing_workflows_are_registered_as_github_only(self):
        content = SYNC_MANIFEST.read_text(encoding="utf-8")
        marker = re.search(r"^github_only:\s*$", content, re.MULTILINE)
        self.assertIsNotNone(marker, "github_only section must exist")
        remainder = content[marker.end():]
        next_section = re.search(
            r"^[A-Za-z_][A-Za-z0-9_-]*:\s*$", remainder, re.MULTILINE
        )
        github_only_content = remainder[:next_section.start()] if next_section else remainder
        registered = set(
            re.findall(
                r"^\s+-\s+workflow_file:\s*([^\s#]+)",
                github_only_content,
                re.MULTILINE,
            )
        )
        self.assertTrue(
            EXPECTED_GITHUB_ONLY.issubset(registered),
            f"missing manifest entries: {sorted(EXPECTED_GITHUB_ONLY - registered)}",
        )

    def test_offline_workflow_is_branch_scoped_and_read_only(self):
        path = ROOT / ".github/workflows/default-branch-validation-remediation.yml"
        content = path.read_text(encoding="utf-8")
        self.assertIn("fix/default-branch-validation-remediation-1011", content)
        self.assertIn("branches:", content)
        self.assertNotIn("workflow_dispatch:", content)
        self.assertNotIn("contents: write", content)
        self.assertIn("persist-credentials: false", content)
        uses = re.findall(r"^\s*-?\s*uses:\s*([^\s#]+)", content, re.MULTILINE)
        self.assertTrue(uses, "expected a pinned checkout action")
        for reference in uses:
            self.assertRegex(reference.rsplit("@", 1)[-1], FULL_SHA, reference)

    def test_registered_workflows_exist(self):
        for filename in EXPECTED_GITHUB_ONLY:
            self.assertTrue(
                (ROOT / ".github/workflows" / filename).is_file(),
                f"manifest entry has no workflow file: {filename}",
            )


if __name__ == "__main__":
    unittest.main()
