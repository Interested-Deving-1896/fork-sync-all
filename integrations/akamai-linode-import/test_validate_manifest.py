import copy
import unittest

from validate_manifest import validate


def valid_manifest():
    return {
        "schema_version": "1.0.0",
        "scope": {
            "source_organizations": ["akamai-developers", "linode"],
            "destination_owner": "Interested-Deving-1896",
            "purpose": "Test-only offline inventory."
        },
        "repositories": [{
            "source_platform": "github",
            "source_owner": "linode",
            "source_repo": "example-sdk",
            "source_default_branch": "main",
            "source_commit_sha": "a" * 40,
            "source_visibility": "public",
            "archived": False,
            "fork": False,
            "license_spdx": "BSD-3-Clause",
            "license_evidence_url": "https://github.com/linode/example-sdk/blob/main/LICENSE",
            "provenance_url": "https://github.com/linode/example-sdk",
            "source_size_kb": 123456,
            "lfs_present": False,
            "submodules_present": False,
            "include_branches": False,
            "include_tags": True,
            "destination_owner": "Interested-Deving-1896",
            "destination_repo": "example-sdk",
            "collision_check": "clear",
            "allowlist_status": "approved"
        }]
    }


class ManifestValidationTests(unittest.TestCase):
    def test_accepts_fully_reviewed_candidate(self):
        self.assertEqual(validate(valid_manifest()), [])

    def test_rejects_empty_manifest(self):
        data = valid_manifest()
        data["repositories"] = []
        self.assertTrue(any("empty" in error for error in validate(data)))

    def test_rejects_mutable_or_short_source_revision(self):
        data = valid_manifest()
        data["repositories"][0]["source_commit_sha"] = "main"
        self.assertTrue(any("full 40-character" in error for error in validate(data)))

    def test_rejects_non_https_or_credential_bearing_evidence_url(self):
        for url in ("http://example.com/license", "https://user:secret@example.com/license"):
            data = valid_manifest()
            data["repositories"][0]["license_evidence_url"] = url
            self.assertTrue(any("HTTPS URL" in error for error in validate(data)))

    def test_rejects_unapproved_allowlist_and_collision(self):
        data = valid_manifest()
        data["repositories"][0]["allowlist_status"] = "not_reviewed"
        data["repositories"][0]["collision_check"] = "not_checked"
        errors = validate(data)
        self.assertTrue(any("allowlist" in error for error in errors))
        self.assertTrue(any("collision" in error for error in errors))

    def test_rejects_archived_and_non_public_candidates(self):
        data = valid_manifest()
        data["repositories"][0]["archived"] = True
        data["repositories"][0]["source_visibility"] = "private"
        errors = validate(data)
        self.assertTrue(any("archived" in error for error in errors))
        self.assertTrue(any("not confirmed public" in error for error in errors))

    def test_rejects_duplicate_sources_and_destinations(self):
        data = valid_manifest()
        duplicate = copy.deepcopy(data["repositories"][0])
        data["repositories"].append(duplicate)
        errors = validate(data)
        self.assertTrue(any("duplicates a source" in error for error in errors))
        self.assertTrue(any("duplicates a destination" in error for error in errors))

    def test_rejects_boolean_or_negative_repository_size(self):
        for size in (True, -1, 1.5, "123"):
            data = valid_manifest()
            data["repositories"][0]["source_size_kb"] = size
            self.assertTrue(any("source_size_kb" in error for error in validate(data)))

    def test_rejects_unknown_fields(self):
        data = valid_manifest()
        data["repositories"][0]["run_command"] = "curl example.invalid"
        self.assertTrue(any("unexpected keys" in error for error in validate(data)))


if __name__ == "__main__":
    unittest.main()
