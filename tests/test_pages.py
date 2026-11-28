"""Exercise publication safety with historical metadata and invalid inputs."""

import tempfile
import unittest
from pathlib import Path

from scripts.pages import build

REPOSITORY_ID = "bd615a3e-66a4-4ac0-8dcb-5aa15e727c32"
INDEX = """# Historical index formatting must survive publication.
apiVersion: v1
entries:
  example:
    - name: example
      version: 0.1.0
      digest: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
      urls:
        - https://github.com/adnoctem/charts/releases/download/example-0.1.0/example-0.1.0.tgz
      annotations:
        artifacthub.io/signKey: |
          fingerprint: historical-key
      maintainers:
        - name: Historical author
      dependencies:
        - name: legacy
          repository: oci://ghcr.io/fmjstudios/helm
          version: 0.1.0
      created: "2024-01-01T00:00:00Z"
generated: "2024-01-01T00:00:00Z"
"""


class PublicationTests(unittest.TestCase):
    """Use separate source, published and output trees for every test."""

    def setUp(self):
        """Prepare a minimal repository and a previously published chart index."""
        # unittest's enterContext registers cleanup even when a test fails.
        # pylint: disable-next=consider-using-with
        temporary = self.enterContext(tempfile.TemporaryDirectory())
        root = Path(temporary)
        self.repository = root / "repository"
        self.source = self.repository / "config" / "pages"
        self.source.mkdir(parents=True)
        self.published = root / "published"
        self.published.mkdir()
        self.output = root / "output"
        self.metadata = f"repositoryID: {REPOSITORY_ID}\nowners: []\n"
        for directory in (self.source, self.published):
            (directory / "artifacthub-repo.yml").write_text(self.metadata)
        (self.published / "index.yaml").write_text(INDEX)
        (self.published / "obsolete.txt").write_text("old development snapshot")
        (self.source / "README.md").write_text("# Charts\n\n[Index](index.yaml)\n")
        (self.source / "_config.yml").write_text("title: Charts\n")
        (self.repository / "LICENSE").write_text("Example license\n")
        (self.repository / ".gitignore").write_text("Chart.lock\n")

    def assemble(self):
        """Assemble the test publication directory."""
        build(self.repository, self.published, self.output)

    def test_preserves_history_and_copies_only_publication_files(self):
        """Keep every index byte while excluding unrelated files from either tree."""
        (self.source / "requirements.txt").write_text("not website content")
        self.assemble()
        self.assertEqual((self.output / "index.yaml").read_bytes(), INDEX.encode())
        self.assertEqual((self.published / "index.yaml").read_bytes(), INDEX.encode())
        self.assertTrue((self.published / "obsolete.txt").exists())
        self.assertEqual(
            {item.name for item in self.output.iterdir()},
            {
                "README.md",
                "_config.yml",
                "artifacthub-repo.yml",
                "LICENSE",
                ".gitignore",
                "index.yaml",
            },
        )

    def test_rejects_repository_identity_change(self):
        """Fail before writing anything when Artifact Hub identity changes."""
        (self.source / "artifacthub-repo.yml").write_text(
            "repositoryID: 00000000-0000-0000-0000-000000000000\n"
        )
        with self.assertRaisesRegex(ValueError, "repositoryID"):
            self.assemble()
        self.assertFalse(self.output.exists())

    def test_rejects_empty_index(self):
        """Do not replace the catalog with an empty or missing entries map."""
        (self.published / "index.yaml").write_text("apiVersion: v1\nentries: {}\n")
        with self.assertRaisesRegex(ValueError, "nonempty"):
            self.assemble()

    def test_rejects_invalid_digest(self):
        """Require package integrity metadata for each indexed chart version."""
        (self.published / "index.yaml").write_text(INDEX.replace("a" * 64, "invalid"))
        with self.assertRaisesRegex(ValueError, "SHA256"):
            self.assemble()

    def test_rejects_old_download_location(self):
        """Catch a recurrence of obsolete repository URLs in package locations."""
        (self.published / "index.yaml").write_text(
            INDEX.replace("github.com/adnoctem/charts", "github.com/fmjstudios/helm")
        )
        with self.assertRaisesRegex(ValueError, "package URL"):
            self.assemble()

    def test_rejects_relative_documentation_link(self):
        """Prevent website links from pointing into the removed source snapshot."""
        (self.source / "README.md").write_text("[Guide](docs/CONTRIBUTING.md)\n")
        with self.assertRaisesRegex(ValueError, "absolute repository link"):
            self.assemble()

    def test_rejects_missing_main_documentation(self):
        """Check repository links against the authoritative source tree."""
        (self.source / "README.md").write_text(
            "[Guide](https://github.com/adnoctem/charts/blob/main/missing.md)\n"
        )
        with self.assertRaisesRegex(ValueError, "does not exist"):
            self.assemble()

    def test_leaves_existing_output_untouched(self):
        """Refuse to overwrite an arbitrary nonempty output directory."""
        self.output.mkdir()
        marker = self.output / "keep.txt"
        marker.write_text("keep")
        with self.assertRaisesRegex(ValueError, "must be empty"):
            self.assemble()
        self.assertEqual(marker.read_text(), "keep")

    def test_rejects_symlinked_input(self):
        """Only publish regular source files."""
        readme = self.source / "README.md"
        readme.unlink()
        readme.symlink_to(self.repository / "LICENSE")
        with self.assertRaisesRegex(ValueError, "regular file"):
            self.assemble()


if __name__ == "__main__":
    unittest.main()
