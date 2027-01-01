"""Regression tests for FSA's pinned, offline-only MPEF pipeline integration."""

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
MPEF_COMMIT = "4643960da05855836cdd20abfc48263916c9aca6bf56b1f86bf49a43192d2607"


def job_body(workflow, name):
    match = re.search(
        rf"^  {re.escape(name)}:\n(?P<body>.*?)(?=^  [a-zA-Z0-9_-]+:\n|\Z)",
        workflow,
        re.M | re.S,
    )
    return None if match is None else match.group("body")


class MPEFPipelineWiringTests(unittest.TestCase):
    def read(self, name):
        return (WORKFLOWS / name).read_text(encoding="utf-8")

    def test_reusable_gate_is_pinned_and_offline_only(self):
        workflow = self.read("mirror-parity-contract.yml")
        self.assertIn("workflow_call:", workflow)
        self.assertIn(MPEF_COMMIT, workflow)
        self.assertIn("permissions:\n  contents: read", workflow)
        self.assertIn(
            "Live GitHub/GitLab collection: **not implemented or performed by this job**",
            workflow,
        )
        self.assertIn("persist-credentials: false", workflow)
        self.assertNotIn("secrets:", workflow)

    def test_full_chain_gate_precedes_publication(self):
        workflow = self.read("full-chain-flush.yml")
        gate = job_body(workflow, "mirror_parity_contract")
        publish = job_body(workflow, "publish_phase")
        self.assertIsNotNone(gate)
        self.assertIsNotNone(publish)
        self.assertIn("needs: [source_phase, post_reconcile_phase]", gate)
        self.assertNotIn("mirror_parity_contract]", gate)
        self.assertIn("uses: ./.github/workflows/mirror-parity-contract.yml", gate)
        self.assertIn("mirror_parity_contract", publish)

    def test_ota_release_gate_precedes_sbom_and_delivery(self):
        workflow = self.read("ota-release.yml")
        gate = job_body(workflow, "mirror_parity_contract")
        sbom = job_body(workflow, "sbom")
        deliver = job_body(workflow, "deliver")
        self.assertIsNotNone(gate)
        self.assertIsNotNone(sbom)
        self.assertIsNotNone(deliver)
        self.assertIn("needs: [guard]", gate)
        self.assertIn("needs: [guard, mirror_parity_contract]", sbom)
        self.assertIn("mirror_parity_contract", deliver)

    def test_release_gate_precedes_release_job(self):
        workflow = self.read("release.yaml")
        gate = job_body(workflow, "mirror_parity_contract")
        release = job_body(workflow, "release")
        self.assertIsNotNone(gate)
        self.assertIsNotNone(release)
        self.assertIn("needs: mirror_parity_contract", release)

    def test_new_workflow_is_registered_in_workflow_allowlist(self):
        allowlist = (ROOT / "scripts" / "validate-workflows.sh").read_text(encoding="utf-8")
        self.assertIn('"mirror-parity-contract.yml"', allowlist)


if __name__ == "__main__":
    unittest.main()
