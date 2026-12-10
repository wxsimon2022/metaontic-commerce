import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "packaging" / "make_update_manifest.py"


def _artifact(dist: Path, name: str, signature: str = "test-signature") -> None:
    (dist / name).write_bytes(b"artifact")
    (dist / f"{name}.sig").write_text(signature + "\n")


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def test_base_url_generates_version_pinned_links(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    out = tmp_path / "latest.json"
    dist.mkdir()
    _artifact(dist, "OpenWorker-macos-arm64.app.tar.gz", "mac-sig")
    _artifact(dist, "OpenWorker-windows-setup.exe", "win-sig")

    result = _run(
        "--version",
        "1.2.3",
        "--tag",
        "v1.2.3",
        "--base-url",
        "https://github.com/wxsimon2022/metaontic-commerce/releases/download/{tag}",
        "--dist",
        str(dist),
        "--out",
        str(out),
    )

    assert result.returncode == 0, result.stderr
    manifest = json.loads(out.read_text())
    assert manifest["version"] == "1.2.3"
    assert manifest["platforms"]["darwin-aarch64"] == {
        "signature": "mac-sig",
        "url": "https://github.com/wxsimon2022/metaontic-commerce/releases/download/v1.2.3/OpenWorker-macos-arm64.app.tar.gz",
    }
    assert manifest["platforms"]["windows-x86_64"]["url"].endswith(
        "/v1.2.3/OpenWorker-windows-setup.exe"
    )


def test_url_template_can_use_asset_and_version(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    out = tmp_path / "latest.json"
    dist.mkdir()
    _artifact(dist, "OpenWorker-macos-x64.app.tar.gz")

    result = _run(
        "--version",
        "1.2.3",
        "--tag",
        "v1.2.3",
        "--url-template",
        "https://dl.example.com/{version}/{asset}",
        "--dist",
        str(dist),
        "--out",
        str(out),
    )

    assert result.returncode == 0, result.stderr
    manifest = json.loads(out.read_text())
    assert manifest["platforms"]["darwin-x86_64"]["url"] == (
        "https://dl.example.com/1.2.3/OpenWorker-macos-x64.app.tar.gz"
    )


def test_missing_signature_is_not_published(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    out = tmp_path / "latest.json"
    dist.mkdir()
    (dist / "OpenWorker-macos-arm64.app.tar.gz").write_bytes(b"artifact")

    result = _run(
        "--version",
        "1.2.3",
        "--tag",
        "v1.2.3",
        "--base-url",
        "https://dl.example.com",
        "--dist",
        str(dist),
        "--out",
        str(out),
    )

    assert result.returncode == 1
    assert "no signed updater artifacts" in result.stderr
    assert not out.exists()
