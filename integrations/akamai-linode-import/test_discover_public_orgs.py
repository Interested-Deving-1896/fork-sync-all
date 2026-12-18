import io
import json
import unittest
from unittest.mock import patch

from discover_public_orgs import InventoryError, build_inventory, inventory_organization


class FakeResponse:
    def __init__(self, payload, link=""):
        self.payload = json.dumps(payload).encode()
        self.headers = {"Link": link}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.payload


def repo(name, org="linode"):
    return {
        "full_name": f"{org}/{name}",
        "name": name,
        "description": None,
        "html_url": f"https://github.com/{org}/{name}",
        "default_branch": "main",
        "visibility": "public",
        "private": False,
        "archived": False,
        "fork": False,
        "size": 10,
        "updated_at": "2026-12-01T00:00:00Z",
        "license": {"spdx_id": "MIT"},
        "topics": ["zeta", "alpha"],
    }


class DiscoveryTests(unittest.TestCase):
    def test_paginates_until_link_header_has_no_next(self):
        pages = [
            FakeResponse([repo("second")], '<https://api.github.com/orgs/linode/repos?type=public&per_page=100&page=2>; rel="next"'),
            FakeResponse([repo("first")]),
        ]
        calls = []

        def opener(request, timeout):
            calls.append(request.full_url)
            return pages.pop(0)

        records = inventory_organization("linode", opener=opener)
        self.assertEqual([r["full_name"] for r in records], ["linode/first", "linode/second"])
        self.assertEqual(len(calls), 2)

    def test_rejects_non_public_record(self):
        response = FakeResponse([{**repo("private"), "private": True}])
        with self.assertRaises(InventoryError):
            inventory_organization("linode", opener=lambda *a, **k: response)

    def test_rejects_wrong_organization_identity(self):
        response = FakeResponse([repo("foreign", org="other-org")])
        with self.assertRaises(InventoryError):
            inventory_organization("linode", opener=lambda *a, **k: response)

    def test_rejects_malformed_license_metadata(self):
        response = FakeResponse([{**repo("bad-license"), "license": "MIT"}])
        with self.assertRaises(InventoryError):
            inventory_organization("linode", opener=lambda *a, **k: response)

    def test_rejects_invalid_size_metadata(self):
        for size in (True, -1, 1.5, "10"):
            response = FakeResponse([{**repo("bad-size"), "size": size}])
            with self.assertRaises(InventoryError):
                inventory_organization("linode", opener=lambda *a, **k: response)

    def test_rejects_malformed_topics_metadata(self):
        response = FakeResponse([{**repo("bad-topics"), "topics": ["valid", 7]}])
        with self.assertRaises(InventoryError):
            inventory_organization("linode", opener=lambda *a, **k: response)

    def test_rejects_pagination_outside_github_api(self):
        response = FakeResponse([repo("one")], '<https://attacker.invalid/page>; rel="next"')
        with self.assertRaises(InventoryError):
            inventory_organization("linode", opener=lambda *a, **k: response)

    def test_rejects_pagination_path_with_extra_suffix(self):
        response = FakeResponse([repo("one")], '<https://api.github.com/orgs/linode/repos-extra?page=2>; rel="next"')
        with self.assertRaises(InventoryError):
            inventory_organization("linode", opener=lambda *a, **k: response)

    def test_rejects_pagination_loop(self):
        next_url = 'https://api.github.com/orgs/linode/repos?type=public&per_page=100&page=1&sort=full_name&direction=asc'
        response = FakeResponse([repo("one")], f'<{next_url}>; rel="next"')
        with self.assertRaises(InventoryError):
            inventory_organization("linode", opener=lambda *a, **k: response)

    def test_inventory_records_scope_and_limitations(self):
        responses = [FakeResponse([repo("one")])]
        result = build_inventory(["linode"], opener=lambda *a, **k: responses.pop(0))
        self.assertEqual(result["total_repositories"], 1)
        self.assertTrue(result["read_only"])
        self.assertIn("does not verify source commit SHAs", result["limitations"][1])

    def test_rejects_out_of_scope_organization(self):
        with self.assertRaises(InventoryError):
            inventory_organization("example", opener=lambda *a, **k: None)


if __name__ == "__main__":
    unittest.main()
