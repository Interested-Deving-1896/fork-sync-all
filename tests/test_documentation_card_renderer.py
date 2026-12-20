import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validate_documentation_card import validate
from render_documentation_card import END, START, render_card, render_readme_preview

FIXTURE = Path(__file__).parent / "fixtures" / "documentation-card-v1.json"


class DocumentationCardRendererTests(unittest.TestCase):
    def setUp(self):
        self.card = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_fixture_is_valid(self):
        validate(self.card)

    def test_renders_deterministic_markdown(self):
        first = render_card(self.card)
        self.assertEqual(first, render_card(self.card))
        self.assertIn("| documentation\\_contract |", first)
        self.assertIn("preview, not published", first)

    def test_escapes_markdown_injection(self):
        self.card["facts"][0]["value"] = "[link](javascript:alert(1))"
        rendered = render_card(self.card)
        self.assertNotIn("[link]", rendered)
        self.assertIn("\\\\[link\\\\]", rendered)

    def test_rejects_non_markdown_renderer(self):
        self.card["presentation"]["format"] = "svg"
        with self.assertRaisesRegex(ValueError, "Markdown cards only"):
            render_card(self.card)

    def test_replaces_only_managed_readme_region(self):
        template = f"# Human intro\\n\\n{START}\\nold generated block\\n{END}\\n\\n# Human ending\\n"
        result = render_readme_preview(template, render_card(self.card))
        self.assertTrue(result.startswith("# Human intro"))
        self.assertTrue(result.endswith("# Human ending\\n"))
        self.assertNotIn("old generated block", result)
        self.assertEqual(result.count(START), 1)
        self.assertEqual(result.count(END), 1)

    def test_rejects_missing_or_reversed_readme_markers(self):
        with self.assertRaisesRegex(ValueError, "exactly one"):
            render_readme_preview("# README", "card")
        with self.assertRaisesRegex(ValueError, "out of order"):
            render_readme_preview(f"{END}\\n{START}", "card")


if __name__ == "__main__":
    unittest.main()
