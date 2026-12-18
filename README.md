# nlzOS-packages

RPM recipes for nlzOS desktop packages, built and published by the openSUSE
Build Service.

**Goal:** build and publish only those packages that no official openSUSE or
vendor repository provides, so the installer can add them like any other
package.

Packaging recipes are maintained on GitHub and synchronized to the openSUSE
Build Service using GitHub Actions. OBS handles compilation, dependency
resolution, automatic rebuilds, signing, and repository publication. The
nlzOS installer consumes this repository through its bundled configuration.

Related repositories: [nlzOS](https://github.com/noeltz/nlzOS),
[dotfiles](https://github.com/noeltz/dotfiles), and
[nlzOS-cc](https://github.com/noeltz/nlzOS-cc).

## Quick start

Add the repository:

```bash
sudo zypper ar -f -p 120 \
  https://download.opensuse.org/repositories/home:/noeltz:/nlzOS-packages/openSUSE_Tumbleweed/ \
  nlzOS-packages

sudo zypper refresh nlzOS-packages
```

> [!WARNING]
> Verify the repository signing key before trusting it.

Install QtEngine:

```bash
sudo zypper install qtengine
```

## Packages

| Package | Description |
|---|---|
| qtengine | Configurable Qt5 and Qt6 platform theme |

## Daily usage

Packages are updated through the normal Tumbleweed update process:

```bash
sudo zypper dup
```

## How it works

| Layer | Role |
|---|---|
| GitHub | Packaging recipes and automation |
| OBS | Builds, signing, and package distribution |
| Python | Package synchronization |
| RPM | Native package format |

| Property | Value |
|---|---|
| Distribution | openSUSE Tumbleweed |
| Architecture | x86_64 |
| OBS project | [home:noeltz:nlzOS-packages](https://build.opensuse.org/project/show/home:noeltz:nlzOS-packages) |

Upstream sources are pinned to exact Git commits and verified using SHA-256
checksums.

## Development

Each package has its own directory under `packages/`, containing its RPM
spec, changelog, source configuration and upstream lock file.

Install the pinned Python dependencies, preview an upstream update, and
synchronize packages:

```bash
python -m pip install -r requirements.txt
python scripts/update.py --package qtengine --dry-run
python scripts/sync.py --dry-run
python scripts/sync.py
```

Packaging changes pushed to the main branch are automatically synchronized
to OBS.

## Monitoring

A scheduled workflow reads the OBS build results and fails when a managed
package is `failed`, `unresolvable`, `broken` or missing. Pending and blocked
builds are not failures, so a green run does not prove the binaries are
published yet.

`scripts/monitor.py` retries the single API call three times with backoff,
because OBS and the authentication in front of it occasionally reject a valid
session. Its exit codes separate a package problem from a monitoring problem:

| Exit | Meaning | Scheduled run | `workflow_dispatch` |
|---|---|---|---|
| 0 | healthy, or still building | success | success |
| 1 | a package failed, OBS refused the request, or the credentials are missing or rejected | failure | failure |
| 2 | OBS stayed unreadable after the retries, so the run proved nothing | warning | failure |

A scheduled run therefore never reports a transient OBS outage as a package
failure; it prints a warning annotation and a step summary that says
monitoring was blind. Only genuinely transient statuses stay warnings: the
5xx family, 408, 429, and timeouts. A 401 or 403 is retried too, because the
authentication in front of OBS is not always instant, but one that survives
every attempt is a stale or revoked secret: that run fails and names
`OBS_USERNAME` and `OBS_PASSWORD`, because only a person can fix it.

Manual runs pass `--strict`, so a deliberate check of the credentials and the
API fails instead of warning.

To check a local OBS result file without contacting OBS, an XML dump works:

```bash
python scripts/monitor.py --fixture /absolute/path/results.xml
```

## License

Individual packaged applications retain their respective upstream licenses.