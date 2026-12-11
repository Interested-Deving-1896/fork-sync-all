import importlib.util
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "automation-observation-graph.py"
SPEC = importlib.util.spec_from_file_location("automation_observation_graph", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ObservationGraphTests(unittest.TestCase):
    def source(self, revision="a" * 40, coverage="complete-for-visible-repositories"):
        return {
            "provider": "github", "namespace": "org", "coverage": coverage,
            "scope": {"repository_count_discovered": 1},
            "repositories": [{
                "repository": "org/repo", "revision": revision,
                "automation_paths": [{"path": ".github/workflows/ci.yml", "object_id": "blob-1"}],
                "consumer_edges": [{
                    "consumer_path": ".github/workflows/ci.yml", "reference": "org/action@v1",
                    "target": "org/action", "resolution": "external-or-provider-native",
                    "target_repository": None, "target_path": None, "target_object_id": None
                }]
            }], "failures": []
        }

    def github_evidence(self, revision="a" * 40, path=".github/workflows/ci.yml"):
        return {
            "provider": "github", "namespace": "org",
            "coverage": "complete-for-visible-repositories", "scope": {},
            "repositories": [{
                "repository": "org/repo",
                "runs": [{
                    "id": 42, "run_attempt": 1, "head_sha": revision,
                    "path": path, "status": "completed", "conclusion": "success"
                }]
            }], "failures": []
        }

    def test_exact_revision_and_workflow_path_link_execution_to_asset(self):
        result = MODULE.reconcile([self.source()], [self.github_evidence()], [])
        matched = [edge for edge in result["edges"]
                   if edge["kind"] == "observed-execution-matches-asset"]
        self.assertEqual(len(matched), 1)
        self.assertEqual(matched[0]["evidence"],
                         "exact-repository-revision-and-workflow-path")
        self.assertEqual(result["summary"]["observed_execution_count"], 1)

    def test_stale_revision_does_not_link_execution_to_current_asset(self):
        result = MODULE.reconcile([self.source()], [self.github_evidence("b" * 40)], [])
        self.assertFalse(any(edge["kind"] == "observed-execution-matches-asset"
                             for edge in result["edges"]))
        self.assertTrue(any(edge["kind"] == "observed-execution-for-repository"
                            for edge in result["edges"]))

    def test_workflow_path_mismatch_does_not_link_execution_to_asset(self):
        result = MODULE.reconcile([self.source()], [self.github_evidence(path="other.yml")], [])
        self.assertFalse(any(edge["kind"] == "observed-execution-matches-asset"
                             for edge in result["edges"]))

    def test_static_consumer_is_not_marked_as_execution(self):
        result = MODULE.reconcile([self.source()], [], [])
        self.assertTrue(any(edge["kind"] == "declared-static-consumer"
                            for edge in result["edges"]))
        self.assertEqual(result["summary"]["observed_execution_count"], 0)
        asset = next(node for node in result["nodes"] if node["type"] == "automation-asset")
        static_edge = next(edge for edge in result["edges"] if edge["kind"] == "declared-static-consumer")
        self.assertEqual(static_edge["source"], asset["id"])

    def test_unknown_provenance_is_preserved(self):
        result = MODULE.reconcile([self.source()], [], [])
        assets = [node for node in result["nodes"] if node["type"] == "automation-asset"]
        self.assertEqual(len(assets), 1)
        self.assertEqual(assets[0]["provenance"], "unknown-or-unverified")

    def test_partial_input_propagates_partial_graph_coverage(self):
        result = MODULE.reconcile([self.source(coverage="partial")], [], [])
        self.assertEqual(result["coverage"], "partial")
        self.assertTrue(result["warnings"])

    def test_gitlab_pipeline_evidence_is_repository_linked_but_not_file_attributed(self):
        source = self.source()
        source["provider"] = "gitlab"
        source["repositories"][0]["automation_paths"] = [
            {"path": ".gitlab-ci.yml", "object_id": "gitlab-blob"}
        ]
        pipeline = {
            "provider": "gitlab", "namespace": "org",
            "coverage": "complete-for-visible-repositories", "scope": {},
            "repositories": [{"repository": "org/repo", "pipelines": [
                {"id": 9, "sha": "a" * 40, "status": "success"}
            ]}], "failures": []
        }
        result = MODULE.reconcile([source], [], [pipeline])
        self.assertTrue(any(edge["kind"] == "observed-execution-for-repository"
                            for edge in result["edges"]))
        self.assertFalse(any(edge["kind"] == "observed-execution-matches-asset"
                             for edge in result["edges"]))


    def test_forgejo_run_evidence_links_only_exact_revision_and_workflow_path(self):
        source = self.source()
        source["provider"] = "forgejo"
        source["repositories"][0]["automation_paths"] = [
            {"path": ".forgejo/workflows/ci.yml", "object_id": "forgejo-blob"}
        ]
        evidence = {
            "provider": "forgejo", "namespace": "org",
            "coverage": "complete-for-visible-repositories", "scope": {},
            "repositories": [{
                "repository": "org/repo",
                "runs": [{
                    "id": 77, "run_attempt": 1, "head_sha": "a" * 40,
                    "path": ".forgejo/workflows/ci.yml",
                    "status": "completed", "conclusion": "success"
                }]
            }], "failures": []
        }
        result = MODULE.reconcile([source], [], [], [evidence])
        matched = [edge for edge in result["edges"]
                   if edge["kind"] == "observed-execution-matches-asset"]
        self.assertEqual(len(matched), 1)
        self.assertEqual(matched[0]["evidence"],
                         "exact-repository-revision-and-workflow-path")
        self.assertEqual(result["summary"]["observed_execution_count"], 1)

    def test_no_secret_values_or_provider_writes_semantics(self):
        result = MODULE.reconcile([self.source()], [self.github_evidence()], [])
        self.assertFalse(result["semantics"]["secret_values_collected"])
        self.assertFalse(result["semantics"]["provider_writes_performed"])


if __name__ == "__main__":
    unittest.main()
