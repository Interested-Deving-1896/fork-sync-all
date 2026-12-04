import json
import tempfile
import unittest
from pathlib import Path
import importlib.util

validator_path = Path(__file__).resolve().parents[1] / "scripts" / "validate-policy-bundle.py"
spec = importlib.util.spec_from_file_location("validate_policy_bundle", validator_path)
validator_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator_module)
validate_policy_bundle = validator_module.validate_policy_bundle

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "schemas" / "policy-bundle-v1.schema.json").read_text())


class PolicyBundleSchemaTests(unittest.TestCase):
    def test_schema_is_valid_draft_2020_12(self):
        Draft202012Validator.check_schema(SCHEMA)

    def test_valid_bundle_passes(self):
        bundle = {"schema_version": 1, "revision": "r1",
                  "rules": [{"id": "read-repo", "effect": "allow",
                             "match": {"action": "read", "repository": "owner/repo"}}]}
        errors = list(Draft202012Validator(SCHEMA, format_checker=FormatChecker()).iter_errors(bundle))
        self.assertEqual(errors, [])

    def test_untrusted_deferrals_and_unknown_fields_are_rejected(self):
        bundle = {"schema_version": 1, "revision": "r1", "mandatory_deferrals": [],
                  "rules": [{"id": "a", "effect": "allow", "match": {"action": "read"}}]}
        errors = list(Draft202012Validator(SCHEMA).iter_errors(bundle))
        self.assertTrue(errors)

    def test_invalid_timestamp_is_rejected(self):
        bundle = {"schema_version": 1, "revision": "r1",
                  "rules": [{"id": "a", "effect": "allow", "match": {"action": "read"},
                             "expires_at": "tomorrow"}]}
        errors = list(Draft202012Validator(SCHEMA, format_checker=FormatChecker()).iter_errors(bundle))
        self.assertTrue(errors)


    def test_cli_validator_accepts_and_rejects_bundles(self):
        valid = {"schema_version": 1, "revision": "r1",
                 "rules": [{"id": "a", "effect": "allow", "match": {"action": "read"}}]}
        invalid = {**valid, "mandatory_deferrals": []}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "policy.json"
            path.write_text(json.dumps(valid), encoding="utf-8")
            self.assertEqual(validate_policy_bundle(path), [])
            path.write_text(json.dumps(invalid), encoding="utf-8")
            self.assertTrue(validate_policy_bundle(path))


if __name__ == "__main__":
    unittest.main()
