import sys
import unittest
from pathlib import Path
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "core" / "polling"))
from engine import PollPolicy, PollState, is_due, next_delay_seconds, next_poll_at


class PollingPolicyTests(unittest.TestCase):
    def test_initial_poll_is_due_immediately(self):
        policy = PollPolicy()
        self.assertTrue(is_due(policy, PollState(), datetime.now(timezone.utc)))

    def test_backoff_is_bounded(self):
        policy = PollPolicy(interval_seconds=60, minimum_seconds=10, maximum_seconds=300)
        self.assertEqual(next_delay_seconds(policy, PollState(consecutive_failures=0)), 60)
        self.assertEqual(next_delay_seconds(policy, PollState(consecutive_failures=2)), 240)
        self.assertEqual(next_delay_seconds(policy, PollState(consecutive_failures=9)), 300)
        self.assertEqual(next_delay_seconds(PollPolicy(max_failures=0), PollState(consecutive_failures=100000)), 3600)

    def test_pause_suppresses_poll(self):
        self.assertIsNone(next_poll_at(PollPolicy(), PollState(paused=True)))

    def test_deadline_and_due(self):
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        policy = PollPolicy(interval_seconds=60)
        state = PollState(last_attempt=now)
        self.assertEqual(next_poll_at(policy, state), now + timedelta(seconds=60))
        self.assertFalse(is_due(policy, state, now + timedelta(seconds=59)))
        self.assertTrue(is_due(policy, state, now + timedelta(seconds=60)))

    def test_naive_timestamps_rejected(self):
        with self.assertRaises(ValueError):
            is_due(PollPolicy(), PollState(), datetime(2026, 1, 1))


if __name__ == "__main__":
    unittest.main()
