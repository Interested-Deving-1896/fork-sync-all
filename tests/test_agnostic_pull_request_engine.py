import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.agnostic_pull_request_engine import (
    EventValidationError,
    normalize_event,
    target_operation_is_authorized,
)

SHA_A = "a" * 40
SHA_B = "b" * 40


def github_payload():
    return {
        "action": "opened",
        "number": 17,
        "repository": {"full_name": "acme/project"},
        "pull_request": {
            "state": "open",
            "draft": False,
            "merged": False,
            "user": {"login": "contributor"},
            "head": {"ref": "topic/change", "sha": SHA_A,
                     "repo": {"full_name": "fork/project"}},
            "base": {"ref": "main", "sha": SHA_B,
                     "repo": {"full_name": "acme/project"}},
        },
    }


class PullRequestEngineTests(unittest.TestCase):
    def test_normalizes_github_fork_and_exact_revisions(self):
        event = normalize_event("github", github_payload(), "delivery-1")
        self.assertTrue(event.is_fork)
        self.assertEqual(event.source_sha, SHA_A)
        self.assertEqual(event.target_sha, SHA_B)
        self.assertEqual(event.number, 17)

    def test_rejects_missing_or_short_sha(self):
        payload = github_payload()
        payload["pull_request"]["head"]["sha"] = "abc"
        with self.assertRaises(EventValidationError):
            normalize_event("github", payload, "delivery-1")

    def test_rejects_event_repository_mismatch(self):
        payload = github_payload()
        payload["repository"]["full_name"] = "attacker/other"
        with self.assertRaises(EventValidationError):
            normalize_event("github", payload, "delivery-1")

    def test_rejects_non_boolean_draft(self):
        payload = github_payload()
        payload["pull_request"]["draft"] = "false"
        with self.assertRaises(EventValidationError):
            normalize_event("github", payload, "delivery-1")

    def test_fingerprint_is_stable_across_duplicate_deliveries(self):
        one = normalize_event("github", github_payload(), "delivery-1")
        retry = normalize_event("github", github_payload(), "delivery-2")
        self.assertEqual(one.fingerprint(), retry.fingerprint())

    def test_fingerprint_binds_delivery_and_revision(self):
        one = normalize_event("github", github_payload(), "delivery-1")
        two_payload = github_payload()
        two_payload["pull_request"]["head"]["sha"] = "c" * 40
        two = normalize_event("github", two_payload, "delivery-1")
        self.assertNotEqual(one.fingerprint(), two.fingerprint())

    def test_target_engine_denies_without_gate_decision(self):
        event = normalize_event("github", github_payload(), "delivery-1")
        self.assertFalse(target_operation_is_authorized(event, "label", None))

    def test_target_engine_requires_exact_revision_bound_decision(self):
        event = normalize_event("github", github_payload(), "delivery-1")
        decision = {
            "allow": True, "operation": "label",
            "event_fingerprint": event.fingerprint(),
            "target_repository": event.target_repository,
            "target_sha": event.target_sha, "source_sha": event.source_sha,
            "decision_id": "gate-123", "expires_at": 2000000000,
        }
        self.assertTrue(target_operation_is_authorized(event, "label", decision))
        decision["source_sha"] = "c" * 40
        self.assertFalse(target_operation_is_authorized(event, "label", decision))

    def test_target_engine_rejects_unlisted_operation(self):
        event = normalize_event("github", github_payload(), "delivery-1")
        self.assertFalse(target_operation_is_authorized(event, "merge", {
            "allow": True, "operation": "merge"
        }))


    def test_normalizes_gitlab_merge_request_with_trusted_target_sha(self):
        payload = {
            "object_attributes": {
                "iid": 8, "state": "opened", "action": "open", "draft": False,
                "source_branch": "topic", "target_branch": "main",
                "last_commit": {"id": SHA_A},
            },
            "project": {"path_with_namespace": "acme/project"},
            "source": {"path_with_namespace": "fork/project"},
            "target": {"path_with_namespace": "acme/project"},
            "user": {"username": "contributor"},
        }
        event = normalize_event("gitlab", payload, "hook-1", target_sha=SHA_B)
        self.assertTrue(event.is_fork)
        self.assertEqual(event.source_sha, SHA_A)
        self.assertEqual(event.target_sha, SHA_B)

    def test_gitlab_event_without_target_sha_fails_closed(self):
        payload = {
            "object_attributes": {
                "iid": 8, "state": "opened", "action": "open", "draft": False,
                "source_branch": "topic", "target_branch": "main",
                "last_commit": {"id": SHA_A},
            },
            "project": {"path_with_namespace": "acme/project"},
            "source": {"path_with_namespace": "fork/project"},
            "target": {"path_with_namespace": "acme/project"},
            "user": {"username": "contributor"},
        }
        with self.assertRaises(EventValidationError):
            normalize_event("gitlab", payload, "hook-1")

    def test_rejects_unknown_provider(self):
        with self.assertRaises(EventValidationError):
            normalize_event("gitea", github_payload(), "delivery-1")


if __name__ == "__main__":
    unittest.main()
