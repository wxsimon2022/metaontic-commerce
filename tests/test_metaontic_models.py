from __future__ import annotations

from types import SimpleNamespace

import pytest

from coworker import metaontic
from coworker.images import ImageService
from coworker.secrets import SecretStore
from coworker.videos import VideoSettingsService


def test_list_models_uses_the_fixed_endpoint_and_filters_by_channel(monkeypatch):
    seen: dict[str, object] = {}

    def fake_get(url, headers=None, timeout=None):
        seen.update(url=url, headers=headers or {}, timeout=timeout)
        return SimpleNamespace(
            status_code=200,
            json=lambda: {"data": [
                {"id": "deepseekv4pro", "object": "model"},
                {"id": "deepseekv4pro", "object": "model"},
                {"id": "doubao-seedream-5-5-261028", "object": "model"},
                {"id": "doubao-seedance-2-0-fast-260128", "object": "model"},
                {"id": "text-embedding-3-large", "object": "model"},
                {"id": "doubao-seedream-disabled", "object": "model", "status": "disabled"},
            ]},
        )

    monkeypatch.setattr(metaontic.httpx, "get", fake_get)
    chat = metaontic.list_models("sk-image-only", "chat")
    image = metaontic.list_models("sk-image-only", "image")
    video = metaontic.list_models("sk-image-only", "video")

    assert chat == {"ok": True, "models": ["deepseekv4pro"]}
    assert image == {"ok": True, "models": ["doubao-seedream-5-5-261028"]}
    assert video == {"ok": True, "models": ["doubao-seedance-2-0-fast-260128"]}
    assert seen["url"] == "https://ai.bileego.com/v1/models"
    assert seen["headers"]["Authorization"] == "Bearer sk-image-only"


def test_list_models_requires_a_key(monkeypatch):
    monkeypatch.setattr(metaontic.httpx, "get", lambda *args, **kwargs: pytest.fail("network should not be called"))
    assert metaontic.list_models("", "chat")["ok"] is False


def test_list_models_rejects_an_unknown_channel(monkeypatch):
    monkeypatch.setattr(metaontic.httpx, "get", lambda *args, **kwargs: pytest.fail("network should not be called"))
    assert metaontic.list_models("sk-key", "audio")["ok"] is False


def test_list_models_skips_retired_models(monkeypatch):
    monkeypatch.setattr(
        metaontic.httpx,
        "get",
        lambda *args, **kwargs: SimpleNamespace(
            status_code=200,
            json=lambda: {"data": [
                {"id": "GLM-5.3", "object": "model"},
                {"id": "GLM-old", "object": "model", "shutdown_date": "2020-01-01"},
                {"id": "doubao-seedream-old", "object": "model", "retires_at": "2020-01-01"},
            ]},
        ),
    )

    assert metaontic.list_models("sk-key", "chat") == {"ok": True, "models": ["GLM-5.3"]}
    assert metaontic.list_models("sk-key", "image") == {"ok": True, "models": []}


def test_image_key_wins_over_the_chat_provider_key(tmp_path):
    secrets = SecretStore(tmp_path / "secrets.json")
    secrets.put(
        "provider:newapi",
        {"api_key": "sk-chat", "base_url": "https://ai.bileego.com/v1"},
    )
    secrets.put(
        "images:default",
        {"api_key": "sk-image", "base_url": "https://ai.bileego.com/v1", "model": "seedream-x"},
    )

    settings = ImageService(secrets, tmp_path / "images").settings()

    assert settings.api_key == "sk-image"


def test_video_key_is_stored_separately_and_never_returned(tmp_path):
    secrets = SecretStore(tmp_path / "secrets.json")
    service = VideoSettingsService(secrets)

    saved = service.save_settings(
        {"api_key": "sk-video", "base_url": "https://ai.bileego.com/v1", "model": "video-x"}
    )

    assert saved["ok"] is True
    assert saved["has_key"] is True
    assert saved["key_hint"] == "••••••••"
    assert "sk-video" not in str(saved)
    assert service.settings().api_key == "sk-video"
