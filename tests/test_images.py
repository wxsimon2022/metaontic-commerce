from __future__ import annotations

import base64
import inspect

import httpx
import pytest

from coworker.images import ImageProviderError, ImageService, image_tools
from coworker.images.models import image_size
from coworker.images.provider import ImageProvider
from coworker.secrets import SecretStore

_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def _service(tmp_path, handler):
    secrets = SecretStore(tmp_path / "secrets.json")
    secrets.put(
        "images:default",
        {
            "api_key": "sk-image-test",
            "base_url": "https://images.example",
            "model": "doubao-seedream-test",
        },
    )
    transport = httpx.MockTransport(handler)

    def factory(settings):
        client = httpx.Client(transport=transport, follow_redirects=True)
        return ImageProvider(settings, client=client, owns_client=True)

    return ImageService(secrets, tmp_path / "images", provider_factory=factory)


def test_image_settings_never_return_the_api_key(tmp_path):
    secrets = SecretStore(tmp_path / "secrets.json")
    service = ImageService(secrets, tmp_path / "images")

    saved = service.save_settings(
        {"api_key": "sk-secret-value", "base_url": "https://images.example", "model": "seedream-test"}
    )

    assert saved["ok"] is True
    assert saved["has_key"] is True
    assert saved["key_hint"] == "sk-s…alue"
    assert "api_key" not in saved
    assert "sk-secret-value" not in str(saved)
    assert service.public_settings()["key_source"] == "store"


def test_image_service_reuses_the_newapi_provider_credentials(tmp_path):
    secrets = SecretStore(tmp_path / "secrets.json")
    secrets.put(
        "provider:newapi",
        {"api_key": "sk-newapi-shared", "base_url": "https://gateway.example/v1"},
    )
    service = ImageService(secrets, tmp_path / "images")

    settings = service.settings()

    assert settings.api_key == "sk-newapi-shared"
    assert settings.base_url == "https://gateway.example/v1"
    assert service.public_settings()["key_source"] == "store"


def test_submit_poll_and_download_artifact(tmp_path):
    seen: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path))
        if request.method == "POST" and request.url.path == "/v1/tasks/doubao":
            body = request.read().decode()
            assert '"model":"doubao-seedream-test"' in body
            assert '"size":"1024x1024"' in body
            return httpx.Response(200, json={"task_id": "upstream-1", "status": "queued"})
        if request.method == "GET" and request.url.path == "/v1/tasks/upstream-1":
            return httpx.Response(200, json={"task_id": "upstream-1", "status": "succeeded"})
        if request.method == "GET" and request.url.path == "/v1/tasks/upstream-1/artifacts":
            return httpx.Response(
                200,
                json={"artifacts": [{"type": "image", "content_url": "https://cdn.example/result.png"}]},
            )
        if request.method == "GET" and request.url.host == "cdn.example":
            return httpx.Response(200, content=_PNG, headers={"content-type": "image/png"})
        return httpx.Response(404, json={"error": {"message": "not found"}})

    service = _service(tmp_path, handler)
    submitted = service.submit({"prompt": "a clean landscape photo", "ratio": "1:1", "quality": "preview"})

    assert submitted["ok"] is True
    task_id = submitted["task"]["id"]
    refreshed = service.refresh(task_id)

    assert refreshed["ok"] is True
    task = refreshed["task"]
    assert task["status"] == "succeeded"
    assert task["image_url"] == "https://cdn.example/result.png"
    found = service.image_file(task_id)
    assert found is not None
    path, mime = found
    assert path.read_bytes() == _PNG
    assert mime == "image/png"
    assert ("POST", "/v1/tasks/doubao") in seen
    assert ("GET", "/v1/tasks/upstream-1") in seen


def test_failed_task_is_terminal_and_keeps_the_reason(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, json={"id": "upstream-2"})
        return httpx.Response(200, json={"status": "failed", "fail_reason": "content policy"})

    service = _service(tmp_path, handler)
    submitted = service.submit({"prompt": "test", "ratio": "16:9"})
    task = service.refresh(submitted["task"]["id"])["task"]

    assert task["status"] == "failed"
    assert task["error"] == "content policy"
    assert task["completed_at"] is not None


def test_upstream_http_error_is_reported_without_key(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "invalid key"}})

    service = _service(tmp_path, handler)
    result = service.submit({"prompt": "test"})

    assert result["ok"] is False
    assert "invalid key" in result["error"]
    assert "sk-image-test" not in result["error"]


def test_image_generation_is_approval_gated_and_sizes_match_quality(tmp_path):
    service = ImageService(SecretStore(tmp_path / "secrets.json"), tmp_path / "images")
    tools = {tool.__name__: tool for tool in image_tools(service)}

    assert tools["image_generate"].__aisuite_tool_metadata__.requires_approval is True
    assert tools["image_status"].__aisuite_tool_metadata__.requires_approval is False
    assert tools["image_list"].__aisuite_tool_metadata__.requires_approval is False
    schema = tools["image_generate"].__coworker_schema__["function"]
    assert "exactly once" in schema["description"]
    assert inspect.signature(tools["image_generate"]).parameters["quality"].default == "high"
    assert image_size("9:16", "preview") == "800x1424"
    assert image_size("9:16", "high") == "1584x2816"


def test_invalid_ratio_is_rejected_before_network(tmp_path):
    service = _service(tmp_path, lambda request: pytest.fail("network should not be called"))

    result = service.submit({"prompt": "test", "ratio": "7:5"})

    assert result["ok"] is False
    assert "ratio" in result["error"]


def test_provider_download_rejects_non_images():
    settings = ImageService(SecretStore("/tmp/nonexistent-openworker-secrets.json"), "/tmp/unused-images").settings()
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, content=b"not an image", headers={"content-type": "text/plain"})
    )
    provider = ImageProvider(settings, client=httpx.Client(transport=transport), owns_client=True)
    try:
        with pytest.raises(ImageProviderError):
            provider.download("https://cdn.example/not-image.txt")
    finally:
        provider.close()
