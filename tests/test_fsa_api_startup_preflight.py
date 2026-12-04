"""Subprocess preflight tests for FSA route merging and CGI deployment.

These tests execute the embedded route-merger Python and the real CGI deployer
against temporary fixtures. They never start an HTTP server or touch system CGI paths.
"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
SERVER = REPO / "fsa-api/server/fsa-start.sh"
DEPLOYER = REPO / "fsa-api/uaa/server/deploy-cgi.sh"


def embedded_route_merger():
    source = SERVER.read_text(encoding="utf-8")
    marker = "python3 - "
    start = source.index(marker, source.index("# ── Merge route manifests"))
    heredoc = source.index("<< 'PYEOF'\n", start) + len("<< 'PYEOF'\n")
    end = source.index("\nPYEOF", heredoc)
    return source[heredoc:end]


class FsaStartupPreflightTests(unittest.TestCase):
    def fixture(self, root, consumer_text=None):
        api = root / "fsa-api"
        (api / "uaa/config").mkdir(parents=True)
        (api / "config").mkdir(parents=True)
        (api / "uaa/config/routes.yml").write_text(
            "routes:\n  - path: /health\n    script: config/health.sh\n",
            encoding="utf-8",
        )
        (api / "config/fsa-routes.yml").write_text(
            "routes:\n  - path: /status\n    script: status.sh\n",
            encoding="utf-8",
        )
        (api / "config/fsa-toggles.yml").write_text("toggles: {}\n", encoding="utf-8")
        (api / "uaa/config/health.sh").write_text("#!/bin/sh\n", encoding="utf-8")
        (api / "status.sh").write_text("#!/bin/sh\n", encoding="utf-8")
        consumer = api / "config/fsa-consumer.yml"
        if consumer_text is not None:
            consumer.write_text(consumer_text, encoding="utf-8")
        return api

    def run_merger(self, root, api):
        output = root / "merged.yml"
        completed = subprocess.run(
            [
                os.environ.get("PYTHON", "python3"), "-",
                str(api / "uaa/config/routes.yml"),
                str(api / "config/fsa-routes.yml"),
                str(api / "config/fsa-toggles.yml"),
                str(api / "config/fsa-consumer.yml"),
                str(output), str(api),
            ],
            input=embedded_route_merger(),
            text=True,
            capture_output=True,
            check=False,
        )
        return completed, output

    def test_valid_manifests_merge_and_normalize_uaa_script_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = self.fixture(root)
            completed, output = self.run_merger(root, api)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            merged = output.read_text(encoding="utf-8")
            self.assertIn("script: uaa/config/health.sh", merged)
            self.assertIn("script: status.sh", merged)

    def test_enabled_consumer_without_routes_file_fails_before_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = self.fixture(
                root,
                "consumer:\n  enabled: true\n  serve_alongside_fsa: true\n",
            )
            completed, output = self.run_merger(root, api)
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("requires a non-empty routes_file", completed.stderr)
            self.assertFalse(output.exists())

    def test_enabled_consumer_with_missing_routes_file_fails_before_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = self.fixture(
                root,
                "consumer:\n  enabled: true\n  serve_alongside_fsa: true\n"
                "  routes_file: fsa-api/consumer/routes.yml\n",
            )
            completed, output = self.run_merger(root, api)
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("consumer routes file not found", completed.stderr)
            self.assertFalse(output.exists())

    def test_non_mapping_route_entry_fails_before_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = self.fixture(root)
            (api / "config/fsa-routes.yml").write_text("routes:\n  - broken\n", encoding="utf-8")
            completed, output = self.run_merger(root, api)
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("must be a YAML mapping", completed.stderr)
            self.assertFalse(output.exists())


class CgiDeployerPreflightTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.script_root = self.root / "scripts"
        self.script_root.mkdir()
        self.script = self.script_root / "health.sh"
        self.script.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        self.script.chmod(0o640)
        self.cgi_dir = self.root / "cgi-bin"
        self.routes = self.root / "routes.yml"

    def tearDown(self):
        self.tmp.cleanup()

    def run_deployer(self, routes):
        self.routes.write_text(routes, encoding="utf-8")
        return subprocess.run(
            ["bash", str(DEPLOYER), str(self.cgi_dir), str(self.routes), str(self.script_root)],
            text=True, capture_output=True, check=False,
        )

    def test_duplicate_cgi_names_fail_without_directory_or_mode_mutation(self):
        completed = self.run_deployer(
            "routes:\n  - path: /one\n    script: health.sh\n"
            "  - path: /two\n    script: health.sh\n"
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("cgi_name collision", completed.stderr)
        self.assertFalse(self.cgi_dir.exists())
        self.assertEqual(self.script.stat().st_mode & 0o777, 0o640)

    def test_empty_route_list_fails_without_directory_creation(self):
        completed = self.run_deployer("routes: []\n")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("empty routes list", completed.stderr)
        self.assertFalse(self.cgi_dir.exists())

    def test_absolute_script_path_fails_without_directory_or_mode_mutation(self):
        completed = self.run_deployer(
            f"routes:\n  - path: /health\n    script: {self.script}\n"
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("must be relative", completed.stderr)
        self.assertFalse(self.cgi_dir.exists())
        self.assertEqual(self.script.stat().st_mode & 0o777, 0o640)


if __name__ == "__main__":
    unittest.main()
