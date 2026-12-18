
#!/usr/bin/env python3
"""Check the OBS build results of the managed packages.

Exit codes:
  0  every managed package is healthy or still building
  1  a package failed, or OBS refused the request or its credentials
  2  OBS could not be read after retrying, so this check proved nothing
"""

import argparse
import os
import random
import re
import subprocess
import sys
import time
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

# One API call is retried, because OBS and the authentication in front of it
# reject a valid session now and then. Three attempts bound the whole check to
# a few extra seconds and still fail loudly when the answer never comes.
OSC_ATTEMPTS = 3
OSC_BACKOFF = (5, 15)
OSC_JITTER = 2.0
OSC_TIMEOUT = 120

RETRYABLE_STATUS = {
    401, 403, 408, 429, 500, 502, 503, 504,
}

# A rejected session is retried like a transient failure, because the
# authentication in front of OBS is not always instant, but a status that
# survives every attempt is a credentials problem: the secret is stale or
# revoked. That is actionable and must fail, not warn.
AUTH_STATUS = {401, 403}

HTTP_STATUS = re.compile(r"HTTP Error (\d{3})")
MISSING_CREDENTIALS = re.compile(r"Password required for")


class OBSError(RuntimeError):
    """Reading the OBS API failed for a reason retrying does not change."""


class OBSUnavailable(OBSError):
    """OBS stayed unreadable after every attempt.

    This is an infrastructure result, not a package failure, and the
    workflow reports it as a warning instead of a red run.
    """


class OBSCredentialsRejected(OBSError):
    """OBS rejected the credentials on every attempt, so they are stale."""


class OBSCredentialsMissing(OBSError):
    """osc found no credentials to send, which is a configuration error."""


def expected_packages():
    return {
        directory.name
        for directory in PACKAGES.iterdir()
        if directory.is_dir()
        and (directory / "package.yaml").is_file()
    }


def first_line(text):
    for line in (text or "").splitlines():
        if line.strip():
            return line.strip()

    return ""


def osc_api(url, *, run=subprocess.run, sleep=time.sleep):
    """Read one API path and return its body.

    A failure that retrying cannot change is raised immediately. A transient
    one is retried with backoff and raised as OBSUnavailable when the attempts
    run out, and a session OBS keeps rejecting is raised as
    OBSCredentialsRejected, because after several attempts it means the
    credentials are stale rather than momentarily unlucky.
    """
    command = ["osc", "-A", API_URL, "api", url]
    detail = "osc was not run"
    rejected = False

    for attempt in range(1, OSC_ATTEMPTS + 1):
        try:
            result = run(
                command,
                check=True,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=OSC_TIMEOUT,
            )

            return result.stdout
        except FileNotFoundError as error:
            raise OBSError("osc is not installed") from error
        except OSError as error:
            raise OBSError(f"cannot run osc: {error}") from error
        except subprocess.TimeoutExpired:
            detail = f"osc timed out after {OSC_TIMEOUT}s"
            rejected = False
        except subprocess.CalledProcessError as error:
            stderr = error.stderr or ""
            detail = first_line(stderr) or (
                f"osc exited with status {error.returncode}"
            )

            if MISSING_CREDENTIALS.search(stderr):
                raise OBSCredentialsMissing(detail) from error

            status = HTTP_STATUS.search(stderr)
            rejected = bool(status) and (
                int(status.group(1)) in AUTH_STATUS
            )

            if status and int(status.group(1)) not in RETRYABLE_STATUS:
                raise OBSError(detail) from error
        if attempt < OSC_ATTEMPTS:
            delay = OSC_BACKOFF[attempt - 1] + random.uniform(0, OSC_JITTER)
            print(
                f"OBS request failed ({detail}); "
                f"retrying in {delay:.1f}s "
                f"(attempt {attempt + 1} of {OSC_ATTEMPTS})",
                file=sys.stderr,
            )
            sleep(delay)

    if rejected:
        raise OBSCredentialsRejected(
            f"{detail} (after {OSC_ATTEMPTS} attempts)"
        )

    raise OBSUnavailable(
        f"{detail} (after {OSC_ATTEMPTS} attempts)"
    )


def fetch_results(*, run=subprocess.run, sleep=time.sleep):
    project = quote(OBS_PROJECT, safe="")

    body = osc_api(
        f"/build/{project}/_result", run=run, sleep=sleep
    )

    return ET.fromstring(body)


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


def write_unavailable_summary(error):
    """Record that this check proved nothing about the packages."""
    summary = os.environ.get(
        "GITHUB_STEP_SUMMARY"
    )

    if not summary:
        return

    lines = [
        "# nlzOS-packages — OBS health",
        "",
        f"OBS build results could not be read: {error}",
        "",
        "This run says nothing about the packages; it is not a package",
        "failure. Monitoring was blind for this check, so the next",
        "scheduled run is the first real answer.",
        "",
        "[OBS project monitor]"
        "(https://build.opensuse.org/project/monitor/"
        f"{OBS_PROJECT})",
    ]

    with open(summary, "a") as handle:
        handle.write("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--fixture",
        type=Path,
        help="Read local XML instead of contacting OBS",
    )

    parser.add_argument(
        "--strict",
        action="store_true",
        help=(
            "Fail, instead of warning, when OBS results "
            "cannot be read"
        ),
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
        try:
            root = fetch_results()
        except OBSCredentialsMissing as error:
            print(
                f"OBS credentials unusable: {error}",
                file=sys.stderr,
            )
            return 1
        except OBSCredentialsRejected as error:
            print(
                f"OBS rejected the credentials: {error}",
                file=sys.stderr,
            )
            print(
                "Update the OBS_USERNAME and OBS_PASSWORD secrets, "
                "then rerun this workflow.",
                file=sys.stderr,
            )
            return 1
        except OBSUnavailable as error:
            print(
                f"OBS results unavailable: {error}",
                file=sys.stderr,
            )
            write_unavailable_summary(error)

            if args.strict:
                return 1

            print(
                "::warning::OBS build results could not be read "
                "after retries; this run is not a package failure.",
            )
            return 2
        except OBSError as error:
            print(
                f"OBS request refused: {error}",
                file=sys.stderr,
            )
            return 1
        except ET.ParseError as error:
            print(
                f"OBS returned unreadable XML: {error}",
                file=sys.stderr,
            )
            return 1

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
