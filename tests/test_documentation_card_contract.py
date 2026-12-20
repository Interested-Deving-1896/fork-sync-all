import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validate_documentation_card import validate


FIXTURE = Path(__file__).parent / "fixtures" / "documentation-card-v1.json"


class DocumentationCardContractTests(unittest.TestCase):
    def setUp(self):
        self.card = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_fixture_is_valid(self):
        validate(self.card)

    def test_rejects_private_or_published_card(self):
        self.card["policy"]["publication_enabled"] = True
        with self.assertRaisesRegex(ValueError, "preview-only"):
            validate(self.card)

    def test_rejects_sensitive_fact_key(self):
        self.card["facts"][0]["key"] = "maintainer_email"
        with self.assertRaisesRegex(ValueError, "prohibited"):
            validate(self.card)

    def test_rejects_unknown_fields(self):
        self.card["unexpected"] = "ignored?"
        with self.assertRaisesRegex(ValueError, "exactly"):
            validate(self.card)

    def test_rejects_unpinned_provenance(self):
        self.card["facts"][0]["source_revision"] = "main"
        with self.assertRaisesRegex(ValueError, "full lowercase commit SHA"):
            validate(self.card)


if __name__ == "__main__":
    unittest.main()
