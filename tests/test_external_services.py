"""Offline tests for the shared external-services result contract."""
from datetime import datetime, timezone
import unittest

from scripts.external_services import (
    Outcome, classify_http_status, classify_transport_failure,
    is_non_blocking_outcome, retry_after_seconds,
)


class ExternalServicesTests(unittest.TestCase):
    def test_status_classes_are_distinct(self):
        self.assertEqual(classify_http_status(204).outcome, Outcome.REACHABLE)
        self.assertEqual(classify_http_status(404).outcome, Outcome.NOT_FOUND)
        self.assertEqual(classify_http_status(410).outcome, Outcome.NOT_FOUND)
        self.assertEqual(classify_http_status(403).outcome, Outcome.BLOCKED_OR_RESTRICTED)
        self.assertEqual(classify_http_status(429).outcome, Outcome.RATE_LIMITED)
        self.assertEqual(classify_http_status(503).outcome, Outcome.TRANSIENT_FAILURE)

    def test_blocked_is_visible_but_not_a_dead_link(self):
        result = classify_http_status(403)
        self.assertIn("validity is unknown", result.reason)
        self.assertTrue(is_non_blocking_outcome(result.outcome))
        self.assertFalse(is_non_blocking_outcome(Outcome.NOT_FOUND))

    def test_retry_after_delta_seconds(self):
        self.assertEqual(retry_after_seconds({"Retry-After": "12"}), 12.0)

    def test_retry_after_http_date(self):
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.assertEqual(
            retry_after_seconds({"retry-after": "Thu, 01 Jan 2026 00:00:10 GMT"}, now),
            10.0,
        )

    def test_invalid_retry_after_is_ignored(self):
        self.assertIsNone(retry_after_seconds({"Retry-After": "not-a-date"}))

    def test_transport_failure_is_retryable(self):
        result = classify_transport_failure("timeout")
        self.assertEqual(result.outcome, Outcome.TRANSIENT_FAILURE)
        self.assertTrue(result.retryable)


if __name__ == "__main__":
    unittest.main()
