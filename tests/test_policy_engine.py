import unittest

from fsa_policy.evaluator import evaluate_policy, policy_digest

NOW = "2026-11-30T17:00:00Z"
REQUEST = {"action": "dispatch", "repository": "owner/repo", "plan_digest": "sha256:plan1", "operation_id": "op-1"}


class PolicyEngineTests(unittest.TestCase):
    def bundle(self, rules, **extra):
        return {"schema_version": 1, "revision": "r1", "rules": rules, **extra}

    def test_explicit_allow(self):
        result = evaluate_policy(self.bundle([{"id": "a", "effect": "allow", "match": {"action": "dispatch", "repository": "owner/repo"}}]), REQUEST, now=NOW)
        self.assertTrue(result["allowed"])
        self.assertEqual(result["effect"], "ALLOW")

    def test_default_deny(self):
        result = evaluate_policy(self.bundle([]), REQUEST, now=NOW)
        self.assertFalse(result["allowed"])
        self.assertIn("NO_MATCHING_ALLOW_DEFAULT_DENY", result["reason_codes"])

    def test_deny_overrides_allow(self):
        rules = [
            {"id": "allow", "effect": "allow", "match": {"action": "dispatch"}},
            {"id": "deny", "effect": "deny", "match": {"repository": "owner/repo"}},
        ]
        result = evaluate_policy(self.bundle(rules), REQUEST, now=NOW)
        self.assertFalse(result["allowed"])
        self.assertIn("EXPLICIT_DENY_OVERRIDES_ALLOW", result["reason_codes"])

    def test_mandatory_deferral_cannot_be_overridden(self):
        bundle = self.bundle([{"id": "allow", "effect": "allow", "match": {"action": "dispatch"}}],
                             mandatory_deferrals=[{"id": "freeze", "match": {"repository": "owner/repo"}}])
        result = evaluate_policy(bundle, REQUEST, now=NOW)
        self.assertFalse(result["allowed"])
        self.assertIn("MANDATORY_DEFERRAL", result["reason_codes"])

    def test_expired_allow_does_not_grant(self):
        rule = {"id": "expired", "effect": "allow", "match": {"action": "dispatch"}, "expires_at": "2026-11-29T00:00:00Z"}
        self.assertFalse(evaluate_policy(self.bundle([rule]), REQUEST, now=NOW)["allowed"])

    def test_request_must_bind_immutable_plan_and_operation(self):
        request = {"action": "dispatch", "repository": "owner/repo"}
        result = evaluate_policy(self.bundle([{"id": "a", "effect": "allow", "match": {"action": "dispatch"}}]), request, now=NOW)
        self.assertFalse(result["allowed"])
        self.assertIn("INCOMPLETE_REQUEST_BINDING", result["reason_codes"])

    def test_exact_match_does_not_expand_wildcards(self):
        rule = {"id": "a", "effect": "allow", "match": {"repository": "*"}}
        self.assertFalse(evaluate_policy(self.bundle([rule]), REQUEST, now=NOW)["allowed"])

    def test_obligations_constraints_and_observe_are_metadata(self):
        rule = {"id": "a", "effect": "allow", "match": {"action": "dispatch"},
                "obligations": ["human-approval"], "constraints": [{"branch": "main"}], "observe_only": True}
        result = evaluate_policy(self.bundle([rule]), REQUEST, now=NOW)
        self.assertTrue(result["allowed"])
        self.assertEqual(result["obligations"], ["human-approval"])
        self.assertEqual(result["constraints"], [{"branch": "main"}])
        self.assertTrue(result["observe_only"])

    def test_digest_is_order_independent_for_object_keys(self):
        self.assertEqual(policy_digest({"a": 1, "b": 2}), policy_digest({"b": 2, "a": 1}))


if __name__ == "__main__":
    unittest.main()
