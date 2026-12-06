import hashlib
import json
import pathlib
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "fsa-api" / "schema" / "agnostic-contract-lifecycle.schema.json"
EXPECTED_UAAPI_GIT_BLOB_SHA = "9f60af4610d93f907bf76d7c6c1cde94201766b8"


class FSAContractLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = SCHEMA.read_bytes()
        cls.schema = json.loads(cls.raw)

    def test_vendored_schema_matches_pinned_uaapi_blob(self):
        header = f"blob {len(self.raw)}\\0".encode("ascii")
        actual = hashlib.sha1(header + self.raw).hexdigest()
        self.assertEqual(actual, EXPECTED_UAAPI_GIT_BLOB_SHA)

    def test_schema_declares_four_lifecycle_records(self):
        kinds = {entry["$ref"].rsplit("/", 1)[-1] for entry in self.schema["oneOf"]}
        self.assertEqual(kinds, {"contract", "contracting", "contracted", "contractor"})

    def test_no_record_claims_platform_authorization(self):
        self.assertIn("does not grant platform authorization", self.schema["description"])


if __name__ == "__main__":
    unittest.main()
