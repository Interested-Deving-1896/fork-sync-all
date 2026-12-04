import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.fsa_consumer_reference_resolver import resolve


class ConsumerReferenceResolverTests(unittest.TestCase):
    def test_resolves_local_workflow_gitlab_shell_and_python_edges(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".github/workflows").mkdir(parents=True)
            (root / ".gitlab").mkdir()
            (root / "scripts").mkdir()
            (root / "pkg").mkdir()
            (root / ".github/workflows/caller.yml").write_text(
                "jobs:\n  call:\n    uses: ./.github/workflows/reusable.yml\n",
                encoding="utf-8",
            )
            (root / ".github/workflows/reusable.yml").write_text("on: workflow_call\n", encoding="utf-8")
            (root / ".gitlab-ci.yml").write_text(
                "include:\n  - local: '.gitlab/child.yml'\n", encoding="utf-8"
            )
            (root / ".gitlab/child.yml").write_text("job:\n  script: echo ok\n", encoding="utf-8")
            (root / "scripts/run.sh").write_text(
                "source ../scripts/common.sh\n", encoding="utf-8"
            )
            (root / "scripts/common.sh").write_text("# shared\n", encoding="utf-8")
            (root / "pkg/consumer.py").write_text("import pkg.helper\n", encoding="utf-8")
            (root / "pkg/helper.py").write_text("VALUE = 1\n", encoding="utf-8")

            result = resolve(root)
            edges = {(edge["kind"], edge["target"]) for edge in result["resolved_edges"]}
            self.assertIn(("github_local_workflow", ".github/workflows/reusable.yml"), edges)
            self.assertIn(("gitlab_local_include", ".gitlab/child.yml"), edges)
            self.assertIn(("shell_source", "scripts/common.sh"), edges)
            self.assertIn(("python_import", "pkg/helper.py"), edges)
            self.assertEqual(result["status"], "static_reference_resolution_not_runtime_call_graph")
            self.assertEqual(result["oversized_files_excluded"], [])

    def test_keeps_dynamic_and_missing_references_unresolved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            (root / "scripts/run.sh").write_text(
                'source "${FSA_LIB_DIR}/mode.sh"\nsource absent.sh\n', encoding="utf-8"
            )
            result = resolve(root)
            statuses = {item["status"] for item in result["unresolved_references"]}
            self.assertIn("dynamic_or_unresolved", statuses)
            self.assertIn("missing_local_target", statuses)
            self.assertTrue(result["limitations"])

    def test_reports_oversized_files_instead_of_silently_omitting_them(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "large.txt").write_text("oversized", encoding="utf-8")
            with patch("scripts.fsa_consumer_reference_resolver.MAX_FILE_BYTES", 1):
                result = resolve(root)
            self.assertEqual(result["oversized_files_excluded"], ["large.txt"])
            self.assertEqual(result["files_considered"], 0)

    def test_reports_symlinks_without_following_targets(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            root = base / "repo"
            root.mkdir()
            outside = base / "outside.txt"
            outside.write_text("import secret_module\n", encoding="utf-8")
            (root / "external-link.py").symlink_to(outside)
            (root / "broken-link.py").symlink_to(base / "missing.py")
            result = resolve(root)
            self.assertEqual(
                result["symlink_paths_excluded"],
                ["broken-link.py", "external-link.py"],
            )
            self.assertEqual(result["files_considered"], 0)
            self.assertEqual(result["resolved_edges"], [])


if __name__ == "__main__":
    unittest.main()
