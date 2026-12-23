import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "amvach_validator",
    ROOT / "scripts" / "validate_machine_verifiable_architecture_ci_hardening.py",
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class AssessmentValidatorTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "config" / "machine-verifiable-architecture-ci-hardening.example.json").read_text())

    def test_example_is_valid_but_not_certified(self):
        report = MODULE.validate(self.data)
        self.assertEqual(report["overall"], "not_certified")
        self.assertEqual(report["not_assessed"], 2)

    def test_verified_control_requires_evidence(self):
        self.data["controls"][0]["status"] = "verified"
        with self.assertRaises(MODULE.ValidationError):
            MODULE.validate(self.data)

    def test_verified_control_requires_commit_bound_evidence(self):
        self.data["controls"][0]["status"] = "verified"
        self.data["controls"][0]["evidence"] = [{"kind": "workflow", "reference": "run/1", "commit": "bad"}]
        with self.assertRaises(MODULE.ValidationError):
            MODULE.validate(self.data)

    def test_duplicate_control_ids_rejected(self):
        self.data["controls"].append(dict(self.data["controls"][0]))
        with self.assertRaises(MODULE.ValidationError):
            MODULE.validate(self.data)

    def test_unknown_fields_rejected(self):
        self.data["unexpected"] = True
        with self.assertRaises(MODULE.ValidationError):
            MODULE.validate(self.data)

    def test_malformed_enum_types_rejected_without_crash(self):
        self.data["controls"][0]["status"] = []
        with self.assertRaises(MODULE.ValidationError):
            MODULE.validate(self.data)

    def test_malformed_domain_type_rejected_without_crash(self):
        self.data["controls"][0]["domain"] = []
        with self.assertRaises(MODULE.ValidationError):
            MODULE.validate(self.data)

    def test_malformed_authorization_mode_rejected_without_crash(self):
        self.data["authorization"]["mode"] = []
        with self.assertRaises(MODULE.ValidationError):
            MODULE.validate(self.data)

    def test_independent_review_cannot_be_disabled(self):
        self.data["authorization"]["independent_review_required"] = False
        with self.assertRaises(MODULE.ValidationError):
            MODULE.validate(self.data)

    def test_writes_are_not_claimed(self):
        self.data["authorization"]["writes_performed"] = True
        with self.assertRaises(MODULE.ValidationError):
            MODULE.validate(self.data)


if __name__ == "__main__":
    unittest.main()
