import unittest

from reconciliation import extract_bugzilla_references, reconcile_change_request


class ReconciliationTests(unittest.TestCase):
    HOSTS = {"bugs.kde.org"}

    def test_bug_and_ccbug_markers_are_extracted_and_deduplicated(self):
        refs = extract_bugzilla_references("Fixes BUG:12345; also CCBUG:12345 and BUG:7.", self.HOSTS)
        self.assertEqual([item["bug_id"] for item in refs], [7, 12345])
        self.assertEqual(len(refs[1]["evidence"]), 2)

    def test_only_allowlisted_https_bugzilla_urls_are_accepted(self):
        text = (
            "https://bugs.kde.org/show_bug.cgi?id=91 "
            "https://bugs.kde.org/bug/92 "
            "http://bugs.kde.org/show_bug.cgi?id=93 "
            "https://evil.example/bug/94"
        )
        self.assertEqual(
            [item["bug_id"] for item in extract_bugzilla_references(text, self.HOSTS)],
            [91, 92],
        )

    def test_url_credentials_and_zero_ids_are_rejected(self):
        text = "https://user:pass@bugs.kde.org/bug/3 https://bugs.kde.org/bug/0"
        self.assertEqual(extract_bugzilla_references(text, self.HOSTS), [])

    def test_reconciles_title_body_and_commit_messages_with_provenance(self):
        result = reconcile_change_request({
            "provider": "github",
            "repository": "org/repo",
            "number": 18,
            "url": "https://github.com/org/repo/pull/18",
            "title": "Fix BUG:123",
            "body": "Related https://bugs.kde.org/show_bug.cgi?id=456",
            "commits": [{"message": "CCBUG:789 follow-up"}],
        }, self.HOSTS)
        self.assertEqual(result["matched_bug_ids"], [123, 456, 789])
        self.assertEqual(result["matches"][0]["evidence"][0]["source"], "title")
        self.assertFalse(result["executed"])
        self.assertFalse(result["remote_writes"])

    def test_provider_and_number_are_validated(self):
        with self.assertRaises(ValueError):
            reconcile_change_request({"provider": "unknown", "number": 1}, self.HOSTS)
        with self.assertRaises(ValueError):
            reconcile_change_request({"provider": "gitlab", "number": 0}, self.HOSTS)

    def test_non_list_commits_are_rejected(self):
        with self.assertRaises(ValueError):
            reconcile_change_request({"provider": "gitlab", "number": 1, "commits": {}}, self.HOSTS)


if __name__ == "__main__":
    unittest.main()
