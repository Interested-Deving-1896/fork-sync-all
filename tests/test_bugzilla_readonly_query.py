import importlib.util
import json
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "bugzilla-readonly-query.py"
SPEC = importlib.util.spec_from_file_location("bugzilla_readonly_query", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class BugzillaReadOnlyQueryTests(unittest.TestCase):
    def setUp(self):
        self.source = MODULE.load_source("kde-bugzilla")

    def test_source_is_public_read_only_and_https(self):
        self.assertEqual(self.source["base_url"], "https://bugs.kde.org")
        self.assertFalse(self.source["mutations_enabled"])
        self.assertEqual(self.source["access"], "public_read_only")

    def test_build_url_requires_bounded_product_scope(self):
        with self.assertRaises(ValueError):
            MODULE.build_url(self.source, "", None, [], 25, 0)
        url = MODULE.build_url(self.source, "KDE neon", "Plasma", ["NEW"], 10, 0)
        self.assertIn("/rest/bug?", url)
        self.assertIn("product=KDE+neon", url)
        self.assertIn("component=Plasma", url)

    def test_rejects_unbounded_limit_and_invalid_status(self):
        with self.assertRaises(ValueError):
            MODULE.build_url(self.source, "KDE", None, [], 51, 0)
        with self.assertRaises(ValueError):
            MODULE.build_url(self.source, "KDE", None, ["INVALID"], 10, 0)

    def test_normalizes_fixture_and_drops_unapproved_fields(self):
        fixture = {"bugs": [{
            "id": 123, "summary": "Example issue", "status": "NEW",
            "product": "KDE", "component": "Plasma", "api_key": "must-not-escape"
        }]}
        response = MagicMock()
        response.status = 200
        response.read.return_value = json.dumps(fixture).encode()
        response.__enter__.return_value = response
        response.__exit__.return_value = False
        with patch.object(MODULE.urllib.request, "build_opener") as opener:
            opener.return_value.open.return_value = response
            url = MODULE.build_url(self.source, "KDE", None, [], 10, 0)
            result = MODULE.query(self.source, url)
        self.assertEqual(result["count"], 1)
        self.assertTrue(result["read_only"])
        self.assertNotIn("api_key", result["bugs"][0])

    def test_rejects_off_host_url(self):
        with self.assertRaises(ValueError):
            MODULE.query(self.source, "https://example.org/rest/bug?product=KDE")

    def test_redirects_are_disabled(self):
        handler = MODULE.NoRedirect()
        request = MODULE.urllib.request.Request("https://bugs.kde.org/rest/bug")
        with self.assertRaises(MODULE.urllib.error.HTTPError):
            handler.redirect_request(request, None, 302, "Found", {}, "https://example.org")


if __name__ == "__main__":
    unittest.main()
