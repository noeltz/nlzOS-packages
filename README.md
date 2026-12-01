# nlzOS-packages

Automatically maintained RPM packages for openSUSE Tumbleweed.

Packaging recipes are maintained on GitHub and synchronized to the openSUSE Build Service using GitHub Actions. OBS handles compilation, dependency resolution, automatic rebuilds, signing and repository publication.

## Repository

- Distribution: openSUSE Tumbleweed
- Architecture: x86_64
- OBS project: [home:noeltz:nlzOS-packages](https://build.opensuse.org/project/show/home:noeltz:nlzOS-packages)

## Installation

Add the repository:

```bash
sudo zypper ar -f -p 120 \
  https://download.opensuse.org/repositories/home:/noeltz:/nlzOS-packages/openSUSE_Tumbleweed/ \
  nlzOS-packages

sudo zypper refresh nlzOS-packages
```

Verify the repository signing key before trusting it.

## Available packages

| Package | Description |
|---|---|
| qtengine | Configurable Qt5 and Qt6 platform theme |

Install QtEngine:

```bash
sudo zypper install qtengine
```

Packages are updated through the normal Tumbleweed update process:

```bash
sudo zypper dup
```

## Infrastructure

- GitHub: Packaging recipes and automation
- OBS: Builds, signing and package distribution
- Python: Package synchronization
- RPM: Native package format

Upstream sources are pinned to exact Git commits and verified using SHA-256 checksums.

## Development

Each package has its own directory under `packages/`, containing its RPM spec, changelog, source configuration and upstream lock file.

Synchronize packages locally:

```bash
python scripts/sync.py --dry-run
python scripts/sync.py
```

Packaging changes pushed to the main branch are automatically synchronized to OBS.

## License

Individual packaged applications retain their respective upstream licenses.
