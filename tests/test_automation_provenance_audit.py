import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "automation-provenance-audit.py"
SPEC = importlib.util.spec_from_file_location("automation_provenance_audit", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ProvenanceAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        subprocess.run(["git", "-C", str(self.root), "config", "user.name", "Fixture Author"], check=True)
        subprocess.run(["git", "-C", str(self.root), "config", "user.email", "fixture@example.invalid"], check=True)
        (self.root / ".github/workflows").mkdir(parents=True)
        self.path = ".github/workflows/ci.yml"
        self.file = self.root / self.path
        self.file.write_text("name: first\n", encoding="utf-8")
        self.commit("first")
        self.first = subprocess.check_output(
            ["git", "-C", str(self.root), "rev-parse", "HEAD"], text=True
        ).strip()
        self.file.write_text("name: second\n", encoding="utf-8")
        self.commit("second")

    def tearDown(self):
        self.temp.cleanup()

    def commit(self, message):
        subprocess.run(["git", "-C", str(self.root), "add", self.path], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-q", "-m", message], check=True)

    def inventory(self, *paths):
        return {"assets": [{"path": path} for path in paths]}

    def test_records_first_and_latest_available_commit(self):
        result = MODULE.audit(self.root, self.inventory(self.path))
        record = result["assets"][0]
        self.assertEqual(record["available_commit_count"], 2)
        self.assertEqual(record["earliest_observed_commit"], self.first)
        self.assertEqual(record["latest_observed_commit"], result["repository_head"])
        self.assertTrue(record["history_complete"])
        self.assertEqual(result["coverage"], "complete-for-supplied-assets")

    def test_never_promotes_repository_history_to_origin_claim(self):
        result = MODULE.audit(self.root, self.inventory(self.path))
        record = result["assets"][0]
        self.assertEqual(record["origin_classification"], "unknown-or-unverified")
        self.assertFalse(record["origin_claimed"])
        self.assertEqual(result["summary"]["origin_claim_count"], 0)
        self.assertTrue(result["semantics"]["repository_presence_is_not_authorship_proof"])

    def test_missing_path_is_explicit_and_partial(self):
        result = MODULE.audit(self.root, self.inventory("missing.yml"))
        self.assertEqual(result["assets"][0]["history_state"], "path-missing-or-symlink")
        self.assertFalse(result["assets"][0]["history_complete"])
        self.assertEqual(result["coverage"], "partial")

    def test_unsafe_and_duplicate_paths_are_not_scanned_twice(self):
        result = MODULE.audit(self.root, self.inventory("../outside.yml", self.path, self.path))
        self.assertEqual(len(result["assets"]), 1)
        self.assertEqual(result["assets"][0]["path"], self.path)

    def test_shallow_history_is_partial(self):
        shallow_file = self.root / ".git" / "shallow"
        shallow_file.write_text(result_head := MODULE.git(self.root, "rev-parse", "HEAD") + "\n",
                                encoding="utf-8")
        result = MODULE.audit(self.root, self.inventory(self.path))
        self.assertTrue(result["repository_history_shallow"])
        self.assertFalse(result["assets"][0]["history_complete"])
        self.assertEqual(result["coverage"], "partial")
        self.assertEqual(result["repository_head"], result_head.strip())

    def test_report_id_is_deterministic_for_same_snapshot(self):
        first = MODULE.audit(self.root, self.inventory(self.path))
        second = MODULE.audit(self.root, self.inventory(self.path))
        self.assertEqual(first["report_id"], second["report_id"])

    def test_schema_is_valid_json_and_enforces_no_origin_claim(self):
        schema_path = Path(__file__).resolve().parents[1] / "schema" / "automation-provenance-audit.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["assets"]["items"]["properties"]["origin_claimed"]["const"], False)
        self.assertEqual(schema["properties"]["summary"]["properties"]["origin_claim_count"]["const"], 0)


if __name__ == "__main__":
    unittest.main()
