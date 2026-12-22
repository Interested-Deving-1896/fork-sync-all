"""Offline tests for the Agnostic OpenDeer Engine."""
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "agnostic-opendeer-engine.py"
FIXTURE = ROOT / "tests" / "fixtures" / "opendeer-engine" / "catalog.json"


def load_engine():
    spec = spec_from_file_location("agnostic_opendeer_engine", SCRIPT)
    assert spec and spec.loader
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class OpenDeerEngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = load_engine()
        self.payload = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_fixture_builds_read_only_plan(self):
        plan = self.engine.build_plan(self.payload)
        self.assertEqual(plan["mode"], "plan_only")
        self.assertFalse(plan["network_accessed"])
        self.assertFalse(plan["remote_writes_performed"])
        self.assertEqual(plan["actions"], [])
        self.assertTrue(plan["review_required"])

    def test_project_topics_are_deduplicated_and_sorted(self):
        project = self.engine.validate_project(self.payload["projects"][0])
        self.assertEqual(project["topics"], ["automation", "linux"])
        self.assertEqual(project["trust"], "unverified")

    def test_external_contribution_never_becomes_approval(self):
        event = self.engine.validate_contribution(self.payload["contributions"][0])
        self.assertFalse(event["approval"])
        self.assertTrue(event["requires_independent_review"])

    def test_rejects_non_https_and_credentials(self):
        record = dict(self.payload["projects"][0], repository_url="http://github.com/example/repo")
        with self.assertRaises(self.engine.OpenDeerError):
            self.engine.validate_project(record)
        record["repository_url"] = "https://user:secret@github.com/example/repo"
        with self.assertRaises(self.engine.OpenDeerError):
            self.engine.validate_project(record)

    def test_rejects_non_opendeer_source_url(self):
        record = dict(self.payload["projects"][0], source_url="https://example.org/listing")
        with self.assertRaises(self.engine.OpenDeerError):
            self.engine.validate_project(record)

    def test_rejects_duplicate_identifiers(self):
        duplicate = dict(self.payload)
        duplicate["projects"] = duplicate["projects"] * 2
        with self.assertRaises(self.engine.OpenDeerError):
            self.engine.build_plan(duplicate)

    def test_rejects_duplicate_repository_identity(self):
        duplicate = dict(self.payload)
        second = dict(duplicate["projects"][0], project_id="another-id")
        duplicate["projects"] = duplicate["projects"] + [second]
        with self.assertRaises(self.engine.OpenDeerError):
            self.engine.build_plan(duplicate)

    def test_rejects_non_https_external_reference(self):
        event = dict(self.payload["contributions"][0], external_reference="http://example.org/pr/1")
        with self.assertRaises(self.engine.OpenDeerError):
            self.engine.validate_contribution(event)

    def test_cli_validate_and_plan(self):
        import subprocess
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "plan.json"
            validated = subprocess.run(
                ["python3", str(SCRIPT), "validate", "--input", str(FIXTURE)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(validated.returncode, 0, validated.stderr)
            planned = subprocess.run(
                ["python3", str(SCRIPT), "plan", "--input", str(FIXTURE), "--output", str(output)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(planned.returncode, 0, planned.stderr)
            self.assertTrue(output.is_file())
            self.assertEqual(json.loads(output.read_text())["actions"], [])


if __name__ == "__main__":
    unittest.main()
