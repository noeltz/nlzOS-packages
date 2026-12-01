# Adding a package to nlzOS-packages

1. Copy the package template to `packages/PACKAGE`.
2. Rename `package.spec` and `package.changes` to match the package name.
3. Configure the upstream repository and tracking policy.
4. Select an upstream release.
5. Resolve its exact Git commit.
6. Download the source archive and calculate its SHA-256 checksum.
7. Create `upstream.lock` with the version, revision, checksum and tag.
8. Create the `_service` checksum verification configuration.
9. Complete the RPM spec, including build dependencies and installed files.
10. Add an initial changelog entry.
11. Run the updater and synchronization scripts in dry-run mode.
12. Commit and push the package directory.
13. Monitor the initial OBS build.
14. Install and verify the resulting RPM.

New packages are automatically discovered by the update, synchronization and monitoring scripts.

The current automation supports one downloaded source archive per package and dotted numeric upstream versions. Packages with different requirements may need manual maintenance or extensions to the infrastructure.
