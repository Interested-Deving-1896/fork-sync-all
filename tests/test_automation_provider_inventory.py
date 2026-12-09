import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "automation-provider-inventory.py"
SPEC = importlib.util.spec_from_file_location("automation_provider_inventory", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class ProviderInventoryTests(unittest.TestCase):
    @patch.object(MODULE, "read_project_file", side_effect=lambda _p, _h, _r, path, _rev: {
        ".github/actions/build/action.yml": """runs:
  using: composite
  steps:
    - uses: actions/setup-node@0123456789abcdef0123456789abcdef01234567
""",
        ".github/workflows/ci.yml": """jobs:
  test:
    steps:
      - uses: ./.github/actions/build
      - uses: actions/checkout@0123456789abcdef0123456789abcdef01234567
    env:
      PASSWORD: literal-secret-value
""",
        ".gitlab-ci.yml": "include:\n  - local: .gitlab/ci/common.yml\n",
        ".gitlab/ci/common.yml": "stages: [test]\n",
    }[path])
    @patch.object(MODULE, "verify_namespace")
    @patch.object(MODULE, "github_tree")
    @patch.object(MODULE, "project_coordinates", return_value=["sample/repo"])
    def test_github_inventory_records_revision_and_only_automation_paths(self, _projects, tree, _verify, read_file):
        tree.return_value = (
            "a" * 40,
            [
                {"path": ".github/workflows/ci.yml", "sha": "b" * 40, "type": "blob", "mode": "100644"},
                {"path": "README.md", "sha": "c" * 40, "type": "blob", "mode": "100644"},
                {"path": ".github/actions/build/action.yml", "sha": "d" * 40, "type": "blob", "mode": "100644"},
                {"path": ".gitlab-ci.yml", "sha": "e" * 40, "type": "blob", "mode": "100644"},
                {"path": ".gitlab/ci/common.yml", "sha": "f" * 40, "type": "blob", "mode": "100644"},
                {"path": ".github/workflows/external.yml", "sha": "1" * 40, "type": "blob", "mode": "120000"},
            ],
            False,
        )
        result = MODULE.inventory("github", "sample")
        self.assertEqual(result["coverage"], "complete-for-visible-repositories")
        repo = result["repositories"][0]
        self.assertEqual(repo["revision"], "a" * 40)
        self.assertEqual([x["path"] for x in repo["automation_paths"]], [
            ".github/actions/build/action.yml", ".github/workflows/ci.yml", ".gitlab-ci.yml", ".gitlab/ci/common.yml"
        ])
        self.assertTrue(result["safety"]["read_only"])
        self.assertFalse(result["safety"]["provider_writes"])
        self.assertTrue(result["safety"]["file_contents_fetched"])
        self.assertTrue(result["safety"]["file_contents_processed_in_memory"])
        self.assertFalse(result["safety"]["file_contents_persisted"])
        self.assertNotIn("literal-secret-value", __import__("json").dumps(result))
        self.assertEqual(len(repo["consumer_edges"]), 4)
        action_dependency = next(edge for edge in repo["consumer_edges"] if edge["relationship"] == "action_dependency")
        self.assertTrue(action_dependency["revision_immutable"])
        local_action = next(edge for edge in repo["consumer_edges"] if edge["reference"] == "./.github/actions/build")
        self.assertEqual(local_action["resolution"], "resolved-local")
        self.assertEqual(local_action["target_object_id"], "d" * 40)
        pinned = next(edge for edge in repo["consumer_edges"] if edge["reference"].startswith("actions/checkout"))
        self.assertTrue(pinned["revision_immutable"])
        local_include = next(edge for edge in repo["consumer_edges"] if edge["relationship"] == "gitlab_pipeline_include")
        self.assertEqual(local_include["resolution"], "resolved-local")

    @patch.object(MODULE, "read_project_file", side_effect=lambda _p, _h, _r, path, _rev:
        "include:\n  - local: /.gitlab/ci/common.yml\n  - project: group/shared\n    ref: main\n    file: /templates/build.yml\n"
        if path == ".gitlab-ci.yml" else "stages: [test]\n")
    @patch.object(MODULE, "verify_namespace")
    @patch.object(MODULE, "gitlab_tree")
    @patch.object(MODULE, "project_coordinates", return_value=["group/subgroup/project"])
    def test_gitlab_inventory_records_nested_project(self, _projects, tree, _verify, read_file):
        tree.return_value = (
            "f" * 40,
            [
                {"path": ".gitlab-ci.yml", "id": "blob-id", "type": "blob", "mode": "100644"},
                {"path": ".gitlab/ci/common.yml", "id": "common-id", "type": "blob", "mode": "100644"},
            ],
            False,
        )
        result = MODULE.inventory("gitlab", "group", include_subgroups=True)
        self.assertEqual(result["repositories"][0]["repository"], "group/subgroup/project")
        self.assertEqual(result["repositories"][0]["automation_paths"][0]["path"], ".gitlab-ci.yml")
        self.assertEqual(result["repositories"][0]["automation_paths"][0]["object_id"], "blob-id")
        self.assertTrue(result["scope"]["include_subgroups"])
        edges = result["repositories"][0]["consumer_edges"]
        self.assertEqual(len(edges), 2)
        self.assertEqual(edges[0]["resolution"], "resolved-local")
        self.assertFalse(edges[1]["revision_immutable"])

    @patch.object(MODULE, "verify_namespace")
    @patch.object(MODULE, "github_tree")
    @patch.object(MODULE, "project_coordinates", return_value=["a/r1", "a/r2"])
    def test_project_limit_marks_partial_coverage(self, _verify, tree, _projects):
        tree.return_value = ("1" * 40, [], False)
        result = MODULE.inventory("github", "a", max_projects=1)
        self.assertEqual(len(result["repositories"]), 1)
        self.assertEqual(result["scope"]["repository_count_discovered"], 2)
        self.assertEqual(result["coverage"], "partial")

    @patch.object(MODULE, "verify_namespace")
    @patch.object(MODULE, "github_tree", side_effect=MODULE.ProviderError("permission denied"))
    @patch.object(MODULE, "project_coordinates", return_value=["a/private"])
    def test_inaccessible_repository_is_explicit(self, _verify, _tree, _projects):
        result = MODULE.inventory("github", "a")
        self.assertEqual(result["coverage"], "partial")
        self.assertEqual(result["failures"][0]["status"], "inaccessible-or-unverified")
        self.assertNotIn("secret", str(result["failures"]).lower())

    def test_unsupported_platform_fails_closed(self):
        with self.assertRaises(MODULE.ProviderError):
            MODULE.inventory("unknown", "sample")

    def test_adapter_call_rejects_write_functions(self):
        with self.assertRaises(MODULE.ProviderError):
            MODULE.adapter_call("github", "", "pa_create_repo", "sample", "repo")

    def test_consumer_reference_redacts_url_credentials_and_query(self):
        edges = MODULE.gitlab_consumer_edges(
            {"include": [{"remote": "https://user:password@example.com/ci.yml?token=secret-value"}]},
            ".gitlab-ci.yml",
            {},
        )
        serialized = __import__("json").dumps(edges)
        self.assertNotIn("password", serialized)
        self.assertNotIn("secret-value", serialized)
        self.assertEqual(edges[0]["reference"], "https://example.com/<redacted>")
        github_edges = MODULE.github_consumer_edges(
            {"jobs": {"test": {"steps": [
                {"uses": "https://user:password@example.com/path@secret-revision"}
            ]}}},
            ".github/workflows/ci.yml",
            {},
        )
        github_serialized = __import__("json").dumps(github_edges)
        self.assertNotIn("password", github_serialized)
        self.assertNotIn("secret-revision", github_serialized)
        self.assertIsNone(github_edges[0]["revision"])

    @patch.object(MODULE, "read_project_file", return_value="jobs: {}\n")
    @patch.object(MODULE, "verify_namespace")
    @patch.object(MODULE, "forge_tree")
    @patch.object(MODULE, "project_coordinates", return_value=["sample/repo"])
    def test_gitea_inventory_uses_forgejo_tree_contract(self, _projects, tree, _verify, read_file):
        tree.return_value = (
            "9" * 40,
            [{"path": ".gitea/workflows/build.yml", "sha": "8" * 40, "type": "blob", "mode": "100644"}],
            False,
        )
        result = MODULE.inventory("gitea", "sample", "https://gitea.example")
        self.assertEqual(result["provider"], "gitea")
        self.assertEqual(result["repositories"][0]["automation_paths"][0]["path"], ".gitea/workflows/build.yml")
        self.assertEqual(result["coverage"], "complete-for-visible-repositories")

    def test_api_base_respects_provider_host(self):
        self.assertEqual(MODULE.api_base("github", ""), "https://api.github.com")
        self.assertEqual(MODULE.api_base("github", "https://ghe.example"), "https://ghe.example/api/v3")
        self.assertEqual(MODULE.api_base("gitlab", "https://gitlab.example/"), "https://gitlab.example/api/v4")
        self.assertEqual(MODULE.api_base("gitea", "https://gitea.example"), "https://gitea.example/api/v1")
        self.assertEqual(MODULE.api_base("forgejo", "https://forgejo.example"), "https://forgejo.example/api/v1")
        self.assertEqual(MODULE.api_base("codeberg", ""), "https://codeberg.org/api/v1")
        with self.assertRaises(MODULE.ProviderError):
            MODULE.api_base("gitea", "")

    def test_scope_rejects_unsafe_namespace_and_host_values(self):
        with self.assertRaises(MODULE.ProviderError):
            MODULE.validate_scope("github", "", "org';print(1)#")
        with self.assertRaises(MODULE.ProviderError):
            MODULE.validate_scope("gitlab", "https://user:pass@gitlab.example", "group")
        with self.assertRaises(MODULE.ProviderError):
            MODULE.validate_scope("gitlab", "file:///etc/passwd", "group")

    @patch.object(MODULE, "get_json", side_effect=MODULE.ProviderError("not found"))
    def test_github_namespace_preflight_fails_closed(self, _get):
        with self.assertRaises(MODULE.ProviderError):
            MODULE.verify_namespace("github", "", "missing-org")

    @patch.object(MODULE, "read_project_file", return_value="jobs: {}\n")
    @patch.object(MODULE, "verify_namespace")
    @patch.object(MODULE, "github_tree")
    @patch.object(MODULE, "project_coordinates", return_value=["sample/repo"])
    def test_consumer_file_limit_marks_partial_coverage(self, _projects, tree, _verify, _read):
        tree.return_value = (
            "a" * 40,
            [
                {"path": ".github/workflows/a.yml", "sha": "1" * 40, "type": "blob", "mode": "100644"},
                {"path": ".github/workflows/b.yml", "sha": "2" * 40, "type": "blob", "mode": "100644"},
            ],
            False,
        )
        result = MODULE.inventory("github", "sample", max_content_files_per_project=1)
        repo = result["repositories"][0]
        self.assertTrue(repo["content_coverage"]["limit_reached"])
        self.assertEqual(repo["content_coverage"]["files_attempted"], 1)
        self.assertEqual(result["coverage"], "partial")

    @patch.object(MODULE, "read_project_file")
    @patch.object(MODULE, "verify_namespace")
    @patch.object(MODULE, "github_tree")
    @patch.object(MODULE, "project_coordinates", return_value=["sample/repo"])
    def test_oversized_source_is_not_parsed(self, _projects, tree, _verify, read_file):
        tree.return_value = (
            "a" * 40,
            [{"path": ".github/workflows/large.yml", "sha": "1" * 40, "type": "blob",
              "mode": "100644", "size": MODULE.MAX_SOURCE_FILE_BYTES + 1}],
            False,
        )
        result = MODULE.inventory("github", "sample")
        read_file.assert_not_called()
        repo = result["repositories"][0]
        self.assertEqual(repo["content_errors"][0]["code"], "source_too_large")
        self.assertEqual(result["coverage"], "partial")

    def test_github_cross_repository_action_and_workflow_references_resolve(self):
        records = [
            {
                "repository": "group/consumer",
                "automation_paths": [],
                "consumer_edges": [
                    {"target": "group/actions/.github/actions/build", "resolution": "external-or-provider-native",
                     "target_path": None, "target_object_id": None},
                    {"target": "group/pipelines/.github/workflows/release.yml", "resolution": "external-or-provider-native",
                     "target_path": None, "target_object_id": None},
                    {"target": "third-party/checkout", "resolution": "external-or-provider-native",
                     "target_path": None, "target_object_id": None},
                    {"target": "group/root-action", "resolution": "external-or-provider-native",
                     "target_path": None, "target_object_id": None},
                ],
            },
            {
                "repository": "group/actions",
                "automation_paths": [{"path": ".github/actions/build/action.yml", "object_id": "a" * 40}],
                "consumer_edges": [],
            },
            {
                "repository": "group/pipelines",
                "automation_paths": [{"path": ".github/workflows/release.yml", "object_id": "b" * 40}],
                "consumer_edges": [],
            },
            {
                "repository": "group/root-action",
                "automation_paths": [{"path": "action.yml", "object_id": "d" * 40}],
                "consumer_edges": [],
            },
        ]
        MODULE.resolve_cross_repository_edges(records, "github")
        edges = records[0]["consumer_edges"]
        self.assertEqual(edges[0]["resolution"], "resolved-cross-repository")
        self.assertEqual(edges[0]["target_repository"], "group/actions")
        self.assertEqual(edges[0]["target_path"], ".github/actions/build/action.yml")
        self.assertEqual(edges[0]["target_object_id"], "a" * 40)
        self.assertEqual(edges[1]["resolution"], "resolved-cross-repository")
        self.assertEqual(edges[1]["target_object_id"], "b" * 40)
        self.assertEqual(edges[2]["resolution"], "external-or-provider-native")
        self.assertEqual(edges[3]["resolution"], "resolved-cross-repository")
        self.assertEqual(edges[3]["target_path"], "action.yml")
        self.assertTrue(MODULE.is_automation_path("action.yml"))
        self.assertTrue(MODULE.is_automation_path("nested/action.yaml"))

    def test_partial_target_tree_keeps_cross_repository_resolution_inconclusive(self):
        records = [
            {
                "repository": "group/consumer",
                "automation_paths": [],
                "consumer_edges": [
                    {"target": "group/partial/.github/actions/build", "resolution": "external-or-provider-native",
                     "target_path": None, "target_object_id": None},
                ],
                "coverage": {"tree_complete": True},
            },
            {
                "repository": "group/partial",
                "automation_paths": [],
                "consumer_edges": [],
                "coverage": {"tree_complete": False},
            },
        ]
        MODULE.resolve_cross_repository_edges(records, "github")
        edge = records[0]["consumer_edges"][0]
        self.assertEqual(edge["resolution"], "repository-visible-inventory-incomplete")
        self.assertEqual(edge["target_repository"], "group/partial")

    def test_failed_and_cap_excluded_repositories_are_not_called_external(self):
        records = [{
            "repository": "group/consumer",
            "automation_paths": [],
            "consumer_edges": [
                {"target": "group/private/action", "resolution": "external-or-provider-native",
                 "target_path": None, "target_object_id": None},
                {"target": "group/not-scanned/action", "resolution": "external-or-provider-native",
                 "target_path": None, "target_object_id": None},
            ],
            "coverage": {"tree_complete": True},
        }]
        MODULE.resolve_cross_repository_edges(
            records, "github",
            failed_projects={"group/private"},
            unscanned_projects={"group/not-scanned"},
        )
        edges = records[0]["consumer_edges"]
        self.assertEqual(edges[0]["resolution"], "repository-inaccessible-or-unverified")
        self.assertEqual(edges[1]["resolution"], "repository-discovered-not-inventoried")

    def test_gitlab_project_include_resolves_when_file_is_in_inventory(self):
        records = [
            {
                "repository": "group/consumer",
                "automation_paths": [],
                "consumer_edges": [
                    {"target": "group/library,.gitlab/ci/common.yml",
                     "resolution": "external-or-provider-native",
                     "target_path": None, "target_object_id": None},
                ],
            },
            {
                "repository": "group/library",
                "automation_paths": [{"path": ".gitlab/ci/common.yml", "object_id": "c" * 40}],
                "consumer_edges": [],
            },
        ]
        MODULE.resolve_cross_repository_edges(records, "gitlab")
        edge = records[0]["consumer_edges"][0]
        self.assertEqual(edge["resolution"], "resolved-cross-repository")
        self.assertEqual(edge["target_repository"], "group/library")
        self.assertEqual(edge["target_object_id"], "c" * 40)

    @patch.object(MODULE, "verify_namespace")
    @patch.object(MODULE, "github_tree", return_value=("a" * 40, [], False))
    @patch.object(MODULE, "project_coordinates", return_value=["sample/one", "sample/two", "sample/three"])
    def test_project_offset_selects_a_bounded_namespace_window(self, _projects, _tree, _verify):
        result = MODULE.inventory("github", "sample", max_projects=1, project_offset=1)
        self.assertEqual([repo["repository"] for repo in result["repositories"]], ["sample/two"])
        self.assertEqual(result["scope"]["project_offset"], 1)
        self.assertEqual(result["scope"]["repository_count_selected"], 1)
        self.assertEqual(result["scope"]["repository_count_discovered"], 3)
        self.assertEqual(result["coverage"], "partial")


    def test_marketplace_evidence_distinguishes_root_and_nested_action_metadata(self):
        evidence = MODULE.marketplace_action_evidence("github", [
            {"path": "action.yml"}, {"path": ".github/actions/build/action.yml"},
            {"path": "nested/action.yaml"},
        ])
        self.assertEqual(evidence["candidate_state"], "single-root-action-metadata-candidate")
        self.assertEqual(evidence["root_action_metadata_paths"], ["action.yml"])
        self.assertEqual(len(evidence["nested_action_metadata_paths"]), 2)
        self.assertEqual(evidence["listing_state"], "not-verified")
        self.assertEqual(evidence["visibility_state"], "not-queried")

    def test_marketplace_evidence_never_claims_listing_for_nested_only_action(self):
        evidence = MODULE.marketplace_action_evidence("github", [
            {"path": ".github/actions/build/action.yml"},
        ])
        self.assertEqual(evidence["candidate_state"], "no-root-action-metadata")
        self.assertEqual(evidence["listing_state"], "not-verified")

    def test_marketplace_evidence_is_not_applied_to_other_platforms(self):
        evidence = MODULE.marketplace_action_evidence("gitlab", [{"path": "action.yml"}])
        self.assertEqual(evidence["platform"], "not-applicable")
        self.assertEqual(evidence["candidate_state"], "not-applicable")

    def test_provider_schema_declares_partial_coverage_and_no_writes(self):
        schema_path = Path(__file__).resolve().parents[1] / "schema" / "automation-provider-inventory.schema.json"
        schema = __import__("json").loads(schema_path.read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["provider"]["enum"], ["github", "gitlab", "gitea", "forgejo", "codeberg"])
        self.assertEqual(schema["properties"]["coverage"]["enum"], ["complete-for-visible-repositories", "partial"])
        self.assertIn("project_offset", schema["properties"]["scope"]["required"])
        self.assertIn("repository_count_selected", schema["properties"]["scope"]["required"])
        self.assertIs(schema["properties"]["safety"]["properties"]["provider_writes"]["const"], False)
        self.assertIs(schema["properties"]["safety"]["properties"]["file_contents_persisted"]["const"], False)
        self.assertIn("consumer_edges", schema["properties"]["repositories"]["items"]["required"])
        self.assertIn("source_too_large", schema["properties"]["repositories"]["items"]["properties"]["content_errors"]["items"]["properties"]["code"]["enum"])
        edge_schema = schema["properties"]["repositories"]["items"]["properties"]["consumer_edges"]["items"]
        self.assertIn("resolved-cross-repository", edge_schema["properties"]["resolution"]["enum"])
        self.assertIn("repository-visible-inventory-incomplete", edge_schema["properties"]["resolution"]["enum"])
        self.assertIn("repository-inaccessible-or-unverified", edge_schema["properties"]["resolution"]["enum"])
        self.assertIn("repository-discovered-not-inventoried", edge_schema["properties"]["resolution"]["enum"])
        self.assertIn("target_repository", edge_schema["properties"])
        marketplace_schema = schema["properties"]["repositories"]["items"]["properties"]["marketplace_evidence"]
        self.assertIn("marketplace_evidence", schema["properties"]["repositories"]["items"]["required"])
        self.assertEqual(marketplace_schema["properties"]["listing_state"]["const"], "not-verified")
        self.assertEqual(marketplace_schema["properties"]["visibility_state"]["const"], "not-queried")


if __name__ == "__main__":
    unittest.main()
