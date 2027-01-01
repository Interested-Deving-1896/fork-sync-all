import json
import tempfile
import unittest
from pathlib import Path

from event_inbox import ChargebeeEventError, SQLiteEventInbox, normalize_event


def event(event_id="ev_1", version=10, resource_id="sub_1", event_type="subscription_changed"):
    return {
        "id": event_id,
        "event_type": event_type,
        "occurred_at": 1735689600,
        "resource_version": version,
        "api_version": "v2",
        "content": {"subscription": {"id": resource_id, "status": "active"}},
    }


class ChargebeeEventInboxTests(unittest.TestCase):
    def test_normalizes_supported_event(self):
        parsed = normalize_event(event())
        self.assertEqual((parsed.event_id, parsed.resource_type, parsed.resource_id),
                         ("ev_1", "subscription", "sub_1"))

    def test_rejects_malformed_envelopes(self):
        for value in (None, [], {}, {**event(), "id": ""}, {**event(), "occurred_at": True},
                      {**event(), "resource_version": -1},
                      {**event(), "content": {"subscription": {}, "invoice": {}}}):
            with self.subTest(value=value), self.assertRaises(ChargebeeEventError):
                normalize_event(value)

    def test_deduplicates_event_ids_durably(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "inbox.sqlite"
            inbox = SQLiteEventInbox(path)
            self.assertEqual(inbox.accept(event()), "accepted")
            self.assertEqual(inbox.accept(event()), "duplicate")
            inbox.close()
            reopened = SQLiteEventInbox(path)
            self.assertEqual(reopened.accept(event()), "duplicate")
            reopened.close()

    def test_resource_versions_are_monotonic_and_stale_events_are_retained(self):
        with tempfile.TemporaryDirectory() as directory:
            inbox = SQLiteEventInbox(Path(directory) / "inbox.sqlite")
            self.assertEqual(inbox.accept(event("ev_12", 12)), "accepted")
            self.assertEqual(inbox.accept(event("ev_11", 11)), "stale")
            self.assertEqual(inbox.accept(event("ev_13", 13)), "accepted")
            ordered = inbox.ordered_events("subscription", "sub_1")
            self.assertEqual([row["resource_version"] for row in ordered], [11, 12, 13])
            inbox.close()

    def test_same_resource_versions_are_not_dropped(self):
        with tempfile.TemporaryDirectory() as directory:
            inbox = SQLiteEventInbox(Path(directory) / "inbox.sqlite")
            self.assertEqual(inbox.accept(event("ev_a", 20)), "accepted")
            self.assertEqual(inbox.accept(event("ev_b", 20)), "accepted")
            inbox.close()


if __name__ == "__main__":
    unittest.main()
