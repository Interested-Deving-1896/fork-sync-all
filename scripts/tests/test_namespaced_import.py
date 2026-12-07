#!/usr/bin/env python3
import importlib.util
import pathlib
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "namespaced_import.py"
SPEC = importlib.util.spec_from_file_location("namespaced_import", SCRIPT)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class NamespacedImportTests(unittest.TestCase):
    def test_accepts_main_under_component_namespace(self):
        self.assertEqual(
            module.validate_branch("reactos-upstream/main", namespaced=True),
            "reactos-upstream/main",
        )

    def test_rejects_unnamespaced_target(self):
        with self.assertRaises(ValueError):
            module.validate_branch("main", namespaced=True)

    def test_rejects_invalid_source_transport_and_credentials(self):
        with self.assertRaises(ValueError):
            module.validate_source_url("git://github.com/org/repo")
        with self.assertRaises(ValueError):
            module.validate_source_url("https://user:secret@github.com/org/repo")

    def test_rejects_mirror_and_ongoing_sync_options(self):
        with self.assertRaisesRegex(ValueError, "OSP/OOC"):
            module.validate_mode_options("true", "false")
        with self.assertRaisesRegex(ValueError, "ongoing sync"):
            module.validate_mode_options("false", "true")
        module.validate_mode_options("false", "false")

    def test_push_is_one_branch_refspec_without_tags_or_force(self):
        args = module.build_push_args(
            "https://github.com/Interested-Deving-1896/ntlinux.git",
            "refs/heads/reactos-upstream/main",
        )
        self.assertEqual(
            args,
            [
                "push", "--no-follow-tags",
                "https://github.com/Interested-Deving-1896/ntlinux.git",
                "HEAD:refs/heads/reactos-upstream/main",
            ],
        )
        self.assertNotIn("--mirror", args)
        self.assertNotIn("--force", args)
        self.assertNotIn("--tags", args)

    def test_source_url_normalization(self):
        self.assertEqual(
            module.validate_source_url("https://github.com/Interested-Deving-1896/reactos.git"),
            "https://github.com/Interested-Deving-1896/reactos",
        )

    def test_existing_target_ref_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "already exists"):
            module.assert_target_ref_absent(
                {"refs/heads/main": "a" * 40, "refs/heads/reactos-upstream/main": "b" * 40},
                "refs/heads/reactos-upstream/main",
            )

    def test_ref_snapshot_parser(self):
        self.assertEqual(
            module.parse_refs("a" * 40 + "\trefs/heads/main\n" + "b" * 40 + "\trefs/tags/v1\n"),
            {"refs/heads/main": "a" * 40, "refs/tags/v1": "b" * 40},
        )

    def test_all_preexisting_refs_and_tags_must_remain_identical(self):
        before = {"refs/heads/main": "a" * 40, "refs/tags/v1": "b" * 40}
        after = {**before, "refs/heads/reactos-upstream/main": "c" * 40}
        module.assert_refs_preserved(
            before, after, "refs/heads/reactos-upstream/main", "c" * 40
        )
        with self.assertRaisesRegex(RuntimeError, "changed or disappeared"):
            module.assert_refs_preserved(
                before,
                {"refs/heads/main": "d" * 40, "refs/heads/reactos-upstream/main": "c" * 40},
                "refs/heads/reactos-upstream/main",
                "c" * 40,
            )

    def test_unexpected_ref_creation_fails(self):
        before = {"refs/heads/main": "a" * 40}
        after = {
            **before,
            "refs/heads/reactos-upstream/main": "c" * 40,
            "refs/heads/unexpected": "d" * 40,
        }
        with self.assertRaisesRegex(RuntimeError, "ref set changed"):
            module.assert_refs_preserved(
                before, after, "refs/heads/reactos-upstream/main", "c" * 40
            )


if __name__ == "__main__":
    unittest.main()
