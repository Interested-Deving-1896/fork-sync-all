import unittest

from fsa_policy.evaluator import evaluate_policy, policy_digest

NOW = "2026-11-30T17:00:00Z"
REQUEST = {"action": "dispatch", "repository": "owner/repo", "plan_digest": "sha256:plan1", "operation_id": "op-1", "source_revision": "fixture-revision-1"}


class PolicyEngineTests(unittest.TestCase):
    def bundle(self, rules, **extra):
        return {"schema_version": 1, "revision": "r1", "rules": rules, **extra}

    def evaluate(self, bundle, request=REQUEST, **kwargs):
        return evaluate_policy(bundle, request, now=NOW, mandatory_deferrals=kwargs.get("mandatory_deferrals", []))

    def test_explicit_allow(self):
        result = self.evaluate(self.bundle([{"id": "a", "effect": "allow", "match": {"action": "dispatch", "repository": "owner/repo"}}]))
        self.assertTrue(result["eligible"])
        self.assertTrue(result["allowed"])
        self.assertEqual(result["effect"], "ALLOW")

    def test_default_deny(self):
        result = self.evaluate(self.bundle([]))
        self.assertFalse(result["allowed"])
        self.assertIn("NO_MATCHING_ALLOW_DEFAULT_DENY", result["reason_codes"])

    def test_deny_overrides_allow(self):
        rules = [{"id": "allow", "effect": "allow", "match": {"action": "dispatch"}},
                 {"id": "deny", "effect": "deny", "match": {"repository": "owner/repo"}}]
        result = self.evaluate(self.bundle(rules))
        self.assertFalse(result["allowed"])
        self.assertIn("EXPLICIT_DENY_OVERRIDES_ALLOW", result["reason_codes"])

    def test_trusted_deferral_cannot_be_overridden(self):
        rules = [{"id": "allow", "effect": "allow", "match": {"action": "dispatch"}}]
        deferrals = [{"id": "freeze", "match": {"repository": "owner/repo"}}]
        result = self.evaluate(self.bundle(rules), mandatory_deferrals=deferrals)
        self.assertFalse(result["allowed"])
        self.assertIn("MANDATORY_DEFERRAL", result["reason_codes"])

    def test_policy_bundle_cannot_supply_mandatory_deferrals(self):
        bundle = self.bundle([], mandatory_deferrals=[{"id": "bad", "match": {"action": "dispatch"}}])
        result = self.evaluate(bundle)
        self.assertFalse(result["allowed"])
        self.assertIn("UNTRUSTED_POLICY_DEFERRALS_FIELD", result["reason_codes"])

    def test_expired_allow_does_not_grant(self):
        rule = {"id": "expired", "effect": "allow", "match": {"action": "dispatch"}, "expires_at": "2026-11-29T00:00:00Z"}
        self.assertFalse(self.evaluate(self.bundle([rule]))["allowed"])

    def test_request_must_bind_plan_and_operation(self):
        result = self.evaluate(self.bundle([{"id": "a", "effect": "allow", "match": {"action": "dispatch"}}]), {"action": "dispatch"})
        self.assertFalse(result["allowed"])
        self.assertIn("INCOMPLETE_REQUEST_BINDING", result["reason_codes"])

    def test_exact_match_does_not_expand_wildcards(self):
        rule = {"id": "a", "effect": "allow", "match": {"repository": "*"}}
        self.assertFalse(self.evaluate(self.bundle([rule]))["allowed"])

    def test_observe_only_cannot_authorize_dispatch(self):
        rule = {"id": "a", "effect": "allow", "match": {"action": "dispatch"}, "observe_only": True}
        result = self.evaluate(self.bundle([rule]))
        self.assertTrue(result["eligible"])
        self.assertFalse(result["allowed"])
        self.assertIn("OBSERVE_ONLY_BLOCKS_NON_READ_ACTION", result["reason_codes"])

    def test_observe_only_read_action_is_permitted(self):
        request = {**REQUEST, "action": "inspect"}
        rule = {"id": "a", "effect": "allow", "match": {"action": "inspect"}, "observe_only": True}
        result = self.evaluate(self.bundle([rule]), request)
        self.assertTrue(result["allowed"])
        self.assertTrue(result["observe_only"])

    def test_unmet_obligations_and_constraints_are_not_authorization(self):
        rule = {"id": "a", "effect": "allow", "match": {"action": "dispatch"},
                "obligations": ["human-approval"], "constraints": [{"branch": "main"}]}
        result = self.evaluate(self.bundle([rule]))
        self.assertTrue(result["eligible"])
        self.assertFalse(result["allowed"])
        self.assertIn("UNSATISFIED_OBLIGATIONS", result["reason_codes"])
        self.assertIn("UNVERIFIED_CONSTRAINTS", result["reason_codes"])

    def test_malformed_and_duplicate_rules_fail_closed(self):
        malformed = self.evaluate(self.bundle([{"id": "bad", "effect": "allow", "match": {}}]))
        duplicate = self.evaluate(self.bundle([
            {"id": "same", "effect": "allow", "match": {"action": "dispatch"}},
            {"id": "same", "effect": "deny", "match": {"action": "dispatch"}}]))
        self.assertIn("INVALID_RULE_MATCH", malformed["reason_codes"])
        self.assertIn("INVALID_OR_DUPLICATE_RULE_ID", duplicate["reason_codes"])
        self.assertFalse(malformed["allowed"])
        self.assertFalse(duplicate["allowed"])

    def test_invalid_evaluation_time_fails_closed(self):
        result = evaluate_policy(self.bundle([]), REQUEST, now="not-a-time", mandatory_deferrals=[])
        self.assertFalse(result["allowed"])
        self.assertIn("INVALID_EVALUATION_TIME", result["reason_codes"])

    def test_digest_is_order_independent_for_object_keys(self):
        self.assertEqual(policy_digest({"a": 1, "b": 2}), policy_digest({"b": 2, "a": 1}))




    def selection_evidence(self, items):
        import hashlib
        import json
        normalized = sorted(items)
        source_revision = "fixture-revision-1"
        evidence_ref = "fixture://selection/1"
        verified_at = "2026-11-30T16:00:00Z"
        expires_at = "2026-11-30T18:00:00Z"
        payload = {
            "complete": True,
            "items": normalized,
            "source_revision": source_revision,
            "evidence_ref": evidence_ref,
            "verified_at": verified_at,
            "expires_at": expires_at,
        }
        digest = "sha256:" + hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        return {**payload, "digest": digest}

    def test_mandatory_inclusion_requires_item_and_verified_selection(self):
        bundle = self.bundle(
            [{"id": "allow", "effect": "allow", "match": {"action": "dispatch"}}],
            mandatory_inclusions=[{"id": "include-readme", "match": {"action": "dispatch"}, "item": "path:README.md"}],
        )
        request = {**REQUEST, "selected_items": ["path:README.md"]}
        evidence = self.selection_evidence(request["selected_items"])
        result = evaluate_policy(bundle, request, now=NOW, mandatory_deferrals=[], verified_selection=evidence)
        self.assertTrue(result["allowed"])
        self.assertEqual(result["mandatory_inclusion_ids"], ["include-readme"])

    def test_missing_mandatory_inclusion_denies(self):
        bundle = self.bundle(
            [{"id": "allow", "effect": "allow", "match": {"action": "dispatch"}}],
            mandatory_inclusions=[{"id": "include-readme", "match": {"action": "dispatch"}, "item": "path:README.md"}],
        )
        request = {**REQUEST, "selected_items": ["path:LICENSE"]}
        evidence = self.selection_evidence(request["selected_items"])
        result = evaluate_policy(bundle, request, now=NOW, mandatory_deferrals=[], verified_selection=evidence)
        self.assertFalse(result["allowed"])
        self.assertIn("MANDATORY_INCLUSION_MISSING", result["reason_codes"])

    def test_mandatory_exclusion_overrides_allow(self):
        bundle = self.bundle(
            [{"id": "allow", "effect": "allow", "match": {"action": "dispatch"}}],
            mandatory_exclusions=[{"id": "exclude-secret", "match": {"action": "dispatch"}, "item": "path:secrets.env"}],
        )
        request = {**REQUEST, "selected_items": ["path:secrets.env"]}
        evidence = self.selection_evidence(request["selected_items"])
        result = evaluate_policy(bundle, request, now=NOW, mandatory_deferrals=[], verified_selection=evidence)
        self.assertFalse(result["allowed"])
        self.assertIn("MANDATORY_EXCLUSION_PRESENT", result["reason_codes"])

    def test_exclusion_wins_conflicting_inclusion(self):
        controls = {"match": {"action": "dispatch"}, "item": "path:blocked"}
        bundle = self.bundle(
            [{"id": "allow", "effect": "allow", "match": {"action": "dispatch"}}],
            mandatory_inclusions=[{"id": "include", **controls}],
            mandatory_exclusions=[{"id": "exclude", **controls}],
        )
        request = {**REQUEST, "selected_items": ["path:blocked"]}
        evidence = self.selection_evidence(request["selected_items"])
        result = evaluate_policy(bundle, request, now=NOW, mandatory_deferrals=[], verified_selection=evidence)
        self.assertFalse(result["allowed"])
        self.assertIn("MANDATORY_EXCLUSION_OVERRIDES_INCLUSION", result["reason_codes"])

    def test_mandatory_controls_fail_closed_without_verified_selection(self):
        bundle = self.bundle(
            [{"id": "allow", "effect": "allow", "match": {"action": "dispatch"}}],
            mandatory_exclusions=[{"id": "exclude", "match": {"action": "dispatch"}, "item": "path:blocked"}],
        )
        request = {**REQUEST, "selected_items": []}
        result = evaluate_policy(bundle, request, now=NOW, mandatory_deferrals=[])
        self.assertFalse(result["allowed"])
        self.assertIn("MANDATORY_SELECTION_EVIDENCE_MISSING", result["reason_codes"])

    def test_mandatory_selection_digest_mismatch_denies(self):
        bundle = self.bundle(
            [{"id": "allow", "effect": "allow", "match": {"action": "dispatch"}}],
            mandatory_exclusions=[{"id": "exclude", "match": {"action": "dispatch"}, "item": "path:blocked"}],
        )
        request = {**REQUEST, "selected_items": []}
        evidence = self.selection_evidence([])
        evidence["digest"] = "sha256:tampered"
        result = evaluate_policy(bundle, request, now=NOW, mandatory_deferrals=[], verified_selection=evidence)
        self.assertFalse(result["allowed"])
        self.assertIn("MANDATORY_SELECTION_EVIDENCE_DIGEST_MISMATCH", result["reason_codes"])

    def test_mandatory_selection_source_revision_must_match_request(self):
        bundle = self.bundle(
            [{"id": "allow", "effect": "allow", "match": {"action": "dispatch"}}],
            mandatory_exclusions=[{"id": "exclude", "match": {"action": "dispatch"}, "item": "path:blocked"}],
        )
        request = {**REQUEST, "selected_items": []}
        evidence = self.selection_evidence([])
        evidence["source_revision"] = "different-revision"
        result = evaluate_policy(bundle, request, now=NOW, mandatory_deferrals=[], verified_selection=evidence)
        self.assertFalse(result["allowed"])
        self.assertIn("MANDATORY_SELECTION_EVIDENCE_INVALID_OR_MISMATCHED", result["reason_codes"])

    def test_malformed_mandatory_selector_fails_closed(self):
        bundle = self.bundle(
            [{"id": "allow", "effect": "allow", "match": {"action": "dispatch"}}],
            mandatory_exclusions=[{"id": "exclude", "match": {"action": {"nested": "value"}}, "item": "path:blocked"}],
        )
        result = evaluate_policy(bundle, REQUEST, now=NOW, mandatory_deferrals=[])
        self.assertFalse(result["allowed"])
        self.assertIn("INVALID_OR_DUPLICATE_MANDATORY_CONTROL", result["reason_codes"])

    def test_mandatory_control_duplicate_ids_fail_closed(self):
        bundle = self.bundle(
            [{"id": "same", "effect": "allow", "match": {"action": "dispatch"}}],
            mandatory_inclusions=[{"id": "same", "match": {"action": "dispatch"}, "item": "path:README.md"}],
        )
        request = {**REQUEST, "selected_items": ["path:README.md"]}
        evidence = self.selection_evidence(request["selected_items"])
        result = evaluate_policy(bundle, request, now=NOW, mandatory_deferrals=[], verified_selection=evidence)
        self.assertFalse(result["allowed"])
        self.assertIn("DUPLICATE_POLICY_CONTROL_ID", result["reason_codes"])

    def test_stale_selection_evidence_denies_even_with_valid_digest(self):
        bundle = self.bundle(
            [{"id": "allow", "effect": "allow", "match": {"action": "dispatch"}}],
            mandatory_exclusions=[{"id": "exclude", "match": {"action": "dispatch"}, "item": "path:blocked"}],
        )
        request = {**REQUEST, "selected_items": []}
        evidence = self.selection_evidence([])
        evidence["expires_at"] = "2026-11-30T16:59:59Z"
        payload = {key: value for key, value in evidence.items() if key != "digest"}
        import hashlib
        import json
        evidence["digest"] = "sha256:" + hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        result = evaluate_policy(bundle, request, now=NOW, mandatory_deferrals=[], verified_selection=evidence)
        self.assertFalse(result["allowed"])
        self.assertIn("MANDATORY_SELECTION_EVIDENCE_STALE_OR_NOT_YET_VALID", result["reason_codes"])


if __name__ == "__main__":
    unittest.main()
