import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("fixture_runner", ROOT / "scripts" / "validate-uaapi-fixtures.py")
RUNNER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUNNER)

class FixtureBackedUAAPIIntegrationTests(unittest.TestCase):
    def test_mutable_or_missing_upstream_pin_fails_closed(self):
        manifest = {"upstream": {"source_revision": "main", "schema_sha256": None}}
        with tempfile.TemporaryDirectory() as directory:
            schema = Path(directory) / "schema.json"
            schema.write_text("{}", encoding="utf-8")
            errors = RUNNER.validate_pin(manifest, schema)
        self.assertTrue(any("immutable 40-character commit SHA" in item for item in errors))
        self.assertTrue(any("SHA-256 digest" in item for item in errors))

    def test_schema_digest_mismatch_fails_closed(self):
        manifest = {"upstream": {"source_revision": "a" * 40, "schema_sha256": "0" * 64}}
        with tempfile.TemporaryDirectory() as directory:
            schema = Path(directory) / "schema.json"
            schema.write_text("{}", encoding="utf-8")
            errors = RUNNER.validate_pin(manifest, schema)
        self.assertIn("upstream schema SHA-256 does not match the manifest", errors)

if __name__ == "__main__":
    unittest.main()
