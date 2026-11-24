import json
import unittest

from scripts.gitlab_resolver_evidence import EvidenceError, validate_response


class GitLabResolverEvidenceTests(unittest.TestCase):
    def test_project_requires_http_success_and_complete_identity(self):
        payload = {"id": 7, "path_with_namespace": "group/project", "default_branch": "main"}
        self.assertEqual(
            validate_response("project", "200", json.dumps(payload))["default_branch"],
            "main",
        )

    def test_project_rejects_http_errors_and_missing_default_branch(self):
        with self.assertRaises(EvidenceError):
            validate_response("project", "403", "{}")
        with self.assertRaises(EvidenceError):
            validate_response(
                "project", "200",
                json.dumps({"id": 7, "path_with_namespace": "group/project"}),
            )

    def test_project_rejects_malformed_json_and_wrong_shape(self):
        with self.assertRaises(EvidenceError):
            validate_response("project", "200", "{")
        with self.assertRaises(EvidenceError):
            validate_response("project", "200", "[]")

    def test_empty_pipeline_array_is_a_valid_observation(self):
        self.assertEqual(
            validate_response("pipelines", "200", "[]"),
            {"complete": True, "pipeline": None},
        )

    def test_pipeline_requires_id_and_status(self):
        result = validate_response(
            "pipelines", "200", '[{"id": 42, "status": "failed"}]'
        )
        self.assertEqual(result["pipeline"], {"id": "42", "status": "failed"})
        with self.assertRaises(EvidenceError):
            validate_response("pipelines", "200", '[{"id": 42}]')

    def test_pipeline_rejects_http_errors_malformed_json_and_wrong_shape(self):
        for status, body in (("401", "[]"), ("403", "[]"), ("404", "[]"), ("429", "[]"), ("500", "[]"), ("000", "[]"), ("200", "{"), ("200", "{}")):
            with self.subTest(status=status, body=body):
                with self.assertRaises(EvidenceError):
                    validate_response("pipelines", status, body)


if __name__ == "__main__":
    unittest.main()
