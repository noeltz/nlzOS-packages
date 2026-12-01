
#!/usr/bin/env python3

import argparse
import os
import subprocess
import sys
import xml.etree.ElementTree as ET

from pathlib import Path
from urllib.parse import quote

import yaml


ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ROOT / "packages"

CONFIG = yaml.safe_load(
    (ROOT / "config.yaml").read_text()
)

API_URL = CONFIG["obs"]["api_url"]
OBS_PROJECT = CONFIG["obs"]["project"]
OBS_REPOSITORY = CONFIG["obs"]["repository"]
ARCHITECTURES = CONFIG["obs"]["architectures"]

HEALTHY = {
    "succeeded",
}

PENDING = {
    "scheduled",
    "building",
    "finished",
    "signing",
    "blocked",
    "dispatching",
    "waiting",
}

ERROR = {
    "failed",
    "unresolvable",
    "broken",
    "disabled",
    "excluded",
    "locked",
    "unknown",
}


def expected_packages():
    return {
        directory.name
        for directory in PACKAGES.iterdir()
        if directory.is_dir()
        and (directory / "package.yaml").is_file()
    }


def fetch_results():
    project = quote(OBS_PROJECT, safe="")

    result = subprocess.run(
        [
            "osc",
            "-A", API_URL,
            "api",
            f"/build/{project}/_result",
        ],
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        timeout=120,
    )

    return ET.fromstring(result.stdout)


def classify(code):
    if code in HEALTHY:
        return "healthy"

    if code in PENDING:
        return "pending"

    return "error"


def inspect_results(root, expected):
    rows = []
    errors = []

    for arch in ARCHITECTURES:
        targets = [
            result
            for result in root.findall("result")
            if result.get("repository")
            == OBS_REPOSITORY
            and result.get("arch") == arch
        ]

        if len(targets) != 1:
            errors.append(
                f"Missing or ambiguous target: "
                f"{OBS_REPOSITORY}/{arch}"
            )
            continue

        target = targets[0]

        statuses = {
            status.get("package"): status
            for status in target.findall("status")
        }

        for package in sorted(expected):
            status = statuses.get(package)

            if status is None:
                rows.append((
                    package, arch, "missing",
                    "error", "Package missing in OBS"
                ))

                errors.append(
                    f"{package}/{arch}: missing"
                )
                continue

            code = status.get("code", "unknown")
            category = classify(code)
            details = status.findtext("details", "")

            rows.append((
                package,
                arch,
                code,
                category,
                details,
            ))

            if category == "error":
                errors.append(
                    f"{package}/{arch}: "
                    f"{code} {details}"
                )

    return rows, errors


def print_results(rows):
    for package, arch, code, category, details in rows:
        print(
            f"{package:25} "
            f"{arch:10} "
            f"{code:15} "
            f"{category}"
        )

        if details:
            print(f"  {details}")


def write_summary(rows, errors):
    summary = os.environ.get(
        "GITHUB_STEP_SUMMARY"
    )

    if not summary:
        return

    icons = {
        "healthy": "OK",
        "pending": "Pending",
        "error": "Error",
    }

    lines = [
        "# nlzOS-packages — OBS health",
        "",
        "| Package | Architecture | Status | Result |",
        "|---|---|---|---|",
    ]

    for package, arch, code, category, _ in rows:
        lines.append(
            f"| {package} | {arch} | "
            f"{code} | {icons[category]} |"
        )

    lines.extend([
        "",
        f"Detected errors: {len(errors)}",
        "",
        "[OBS project monitor]"
        "(https://build.opensuse.org/project/monitor/"
        f"{OBS_PROJECT})",
    ])

    with open(summary, "a") as handle:
        handle.write("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--fixture",
        type=Path,
        help="Read local XML instead of contacting OBS",
    )

    args = parser.parse_args()

    expected = expected_packages()

    if not expected:
        raise RuntimeError(
            "No managed packages found"
        )

    if args.fixture:
        root = ET.parse(args.fixture).getroot()
    else:
        root = fetch_results()

    rows, errors = inspect_results(
        root, expected
    )

    print_results(rows)
    write_summary(rows, errors)

    if errors:
        print(
            "\nOBS build errors detected:",
            file=sys.stderr,
        )

        for error in errors:
            print(
                f"- {error}",
                file=sys.stderr,
            )

        return 1

    print("\nNo OBS build errors detected")
    return 0


if __name__ == "__main__":
    sys.exit(main())
