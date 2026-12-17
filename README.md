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

## License

Individual packaged applications retain their respective upstream licenses.