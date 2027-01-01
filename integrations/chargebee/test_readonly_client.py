import base64
import json
import unittest
import urllib.parse

from readonly_client import (
    ChargebeeAPIError,
    ChargebeeRateLimited,
    ChargebeeReadOnlyClient,
    ChargebeeTransportError,
    HTTPResponse,
)


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, url, headers, timeout):
        self.calls.append((method, url, headers, timeout))
        return self.responses.pop(0)


def response(payload, status=200):
    return HTTPResponse(status, {}, json.dumps(payload).encode("utf-8"))


class ChargebeeReadOnlyClientTests(unittest.TestCase):
    def client(self, transport, **kwargs):
        return ChargebeeReadOnlyClient(
            site_name="sample-test",
            api_key="test-key-not-real",
            base_url="https://sample-test.chargebee.com/api/v2",
            transport=transport,
            **kwargs,
        )

    def test_list_all_follows_next_offset_until_complete(self):
        transport = FakeTransport([
            response({"list": [{"customer": {"id": "c1"}}], "next_offset": "cursor-2"}),
            response({"list": [{"customer": {"id": "c2"}}], "next_offset": None}),
        ])
        result = self.client(transport).list_all("customers")
        self.assertEqual([row["customer"]["id"] for row in result], ["c1", "c2"])
        self.assertEqual(len(transport.calls), 2)
        self.assertEqual(transport.calls[0][0], "GET")
        self.assertEqual(urllib.parse.parse_qs(urllib.parse.urlsplit(transport.calls[1][1]).query)["offset"], ["cursor-2"])

    def test_basic_auth_header_is_correct_and_key_is_not_in_repr(self):
        transport = FakeTransport([response({"customer": {"id": "c1"}})])
        client = self.client(transport)
        client.retrieve("customers", "c1")
        expected = "Basic " + base64.b64encode(b"test-key-not-real:").decode("ascii")
        self.assertEqual(transport.calls[0][2]["Authorization"], expected)
        self.assertNotIn("test-key-not-real", repr(client))

    def test_retrieve_returns_only_expected_envelope(self):
        transport = FakeTransport([response({"customer": {"id": "c1"}})])
        self.assertEqual(self.client(transport).retrieve("customers", "c1"), {"id": "c1"})

    def test_repeated_cursor_fails_closed(self):
        transport = FakeTransport([
            response({"list": [], "next_offset": "same"}),
            response({"list": [], "next_offset": "same"}),
        ])
        with self.assertRaises(ChargebeeTransportError):
            self.client(transport).list_all("customers")

    def test_page_bound_fails_closed(self):
        transport = FakeTransport([
            response({"list": [], "next_offset": "next"}),
        ])
        with self.assertRaises(ChargebeeTransportError):
            self.client(transport, max_pages=1).list_all("customers")

    def test_rate_limit_is_distinct(self):
        with self.assertRaises(ChargebeeRateLimited):
            self.client(FakeTransport([response({}, status=429)])).list_all("customers")

    def test_non_success_http_is_rejected(self):
        with self.assertRaises(ChargebeeAPIError):
            self.client(FakeTransport([response({}, status=403)])).list_all("customers")

    def test_arbitrary_host_and_http_are_rejected(self):
        for url in ("http://sample-test.chargebee.com/api/v2", "https://attacker.example/api/v2", "https://sample-test.chargebee.com.evil.test/api/v2"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                ChargebeeReadOnlyClient(site_name="sample-test", api_key="x", base_url=url, transport=FakeTransport([]))

    def test_only_get_transport_is_permitted(self):
        transport = FakeTransport([response({"list": [], "next_offset": None})])
        self.client(transport).list_all("customers")
        self.assertTrue(all(call[0] == "GET" for call in transport.calls))


if __name__ == "__main__":
    unittest.main()
