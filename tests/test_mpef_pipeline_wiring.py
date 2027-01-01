"""Regression tests for FSA's pinned, offline-only MPEF pipeline integration."""

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
MPEF_COMMIT = "4643960da05855836cdd20abfc48263916c9aca6bf56b1f86bf49a43192d2607"


class MPEFPipelineWiringTests(unittest.TestCase):
    def read(self, name):
        return (WORKFLOWS / name).read_text(encoding="utf-8")

    def test_reusable_gate_is_pinned_and_offline_only(self):
        workflow = self.read("mirror-parity-contract.yml")
        self.assertIn("workflow_call:", workflow)
        self.assertIn(MPEF_COMMIT, workflow)
        self.assertIn("permissions:\n  contents: read", workflow)
        self.assertIn("Live GitHub/GitLab collection: **not implemented or performed by this job**", workflow)
        self.assertNotIn("secrets:", workflow)

    def test_full_chain_gate_precedes_publication(self):
        workflow = self.read("full-chain-flush.yml")
        self.assertRegex(
            workflow,
            r"mirror_parity_contract:\n(?:(?!\n  [a-zA-Z_]+:).)*?uses: \.\/\.github\/workflows\/mirror-parity-contract\.yml",
        )
        publish = re.search(r"  publish_phase:\n(?P<body>.*?)(?=\n  [a-zA-Z_]+:|\Z)", workflow, re.S)
        self.assertIsNotNone(publish)
        self.assertIn("mirror_parity_contract", publish.group("body"))

    def test_ota_release_gate_precedes_sbom_and_delivery(self):
        workflow = self.read("ota-release.yml")
        self.assertIn("mirror_parity_contract", workflow)
        self.assertRegex(workflow, r"sbom:\n(?:(?!\n  [a-zA-Z_]+:).)*?needs: \[guard, mirror_parity_contract\]")
        self.assertRegex(workflow, r"deliver:\n(?:(?!\n  [a-zA-Z_]+:).)*?mirror_parity_contract")

    def test_release_gate_precedes_release_job(self):
        workflow = self.read("release.yaml")
        self.assertIn("mirror_parity_contract", workflow)
        self.assertRegex(workflow, r"release:\n(?:(?!\n  [a-zA-Z_]+:).)*?needs: mirror_parity_contract")

    def test_new_workflow_is_registered_in_workflow_allowlist(self):
        allowlist = (ROOT / "scripts" / "validate-workflows.sh").read_text(encoding="utf-8")
        self.assertIn('"mirror-parity-contract.yml"', allowlist)


if __name__ == "__main__":
    unittest.main()
