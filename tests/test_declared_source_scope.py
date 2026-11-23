import json
import tempfile
import unittest
from pathlib import Path

import yaml
import importlib.util

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build-declared-source-scope.py"
SPEC = importlib.util.spec_from_file_location("declared_source_scope", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
build_scope = MODULE.build_scope


class DeclaredSourceScopeTests(unittest.TestCase):
    def make_root(self, root: Path) -> None:
        (root / "config").mkdir()
        (root / "registered-imports.json").write_text(json.dumps([
            {"source_url": "https://github.com/acme/lib.git", "target_name": "lib", "platform": "github"},
            {"source_url": "https://gitlab.com/group/tool.git", "target_name": "tool", "platform": "gitlab"},
        ]))
        (root / "config/template-consumers.yml").write_text(yaml.safe_dump({
            "consumers": [{"name": "consumer"}, {"name": "other-org/consumer"}]
        }))
        (root / "config/live-chain-manifest.json").write_text(json.dumps({
            "source": {"namespace": "source-org"},
            "mirrors": [{"platform": "github", "namespace": "mirror-org"}],
            "projects": [{"name": "consumer", "readme_policy": "managed"}],
        }))
        (root / ".gitmodules").write_text(
            '[submodule "lib"]\n\tpath = vendor/lib\n\turl = https://github.com/acme/lib.git\n'
        )
        (root / "config/subtree-manifest.yml").write_text(
            "subtrees:\n  - name: docs\n    remote: https://github.com/acme/docs.git\n    prefix: vendor/docs\n"
        )
        (root / "config/gitlab-mirror-sources.yml").write_text("sources: []\n")
        (root / "config/gitlab-subgroups.yml").write_text("subgroups:\n  ops:\n    path: openos-project/ops\n    repos: [lib]\n")
        (root / "config/gitlab-subgroups-ooc.yml").write_text("subgroups: {}\n")
        (root / "config/shell-tools-registry.yml").write_text(
            "tools:\n  - repo: helper\n    upstream: https://github.com/acme/helper\n"
        )

    def test_unions_sources_and_preserves_multiple_declarations(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.make_root(root)
            report = build_scope(root)
        repos = {(x["platform"], x["repository"]): x for x in report["repositories"]}
        lib = repos[("github", "acme/lib")]
        self.assertEqual(
            {d["registry"] for d in lib["declarations"]},
            {"registered-imports.json", ".gitmodules"},
        )
        self.assertIn(("github", "Interested-Deving-1896/lib"), repos)
        self.assertIn(("gitlab", "group/tool"), repos)
        self.assertIn(("github", "source-org/consumer"), repos)
        self.assertIn(("github", "mirror-org/consumer"), repos)
        self.assertIn(("github", "acme/docs"), repos)
        self.assertIn(("github", "acme/helper"), repos)
        self.assertIn(("gitlab", "openos-project/ops/lib"), repos)
        self.assertTrue(report["read_only"])
        self.assertFalse(report["network_access"])

    def test_scope_is_deterministic(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.make_root(root)
            first = build_scope(root)
            second = build_scope(root)
        self.assertEqual(first, second)

    def test_missing_inputs_are_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            report = build_scope(Path(directory))
        self.assertEqual(report["repository_count"], 0)
        self.assertTrue(report["missing_inputs"])


if __name__ == "__main__":
    unittest.main()
