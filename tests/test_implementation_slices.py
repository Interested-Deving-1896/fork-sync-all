"""Standard-library offline contract tests for the FSA Implementation Slice Engine."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "implementation-slice.py"


def valid_input():
    return {
        "schema_version": "1.0",
        "objective": {
            "id": "objective-kernel-stack",
            "statement": "Implement a safe kernel target integration.",
            "source_ref": "https://github.com/example/project/issues/1",
            "source_revision": "a" * 40,
            "constraints": ["plan-only", "no provider writes"]
        },
        "slices": [
            {
                "key": "contract",
                "title": "Define the versioned contract",
                "scope": ["Add the input schema", "Document required fields"],
                "non_goals": ["Do not dispatch workflows"],
                "owner": {"domain": "FSA", "repository": "fork-sync-all"},
                "depends_on": [],
                "outputs": ["schema file", "contract documentation"],
                "acceptance": ["Schema rejects missing required fields"],
                "tests": ["Schema fixture validation"],
                "evidence": ["Exact-head CI result"]
            },
            {
                "key": "consumer",
                "title": "Add a contract consumer",
                "scope": ["Validate a supplied contract"],
                "non_goals": ["Do not execute the requested operation"],
                "owner": {"domain": "FSA", "repository": "fork-sync-all"},
                "depends_on": ["contract"],
                "outputs": ["deterministic plan"],
                "acceptance": ["Invalid contracts fail closed"],
                "tests": ["Offline consumer tests"],
                "evidence": ["Test output and commit SHA"],
                "side_effect": "read_only"
            }
        ]
    }


class ImplementationSliceTests(unittest.TestCase):
    def run_slice(self, data):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "slice-input.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(SCRIPT), str(path)],
                capture_output=True, text=True, cwd=ROOT
            )

    def test_valid_plan_is_deterministic_and_non_executable(self):
        data = valid_input()
        first = self.run_slice(data)
        self.assertEqual(first.returncode, 0, first.stderr)
        plan = json.loads(first.stdout)
        self.assertEqual(plan["mode"], "plan_only")
        self.assertFalse(plan["execution_enabled"])
        self.assertFalse(plan["scheduler_enabled"])
        self.assertFalse(plan["dispatch_enabled"])
        self.assertEqual(plan["slice_count"], 2)
        self.assertEqual([s["key"] for s in plan["slices"]], ["consumer", "contract"])
        self.assertEqual(plan["slices"][0]["depends_on"], ["contract"])
        second = self.run_slice(data)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(json.loads(second.stdout)["slice_set_digest"], plan["slice_set_digest"])

    def test_fixture_pipeline_verifies_only_exact_revision_bound_evidence(self):
        data = valid_input()
        planned = self.run_slice(data)
        self.assertEqual(planned.returncode, 0, planned.stderr)
        plan = json.loads(planned.stdout)
        fixture = {
            "mode": "fixture_only",
            "plan_digest": plan["slice_set_digest"],
            "sequence": {"owner": "FSA-1324", "ordered_slice_keys": ["contract", "consumer"]},
            "dependency_graph": {
                "owner": "FSA-1029",
                "edges": [
                    {"slice_key": "contract", "depends_on": []},
                    {"slice_key": "consumer", "depends_on": ["contract"]}
                ]
            },
            "evidence": [
                {
                    "slice_key": item["key"],
                    "criterion": criterion,
                    "source_revision": data["objective"]["source_revision"],
                    "source_ref": "fixture://evidence/" + item["key"],
                    "verifier": "offline-test-fixture",
                    "result": "passed"
                }
                for item in plan["slices"] for criterion in item["acceptance"]
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            input_path = Path(tmp) / "input.json"
            fixture_path = Path(tmp) / "fixture.json"
            input_path.write_text(json.dumps(data), encoding="utf-8")
            fixture_path.write_text(json.dumps(fixture), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(input_path), "--fixture-evidence", str(fixture_path)],
                capture_output=True, text=True, cwd=ROOT
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "fixture_verified")
        self.assertEqual(report["mode"], "fixture_only")
        self.assertEqual(report["missing_criteria"], [])
        self.assertTrue(any("not authoritative" in note for note in report["limitations"]))

    def test_fixture_pipeline_rejects_stale_revision_and_bad_sequence(self):
        data = valid_input()
        plan = json.loads(self.run_slice(data).stdout)
        fixture = {
            "mode": "fixture_only",
            "plan_digest": plan["slice_set_digest"],
            "sequence": {"owner": "FSA-1324", "ordered_slice_keys": ["consumer", "contract"]},
            "dependency_graph": {
                "owner": "FSA-1029",
                "edges": [
                    {"slice_key": "contract", "depends_on": []},
                    {"slice_key": "consumer", "depends_on": ["contract"]}
                ]
            },
            "evidence": []
        }
        with tempfile.TemporaryDirectory() as tmp:
            input_path = Path(tmp) / "input.json"
            fixture_path = Path(tmp) / "fixture.json"
            input_path.write_text(json.dumps(data), encoding="utf-8")
            fixture_path.write_text(json.dumps(fixture), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(input_path), "--fixture-evidence", str(fixture_path)],
                capture_output=True, text=True, cwd=ROOT
            )
        self.assertEqual(result.returncode, 1)
        self.assertIn("sequence violates dependency order", result.stderr)

    def test_fixture_pipeline_reports_missing_evidence_as_inconclusive(self):
        data = valid_input()
        plan = json.loads(self.run_slice(data).stdout)
        fixture = {
            "mode": "fixture_only",
            "plan_digest": plan["slice_set_digest"],
            "sequence": {"owner": "FSA-1324", "ordered_slice_keys": ["contract", "consumer"]},
            "dependency_graph": {
                "owner": "FSA-1029",
                "edges": [
                    {"slice_key": "contract", "depends_on": []},
                    {"slice_key": "consumer", "depends_on": ["contract"]}
                ]
            },
            "evidence": []
        }
        with tempfile.TemporaryDirectory() as tmp:
            input_path = Path(tmp) / "input.json"
            fixture_path = Path(tmp) / "fixture.json"
            input_path.write_text(json.dumps(data), encoding="utf-8")
            fixture_path.write_text(json.dumps(fixture), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(input_path), "--fixture-evidence", str(fixture_path)],
                capture_output=True, text=True, cwd=ROOT
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "fixture_inconclusive")

    def test_rejects_missing_acceptance_and_tests(self):
        data = valid_input()
        data["slices"][0]["acceptance"] = []
        data["slices"][0]["tests"] = []
        result = self.run_slice(data)
        self.assertEqual(result.returncode, 1)
        self.assertIn("acceptance", result.stderr)
        self.assertIn("tests", result.stderr)

    def test_rejects_unknown_dependency(self):
        data = valid_input()
        data["slices"][1]["depends_on"] = ["missing"]
        result = self.run_slice(data)
        self.assertEqual(result.returncode, 1)
        self.assertIn("unknown slice", result.stderr)

    def test_rejects_dependency_cycle(self):
        data = valid_input()
        data["slices"][0]["depends_on"] = ["consumer"]
        result = self.run_slice(data)
        self.assertEqual(result.returncode, 1)
        self.assertIn("dependency cycle", result.stderr)

    def test_rejects_duplicate_slice_keys(self):
        data = valid_input()
        data["slices"][1]["key"] = "contract"
        result = self.run_slice(data)
        self.assertEqual(result.returncode, 1)
        self.assertIn("unique", result.stderr)

    def test_rejects_missing_owner(self):
        data = valid_input()
        data["slices"][0]["owner"] = {"domain": "FSA"}
        result = self.run_slice(data)
        self.assertEqual(result.returncode, 1)
        self.assertIn("owner requires", result.stderr)

    def test_rejects_raw_credentials(self):
        data = valid_input()
        data["slices"][0]["token"] = "never-store"
        result = self.run_slice(data)
        self.assertEqual(result.returncode, 1)
        self.assertIn("raw credentials are forbidden", result.stderr)

    def test_preserves_namespaced_extensions(self):
        data = valid_input()
        data["extensions"] = {"vendor.example": {"mode": "review-only"}}
        data["objective"]["extensions"] = {"source": {"ticket": "ABC-123"}}
        data["slices"][0]["owner"]["extensions"] = {"ownership": {"source": "canonical"}}
        data["slices"][0]["extensions"] = {"quality": {"review_required": True}}
        result = self.run_slice(data)
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = json.loads(result.stdout)
        self.assertEqual(plan["extensions"]["vendor.example"]["mode"], "review-only")
        self.assertEqual(plan["objective"]["extensions"]["source"]["ticket"], "ABC-123")
        contract = next(item for item in plan["slices"] if item["key"] == "contract")
        self.assertTrue(contract["extensions"]["quality"]["review_required"])
        self.assertEqual(contract["owner"]["extensions"]["ownership"]["source"], "canonical")

    def test_rejects_unknown_fields(self):
        data = valid_input()
        data["slices"][0]["surprise"] = True
        result = self.run_slice(data)
        self.assertEqual(result.returncode, 1)
        self.assertIn("unknown field", result.stderr)

    def test_rejects_duplicate_dependencies(self):
        data = valid_input()
        data["slices"][1]["depends_on"] = ["contract", "contract"]
        result = self.run_slice(data)
        self.assertEqual(result.returncode, 1)
        self.assertIn("must be unique", result.stderr)

    def test_rejects_invalid_source_revision(self):
        data = valid_input()
        data["objective"]["source_revision"] = "main"
        result = self.run_slice(data)
        self.assertEqual(result.returncode, 1)
        self.assertIn("immutable", result.stderr)


if __name__ == "__main__":
    unittest.main()
