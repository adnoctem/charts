"""Assemble the Pages publication tree without changing released chart metadata."""

import argparse
import re
import shutil
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID

import yaml

SITE_FILES = ("README.md", "_config.yml", "artifacthub-repo.yml")
REPOSITORY_FILES = ("LICENSE", ".gitignore")


def load_mapping(path):
    """Read a YAML mapping and reject missing or malformed publication inputs."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise TypeError(f"Expected a YAML mapping in {path}")
    return data


def validate_index(path):
    """Check the existing Helm index without reserializing its historical entries."""
    index = load_mapping(path)
    entries = index.get("entries")
    if index.get("apiVersion") != "v1" or not isinstance(entries, dict) or not entries:
        raise ValueError("Expected a nonempty Helm v1 repository index")
    count = 0
    for name, versions in entries.items():
        if not isinstance(versions, list) or not versions:
            raise ValueError(f"Missing versions for {name}")
        seen = set()
        for entry in versions:
            version = entry.get("version")
            if entry.get("name") != name or not isinstance(version, str) or not version:
                raise ValueError(f"Invalid chart name/version in {name}")
            if version in seen:
                raise ValueError(f"Duplicate chart version: {name} {version}")
            seen.add(version)
            if not re.fullmatch(r"[a-f0-9]{64}", entry.get("digest", "")):
                raise ValueError(f"Missing SHA256 digest: {name} {version}")
            urls = entry.get("urls")
            if not isinstance(urls, list) or not urls:
                raise ValueError(f"Missing package URL: {name} {version}")
            for url in urls:
                parsed = urlparse(url)
                if (
                    parsed.scheme != "https"
                    or parsed.netloc != "github.com"
                    or not parsed.path.startswith("/adnoctem/charts/releases/download/")
                ):
                    raise ValueError(f"Unexpected package URL: {url}")
            count += 1
    return count


def build(repository, published, output):
    """Copy only approved files, preserving the index bytes and repository identity."""
    source = repository / "config" / "pages"
    inputs = {name: source / name for name in SITE_FILES}
    inputs.update({name: repository / name for name in REPOSITORY_FILES})
    inputs["index.yaml"] = published / "index.yaml"
    for path in (*inputs.values(), published / "artifacthub-repo.yml"):
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Expected a regular file: {path}")

    metadata = load_mapping(inputs["artifacthub-repo.yml"])
    identity = metadata.get("repositoryID")
    UUID(identity)
    previous = load_mapping(published / "artifacthub-repo.yml")
    if identity != previous.get("repositoryID"):
        raise ValueError(
            "Artifact Hub repositoryID must match the published repository"
        )
    load_mapping(inputs["_config.yml"])
    readme = inputs["README.md"].read_text(encoding="utf-8")
    if re.search(r"fmjstudios|fmj\.studio|FMJ Studios|adnoctem/helm", readme):
        raise ValueError("The landing page contains obsolete organization references")
    for link in re.findall(r"\]\(([^)]+)\)", readme):
        if link == "index.yaml":
            continue
        if not link.startswith(("https://", "mailto:", "#")):
            raise ValueError(
                f"Use an absolute repository link on the landing page: {link}"
            )
        prefix = "https://github.com/adnoctem/charts/"
        if link.startswith(prefix):
            relative = re.sub(r"^(blob|tree)/main/", "", link[len(prefix) :])
            if (
                relative != link[len(prefix) :]
                and not (repository / relative.split("#", 1)[0]).exists()
            ):
                raise ValueError(f"Landing page link target does not exist: {link}")

    count = validate_index(inputs["index.yaml"])
    if output.exists() and any(output.iterdir()):
        raise ValueError(
            "Pages output directory must be empty; choose a fresh directory"
        )
    output.mkdir(parents=True, exist_ok=True)
    for name, path in inputs.items():
        shutil.copyfile(path, output / name)
    print(f"Prepared {len(inputs)} publication files with {count} chart versions")


def main():
    """Build a local publication directory; never commit, push or deploy it."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, required=True)
    parser.add_argument("--published", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.repository.resolve(), args.published.resolve(), args.output.resolve())


if __name__ == "__main__":
    main()
