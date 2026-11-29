import json
import unittest
from datetime import datetime, timezone

from parse_pr_gate_rate_limit import classify


def response(remaining=500, reset=1790000000):
    return json.dumps({"resources": {"core": {"remaining": remaining, "reset": reset}}})


class RateLimitClassificationTests(unittest.TestCase):
    def test_sufficient_quota(self):
        result = classify("200", 0, response(500), 400)
        self.assertEqual(result["reason"], "ok")
        self.assertEqual(result["healthy"], "true")
        self.assertEqual(result["quota_remaining"], "500")

    def test_low_quota_is_confirmed_quota(self):
        result = classify("200", 0, response(12), 400)
        self.assertEqual(result["reason"], "quota")
        self.assertEqual(result["healthy"], "false")

    def test_malformed_json_is_unknown(self):
        self.assertEqual(classify("200", 0, "{", 400)["reason"], "api_unavailable")

    def test_empty_body_is_unknown(self):
        self.assertEqual(classify("200", 0, "", 400)["reason"], "api_unavailable")

    def test_missing_fields_are_unknown(self):
        self.assertEqual(classify("200", 0, '{"resources":{}}', 400)["reason"], "api_unavailable")

    def test_boolean_is_not_an_integer_quota(self):
        self.assertEqual(classify("200", 0, response(True), 400)["reason"], "api_unavailable")

    def test_http_error_is_unknown(self):
        self.assertEqual(classify("403", 0, response(0), 400)["reason"], "api_unavailable")

    def test_transport_failure_is_unknown(self):
        self.assertEqual(classify("", 7, "", 400)["reason"], "api_unavailable")


if __name__ == "__main__":
    unittest.main()
