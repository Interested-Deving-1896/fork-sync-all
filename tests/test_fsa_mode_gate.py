import copy
import unittest

from scripts.fsa_mode_gate import evaluate


def request(capability="read_only", mode="audit"):
    return {
        "schema_version": 1,
        "operation": {
            "operation_id": "op-001",
            "repository": "owner/repo",
            "capability": capability,
            "target_ref": "refs/heads/main" if capability == "ref_mutation" else None,
        },
        "context": {
            "repository": {"value": "owner/repo", "trust": "verified", "source": "provider-observation"},
            "node_role": {"value": "source", "trust": "verified", "source": "signed-node-identity"},
            "execution_mode": {"value": mode, "trust": "verified", "source": "approved-mode-policy"},
            "authorization": None,
        },
        "policy": {
            "schema_version": 1,
            "version": "test-policy-v1",
            "trust": "verified",
            "source": "fixture",
            "rules": {
                "audit": {"read_only": "allow", "provider_read": "allow"},
                "plan": {"read_only": "allow", "provider_read": "allow"},
                "offline_rehearsal": {"read_only": "allow", "local_execution": "allow"},
                "live_operation": {"read_only": "allow", "ref_mutation": "allow"},
            },
            "role_rules": {
                "source": {"read_only": "allow", "provider_read": "allow", "ref_mutation": "allow"},
            },
        },
    }


class FsaModeGateTests(unittest.TestCase):
    def test_verified_audit_read_is_allowed(self):
        result = evaluate(request())
        self.assertEqual(result["decision"], "allow")
        self.assertEqual(result["execution_mode"], "audit")
        self.assertTrue(result["policy_digest"])

    def test_unlisted_capability_is_denied(self):
        result = evaluate(request("repository_write", "audit"))
        self.assertEqual(result["decision"], "deny")
        self.assertIn("mode_policy_denied", result["reason_codes"])

    def test_node_role_policy_can_deny_mode_allowed_capability(self):
        data = request()
        data["policy"]["role_rules"]["source"].pop("read_only")
        result = evaluate(data)
        self.assertEqual(result["decision"], "deny")
        self.assertIn("node_role_policy_denied", result["reason_codes"])

    def test_unknown_mode_holds(self):
        data = request()
        data["context"]["execution_mode"]["value"] = "production"
        result = evaluate(data)
        self.assertEqual(result["decision"], "hold")
        self.assertIn("unknown_execution_mode", result["reason_codes"])

    def test_unverified_role_holds(self):
        data = request()
        data["context"]["node_role"]["trust"] = "unverified"
        result = evaluate(data)
        self.assertEqual(result["decision"], "hold")
        self.assertIn("unverified_node_role", result["reason_codes"])

    def test_repository_scope_mismatch_holds(self):
        data = request()
        data["context"]["repository"]["value"] = "other/repo"
        result = evaluate(data)
        self.assertEqual(result["decision"], "hold")

    def test_mutation_needs_global_authorization(self):
        data = request("ref_mutation", "live_operation")
        result = evaluate(data)
        self.assertEqual(result["decision"], "hold")
        self.assertIn("global_authorization_missing", result["reason_codes"])

    def test_authorization_must_be_exactly_bound(self):
        data = request("ref_mutation", "live_operation")
        data["context"]["authorization"] = {
            "authority": "global-authorization-gate",
            "trust": "verified",
            "decision": "allow",
            "operation_id": "different-operation",
            "repository": "owner/repo",
            "capability": "ref_mutation",
            "target_ref": "refs/heads/main",
        }
        result = evaluate(data)
        self.assertEqual(result["decision"], "hold")
        self.assertIn("authorization_binding_mismatch_operation_id", result["reason_codes"])

    def test_exact_authorization_can_satisfy_gate_but_not_create_authority(self):
        data = request("ref_mutation", "live_operation")
        data["context"]["authorization"] = {
            "authority": "global-authorization-gate",
            "trust": "verified",
            "decision": "allow",
            "operation_id": "op-001",
            "repository": "owner/repo",
            "capability": "ref_mutation",
            "target_ref": "refs/heads/main",
        }
        result = evaluate(data)
        self.assertEqual(result["decision"], "allow")
        self.assertEqual(result["authorization_authority"], "global-authorization-gate")

    def test_authorization_denial_is_never_overridden(self):
        data = request("ref_mutation", "live_operation")
        data["context"]["authorization"] = {
            "authority": "global-authorization-gate",
            "trust": "verified",
            "decision": "deny",
            "operation_id": "op-001",
            "repository": "owner/repo",
            "capability": "ref_mutation",
            "target_ref": "refs/heads/main",
        }
        result = evaluate(data)
        self.assertEqual(result["decision"], "deny")
        self.assertIn("global_authorization_denied", result["reason_codes"])

    def test_untrusted_policy_holds(self):
        data = request()
        data["policy"]["trust"] = "unverified"
        result = evaluate(data)
        self.assertEqual(result["decision"], "hold")

    def test_policy_digest_changes_with_policy(self):
        data = request()
        first = evaluate(data)["policy_digest"]
        changed = copy.deepcopy(data)
        changed["policy"]["version"] = "test-policy-v2"
        second = evaluate(changed)["policy_digest"]
        self.assertNotEqual(first, second)

    def test_malformed_request_holds(self):
        self.assertEqual(evaluate({})["decision"], "hold")


if __name__ == "__main__":
    unittest.main()
