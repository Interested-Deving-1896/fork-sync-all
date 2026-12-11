import copy
import unittest

from scripts.sogi123_resource_catalog import validate_catalogue


def valid_catalogue():
    return {
        "schema_version": 1,
        "catalogue_id": "sogi123-bc",
        "observed_at": "2026-12-11T00:00:00Z",
        "resources": [{
            "id": "sogi123.bc",
            "title": "British Columbia",
            "canonical_url": "https://www.sogieducation.org/our-work/where-we-support/british-columbia/",
            "publisher": "SOGI 123 / ARC Foundation",
            "resource_type": "educator_guidance",
            "audiences": ["educator", "family_caregiver"],
            "regions": ["British Columbia, Canada"],
            "languages": ["en"],
            "license_status": "unknown",
            "source_status": "transitioning",
            "last_checked": "2026-12-11T00:00:00Z",
            "provenance": [{
                "url": "https://www.sogieducation.org/an-update-on-sogi-123/",
                "observed_at": "2026-12-11T00:00:00Z",
                "evidence_type": "publisher_update",
            }],
        }],
    }


class Sogi123CatalogueTests(unittest.TestCase):
    def test_valid_metadata_is_accepted(self):
        self.assertEqual(validate_catalogue(valid_catalogue()), [])

    def test_unknown_license_is_not_promoted_or_rejected(self):
        data = valid_catalogue()
        data["resources"][0]["license_status"] = "unknown"
        self.assertEqual(validate_catalogue(data), [])

    def test_duplicate_resource_ids_are_rejected(self):
        data = valid_catalogue()
        data["resources"].append(copy.deepcopy(data["resources"][0]))
        self.assertTrue(any("duplicate resource identifier" in e for e in validate_catalogue(data)))

    def test_non_https_urls_are_rejected(self):
        data = valid_catalogue()
        data["resources"][0]["canonical_url"] = "http://example.org/resource"
        self.assertTrue(any("must be HTTPS" in e for e in validate_catalogue(data)))

    def test_person_level_sensitive_fields_are_rejected(self):
        data = valid_catalogue()
        data["resources"][0]["gender_identity"] = "example"
        self.assertTrue(any("sensitive data field is forbidden" in e for e in validate_catalogue(data)))

    def test_student_records_are_rejected(self):
        data = valid_catalogue()
        data["student_records"] = []
        self.assertTrue(any("sensitive data field is forbidden" in e for e in validate_catalogue(data)))

    def test_unknown_fields_are_rejected(self):
        data = valid_catalogue()
        data["resources"][0]["endorsement"] = "official"
        self.assertTrue(any("unknown fields" in e for e in validate_catalogue(data)))

    def test_unhashable_audience_value_is_rejected_without_crashing(self):
        data = valid_catalogue()
        data["resources"][0]["audiences"] = [{"unexpected": "object"}]
        errors = validate_catalogue(data)
        self.assertTrue(any(".audiences:" in e for e in errors))

    def test_unhashable_enum_values_are_rejected_without_crashing(self):
        data = valid_catalogue()
        data["resources"][0]["resource_type"] = {"unexpected": "object"}
        data["resources"][0]["license_status"] = ["unknown"]
        data["resources"][0]["source_status"] = {"active": True}
        data["resources"][0]["provenance"][0]["evidence_type"] = []
        errors = validate_catalogue(data)
        self.assertGreaterEqual(len(errors), 4)

    def test_boolean_schema_version_is_rejected(self):
        data = valid_catalogue()
        data["schema_version"] = True
        self.assertTrue(any("schema_version" in e for e in validate_catalogue(data)))

    def test_unknown_source_status_is_not_green(self):
        data = valid_catalogue()
        data["resources"][0]["source_status"] = "approved"
        self.assertTrue(any("unsupported state" in e for e in validate_catalogue(data)))


if __name__ == "__main__":
    unittest.main()
