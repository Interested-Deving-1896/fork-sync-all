"""Unit tests for the read-only ShellCheck Engine."""
import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = Path(__file__).resolve().parents[1] / "engines/shellcheck/shellcheck_engine.py"
SPEC = importlib.util.spec_from_file_location("shellcheck_engine", MODULE_PATH)
assert SPEC and SPEC.loader
engine = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(engine)

class ShellCheckEngineTests(unittest.TestCase):
    def test_shell_shebang_detection_handles_env_and_exact_interpreters(self):
        self.assertTrue(engine.has_shell_shebang("#!/bin/sh"))
        self.assertTrue(engine.has_shell_shebang("#!/usr/bin/env bash"))
        self.assertTrue(engine.has_shell_shebang("#!/usr/bin/env -S bash -e"))
        self.assertTrue(engine.has_shell_shebang("#!/usr/bin/dash"))
        self.assertFalse(engine.has_shell_shebang("#!/usr/bin/notbash"))
        self.assertFalse(engine.has_shell_shebang("#!/usr/bin/python3"))
        self.assertFalse(engine.has_shell_shebang("#!"))

    def test_discovery_is_tracked_sorted_and_skips_symlinks(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            (root / "z.sh").write_text("#!/bin/sh\ntrue\n")
            (root / "a.bash").write_text("#!/usr/bin/env bash\ntrue\n")
            (root / "notes.txt").write_text("not a script\n")
            (root / "link.sh").symlink_to(root / "z.sh")
            subprocess.run(["git", "-C", str(root), "add", "z.sh", "a.bash", "notes.txt", "link.sh"], check=True)
            self.assertEqual(engine.discover_shell_files(root), ["a.bash", "z.sh"])

    def test_markdown_report_summarizes_findings(self):
        report = engine.markdown_report([{
            "file": "scripts/example.sh", "line": 7, "code": 2086,
            "level": "warning", "message": "Double quote to prevent globbing."
        }], 3)
        self.assertIn("Shell scripts scanned: **3**", report)
        self.assertIn("SC2086", report)
        self.assertIn("Double quote to prevent globbing.", report)

    def test_empty_scan_does_not_invoke_shellcheck(self):
        with patch.object(engine.subprocess, "run") as run:
            result = engine.run_shellcheck(Path("."), [], "shellcheck", "warning", None)
        self.assertEqual(result, ([], 0, ""))
        run.assert_not_called()

if __name__ == "__main__":
    unittest.main()
