"""Offline tests for the provider-neutral Linktree profile engine."""
import json
from pathlib import Path
import tempfile
import unittest

from scripts.linktree_engine import render_profile, validate_profile

ROOT = Path(__file__).resolve().parents[1]

class LinktreeEngineTests(unittest.TestCase):
    def setUp(self):
        self.profile = json.loads((ROOT / "examples" / "linktree-profile.example.json").read_text(encoding="utf-8"))

    def test_example_profile_is_valid(self):
        self.assertEqual(validate_profile(self.profile), [])

    def test_rejects_unsafe_link_scheme(self):
        self.profile["links"][0]["url"] = "javascript:alert(1)"
        self.assertTrue(any("absolute HTTP(S)" in error for error in validate_profile(self.profile)))

    def test_rejects_embedded_credentials(self):
        self.profile["links"][0]["url"] = "https://user:pass@example.com/"
        self.assertTrue(any("absolute HTTP(S)" in error for error in validate_profile(self.profile)))

    def test_rejects_duplicate_ids(self):
        self.profile["links"].append(dict(self.profile["links"][0]))
        self.assertTrue(any("must be unique" in error for error in validate_profile(self.profile)))

    def test_rejects_invalid_theme_color(self):
        self.profile["theme"]["accent"] = "red"
        self.assertTrue(any("theme.accent" in error for error in validate_profile(self.profile)))

    def test_renderer_escapes_user_content_and_emits_accessible_links(self):
        self.profile["name"] = "<script>alert(1)</script>"
        self.profile["links"][0]["label"] = "A & B"
        page, css = render_profile(self.profile)
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn('rel="noopener noreferrer"', page)
        self.assertIn('aria-label="Profile links"', page)
        self.assertIn("prefers-reduced-motion", css)

    def test_render_command_outputs_two_static_files(self):
        from scripts.linktree_engine import main
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "profile.json"
            output = Path(directory) / "site"
            source.write_text(json.dumps(self.profile), encoding="utf-8")
            self.assertEqual(main(["render", str(source), "--output", str(output)]), 0)
            self.assertTrue((output / "index.html").is_file())
            self.assertTrue((output / "style.css").is_file())

if __name__ == "__main__":
    unittest.main()
