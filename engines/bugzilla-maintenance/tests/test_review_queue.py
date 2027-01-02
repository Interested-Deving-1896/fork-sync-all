import unittest

from review_queue import build_review_queue, record_disposition


def result(provider="github", repo="org/repo", number=4, bug_id=12, evidence=None):
    return {
        "provider": provider, "repository": repo,
        "change_request_number": number,
        "change_request_url": "https://github.com/org/repo/pull/4",
        "executed": False, "remote_writes": False,
        "matches": [{
            "bug_id": bug_id,
            "relationship": "explicit_reference_candidate",
            "confidence": "explicit",
            "evidence": evidence or [{
                "source": "body", "kind": "BUG", "text": "BUG:12",
                "start": 0, "end": 6,
            }],
        }],
    }


class ReviewQueueTests(unittest.TestCase):
    def test_deduplicates_same_candidate_and_preserves_evidence(self):
        first = result()
        second = result(evidence=[{
            "source": "commit[0].message", "kind": "CCBUG",
            "text": "CCBUG:12", "start": 0, "end": 8,
        }])
        queue = build_review_queue([first, second])
        self.assertEqual(len(queue), 1)
        self.assertEqual(len(queue[0]["evidence"]), 2)
        self.assertEqual(queue[0]["disposition"], "pending")
        self.assertFalse(queue[0]["remote_writes"])

    def test_distinguishes_provider_repository_and_bug(self):
        queue = build_review_queue([
            result(),
            result(provider="gitlab"),
            result(repo="other/repo"),
            result(bug_id=13),
        ])
        self.assertEqual(len(queue), 4)

    def test_rejects_executed_or_malformed_input(self):
        with self.assertRaises(ValueError):
            build_review_queue([{**result(), "executed": True}])
        with self.assertRaises(ValueError):
            build_review_queue([{**result(), "matches": "bad"}])

    def test_disposition_requires_reviewer_and_rationale(self):
        entry = build_review_queue([result()])[0]
        with self.assertRaises(ValueError):
            record_disposition(entry, "accepted", "", "looks good")
        with self.assertRaises(ValueError):
            record_disposition(entry, "accepted", "reviewer", "")

    def test_disposition_appends_audit_event_without_mutating_input(self):
        entry = build_review_queue([result()])[0]
        updated = record_disposition(entry, "needs_more_evidence",
                                     "human-reviewer", "Verify issue state")
        self.assertEqual(entry["disposition"], "pending")
        self.assertEqual(updated["disposition"], "needs_more_evidence")
        self.assertEqual(updated["audit_events"][0]["from"], "pending")
        self.assertFalse(updated["audit_events"][0]["executed"])
        self.assertFalse(updated["remote_writes"])

    def test_rejects_unsupported_disposition(self):
        entry = build_review_queue([result()])[0]
        with self.assertRaises(ValueError):
            record_disposition(entry, "closed", "reviewer", "not allowed")


if __name__ == "__main__":
    unittest.main()
