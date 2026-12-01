
#!/usr/bin/env python3

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import tempfile
import urllib.request
import xml.etree.ElementTree as ET

from pathlib import Path
from urllib.parse import quote

import yaml


ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ROOT / "packages"

CONFIG = yaml.safe_load(
    (ROOT / "config.yaml").read_text()
)

DEFAULT_PATTERN = (
    r"^v?(?P<version>[0-9]+(?:\.[0-9]+)+)$"
)

BOT_EMAIL = (
    "41898282+github-actions[bot]"
    "@users.noreply.github.com"
)


def load_yaml(path):
    return yaml.safe_load(path.read_text())


def version_key(version):
    if not re.fullmatch(
        r"[0-9]+(?:\.[0-9]+)+", version
    ):
        raise ValueError(
            f"Unsupported version: {version}"
        )

    parts = [
        int(part) for part in version.split(".")
    ]

    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()

    return tuple(parts)


def parse_tag(tag, pattern=DEFAULT_PATTERN):
    match = re.fullmatch(pattern, tag)

    if not match:
        return None

    version = match.group("version")
    version_key(version)

    return version


def github_api(endpoint):
    url = "https://api.github.com" + endpoint

    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "nlzOS-packages/1.0",
    }

    token = os.environ.get("GITHUB_TOKEN")

    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = urllib.request.Request(
        url, headers=headers
    )

    with urllib.request.urlopen(
        request, timeout=60
    ) as response:
        return json.load(response)


def github_pages(endpoint):
    page = 1

    while True:
        entries = github_api(
            f"{endpoint}?per_page=100&page={page}"
        )

        if not isinstance(entries, list):
            raise RuntimeError(
                "Unexpected GitHub API response"
            )
        yield from entries

        if len(entries) < 100:
            break

        page += 1


def upstream_versions(config, policy):
    upstream = config["upstream"]

    if upstream["type"] != "github":
        raise ValueError(
            "Only GitHub upstreams are supported"
        )

    repository = upstream["repository"]

    if not re.fullmatch(
        r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",
        repository,
    ):
        raise ValueError("Invalid GitHub repository")

    pattern = upstream.get(
        "tag_pattern", DEFAULT_PATTERN
    )

    track = upstream.get("track", "releases")

    if track == "releases":
        entries = github_pages(
            f"/repos/{repository}/releases"
        )

        for entry in entries:
            if entry["draft"]:
                continue

            if (
                entry["prerelease"]
                and not policy.get(
                    "allow_prerelease", False
                )
            ):
                continue

            tag = entry["tag_name"]
            version = parse_tag(tag, pattern)

            if version is not None:
                yield version, tag

    elif track == "tags":
        entries = github_pages(
            f"/repos/{repository}/tags"
        )

        for entry in entries:
            tag = entry["name"]
            version = parse_tag(tag, pattern)

            if version is not None:
                yield version, tag

    else:
        raise ValueError(
            f"Unsupported tracking mode: {track}"
        )


def resolve_revision(repository, tag):
    endpoint = (
        f"/repos/{repository}/git/ref/tags/"
        + quote(tag, safe="")
    )

    result = github_api(endpoint)

    if result.get("ref") != f"refs/tags/{tag}":
        raise RuntimeError(
            f"Unexpected Git reference for {tag}"
        )

    obj = result["object"]
    visited = set()

    for _ in range(10):
        revision = obj["sha"]
        object_type = obj["type"]

        if not re.fullmatch(
            r"[0-9a-f]{40}", revision
        ):
            raise ValueError("Invalid Git object SHA")

        if object_type == "commit":
            return revision

        if object_type != "tag":
            raise RuntimeError(
                f"Unexpected Git object: {object_type}"
            )
        if revision in visited:
            raise RuntimeError(
                "Circular annotated tag reference"
            )
        visited.add(revision)

        result = github_api(
            f"/repos/{repository}/git/tags/{revision}"
        )

        obj = result["object"]

    raise RuntimeError(
        "Maximum annotated tag depth exceeded"
    )


def download_checksum(url):
    if not url.startswith("https://"):
        raise ValueError("HTTPS is required")

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "nlzOS-packages/1.0"
        },
    )

    digest = hashlib.sha256()
    size = 0

    with urllib.request.urlopen(
        request, timeout=120
    ) as response:

        if not response.geturl().startswith(
            "https://"
        ):
            raise ValueError("Insecure redirect")

        while True:
            chunk = response.read(1024 * 1024)

            if not chunk:
                break

            digest.update(chunk)
            size += len(chunk)

    if size == 0:
        raise RuntimeError("Empty source archive")

    return digest.hexdigest()


def replace_field(text, field, value):
    pattern = (
        rf"(?m)^{re.escape(field)}:[ \t]*[^\n]*$"
    )

    replacement = f"{field}:        {value}"

    updated, count = re.subn(
        pattern,
        lambda _: replacement,
        text,
    )

    if count != 1:
        raise RuntimeError(
            f"Expected exactly one {field} field, "
            f"found {count}"
        )

    return updated


def make_changelog(old, version, tag):
    date = dt.datetime.now(
        dt.timezone.utc
    ).strftime("%a %b %d %H:%M:%S UTC %Y")

    entry = (
        "-" * 67 + "\n"
        f"{date} - {BOT_EMAIL}\n\n"
        f"- Update to upstream version {version}.\n"
        f"- Upstream tag: {tag}.\n"
        "- Refresh pinned source and SHA-256 "
        "checksum.\n\n"
    )

    return entry + old


def update_service(text, filename, checksum):
    root = ET.fromstring(text)

    services = [
        service
        for service in root.findall("service")
        if service.get("name") == "verify_file"
    ]

    if len(services) != 1:
        raise RuntimeError(
            "Expected one verify_file service"
        )

    service = services[0]

    for name, value in {
        "file": filename,
        "verifier": "sha256",
        "checksum": checksum,
    }.items():
        params = service.findall(
            f"param[@name='{name}']"
        )

        if len(params) != 1:
            raise RuntimeError(
                f"Expected one service parameter: {name}"
            )
        params[0].text = value

    ET.indent(root, space="  ")

    return (
        ET.tostring(root, encoding="unicode")
        + "\n"
    )


def prepare_update(package_dir, config, lock,
                   version, tag, revision, checksum):

    name = package_dir.name

    spec_path = package_dir / f"{name}.spec"
    changes_path = package_dir / f"{name}.changes"
    service_path = package_dir / "_service"
    lock_path = package_dir / "upstream.lock"

    filename = config["source"]["filename"].format(
        version=version,
        revision=revision,
    )

    if (
        Path(filename).name != filename
        or filename.startswith(".")
    ):
        raise ValueError("Invalid archive filename")

    url = config["source"]["url"].format(
        version=version,
        revision=revision,
    )

    spec = spec_path.read_text()

    current = re.findall(
        r"(?m)^Version:[ \t]*(\S+)[ \t]*$",
        spec,
    )

    if current != [str(lock["version"])]:
        raise RuntimeError(
            "Spec version and lock version differ"
        )

    spec = replace_field(
        spec, "Version", version
    )

    spec = replace_field(
        spec, "Source0", f"{url}#/{filename}"
    )

    updated_lock = dict(lock)
    updated_lock.update({
        "version": version,
        "revision": revision,
        "sha256": checksum,
        "tag": tag,
    })

    return {
        spec_path: spec,
        changes_path: make_changelog(
            changes_path.read_text(),
            version,
            tag,
        ),
        service_path: update_service(
            service_path.read_text(),
            filename,
            checksum,
        ),
        lock_path: yaml.safe_dump(
            updated_lock,
            sort_keys=False,
        ),
    }


def check_package(package_dir):
    name = package_dir.name

    config = load_yaml(
        package_dir / "package.yaml"
    )

    policy = {
        **CONFIG.get("updates", {}),
        **config.get("updates", {}),
    }

    if not policy.get("enabled", True):
        print(f"{name}: updates disabled")
        return {}

    lock = load_yaml(
        package_dir / "upstream.lock"
    )

    current = str(lock["version"])
    repository = config["upstream"]["repository"]

    print(f"\nChecking {name}: {current}", flush=True)

    candidates = list(
        upstream_versions(config, policy)
    )

    if not candidates:
        raise RuntimeError(
            "No matching upstream versions"
        )

    current_tags = [
        tag for version, tag in candidates
        if version_key(version)
        == version_key(current)
    ]

    # Detect moved tags for the currently pinned version.
    locked_tag = lock.get("tag")

    if locked_tag:
        current_tags = [locked_tag]

    template = config["source"]["url"]
    if "{revision}" in template:
        for tag in current_tags:
            revision = resolve_revision(
                repository, tag
            )

            if revision != lock["revision"]:
                raise RuntimeError(
                    f"Upstream tag {tag} no longer matches "
                    "the pinned revision"
                )

    newer = [
        (version, tag)
        for version, tag in candidates
        if version_key(version) > version_key(current)
    ]

    if not newer:
        print(f"{name}: already up to date")
        return {}

    newest_key = max(
        version_key(version)
        for version, _ in newer
    )

    selected = {
        (version, tag)
        for version, tag in newer
        if version_key(version) == newest_key
    }

    if len(selected) != 1:
        raise RuntimeError(
            f"Ambiguous newest version: {selected}"
        )

    version, tag = selected.pop()

    print(
        f"{name}: {current} -> {version}",
        flush=True,
            )

    template = config["source"]["url"]

    if "{revision}" in template:
        revision = resolve_revision(repository, tag)
    else:
        revision = tag

    url = template.format(
        version=version,
        revision=revision,
    )

    checksum = download_checksum(url)

    print(f"Revision: {revision}")
    print(f"SHA256:   {checksum}")

    return prepare_update(
        package_dir,
        config,
        lock,
        version,
        tag,
        revision,
        checksum,
    )


def write_file(path, content):
    path.parent.mkdir(
        parents=True, exist_ok=True
    )

    with tempfile.NamedTemporaryFile(
        mode="w",
        dir=path.parent,
        delete=False,
    ) as handle:
        handle.write(content)
        temporary = Path(handle.name)

    temporary.replace(path)


def heartbeat():
    now = dt.datetime.now(dt.timezone.utc)
    year, week, _ = now.isocalendar()

    content = json.dumps(
        {
            "successful_check_week":
                f"{year}-W{week:02d}"
        },
        indent=2,
    ) + "\n"

    return {
        ROOT / ".automation" / "last-check.json":
            content
    }


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--package")
    parser.add_argument(
        "--dry-run",
        action="store_true",
    )
    parser.add_argument(
        "--heartbeat",
        action="store_true",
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
        parser.error("No matching packages")

    planned = {}
    failures = []

    for directory in directories:
        try:
            planned.update(
                check_package(directory)
            )
        except Exception as exc:
            print(
                f"ERROR: {directory.name}: {exc}",
                flush=True,
            )
            failures.append(directory.name)

    if failures:
        raise SystemExit(
            "Update check failed; no changes written: "
            + ", ".join(failures)
        )

    if args.heartbeat and not args.package:
        planned.update(heartbeat())

    for path, content in planned.items():
        if (
            path.exists()
            and path.read_text() == content
        ):
            continue

        print(
            f"{'Would update' if args.dry_run else 'Update'}: "
            f"{path.relative_to(ROOT)}"
        )

        if not args.dry_run:
            write_file(path, content)

    print("\nUpdate check completed successfully")


if __name__ == "__main__":
    main()
