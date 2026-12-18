import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[1]
        / "scripts"
    ),
)

import monitor


def completed(body="<resultlist/>"):
    return subprocess.CompletedProcess(
        ["osc"], 0, stdout=body, stderr=""
    )


def osc_error(stderr, returncode=1):
    return subprocess.CalledProcessError(
        returncode, ["osc"], output="", stderr=stderr
    )


def http_error(status, message="Unauthorized"):
    return osc_error(
        f"Server returned an error: "
        f"HTTP Error {status}: {message}\n"
    )


class Runner:
    """subprocess.run stand-in that replays prepared outcomes."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.commands = []

    def __call__(self, command, **kwargs):
        self.commands.append(command)

        outcome = self.outcomes.pop(0)

        if isinstance(outcome, BaseException):
            raise outcome

        return outcome


class Sleeper:
    def __init__(self):
        self.delays = []

    def __call__(self, delay):
        self.delays.append(delay)


class OscApiTest(unittest.TestCase):
    def read(self, *outcomes):
        runner = Runner(*outcomes)
        sleeper = Sleeper()

        with contextlib.redirect_stderr(io.StringIO()):
            body = monitor.osc_api(
                "/build/project/_result",
                run=runner,
                sleep=sleeper,
            )

        return body, runner, sleeper

    def test_retries_unauthorized_and_succeeds(self):
        body, runner, sleeper = self.read(
            http_error(401), completed("<ok/>")
        )

        self.assertEqual(body, "<ok/>")
        self.assertEqual(len(runner.commands), 2)
        self.assertEqual(len(sleeper.delays), 1)
        self.assertGreaterEqual(
            sleeper.delays[0], monitor.OSC_BACKOFF[0]
        )
        self.assertLess(
            sleeper.delays[0],
            monitor.OSC_BACKOFF[0] + monitor.OSC_JITTER + 0.001,
        )

    def test_retries_a_timeout_and_succeeds(self):
        body, runner, sleeper = self.read(
            subprocess.TimeoutExpired(["osc"], monitor.OSC_TIMEOUT),
            completed("<ok/>"),
        )

        self.assertEqual(body, "<ok/>")
        self.assertEqual(len(runner.commands), 2)

    def test_gives_up_after_every_attempt(self):
        with self.assertRaises(monitor.OBSUnavailable) as raised:
            self.read(
                http_error(503),
                http_error(503),
                http_error(503),
            )

        self.assertIn(
            "3 attempts", str(raised.exception)
        )
        self.assertIn("503", str(raised.exception))

    def test_persistent_unauthorized_is_a_credentials_failure(self):
        # A 401 is retried, because the authentication in front of OBS is not
        # always instant, but one that survives every attempt is actionable:
        # the secret is stale or revoked, so it must not be downgraded to a
        # warning.
        with self.assertRaises(monitor.OBSCredentialsRejected):
            self.read(
                http_error(401),
                http_error(401),
                http_error(403),
            )

    def test_a_later_timeout_makes_the_run_transient(self):
        # Only the last attempt decides: a timeout after a 401 is not a
        # credentials verdict.
        with self.assertRaises(monitor.OBSUnavailable):
            self.read(
                http_error(401),
                subprocess.TimeoutExpired(["osc"], monitor.OSC_TIMEOUT),
                subprocess.TimeoutExpired(["osc"], monitor.OSC_TIMEOUT),
            )

    def test_attempts_and_delays_are_bounded(self):
        runner = Runner(
            *[http_error(503) for _ in range(monitor.OSC_ATTEMPTS)]
        )
        sleeper = Sleeper()

        with contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaises(monitor.OBSUnavailable):
            monitor.osc_api(
                "/build/project/_result",
                run=runner,
                sleep=sleeper,
            )

        self.assertEqual(
            len(runner.commands), monitor.OSC_ATTEMPTS
        )
        self.assertEqual(
            len(sleeper.delays), monitor.OSC_ATTEMPTS - 1
        )

    def test_missing_credentials_is_not_retried(self):
        runner = Runner(
            osc_error(
                "Password required for user noeltz "
                "(apiurl: api.opensuse.org)\n"
            )
        )
        sleeper = Sleeper()

        with self.assertRaises(monitor.OBSCredentialsMissing):
            monitor.osc_api(
                "/build/project/_result",
                run=runner,
                sleep=sleeper,
            )

        self.assertEqual(len(runner.commands), 1)
        self.assertEqual(sleeper.delays, [])

    def test_refused_request_is_not_retried(self):
        runner = Runner(http_error(400, "Bad Request"))
        sleeper = Sleeper()

        with self.assertRaises(monitor.OBSError) as raised:
            monitor.osc_api(
                "/build/project/_result",
                run=runner,
                sleep=sleeper,
            )

        self.assertNotIsInstance(
            raised.exception, monitor.OBSUnavailable
        )
        self.assertEqual(len(runner.commands), 1)
        self.assertEqual(sleeper.delays, [])

    def test_missing_osc_is_fatal(self):
        runner = Runner(FileNotFoundError("osc"))
        sleeper = Sleeper()

        with self.assertRaises(monitor.OBSError):
            monitor.osc_api(
                "/build/project/_result",
                run=runner,
                sleep=sleeper,
            )

        self.assertEqual(len(runner.commands), 1)

    def test_fetch_results_parses_the_body(self):
        runner = Runner(
            completed(
                "<resultlist>"
                f'<result repository="{monitor.OBS_REPOSITORY}"'
                f' arch="{monitor.ARCHITECTURES[0]}"/>'
                "</resultlist>"
            )
        )

        root = monitor.fetch_results(
            run=runner, sleep=Sleeper()
        )

        self.assertEqual(root.tag, "resultlist")


class MainTest(unittest.TestCase):
    def results_xml(self, code):
        statuses = "".join(
            f'<status package="{name}" code="{code}"/>'
            for name in sorted(monitor.expected_packages())
        )

        return (
            "<resultlist>"
            f'<result repository="{monitor.OBS_REPOSITORY}"'
            f' arch="{monitor.ARCHITECTURES[0]}">'
            f"{statuses}"
            "</result>"
            "</resultlist>"
        )

    def run_main(self, *argv, **environment):
        out, err = io.StringIO(), io.StringIO()
        target = os.environ.copy()
        target.update(environment)

        with patch.object(sys, "argv", ["monitor.py", *argv]), \
                patch.dict(os.environ, target, clear=True), \
                contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = monitor.main()

        return code, out.getvalue(), err.getvalue()

    def fixture(self, body):
        handle = tempfile.NamedTemporaryFile(
            "w",
            suffix=".xml",
            delete=False,
        )

        with handle:
            handle.write(body)

        self.addCleanup(Path(handle.name).unlink)

        return handle.name

    def test_unavailable_warns_and_succeeds(self):
        with patch.object(
            monitor,
            "fetch_results",
            side_effect=monitor.OBSUnavailable(
                "Server returned an error: HTTP Error 401 "
                "(after 3 attempts)"
            ),
        ):
            code, out, err = self.run_main()

        self.assertEqual(code, 2)
        self.assertIn("::warning::", out)
        self.assertIn("OBS results unavailable", err)

    def test_unavailable_fails_when_strict(self):
        with patch.object(
            monitor,
            "fetch_results",
            side_effect=monitor.OBSUnavailable("401"),
        ):
            code, out, _ = self.run_main("--strict")

        self.assertEqual(code, 1)
        self.assertNotIn("::warning::", out)

    def test_unavailable_records_the_blind_run(self):
        summary = Path(self.fixture(""))

        with patch.object(
            monitor,
            "fetch_results",
            side_effect=monitor.OBSUnavailable("401"),
        ):
            self.run_main(
                GITHUB_STEP_SUMMARY=str(summary)
            )

        self.assertIn(
            "could not be read",
            summary.read_text(),
        )

    def test_missing_credentials_fails(self):
        with patch.object(
            monitor,
            "fetch_results",
            side_effect=monitor.OBSCredentialsMissing(
                "Password required for user noeltz"
            ),
        ):
            code, _, err = self.run_main()

        self.assertEqual(code, 1)
        self.assertIn("credentials unusable", err)

    def test_rejected_credentials_fail_with_guidance(self):
        with patch.object(
            monitor,
            "fetch_results",
            side_effect=monitor.OBSCredentialsRejected(
                "Server returned an error: HTTP Error 401 "
                "(after 3 attempts)"
            ),
        ):
            code, out, err = self.run_main()

        self.assertEqual(code, 1)
        self.assertNotIn("::warning::", out)
        self.assertIn("rejected the credentials", err)
        self.assertIn("OBS_PASSWORD", err)

    def test_refused_request_fails(self):
        with patch.object(
            monitor,
            "fetch_results",
            side_effect=monitor.OBSError(
                "Server returned an error: HTTP Error 400"
            ),
        ):
            code, _, err = self.run_main()

        self.assertEqual(code, 1)
        self.assertIn("request refused", err)

    def test_unreadable_xml_fails(self):
        with patch.object(
            monitor,
            "fetch_results",
            side_effect=monitor.ET.ParseError(
                "no element found: line 1, column 0"
            ),
        ):
            code, _, err = self.run_main()

        self.assertEqual(code, 1)
        self.assertIn("unreadable XML", err)

    def test_fixture_stays_offline(self):
        with patch.object(
            monitor,
            "fetch_results",
            side_effect=AssertionError("contacted OBS"),
        ):
            code, out, _ = self.run_main(
                "--fixture",
                self.fixture(self.results_xml("succeeded")),
            )

        self.assertEqual(code, 0)
        self.assertIn("No OBS build errors", out)

    def test_fixture_reports_a_failed_package(self):
        with patch.object(
            monitor,
            "fetch_results",
            side_effect=AssertionError("contacted OBS"),
        ):
            code, _, err = self.run_main(
                "--fixture",
                self.fixture(self.results_xml("failed")),
            )

        self.assertEqual(code, 1)
        self.assertIn("OBS build errors detected", err)


if __name__ == "__main__":
    unittest.main()
