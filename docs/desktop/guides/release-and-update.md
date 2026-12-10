# Desktop release and online update

Releases are built and published by GitHub Actions. A tag push is the release
switch: it builds every desktop target, publishes a GitHub Release, and uploads
the signed updater manifest. No local release script or manual asset upload is
required.

The mandatory versioning, verification, and rollback rules live in the
[desktop release standard](release-standard.md).

The app checks for updates 15 seconds after launch and every 30 minutes,
pre-downloads a signed release in the background, then asks the user to restart.
It reads the manifest from:

```text
https://github.com/wxsimon2022/metaontic-commerce/releases/latest/download/latest.json
```

## What the pipeline builds

| Target | Artifacts |
| --- | --- |
| macOS Apple Silicon | `.dmg`, signed `.app.tar.gz` + `.sig` |
| macOS Intel | `.dmg`, signed `.app.tar.gz` + `.sig` |
| Windows x64 | NSIS `.exe` + `.sig` |
| All platforms | `latest.json` updater manifest |

The workflow fails if the tag does not match both `surfaces/gui/src-tauri/tauri.conf.json`
and `pyproject.toml`, so an installed app can never see a phantom update.

## One-time repository setup

The updater signature is independent of Apple notarization and Windows
Authenticode. Configure these repository secrets before the first release:

| Secret | Purpose |
| --- | --- |
| `TAURI_SIGNING_PRIVATE_KEY` | Contents of the Tauri updater private key |
| `TAURI_SIGNING_PRIVATE_KEY_PASSWORD` | Password for that key |

Use the key that matches `plugins.updater.pubkey` in `tauri.conf.json`. The key is
the trust root for every later update; back it up and never commit it.

Apple signing and notarization are optional. When these secrets exist, the macOS
build is signed and notarized:

```text
APPLE_CERTIFICATE
APPLE_CERTIFICATE_PASSWORD
APPLE_SIGNING_IDENTITY
APPLE_API_KEY_CONTENT
APPLE_API_KEY
APPLE_API_ISSUER
```

Without them the macOS build is unsigned: it still installs and auto-updates, but
the first launch requires right-click → Open or `xattr -cr`. Windows builds are
currently unsigned and may show a SmartScreen warning.

Set the updater secrets from a local key file without printing them:

```bash
gh secret set TAURI_SIGNING_PRIVATE_KEY -R wxsimon2022/metaontic-commerce \
  < ~/.tauri/metaontic-updater.key
gh secret set TAURI_SIGNING_PRIVATE_KEY_PASSWORD -R wxsimon2022/metaontic-commerce
```

Check the configured names with `gh secret list -R wxsimon2022/metaontic-commerce`
(values are never shown).

## Publish a release

1. Bump the version in both files:

```text
surfaces/gui/src-tauri/tauri.conf.json
pyproject.toml
```

2. Commit the version bump and push `master`:

```bash
git add surfaces/gui/src-tauri/tauri.conf.json pyproject.toml
git commit -m "release: v0.3.6"
git push origin master
```

3. Tag and push the tag:

```bash
git tag v0.3.6
git push origin v0.3.6
```

4. Follow the run:

```bash
gh run watch --repo wxsimon2022/metaontic-commerce
```

The release job publishes the GitHub Release automatically (`draft: false`). Do
not create the release or upload assets by hand.

A manual `workflow_dispatch` run builds and uploads workflow artifacts only; it
does not publish a release.

## Verify a release

```bash
gh release view v0.3.6 -R wxsimon2022/metaontic-commerce
curl -fsSL https://github.com/wxsimon2022/metaontic-commerce/releases/latest/download/latest.json
```

Confirm:

1. `latest.json` exists and its `version` matches the tag.
2. Every platform entry has a non-empty `signature` and a URL on the same tag.
3. The macOS and Windows assets are attached to the release.
4. A previous install sees the update, downloads it, and restarts into the new
   version with sessions and the sidecar intact.

Settings also has a manual **Check for updates** action.

## Rollback

Do not move or reuse a published tag. Ship a new patch version instead; the
newest published (non-draft, non-prerelease) GitHub Release is what installed
apps poll. If a release is broken, mark it as a prerelease or delete it and
publish a fixed patch version with a higher tag.

## Local builds

`packaging/build_dmg.sh` and `packaging/build_windows.ps1` remain available for
local debugging, but pipeline releases do not depend on them being run on a
maintainer machine. If `TAURI_SIGNING_PRIVATE_KEY` or
`TAURI_SIGNING_PRIVATE_KEY_PATH` is present, the build scripts enable updater
artifacts automatically.

## Platform notes

- macOS updates use the signed `.app.tar.gz`, not the `.dmg`.
- Windows updates use the NSIS `.exe` in passive mode.
- Desktop releases currently ship Windows and macOS only; Linux is not part of
  the release pipeline.
- The original OpenWorker app trusts a different updater public key and cannot
  auto-update into these builds. Ship the first build as a manual install.
