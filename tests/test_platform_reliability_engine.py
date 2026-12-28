import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "scripts" / "platform-reliability-engine.py"
NOW = 2_000_000_000


def observed_at(offset_seconds=0):
    return datetime.fromtimestamp(NOW + offset_seconds, tz=timezone.utc).isoformat()


def run_engine(observations):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "input.json"
        path.write_text(json.dumps({"observations": observations}), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(ENGINE), "--input", str(path), "--now-epoch", str(NOW)],
            text=True, capture_output=True, check=True,
        )
        return json.loads(result.stdout)


class PlatformReliabilityEngineTests(unittest.TestCase):
    def test_healthy_quota_is_not_an_incident(self):
        result = run_engine([{
            "kind": "quota", "platform": "gitlab", "namespace": "openos-project",
            "resource": "ci_compute_minutes", "limit": 400, "used": 100,
            "unit": "minutes", "window": "monthly", "observed_at": observed_at(-30),
        }])
        self.assertEqual(result["summary"]["incidents"], 0)
        self.assertEqual(result["assessments"][0]["status"], "healthy")

    def test_compute_quota_exhaustion_is_separate_and_read_only(self):
        result = run_engine([{
            "kind": "quota", "platform": "gitlab", "namespace": "openos-project",
            "resource": "ci_compute_minutes", "limit": 400, "remaining": 0,
            "unit": "minutes", "window": "monthly", "observed_at": observed_at(-30),
        }])
        item = result["incidents"][0]
        self.assertEqual(item["status"], "exhausted")
        self.assertEqual(item["severity"], "critical")
        self.assertIn("evaluate_an_authorized_isolated_self_hosted_runner", item["recommendations"])
        self.assertFalse(result["mutations_performed"])
        self.assertEqual(result["mode"], "observe_only")

    def test_api_rate_limit_exhaustion_is_not_compute_quota(self):
        result = run_engine([{
            "kind": "quota", "platform": "github", "namespace": "owner/repo",
            "resource": "api_primary", "limit": 5000, "remaining": 0,
            "unit": "requests", "window": "hour", "observed_at": observed_at(-30),
        }])
        self.assertEqual(result["incidents"][0]["resource"], "api_primary")
        self.assertNotEqual(result["incidents"][0]["resource"], "ci_compute_minutes")

    def test_stale_quota_observation_fails_closed(self):
        result = run_engine([{
            "kind": "quota", "platform": "gitlab", "resource": "ci_compute_minutes",
            "limit": 400, "remaining": 300, "unit": "minutes", "window": "monthly",
            "observed_at": observed_at(-3600),
        }])
        self.assertEqual(result["assessments"][0]["status"], "unknown")
        self.assertEqual(result["assessments"][0]["reason"], "observation_is_stale")

    def test_runner_outage_and_crash_are_classified_with_evidence(self):
        result = run_engine([
            {"kind": "failure", "platform": "gitlab", "failure_class": "runner_unavailable",
             "runner_id": "runner-1", "observed_at": observed_at(-20), "source_reference": "job/42"},
            {"kind": "failure", "platform": "github", "failure_class": "crash",
             "commit_sha": "abc123", "error_fingerprint": "panic-x", "observed_at": observed_at(-20)},
        ])
        self.assertEqual(result["assessments"][0]["category"], "runner_capacity_or_availability")
        self.assertEqual(result["assessments"][1]["category"], "platform_or_job_crash")
        self.assertTrue(result["assessments"][0]["evidence"]["source_reference"])

    def test_stale_failure_event_fails_closed(self):
        result = run_engine([{
            "kind": "failure", "platform": "gitlab", "failure_class": "ci_quota_exceeded",
            "observed_at": observed_at(-3600),
        }])
        self.assertEqual(result["assessments"][0]["status"], "unknown")
        self.assertEqual(result["assessments"][0]["reason"], "observation_is_stale")

    def test_incident_fingerprints_are_stable_for_same_failure(self):
        observation = {"kind": "failure", "platform": "gitlab", "failure_class": "ci_quota_exceeded",
                       "provider_error_code": "ci_quota_exceeded"}
        result = run_engine([observation, observation])
        self.assertEqual(result["assessments"][0]["incident_id"], result["assessments"][1]["incident_id"])

    def test_non_finite_quota_values_fail_closed(self):
        result = run_engine([{
            "kind": "quota", "platform": "gitlab", "resource": "ci_compute_minutes",
            "limit": float("nan"), "remaining": 10, "unit": "minutes",
            "window": "monthly", "observed_at": observed_at(-30),
        }])
        self.assertEqual(result["assessments"][0]["status"], "unknown")
        self.assertEqual(result["assessments"][0]["reason"], "missing_or_invalid_quota_values")

    def test_malformed_input_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            path.write_text('{"not_observations":[]}', encoding="utf-8")
            result = subprocess.run([sys.executable, str(ENGINE), "--input", str(path)],
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
