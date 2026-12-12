import importlib.util
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "tools" / "validate_microg_source_admission.py"
SPEC = importlib.util.spec_from_file_location("admission", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

def valid_request():
    return {
        "schema_version": "1.0",
        "request_id": "microg-req-0001",
        "correlation_id": "fsa-bdfs-0001",
        "source": {"provider": "github", "canonical_repository": "Interested-Deving-1896/GmsCore",
                   "immutable_commit": "a" * 40},
        "intent": {"release_requested": True, "capability": "microg",
                   "components": ["core"], "output_formats": ["apk", "dwarfs"]},
        "authorization": {"decision": "approved", "policy_version": "1",
                          "actor": "maintainer", "workflow_identity": "fsa-admission",
                          "evidence_ref": "evidence://approval/1"},
        "target_matrix": [{"target_id": "linux-amd64", "os": "linux",
                           "architecture": "amd64", "runtime_profile": "native"}],
        "evidence": {"provenance_ref": "evidence://source/1", "license_ref": "evidence://license/1",
                     "security_review_ref": "evidence://security/1"},
        "execution": {"mode": "dry_run", "checkout": False, "build": False, "sign": False,
                      "publish": False, "promote_namespace": False, "activate_device": False}
    }

class AdmissionContractTests(unittest.TestCase):
    def test_valid_dry_run(self):
        self.assertEqual(MODULE.validate(valid_request()), [])

    def test_rejects_unpinned_revision(self):
        request = valid_request()
        request["source"]["immutable_commit"] = "main"
        self.assertTrue(any("immutable_commit" in e for e in MODULE.validate(request)))

    def test_rejects_live_execution_flags(self):
        request = valid_request()
        request["execution"]["build"] = True
        self.assertTrue(any("execution.build" in e for e in MODULE.validate(request)))

    def test_rejects_secret_material_field(self):
        request = valid_request()
        request["credentials_token"] = "must-not-appear"
        self.assertTrue(any("secret-like field" in e for e in MODULE.validate(request)))

    def test_rejects_missing_evidence(self):
        request = valid_request()
        del request["evidence"]["license_ref"]
        self.assertTrue(any("evidence.license_ref" in e for e in MODULE.validate(request)))

    def test_rejects_duplicate_target_ids(self):
        request = valid_request()
        request["target_matrix"].append(dict(request["target_matrix"][0]))
        self.assertTrue(any("duplicate target_id" in e for e in MODULE.validate(request)))


def valid_response():
    return {
        "schema_version": "1.0",
        "request_id": "microg-req-0001",
        "correlation_id": "fsa-bdfs-0001",
        "overall_status": "adapter-required",
        "targets": [{
            "target_id": "linux-amd64", "status": "adapter-required",
            "limitations": ["native adapter not yet qualified"],
            "evidence_refs": ["evidence://plan/1"], "plan_ref": "evidence://plan/1"
        }],
        "execution": {
            "mode": "dry_run", "checkout_performed": False, "build_performed": False,
            "sign_performed": False, "publish_performed": False,
            "namespace_promotion_performed": False, "device_activation_performed": False
        }
    }

class AdmissionResponseTests(unittest.TestCase):
    def test_valid_response_bound_to_request(self):
        self.assertEqual(MODULE.validate_response(valid_response(), valid_request()), [])

    def test_rejects_request_or_correlation_mismatch(self):
        response = valid_response()
        response["correlation_id"] = "different-correlation"
        self.assertTrue(any("correlation_id does not match" in e for e in MODULE.validate_response(response, valid_request())))

    def test_rejects_target_matrix_mismatch(self):
        response = valid_response()
        response["targets"][0]["target_id"] = "arm64"
        self.assertTrue(any("exactly match request" in e for e in MODULE.validate_response(response, valid_request())))

    def test_rejects_dry_run_artifact_claim(self):
        response = valid_response()
        response["targets"][0]["artifact_ref"] = "artifact://unbuilt.apk"
        self.assertTrue(any("cannot claim build_ref or artifact_ref" in e for e in MODULE.validate_response(response, valid_request())))

    def test_rejects_overstated_overall_status(self):
        response = valid_response()
        response["overall_status"] = "supported"
        self.assertTrue(any("cannot be supported" in e for e in MODULE.validate_response(response)))

    def test_rejects_unknown_response_fields(self):
        response = valid_response()
        response["unexpected"] = "value"
        self.assertTrue(any("unknown response fields" in e for e in MODULE.validate_response(response)))

    def test_rejects_missing_evidence_refs(self):
        response = valid_response()
        response["targets"][0]["evidence_refs"] = []
        self.assertTrue(any("evidence_refs must be a non-empty" in e for e in MODULE.validate_response(response)))

if __name__ == "__main__":
    unittest.main()
