"""Offline regression tests for provider verification and mirror parity."""
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import provider_verification as pv


class ProviderVerificationTests(unittest.TestCase):
    def fixture(self, name):
        return json.loads((ROOT / "tests/fixtures/provider-verification" / (name + ".json")).read_text())

    def request(self):
        data = self.fixture("github")
        data["identity"] = {key: data[key] for key in ("provider", "host", "namespace", "repository")}
        return data

    def now(self):
        return datetime(2026, 12, 16, 12, 5, tzinfo=timezone.utc)

    def test_github_identity_and_host_normalization(self):
        data = self.fixture("github")
        data["host"] = "HTTPS://GITHUB.COM/"
        identity = pv.normalize_identity(data)
        self.assertEqual(identity["host"], "https://github.com")
        self.assertEqual(identity["repository"]["id"], "repo-200")

    def test_gitlab_subgroup_identity(self):
        self.assertEqual(pv.normalize_identity(self.fixture("gitlab"))["namespace"]["kind"], "subgroup")

    def test_top_level_non_object_inputs_are_contract_errors(self):
        with self.assertRaises(pv.ContractError):
            pv.normalize_identity([])
        with self.assertRaises(pv.ContractError):
            pv.evaluate_verification([])
        with self.assertRaises(pv.ContractError):
            pv.compare_mirror_parity([], {}, {"edge_id": "edge-1", "required_refs": ["refs/heads/main"]})

    def test_identity_ambiguity_flag_must_be_boolean(self):
        for invalid in (1, "true", None, [], {}):
            with self.subTest(identity_ambiguous=invalid):
                data = self.request()
                data["identity_ambiguous"] = invalid
                with self.assertRaises(pv.ContractError):
                    pv.evaluate_verification(data, now=self.now())

    def test_now_must_be_a_timezone_aware_datetime(self):
        for invalid in ("2026-12-16T12:05:00Z", None):
            if invalid is None:
                continue
            with self.subTest(now=invalid):
                with self.assertRaises(pv.ContractError):
                    pv.evaluate_verification(self.request(), now=invalid)
        with self.assertRaises(pv.ContractError):
            pv.evaluate_verification(self.request(), now=datetime(2026, 12, 16, 12, 5))

    def test_identity_ambiguity_records_must_be_an_array(self):
        for invalid in (None, {}, "not-an-array"):
            with self.subTest(records=invalid):
                with self.assertRaises(pv.ContractError):
                    pv.detect_identity_ambiguity(invalid)

    def test_malformed_url_authority_and_idna_are_contract_errors(self):
        data = self.fixture("github")
        for host in ("https://[broken", "https://\\ud800.example"):
            data["host"] = host
            with self.assertRaises(pv.ContractError):
                pv.normalize_identity(data)

    def test_name_without_stable_id_rejected(self):
        data = self.fixture("github")
        del data["repository"]["id"]
        with self.assertRaises(pv.ContractError):
            pv.normalize_identity(data)

    def test_http_and_embedded_credentials_rejected(self):
        data = self.fixture("github")
        data["host"] = "http://github.com"
        with self.assertRaises(pv.ContractError):
            pv.normalize_identity(data)
        data["host"] = "https://user:pass@github.com"
        with self.assertRaises(pv.ContractError):
            pv.normalize_identity(data)

    def test_host_path_and_invalid_port_rejected(self):
        data = self.fixture("github")
        data["host"] = "https://github.com/api/v3"
        with self.assertRaises(pv.ContractError):
            pv.normalize_identity(data)
        data["host"] = "https://github.com:bad"
        with self.assertRaises(pv.ContractError):
            pv.normalize_identity(data)

    def test_canonical_url_path_must_match_identity_paths(self):
        data = self.fixture("github")
        data["repository"]["canonical_url"] = "https://github.com/other/fork-sync-all"
        with self.assertRaises(pv.ContractError):
            pv.normalize_identity(data)

    def test_secret_fields_rejected(self):
        for key in ("access_token", "api_key", "API-Key"):
            with self.subTest(key=key):
                data = self.fixture("github")
                data[key] = "never-store"
                with self.assertRaises(pv.ContractError):
                    pv.normalize_identity(data)

    def test_conflicting_urls_for_same_stable_identity_ambiguous(self):
        first = self.fixture("github")
        second = self.fixture("github")
        second["repository"]["canonical_url"] = "https://github.com/other/fork-sync-all"
        # Both records must be structurally valid; the changed namespace path
        # preserves the same stable namespace ID while creating a path conflict.
        second["namespace"]["path"] = "other"
        self.assertEqual(len(pv.detect_identity_ambiguity([first, second])), 1)

    def test_fresh_complete_evidence_verified(self):
        self.assertEqual(pv.evaluate_verification(self.request(), now=self.now())["status"], "verified")

    def test_non_utc_clock_is_normalized_before_freshness_comparison(self):
        local_clock = self.now().astimezone(timezone(timedelta(hours=-7)))
        self.assertEqual(pv.evaluate_verification(self.request(), now=local_clock)["status"], "verified")

    def test_future_evidence_is_unknown(self):
        data = self.request()
        data["observation"]["observed_at"] = "2026-12-17T00:00:00Z"
        self.assertEqual(pv.evaluate_verification(data, now=self.now())["status"], "unknown")

    def test_partial_pagination_never_verified(self):
        data = self.request()
        data["observation"]["pagination_complete"] = False
        self.assertEqual(pv.evaluate_verification(data, now=self.now())["status"], "partial")

    def test_missing_check_remains_verifying(self):
        data = self.request()
        data["checks"].pop()
        self.assertEqual(pv.evaluate_verification(data, now=self.now())["status"], "verifying")

    def test_missing_evidence_reference_is_unknown(self):
        data = self.request()
        data["checks"][0]["evidence_ref"] = ""
        self.assertEqual(pv.evaluate_verification(data, now=self.now())["status"], "unknown")

    def test_non_string_check_result_is_unknown_not_exception(self):
        data = self.request()
        data["checks"][0]["result"] = ["pass"]
        self.assertEqual(pv.evaluate_verification(data, now=self.now())["status"], "unknown")

    def test_failed_check_is_failed(self):
        data = self.request()
        data["checks"][0]["result"] = "fail"
        self.assertEqual(pv.evaluate_verification(data, now=self.now())["status"], "failed")

    def test_failed_check_without_attributable_evidence_is_unknown(self):
        data = self.request()
        data["checks"][0]["result"] = "fail"
        data["checks"][0]["evidence_ref"] = "fixture:not-captured"
        self.assertEqual(pv.evaluate_verification(data, now=self.now())["status"], "unknown")

    def test_denied_permission_blocks(self):
        data = self.request()
        data["observation"]["permission_state"] = "denied"
        self.assertEqual(pv.evaluate_verification(data, now=self.now())["status"], "blocked")

    def test_stale_evidence_not_verified(self):
        later = datetime(2026, 12, 17, tzinfo=timezone.utc)
        self.assertEqual(pv.evaluate_verification(self.request(), now=later)["status"], "stale")

    def test_ambiguous_mapping_is_unknown(self):
        data = self.request()
        data["identity_ambiguous"] = True
        self.assertEqual(pv.evaluate_verification(data, now=self.now())["status"], "unknown")

    def test_observation_identity_must_match_request_identity(self):
        data = self.request()
        data["observation"]["identity"] = self.fixture("gitlab")
        self.assertEqual(pv.evaluate_verification(data, now=self.now())["status"], "unknown")

    def test_missing_observation_identity_cannot_verify(self):
        data = self.request()
        del data["observation"]["identity"]
        self.assertEqual(pv.evaluate_verification(data, now=self.now())["status"], "unknown")

    def test_check_evidence_must_be_in_captured_observation(self):
        data = self.request()
        data["checks"][0]["evidence_ref"] = "fixture:unrecorded"
        self.assertEqual(pv.evaluate_verification(data, now=self.now())["status"], "unknown")

    def test_malformed_observation_evidence_list_cannot_verify(self):
        data = self.request()
        data["observation"]["evidence_refs"] = ["fixture:github:identity", ""]
        self.assertEqual(pv.evaluate_verification(data, now=self.now())["status"], "unknown")

    def test_equal_required_refs_have_parity(self):
        source = {"revision": "c" * 40, "coverage_complete": True, "pagination_complete": True,
                  "refs": {"refs/heads/main": "a" * 40}}
        target = {"revision": "d" * 40, "coverage_complete": True, "pagination_complete": True,
                  "refs": {"refs/heads/main": "a" * 40}}
        result = pv.compare_mirror_parity(source, target, {"edge_id": "github-to-gitlab",
                                                            "required_refs": ["refs/heads/main"]})
        self.assertEqual(result["status"], "parity")
        self.assertFalse(result["remediation_authorized"])

    def test_missing_or_abbreviated_snapshot_revisions_never_prove_parity(self):
        source = {"coverage_complete": True, "pagination_complete": True,
                  "refs": {"refs/heads/main": "a" * 40}}
        target = {"revision": "d" * 40, "coverage_complete": True, "pagination_complete": True,
                  "refs": {"refs/heads/main": "a" * 40}}
        result = pv.compare_mirror_parity(source, target, {"edge_id": "edge-1",
                                                            "required_refs": ["refs/heads/main"]})
        self.assertEqual(result["status"], "partial")
        self.assertFalse(result["coverage"]["source_revision_valid"])
        source["revision"] = "short"
        result = pv.compare_mirror_parity(source, target, {"edge_id": "edge-1",
                                                            "required_refs": ["refs/heads/main"]})
        self.assertEqual(result["status"], "partial")

    def test_sha_mismatch_is_finding_only(self):
        source = {"revision": "c" * 40, "coverage_complete": True, "pagination_complete": True,
                  "refs": {"refs/heads/main": "a" * 40}}
        target = {"revision": "d" * 40, "coverage_complete": True, "pagination_complete": True,
                  "refs": {"refs/heads/main": "b" * 40}}
        result = pv.compare_mirror_parity(source, target, {"edge_id": "edge-1",
                                                            "required_refs": ["refs/heads/main"]})
        self.assertEqual(result["status"], "mismatch")
        self.assertFalse(result["remediation_authorized"])

    def test_incomplete_inventory_is_partial(self):
        source = {"revision": "c" * 40, "coverage_complete": False, "pagination_complete": True,
                  "refs": {"refs/heads/main": "a" * 40}}
        target = {"revision": "d" * 40, "coverage_complete": True,
                  "refs": {"refs/heads/main": "a" * 40}}
        result = pv.compare_mirror_parity(source, target, {"edge_id": "edge-1",
                                                            "required_refs": ["refs/heads/main"]})
        self.assertEqual(result["status"], "partial")

    def test_invalid_object_id_rejected(self):
        source = {"revision": "c" * 40, "coverage_complete": True, "pagination_complete": True,
                  "refs": {"refs/heads/main": "abc"}}
        target = {"revision": "d" * 40, "coverage_complete": True,
                  "refs": {"refs/heads/main": "abc"}}
        with self.assertRaises(pv.ContractError):
            pv.compare_mirror_parity(source, target, {"edge_id": "edge-1",
                                                       "required_refs": ["refs/heads/main"]})

    def test_tag_comparison_is_opt_in(self):
        source = {"revision": "c" * 40, "coverage_complete": True, "pagination_complete": True,
                  "refs": {"refs/heads/main": "a" * 40}, "tags": {"v1": "a" * 40}}
        target = {"revision": "d" * 40, "coverage_complete": True, "pagination_complete": True,
                  "refs": {"refs/heads/main": "a" * 40}, "tags": {"v1": "b" * 40}}
        result = pv.compare_mirror_parity(source, target, {"edge_id": "edge-1",
                                                            "required_refs": ["refs/heads/main"],
                                                            "compare_tags": True})
        self.assertEqual(result["mismatches"][0]["ref"], "tag:v1")


    def test_malformed_tag_comparison_policy_is_rejected(self):
        source = {"revision": "c" * 40, "coverage_complete": True, "pagination_complete": True,
                  "refs": {"refs/heads/main": "a" * 40}}
        target = {"revision": "d" * 40, "coverage_complete": True, "pagination_complete": True,
                  "refs": {"refs/heads/main": "a" * 40}}
        for invalid in ("true", 1, None, [], {}):
            with self.subTest(compare_tags=invalid):
                with self.assertRaises(pv.ContractError):
                    pv.compare_mirror_parity(source, target, {
                        "edge_id": "edge-1",
                        "required_refs": ["refs/heads/main"],
                        "compare_tags": invalid,
                    })



if __name__ == "__main__":
    unittest.main()
