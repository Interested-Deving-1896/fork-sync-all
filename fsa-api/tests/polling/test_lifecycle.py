import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "core" / "polling"))
from datetime import datetime, timedelta, timezone

from lifecycle import PollCheckpoint, PollLifecycle, plan_poll, observation_idempotency_key
from engine import PollPolicy


class PollLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.policy = PollPolicy(interval_seconds=60, minimum_seconds=30, maximum_seconds=600)
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def test_initial_checkpoint_is_due(self):
        plan = plan_poll(self.policy, PollCheckpoint("target-a", cursor="opaque"), self.now)
        self.assertEqual(plan.lifecycle, PollLifecycle.DUE)
        self.assertEqual(plan.cursor, "opaque")

    def test_future_lease_is_in_progress(self):
        checkpoint = PollCheckpoint("target-a", lease_expires_at=self.now + timedelta(seconds=10))
        self.assertEqual(plan_poll(self.policy, checkpoint, self.now).lifecycle, PollLifecycle.IN_PROGRESS)

    def test_expired_lease_can_be_replanned(self):
        checkpoint = PollCheckpoint("target-a", lease_expires_at=self.now - timedelta(seconds=1))
        self.assertEqual(plan_poll(self.policy, checkpoint, self.now).lifecycle, PollLifecycle.DUE)

    def test_pause_and_exhaustion(self):
        self.assertEqual(plan_poll(self.policy, PollCheckpoint("x", paused=True), self.now).lifecycle, PollLifecycle.PAUSED)
        exhausted = PollCheckpoint("x", consecutive_failures=8)
        self.assertEqual(plan_poll(self.policy, exhausted, self.now).lifecycle, PollLifecycle.EXHAUSTED)

    def test_waiting_deadline(self):
        checkpoint = PollCheckpoint("x", last_attempt_at=self.now)
        plan = plan_poll(self.policy, checkpoint, self.now + timedelta(seconds=1))
        self.assertEqual(plan.lifecycle, PollLifecycle.WAITING)

    def test_checkpoint_rejects_invalid_failure_count(self):
        for failures in (-1, 1.5, True):
            with self.subTest(failures=failures):
                with self.assertRaises(ValueError):
                    plan_poll(self.policy, PollCheckpoint("x", consecutive_failures=failures), self.now)

    def test_checkpoint_rejects_non_string_cursor(self):
        with self.assertRaises(ValueError):
            plan_poll(self.policy, PollCheckpoint("x", cursor={"secret": "not-opaque"}), self.now)

    def test_checkpoint_rejects_naive_timestamps_even_when_paused(self):
        checkpoint = PollCheckpoint("x", last_attempt_at=datetime(2026, 1, 1), paused=True)
        with self.assertRaises(ValueError):
            plan_poll(self.policy, checkpoint, self.now)

    def test_idempotency_key_is_stable_and_timezone_normalized(self):
        a = observation_idempotency_key("x", self.now, "a" * 64)
        b = observation_idempotency_key("x", self.now.astimezone(timezone(timedelta(hours=2))), "a" * 64)
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
