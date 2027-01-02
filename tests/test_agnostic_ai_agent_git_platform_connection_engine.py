import copy
import importlib.util
import unittest
from datetime import datetime, timezone
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "agnostic_ai_agent_git_platform_connection_engine.py"
SPEC = importlib.util.spec_from_file_location("agent_git_connection", MODULE_PATH)
ENGINE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(ENGINE)

NOW = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)
REQUEST = {
    "request_id": "req-001",
    "agent_identity": {
        "agent_id": "fsa-agent:test",
        "issuer": "https://identity.example.test",
        "subject": "runtime-123",
        "verified": True,
    },
    "target": {
        "provider": "github",
        "instance": "https://github.com",
        "repository_id": "1168744302",
        "repository": "Interested-Deving-1896/fork-sync-all",
    },
    "intent": "Inspect repository metadata and open pull requests.",
    "requested_operations": ["repository.read", "pull_requests.read"],
    "ttl_seconds": 600,
}
SNAPSHOT = {
    "provider": "github",
    "instance": "https://github.com",
    "repository_id": "1168744302",
    "observed_at": "2027-01-01T11:59:00Z",
    "max_age_seconds": 300,
    "complete": True,
    "capabilities": {
        "repository.read": "read_only",
        "pull_requests.read": "supported",
    },
}


class AgentGitConnectionTests(unittest.TestCase):
    def test_deterministic_read_only_session_plan(self):
        first = ENGINE.plan_session(REQUEST, SNAPSHOT, now=NOW)
        second = ENGINE.plan_session(REQUEST, SNAPSHOT, now=NOW)
        self.assertEqual(first, second)
        self.assertEqual(first["status"], "planned")
        self.assertEqual(first["provider_calls"], 0)
        self.assertFalse(first["execution_enabled"])
        self.assertFalse(first["mutation_enabled"])
        self.assertFalse(first["session"]["credential_values_included"])
        self.assertTrue(first["session"]["agent_identity"]["verified"])
        self.assertEqual(first["session"]["allowed_operations"], ["pull_requests.read", "repository.read"])

    def test_unverified_agent_identity_is_rejected(self):
        request = copy.deepcopy(REQUEST)
        request["agent_identity"]["verified"] = False
        with self.assertRaisesRegex(ENGINE.ConnectionError, "not verified"):
            ENGINE.plan_session(request, SNAPSHOT, now=NOW)

    def test_verified_flag_is_an_upstream_assertion_not_local_authentication(self):
        request = copy.deepcopy(REQUEST)
        request["agent_identity"] = {"agent_id": "spoofed", "issuer": "caller", "subject": "me", "verified": True}
        # This offline planner forwards a caller-supplied assertion. It does not
        # authenticate the issuer or prove that the claim is genuine; a trusted
        # identity adapter must establish that before invoking this function.
        result = ENGINE.plan_session(request, SNAPSHOT, now=NOW)
        self.assertEqual(result["session"]["agent_identity"]["agent_id"], "spoofed")
        self.assertTrue(result["session"]["agent_identity"]["verified"])
        self.assertFalse(result["session"]["execution_enabled"])

    def test_ambiguous_or_credential_bearing_target_is_rejected(self):
        request = copy.deepcopy(REQUEST)
        request["target"]["instance"] = "https://user:pass@github.com"
        with self.assertRaisesRegex(ENGINE.ConnectionError, "HTTPS origin"):
            ENGINE.plan_session(request, SNAPSHOT, now=NOW)

    def test_provider_instance_must_be_a_real_https_origin(self):
        for invalid in (
            "http://github.com",
            "https://github.com/org/repo",
            "https://github.com?redirect=evil",
            "https://github.com#fragment",
            "https://user:pass@github.com",
            "https://",
        ):
            request = copy.deepcopy(REQUEST)
            request["target"]["instance"] = invalid
            with self.subTest(instance=invalid):
                with self.assertRaises(ENGINE.ConnectionError):
                    ENGINE.plan_session(request, SNAPSHOT, now=NOW)

    def test_provider_origin_is_normalized_before_target_comparison(self):
        request = copy.deepcopy(REQUEST)
        request["target"]["instance"] = "https://GITHUB.COM/"
        snapshot = copy.deepcopy(SNAPSHOT)
        snapshot["instance"] = "https://github.com/"
        result = ENGINE.plan_session(request, snapshot, now=NOW)
        self.assertEqual(result["session"]["target"]["instance"], "https://github.com")

    def test_snapshot_with_non_origin_url_is_rejected(self):
        snapshot = copy.deepcopy(SNAPSHOT)
        snapshot["instance"] = "https://github.com/org"
        with self.assertRaisesRegex(ENGINE.ConnectionError, "HTTPS origin"):
            ENGINE.plan_session(REQUEST, snapshot, now=NOW)

    def test_target_mismatch_is_rejected(self):
        snapshot = copy.deepcopy(SNAPSHOT)
        snapshot["repository_id"] = "other-id"
        with self.assertRaisesRegex(ENGINE.ConnectionError, "does not match"):
            ENGINE.plan_session(REQUEST, snapshot, now=NOW)

    def test_incomplete_and_stale_capability_snapshots_are_rejected(self):
        snapshot = copy.deepcopy(SNAPSHOT)
        snapshot["complete"] = False
        with self.assertRaisesRegex(ENGINE.ConnectionError, "incomplete"):
            ENGINE.plan_session(REQUEST, snapshot, now=NOW)
        snapshot = copy.deepcopy(SNAPSHOT)
        snapshot["observed_at"] = "2027-01-01T10:00:00Z"
        with self.assertRaisesRegex(ENGINE.ConnectionError, "stale"):
            ENGINE.plan_session(REQUEST, snapshot, now=NOW)

    def test_unsupported_capability_is_rejected(self):
        snapshot = copy.deepcopy(SNAPSHOT)
        snapshot["capabilities"]["pull_requests.read"] = "unverified"
        with self.assertRaisesRegex(ENGINE.ConnectionError, "not verified"):
            ENGINE.plan_session(REQUEST, snapshot, now=NOW)

    def test_unknown_or_mutating_operation_is_rejected(self):
        request = copy.deepcopy(REQUEST)
        request["requested_operations"] = ["repository.read", "workflow.dispatch"]
        with self.assertRaisesRegex(ENGINE.ConnectionError, "unsupported or mutation-capable"):
            ENGINE.plan_session(request, SNAPSHOT, now=NOW)

    def test_secret_fields_are_rejected(self):
        request = copy.deepcopy(REQUEST)
        request["access_token"] = "do-not-log"
        with self.assertRaisesRegex(ENGINE.ConnectionError, "secret-bearing"):
            ENGINE.plan_session(request, SNAPSHOT, now=NOW)

    def test_duplicate_operations_and_invalid_ttl_are_rejected(self):
        request = copy.deepcopy(REQUEST)
        request["requested_operations"].append("repository.read")
        with self.assertRaisesRegex(ENGINE.ConnectionError, "duplicates"):
            ENGINE.plan_session(request, SNAPSHOT, now=NOW)
        request = copy.deepcopy(REQUEST)
        request["ttl_seconds"] = 999999
        with self.assertRaisesRegex(ENGINE.ConnectionError, "ttl_seconds"):
            ENGINE.plan_session(request, SNAPSHOT, now=NOW)

    def test_authorization_evidence_must_match_exact_request(self):
        planned = ENGINE.plan_session(REQUEST, SNAPSHOT, now=NOW)
        evidence = {
            "decision": "allow",
            "agent_id": "fsa-agent:test",
            "provider": "github",
            "instance": "https://github.com",
            "repository_id": "1168744302",
            "operations": ["pull_requests.read", "repository.read"],
            "request_digest": planned["session"]["request_digest"],
            "expires_at": "2027-01-01T12:05:00Z",
            "evidence_ref": "fsa://authorization/decision/123",
        }
        accepted = ENGINE.plan_session(REQUEST, SNAPSHOT, authorization_evidence=evidence, now=NOW)
        self.assertEqual(accepted["session"]["authorization_evidence_ref"], evidence["evidence_ref"])
        evidence["repository_id"] = "other"
        with self.assertRaisesRegex(ENGINE.ConnectionError, "repository identity mismatch"):
            ENGINE.plan_session(REQUEST, SNAPSHOT, authorization_evidence=evidence, now=NOW)

    def test_denied_expired_or_wrong_digest_authorization_is_rejected(self):
        planned = ENGINE.plan_session(REQUEST, SNAPSHOT, now=NOW)
        evidence = {
            "decision": "deny",
            "agent_id": "fsa-agent:test",
            "provider": "github",
            "instance": "https://github.com",
            "repository_id": "1168744302",
            "operations": ["pull_requests.read", "repository.read"],
            "request_digest": planned["session"]["request_digest"],
            "expires_at": "2027-01-01T12:05:00Z",
            "evidence_ref": "fsa://authorization/decision/123",
        }
        with self.assertRaisesRegex(ENGINE.ConnectionError, "not allow"):
            ENGINE.plan_session(REQUEST, SNAPSHOT, authorization_evidence=evidence, now=NOW)
        evidence["decision"] = "allow"
        evidence["expires_at"] = "2026-12-31T12:00:00Z"
        with self.assertRaisesRegex(ENGINE.ConnectionError, "expired"):
            ENGINE.plan_session(REQUEST, SNAPSHOT, authorization_evidence=evidence, now=NOW)
        evidence["expires_at"] = "2027-01-01T12:05:00Z"
        evidence["request_digest"] = "0" * 64
        with self.assertRaisesRegex(ENGINE.ConnectionError, "digest mismatch"):
            ENGINE.plan_session(REQUEST, SNAPSHOT, authorization_evidence=evidence, now=NOW)


if __name__ == "__main__":
    unittest.main()
