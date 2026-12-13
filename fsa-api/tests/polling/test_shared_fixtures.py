import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "core" / "polling"))
from engine import PollPolicy
from lifecycle import PollCheckpoint, plan_poll


class SharedPollingFixtureTests(unittest.TestCase):
    def test_shared_lifecycle_fixtures_match_reference_contract(self):
        fixture = json.loads((ROOT / "tests/fixtures/agnostic-polling-checkpoints-v1.json").read_text())
        self.assertEqual(fixture["contract"], "agnostic-polling-checkpoint/v1")
        self.assertEqual(fixture["observation_contract"], "agnostic-polling-observation/v1")
        p = fixture["policy"]
        policy = PollPolicy(p["interval_seconds"], p["minimum_seconds"], p["maximum_seconds"], p["max_failures"], p["backoff_factor"])
        now = datetime.fromisoformat(fixture["now"].replace("Z", "+00:00"))
        for case in fixture["cases"]:
            with self.subTest(case=case["name"]):
                cp = case["checkpoint"]
                checkpoint = PollCheckpoint(
                    target_id=cp["target_id"],
                    consecutive_failures=cp["consecutive_failures"],
                    last_attempt_at=datetime.fromisoformat(cp["last_attempt_at"].replace("Z", "+00:00")) if "last_attempt_at" in cp else None,
                    lease_expires_at=datetime.fromisoformat(cp["lease_expires_at"].replace("Z", "+00:00")) if "lease_expires_at" in cp else None,
                    cursor=cp.get("cursor"),
                    paused=cp["paused"],
                )
                self.assertEqual(plan_poll(policy, checkpoint, now).lifecycle.value, case["expected"])
                self.assertEqual(cp["schema"], fixture["contract"])
                self.assertTrue(cp["read_only"])
        for case in fixture["invalid_cases"]:
            with self.subTest(invalid=case["name"]):
                cp = case["checkpoint"]
                self.assertEqual(cp["schema"], fixture["contract"])
                if cp.get("read_only") is not True:
                    with self.assertRaises(AssertionError):
                        self.assertIs(cp.get("read_only"), True)
                else:
                    checkpoint = PollCheckpoint(cp["target_id"], cp["consecutive_failures"], cursor=cp.get("cursor"), paused=cp["paused"])
                    with self.assertRaises(ValueError):
                        plan_poll(policy, checkpoint, now)


if __name__ == "__main__":
    unittest.main()
