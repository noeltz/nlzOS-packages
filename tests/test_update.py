
import sys
import unittest
import xml.etree.ElementTree as ET

from pathlib import Path
from unittest.mock import patch
from update import resolve_revision


sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[1]
        / "scripts"
    ),
)

from update import (
    version_key,
    parse_tag,
    replace_field,
    update_service,
    make_changelog,
)


class VersionTests(unittest.TestCase):

    def test_numeric_comparison(self):
        self.assertGreater(
            version_key("1.2.10"),
            version_key("1.2.9"),
        )

    def test_major_version(self):
        self.assertGreater(
            version_key("2.0.0"),
            version_key("1.99.99"),
        )

    def test_equal_versions(self):
        self.assertEqual(
            version_key("1.2"),
            version_key("1.2.0"),
        )

    def test_tag_prefix(self):
        self.assertEqual(
            parse_tag("v0.2.5"),
            "0.2.5",
        )

    def test_numeric_tag(self):
        self.assertEqual(
            parse_tag("0.2.5"),
            "0.2.5",
        )

    def test_prerelease_rejected(self):
        self.assertIsNone(
            parse_tag("v1.0.0-rc1")
        )

    def test_nightly_rejected(self):
        self.assertIsNone(
            parse_tag("nightly")
        )

    def test_custom_pattern(self):
        self.assertEqual(
            parse_tag(
                "release-1.2.3",
                r"release-(?P<version>[0-9.]+)",
            ),
            "1.2.3",
        )


class RecipeTests(unittest.TestCase):

    def test_replace_version(self):
        original = (
            "Name: qtengine\n"
            "Version: 0.2.4\n"
            "Release: 0\n"
        )

        updated = replace_field(
            original,
            "Version",
            "0.2.5",
        )

        self.assertIn("0.2.5", updated)
        self.assertIn("Release: 0", updated)
        self.assertNotIn("0.2.4", updated)

    def test_missing_field(self):
        with self.assertRaises(RuntimeError):
            replace_field(
                "Name: qtengine\n",
                "Version",
                "0.2.5",
            )

    def test_duplicate_field(self):
        with self.assertRaises(RuntimeError):
            replace_field(
                "Version: 1.0\nVersion: 2.0\n",
                "Version",
                "3.0",
            )

    def test_update_service(self):
        original = """
        <services>
          <service name="verify_file">
            <param name="file">old.tar.gz</param>
            <param name="verifier">sha256</param>
            <param name="checksum">old</param>
          </service>
        </services>
        """

        updated = update_service(
            original,
            "new.tar.gz",
            "a" * 64,
        )

        root = ET.fromstring(updated)
        service = root.find("service")

        self.assertEqual(
            service.find(
                "param[@name='file']"
            ).text,
            "new.tar.gz",
        )

        self.assertEqual(
            service.find(
                "param[@name='checksum']"
            ).text,
            "a" * 64,
        )

    def test_changelog_preserves_history(self):
        old = "- Initial packaging.\n"

        updated = make_changelog(
            old,
            "0.2.5",
            "v0.2.5",
        )

        self.assertIn("0.2.5", updated)
        self.assertTrue(updated.endswith(old))


class RevisionTests(unittest.TestCase):

    @patch("update.github_api")
    def test_lightweight_tag(self, api):
        api.return_value = {
            "ref": "refs/tags/v1.0.0",
            "object": {
                "type": "commit",
                "sha": "a" * 40,
            },
        }

        revision = resolve_revision(
            "example/project", "v1.0.0"
        )

        self.assertEqual(revision, "a" * 40)

        api.assert_called_once_with(
            "/repos/example/project/git/ref/tags/v1.0.0"
        )

    @patch("update.github_api")
    def test_annotated_tag(self, api):
        api.side_effect = [
            {
                "ref": "refs/tags/v1.0.0",
                "object": {
                    "type": "tag",
                    "sha": "b" * 40,
                },
            },
            {
                "object": {
                    "type": "commit",
                    "sha": "a" * 40,
                },
            },
        ]

        revision = resolve_revision(
            "example/project", "v1.0.0"
        )

        self.assertEqual(revision, "a" * 40)
        self.assertEqual(api.call_count, 2)

    @patch("update.github_api")
    def test_incorrect_reference(self, api):
        api.return_value = {
            "ref": "refs/heads/v1.0.0",
            "object": {
                "type": "commit",
                "sha": "a" * 40,
            },
        }

        with self.assertRaises(RuntimeError):
            resolve_revision(
                "example/project", "v1.0.0"
            )

    @patch("update.github_api")
    def test_invalid_commit(self, api):
        api.return_value = {
            "ref": "refs/tags/v1.0.0",
            "object": {
                "type": "commit",
                "sha": "invalid",
            },
        }

        with self.assertRaises(ValueError):
            resolve_revision(
                "example/project", "v1.0.0"
            )


if __name__ == "__main__":
    unittest.main()
