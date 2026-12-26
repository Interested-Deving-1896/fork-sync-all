import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "aaie_validator", ROOT / "scripts" / "validate-assimilate-incorporate-intake.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(MODULE)


class AssimilateIncorporateIntakeTests(unittest.TestCase):
    def setUp(self):
        self.record = json.loads(
            (ROOT / "config" / "agnostic-assimilate-incorporate-intake.example.json").read_text()
        )

    def test_example_record_is_valid_and_deferred(self):
        self.assertEqual(MODULE.validate(self.record), [])
        self.assertEqual(self.record["disposition"], "defer")

    def test_accept_requires_complete_evidence(self):
        self.record["disposition"] = "accept"
        errors = MODULE.validate(self.record)
        self.assertTrue(any("accept requires complete assessment" in error for error in errors))

    def test_verified_acceptance_requires_all_gates(self):
        self.record["disposition"] = "accept"
        self.record["assessment"].update({
            "status": "complete",
            "provenance": "verified",
            "license": "compatible",
            "security": "no_known_issue",
            "compatibility": "compatible",
            "coverage_gaps": [],
        })
        self.assertEqual(MODULE.validate(self.record), [])

    def test_accept_with_conditions_requires_conditions(self):
        self.record["disposition"] = "accept_with_conditions"
        self.record["conditions"] = []
        self.assertTrue(any("requires at least one condition" in error for error in MODULE.validate(self.record)))

    def test_invalid_url_and_digest_are_rejected(self):
        self.record["source"]["canonical_url"] = "javascript:alert(1)"
        self.record["source"]["content_sha256"] = "not-a-hash"
        errors = MODULE.validate(self.record)
        self.assertTrue(any("absolute HTTP(S)" in error for error in errors))
        self.assertTrue(any("SHA-256" in error for error in errors))

    def test_independent_review_cannot_be_disabled(self):
        self.record["authorization"]["independent_review_required"] = False
        self.assertTrue(any("independent review" in error for error in MODULE.validate(self.record)))

    def test_duplicate_capabilities_are_rejected(self):
        self.record["capabilities"].append(self.record["capabilities"][0])
        self.assertTrue(any("must be unique" in error for error in MODULE.validate(self.record)))

    def test_malformed_enum_types_fail_closed_without_crashing(self):
        self.record["source"]["kind"] = []
        self.record["disposition"] = {}
        self.record["assessment"]["status"] = []
        errors = MODULE.validate(self.record)
        self.assertTrue(any("source.kind" in error for error in errors))
        self.assertTrue(any("disposition" in error for error in errors))
        self.assertTrue(any("assessment.status" in error for error in errors))

    def test_unexpected_fields_are_rejected(self):
        self.record["unreviewed_write_permission"] = True
        self.record["source"]["extra"] = "unexpected"
        errors = MODULE.validate(self.record)
        self.assertTrue(any("unexpected top-level" in error for error in errors))
        self.assertTrue(any("source has unexpected" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
