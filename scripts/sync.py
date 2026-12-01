
#!/usr/bin/env python3

import argparse
import hashlib
import re
import shutil
import subprocess
import tempfile
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET

from pathlib import Path
from urllib.parse import quote

import yaml


ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ROOT / "packages"

CONFIG_FILES = {
    "package.yaml",
    "README.md",
}

CONFIG = yaml.safe_load(
    (ROOT / "config.yaml").read_text()
)

API_URL = CONFIG["obs"]["api_url"]
OBS_PROJECT = CONFIG["obs"]["project"]


def osc(*args, cwd=None, capture=False):
    return subprocess.run(
        ["osc", "-A", API_URL, *map(str, args)],
        cwd=cwd,
        check=True,
        text=True,
        stdout=subprocess.PIPE if capture else None,
    )


def load_yaml(path):
    with path.open() as handle:
        return yaml.safe_load(handle)


def sha256sum(path):
    digest = hashlib.sha256()

    with path.open("rb") as handle:
        for chunk in iter(
            lambda: handle.read(1024 * 1024), b""
        ):
            digest.update(chunk)

    return digest.hexdigest()


def validate_filename(filename):
    if (
        not filename
        or Path(filename).name != filename
        or filename.startswith(".")
        or filename == "_meta"
        or filename == "_project"
    ):
        raise ValueError(f"Invalid filename: {filename}")


def download_source(package_dir, destination):
    config = load_yaml(package_dir / "package.yaml")
    lock = load_yaml(package_dir / "upstream.lock")

    version = str(lock["version"])
    revision = str(lock["revision"])
    checksum = str(lock["sha256"])

    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Invalid Git revision")

    if not re.fullmatch(r"[0-9a-f]{64}", checksum):
        raise ValueError("Invalid SHA-256 checksum")

    url = config["source"]["url"].format(
        version=version,
        revision=revision,
    )

    filename = config["source"]["filename"].format(
        version=version,
        revision=revision,
    )

    validate_filename(filename)

    if not url.startswith("https://"):
        raise ValueError("Source URL must use HTTPS")

    target = destination / filename

    print(f"Downloading {filename}", flush=True)

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "nlzOS-packages/1.0"
        },
    )

    with urllib.request.urlopen(
        request, timeout=120
    ) as response:
        if not response.geturl().startswith("https://"):
            raise ValueError("Insecure source redirect")

        with target.open("wb") as handle:
            shutil.copyfileobj(response, handle)

    actual = sha256sum(target)

    if actual != checksum:
        raise RuntimeError(
            f"Checksum mismatch for {filename}\n"
            f"Expected: {checksum}\n"
            f"Actual:   {actual}"
        )

    print("Source checksum verified", flush=True)


def package_exists(package):
    result = osc(
        "ls", OBS_PROJECT,
        capture=True,
    )

    return package in result.stdout.splitlines()


def create_package(package):
    print(f"Creating OBS package: {package}")

    metadata = ET.Element(
        "package",
        {
            "name": package,
            "project": OBS_PROJECT,
        },
    )

    ET.SubElement(metadata, "title").text = package

    ET.SubElement(metadata, "description").text = (
        "Automatically maintained by nlzOS-packages."
    )

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "meta.xml"

        ET.ElementTree(metadata).write(
            path,
            encoding="utf-8",
        )

        osc(
            "meta", "pkg",
            OBS_PROJECT, package,
            "-F", path,
        )


def prepare_sources(package_dir, destination):
    for source in sorted(package_dir.iterdir()):
        if (
            source.name in CONFIG_FILES
            or source.name.startswith(".")
        ):
            continue

        if source.is_symlink() or not source.is_file():
            raise ValueError(
                f"Unsupported package entry: {source}"
            )

        validate_filename(source.name)

        shutil.copy2(
            source,
            destination / source.name,
        )

    if not list(destination.glob("*.spec")):
        raise RuntimeError("No RPM spec file found")

    download_source(package_dir, destination)


def remote_files(package):
    project = quote(OBS_PROJECT, safe="")
    package = quote(package, safe="")

    result = osc(
        "api",
        f"/source/{project}/{package}",
        capture=True,
    )

    root = ET.fromstring(result.stdout)

    return {
        entry.attrib["name"]
        for entry in root.findall("entry")
        if not entry.attrib["name"].startswith("_service:")
    }


def sync_package(package_dir, dry_run=False):
    package = package_dir.name

    if not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_.+-]*",
        package,
    ):
        raise ValueError(f"Invalid package name: {package}")

    print(
        f"\n=== Synchronizing {package} ===",
        flush=True,
    )

    with tempfile.TemporaryDirectory(
        prefix="nlzos-"
    ) as tmp:
        workspace = Path(tmp)

        desired = workspace / "desired"
        desired.mkdir()

        prepare_sources(package_dir, desired)

        exists = package_exists(package)

        if not exists:
            if dry_run:
                print(f"Would create {package}")
                return

            create_package(package)

        tracked = remote_files(package)

        osc(
            "checkout",
            OBS_PROJECT,
            package,
            cwd=workspace,
        )

        checkout = workspace / OBS_PROJECT / package

        wanted = {
            path.name for path in desired.iterdir()
        }

        # Remove obsolete source files.
        for filename in sorted(tracked - wanted):
            validate_filename(filename)

            print(f"Remove: {filename}")

            if not dry_run:
                osc("rm", filename, cwd=checkout)

        # Add new files or update changed files.
        for source in sorted(desired.iterdir()):
            target = checkout / source.name

            if (
                target.is_file()
                and sha256sum(source)
                == sha256sum(target)
            ):
                continue

            print(f"Update: {source.name}")

            if dry_run:
                continue

            shutil.copy2(source, target)

            if source.name not in tracked:
                osc(
                    "add",
                    source.name,
                    cwd=checkout,
                )

        if dry_run:
            print("Dry run complete")
            return

        status = osc(
            "status",
            cwd=checkout,
            capture=True,
        ).stdout.strip()

        if not status:
            print("Already synchronized")
            return

        print(status)

        osc(
            "commit",
            "--noservice",
            "-m",
            "Synchronize from nlzOS-packages",
            cwd=checkout,
        )

        print(f"Successfully synchronized {package}")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--package",
        help="Synchronize only this package",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect changes without uploading",
    )

    args = parser.parse_args()

    directories = sorted(
        path for path in PACKAGES.iterdir()
        if path.is_dir()
        and (path / "package.yaml").is_file()
    )

    if args.package:
        directories = [
            path for path in directories
            if path.name == args.package
        ]

        if not directories:
            parser.error("Unknown package")

    if not directories:
        parser.error("No packages found")

    failures = []

    for directory in directories:
        try:
            sync_package(
                directory,
                dry_run=args.dry_run,
            )

        except Exception as exc:
            print(
                f"ERROR: {directory.name}: {exc}",
                flush=True,
            )

            failures.append(directory.name)

    if failures:
        raise SystemExit(
            "Synchronization failed: "
            + ", ".join(failures)
        )

    print("\nAll packages synchronized successfully")


if __name__ == "__main__":
    main()
