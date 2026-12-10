import json
import sys
import unittest
from pathlib import Path

POLLING = Path(__file__).resolve().parents[2] / "core" / "polling"
sys.path.insert(0, str(POLLING))
from lifecycle import observation_idempotency_key
from engine import PollPolicy


class PollingContractTests(unittest.TestCase):
    def test_contract_schema_ids_are_versioned_and_read_only(self):
        root = Path(__file__).resolve().parents[2].parent / "schemas"
        observation = json.loads((root / "polling-observation-v1.schema.json").read_text())
        checkpoint = json.loads((root / "polling-checkpoint-v1.schema.json").read_text())
        self.assertEqual(observation["properties"]["schema"]["const"], "agnostic-polling-observation/v1")
        self.assertEqual(observation["properties"]["read_only"]["const"], True)
        self.assertEqual(checkpoint["properties"]["schema"]["const"], "agnostic-polling-checkpoint/v1")
        self.assertEqual(checkpoint["properties"]["read_only"]["const"], True)

    def test_deduplication_requires_sha256_digest(self):
        from datetime import datetime, timezone
        with self.assertRaises(ValueError):
            observation_idempotency_key("target", datetime.now(timezone.utc), "not-a-digest")
        key = observation_idempotency_key("target", datetime.now(timezone.utc), "a" * 64)
        self.assertEqual(len(key), 64)

    def test_policy_contract_has_bounded_defaults(self):
        policy = PollPolicy()
        policy.validate()
        self.assertLessEqual(policy.interval_seconds, policy.maximum_seconds)


if __name__ == "__main__":
    unittest.main()
