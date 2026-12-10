#!/usr/bin/env python3
"""Compose the Tauri updater manifest (latest.json) from staged release artifacts.

Run by the release CI job after all platform builds are staged in one directory:

    python3 make_update_manifest.py --version 0.1.2 --tag v0.1.2 \
        --repo andrewyng/aisuite --dist dist/ --out dist/latest.json

For a static host, pass the stable asset base URL:

    python3 make_update_manifest.py --version 0.1.2 --tag v0.1.2 \
        --base-url https://dl.example.com/metaontic/v0.1.2 \
        --dist dist/ --out dist/latest.json

Looks for the updater artifacts by their STABLE names (the same names release.yml
uploads):

    OpenWorker-macos-arm64.app.tar.gz(.sig)   -> platforms["darwin-aarch64"]
    OpenWorker-macos-x64.app.tar.gz(.sig)     -> platforms["darwin-x86_64"]
    OpenWorker-windows-setup.exe(.sig)        -> platforms["windows-x86_64"]

URLs point at the TAG-pinned download path (releases/download/<tag>/<asset>), never at
`latest/` — a manifest must reference exactly the artifacts it shipped with, or a
half-published release would mix versions. Platforms whose artifact or .sig is missing
are SKIPPED with a warning (e.g. a mac-only hotfix release), so shipped apps on other
platforms simply see no update rather than a broken one.

The MetaOntic desktop app reads the manifest from the latest GitHub Release:
`https://github.com/<repo>/releases/latest/download/latest.json`.
"""

from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import sys
from collections.abc import Callable

# stable asset name -> Tauri platform key
ARTIFACTS = {
    "OpenWorker-macos-arm64.app.tar.gz": "darwin-aarch64",
    "OpenWorker-macos-x64.app.tar.gz": "darwin-x86_64",
    "OpenWorker-windows-setup.exe": "windows-x86_64",
}


def collect_artifacts(dist: pathlib.Path) -> list[tuple[str, str, pathlib.Path]]:
    """Return (asset, platform, signature path) for every signed staged artifact."""
    entries: list[tuple[str, str, pathlib.Path]] = []
    for asset, platform in ARTIFACTS.items():
        artifact = dist / asset
        sig = dist / (asset + ".sig")
        if not artifact.exists():
            print(
                f"warning: {asset} not in {dist} — skipping {platform}",
                file=sys.stderr,
            )
            continue
        if not sig.exists():
            print(
                f"warning: {asset} has no .sig — skipping {platform} (unsigned updates never install)",
                file=sys.stderr,
            )
            continue
        entries.append((asset, platform, sig))
    return entries


def build_manifest(
    *,
    version: str,
    notes: str,
    entries: list[tuple[str, str, pathlib.Path]],
    url_for: Callable[[str], str],
) -> dict[str, object]:
    """Build the Tauri updater JSON document for the staged artifacts."""
    platforms = {
        platform: {
            "signature": sig.read_text().strip(),
            "url": url_for(asset),
        }
        for asset, platform, sig in entries
    }
    return {
        "version": version,
        "notes": notes,
        "pub_date": datetime.datetime.now(datetime.timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z"),
        "platforms": platforms,
    }


def write_manifest(out: pathlib.Path, manifest: dict[str, object]) -> None:
    out.write_text(json.dumps(manifest, indent=2) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--version", required=True, help="bare version, e.g. 0.1.2")
    ap.add_argument(
        "--tag", required=True, help="git tag the assets live under, e.g. v0.1.2"
    )
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--repo", help="GitHub owner/name, e.g. andrewyng/aisuite"
    )
    source.add_argument(
        "--base-url",
        help="stable asset base URL; {tag} and {version} are expanded if present",
    )
    source.add_argument(
        "--url-template",
        help="full URL template; {tag}, {version}, and {asset} are expanded",
    )
    ap.add_argument(
        "--dist", required=True, type=pathlib.Path, help="staged artifacts dir"
    )
    ap.add_argument("--out", required=True, type=pathlib.Path)
    ap.add_argument(
        "--notes", default="", help="release notes line shown in the update prompt"
    )
    args = ap.parse_args()

    entries = collect_artifacts(args.dist)

    if not entries:
        print(
            "error: no signed updater artifacts found — refusing to write an empty manifest",
            file=sys.stderr,
        )
        return 1

    if args.repo:
        url_for = lambda asset: (  # noqa: E731
            f"https://github.com/{args.repo}/releases/download/{args.tag}/{asset}"
        )
    elif args.base_url:
        base = args.base_url.format(tag=args.tag, version=args.version).rstrip("/")
        url_for = lambda asset: f"{base}/{asset}"  # noqa: E731
    else:
        template = args.url_template
        if "{asset}" not in template:
            print("error: --url-template must contain {asset}", file=sys.stderr)
            return 2
        url_for = lambda asset: template.format(  # noqa: E731
            tag=args.tag, version=args.version, asset=asset
        )

    manifest = build_manifest(
        version=args.version,
        notes=args.notes,
        entries=entries,
        url_for=url_for,
    )
    write_manifest(args.out, manifest)
    print(f"wrote {args.out} ({', '.join(sorted(manifest['platforms']))})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
