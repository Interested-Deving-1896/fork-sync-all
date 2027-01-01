import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "agnostic_current_disposition",
    ROOT / "engines" / "agnostic_current_disposition_engine.py",
)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

REV = "a" * 40
NOW = "2026-12-30T12:00:00Z"


def sample(**overrides):
    value = {
        "schema_version": "1.0.0",
        "subject": {"kind": "pull_request", "id": "github:repo:7", "revision": REV},
        "observed_at": "2026-12-30T11:59:00Z",
        "required_dimensions": ["lifecycle", "validation", "review", "policy"],
        "dimensions": {
            "lifecycle": {"status": "pass", "revision": REV, "observed_at": "2026-12-30T11:59:00Z", "evidence": ["pr://7"]},
            "validation": {"status": "pass", "revision": REV, "observed_at": "2026-12-30T11:59:00Z", "evidence": ["checks://sha/" + REV]},
            "review": {"status": "pass", "revision": REV, "observed_at": "2026-12-30T11:59:00Z", "evidence": ["reviews://7"]},
            "policy": {"status": "pass", "revision": REV, "observed_at": "2026-12-30T11:59:00Z", "evidence": ["ruleset://main"]},
        },
    }
    value.update(overrides)
    return value


class CurrentDispositionTests(unittest.TestCase):
    def test_all_required_dimensions_yield_current_not_authorization(self):
        result = MODULE.evaluate(sample(), evaluated_at=NOW)
        self.assertEqual(result["current_disposition"], "current")
        self.assertEqual(result["authorization"], "not_evaluated")
        self.assertFalse(result["mutation_performed"])
        self.assertFalse(result["provider_state_changed"])

    def test_missing_dimension_is_unknown_not_current(self):
        data = sample()
        del data["dimensions"]["review"]
        self.assertEqual(MODULE.evaluate(data, evaluated_at=NOW)["current_disposition"], "unknown")

    def test_failed_dimension_dominates_pending_and_unknown(self):
        data = sample()
        data["dimensions"]["policy"]["status"] = "fail"
        self.assertEqual(MODULE.evaluate(data, evaluated_at=NOW)["current_disposition"], "fail")

    def test_revision_mismatch_is_unknown(self):
        data = sample()
        data["dimensions"]["validation"]["revision"] = "b" * 40
        result = MODULE.evaluate(data, evaluated_at=NOW)
        self.assertEqual(result["current_disposition"], "unknown")
        self.assertIn("revision_mismatch", result["reasons"])

    def test_stale_snapshot_is_not_current(self):
        data = sample(observed_at="2026-12-30T10:00:00Z")
        result = MODULE.evaluate(data, evaluated_at=NOW, max_age_seconds=60)
        self.assertEqual(result["current_disposition"], "stale")
        self.assertFalse(result["evidence_fresh"])

    def test_passing_dimension_requires_evidence(self):
        data = sample()
        data["dimensions"]["review"]["evidence"] = []
        self.assertEqual(MODULE.evaluate(data, evaluated_at=NOW)["current_disposition"], "unknown")

    def test_failure_without_evidence_is_unknown_not_an_authoritative_failure(self):
        data = sample()
        data["dimensions"]["policy"]["status"] = "fail"
        data["dimensions"]["policy"]["evidence"] = []
        self.assertEqual(MODULE.evaluate(data, evaluated_at=NOW)["current_disposition"], "unknown")

    def test_future_snapshot_is_stale(self):
        data = sample(observed_at="2026-12-30T13:00:00Z")
        self.assertEqual(MODULE.evaluate(data, evaluated_at=NOW)["current_disposition"], "stale")

    def test_old_dimension_evidence_is_stale_even_when_snapshot_is_fresh(self):
        data = sample()
        data["dimensions"]["review"]["observed_at"] = "2026-12-30T10:00:00Z"
        result = MODULE.evaluate(data, evaluated_at=NOW, max_age_seconds=60)
        self.assertEqual(result["dimensions"]["review"]["status"], "stale")
        self.assertEqual(result["current_disposition"], "stale")

    def test_unknown_dimension_is_rejected(self):
        data = sample()
        data["dimensions"]["untrusted"] = {"status": "pass", "revision": REV, "observed_at": "2026-12-30T11:59:00Z", "evidence": ["x"]}
        with self.assertRaises(ValueError):
            MODULE.evaluate(data, evaluated_at=NOW)

    def test_unsupported_status_is_unknown(self):
        data = sample()
        data["dimensions"]["review"]["status"] = "looks-good"
        self.assertEqual(MODULE.evaluate(data, evaluated_at=NOW)["current_disposition"], "unknown")

    def test_timezone_is_required(self):
        with self.assertRaises(ValueError):
            MODULE.evaluate(sample(), evaluated_at="2026-12-30T12:00:00")

    def test_duplicate_required_dimensions_rejected(self):
        data = sample(required_dimensions=["review", "review"])
        with self.assertRaises(ValueError):
            MODULE.evaluate(data, evaluated_at=NOW)


if __name__ == "__main__":
    unittest.main()
