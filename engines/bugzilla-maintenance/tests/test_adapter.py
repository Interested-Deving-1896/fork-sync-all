import json
import os
import urllib.error
import unittest
from unittest.mock import patch

from adapter import BugzillaError, BugzillaReadOnlyClient


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload
        self.closed = False

    def read(self):
        return self.payload

    def close(self):
        self.closed = True


class FakeOpener:
    def __init__(self, payload=b'{"bugs": []}'):
        self.payload = payload
        self.requests = []
        self.timeout = None

    def open(self, request, timeout):
        self.requests.append(request)
        self.timeout = timeout
        return FakeResponse(self.payload)


class AdapterTests(unittest.TestCase):
    def make_client(self, opener=None, url="https://bugs.example.org"):
        return BugzillaReadOnlyClient(url, {"bugs.example.org"}, opener=opener)

    def test_rejects_non_https_and_unlisted_hosts(self):
        with self.assertRaises(ValueError):
            self.make_client(url="http://bugs.example.org")
        with self.assertRaises(ValueError):
            BugzillaReadOnlyClient("https://evil.example", {"bugs.example.org"})

    def test_rejects_credentials_in_url_and_nonstandard_ports(self):
        with self.assertRaises(ValueError):
            self.make_client(url="https://user:pass@bugs.example.org")
        with self.assertRaises(ValueError):
            self.make_client(url="https://bugs.example.org:8443")

    def test_search_is_get_only_and_uses_allowlisted_host(self):
        opener = FakeOpener()
        client = self.make_client(opener)
        self.assertEqual(client.search_bugs({"status": "NEW"})["bugs"], [])
        request = opener.requests[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertEqual(request.full_url.split("?")[0], "https://bugs.example.org/rest/bug")
        self.assertIn("status=NEW", request.full_url)

    def test_api_key_is_header_only_and_not_in_url(self):
        opener = FakeOpener()
        with patch.dict(os.environ, {"BUGZILLA_API_KEY": "do-not-leak"}):
            self.make_client(opener).get_bug(42)
        request = opener.requests[0]
        self.assertEqual(request.get_header("X-bugzilla-api-key"), "do-not-leak")
        self.assertNotIn("do-not-leak", request.full_url)

    def test_bug_id_validation(self):
        client = self.make_client(FakeOpener())
        for value in (0, -1, True, "42"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                client.get_bug(value)

    def test_history_and_comments_use_read_only_get_endpoints(self):
        opener = FakeOpener()
        client = self.make_client(opener)
        client.get_history(7)
        client.get_comments(7)
        self.assertEqual([request.get_method() for request in opener.requests], ["GET", "GET"])
        self.assertTrue(opener.requests[0].full_url.endswith("/rest/bug/7/history"))
        self.assertTrue(opener.requests[1].full_url.endswith("/rest/bug/7/comment"))

    def test_redirect_is_reported_without_following_or_leaking_location(self):
        opener = FakeOpener()
        def redirect(*args, **kwargs):
            raise urllib.error.HTTPError("https://bugs.example.org", 302, "Found",
                                         {"Location": "https://attacker.example/secret"}, None)
        opener.open = redirect
        with self.assertRaisesRegex(BugzillaError, "HTTP 302") as caught:
            self.make_client(opener).search_bugs()
        self.assertNotIn("attacker", str(caught.exception))

    def test_http_error_body_is_not_exposed(self):
        opener = FakeOpener()
        def fail(*args, **kwargs):
            raise urllib.error.HTTPError("https://bugs.example.org", 403, "Forbidden", {},
                                         None)
        opener.open = fail
        with self.assertRaisesRegex(BugzillaError, "HTTP 403"):
            self.make_client(opener).search_bugs()

    def test_invalid_json_is_rejected(self):
        with self.assertRaisesRegex(BugzillaError, "invalid JSON"):
            self.make_client(FakeOpener(b"not-json")).search_bugs()

    def test_api_error_is_sanitized(self):
        client = self.make_client(FakeOpener(json.dumps(
            {"error": True, "code": 123, "message": "private detail"}).encode()))
        with self.assertRaisesRegex(BugzillaError, "123") as caught:
            client.search_bugs()
        self.assertNotIn("private detail", str(caught.exception))

    def test_timeout_bounds(self):
        with self.assertRaises(ValueError):
            BugzillaReadOnlyClient("https://bugs.example.org", {"bugs.example.org"},
                                   timeout=0)


if __name__ == "__main__":
    unittest.main()
