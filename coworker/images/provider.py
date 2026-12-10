"""HTTP client for the New API-compatible Seedream task protocol.

The protocol is deliberately small: submit an asynchronous task, poll its state, then read
its artifacts. This module owns only that public HTTP contract.
"""

from __future__ import annotations

import base64
import json
from typing import Any, Optional
from urllib.parse import quote, urlsplit

import httpx

from .models import (
    FAILED_STATES,
    SUCCESS_STATES,
    ImageProviderError,
    ImageRequest,
    ImageSettings,
)

_MAX_IMAGE_BYTES = 25 * 1024 * 1024


def _nested_dict(data: Any) -> dict[str, Any]:
    return data if isinstance(data, dict) else {}


def _first(*values: Any) -> Any:
    for value in values:
        if value not in (None, ""):
            return value
    return None


def _upstream_message(data: Any) -> str:
    payload = _nested_dict(data)
    error = payload.get("error")
    if isinstance(error, dict):
        message = _first(error.get("message"), error.get("code"), error.get("type"))
        if message:
            return str(message)
    if isinstance(error, str) and error.strip():
        return error.strip()
    return str(_first(payload.get("message"), payload.get("fail_reason"), payload.get("detail"), ""))


def _status_of(data: Any) -> str:
    payload = _nested_dict(data)
    nested = _nested_dict(payload.get("data"))
    task = _nested_dict(payload.get("task"))
    status = _first(payload.get("status"), payload.get("state"), nested.get("status"), task.get("status"))
    return str(status or "processing").strip().lower()


def _task_id_of(data: Any) -> str:
    payload = _nested_dict(data)
    nested = _nested_dict(payload.get("data"))
    task = _nested_dict(payload.get("task"))
    return str(_first(payload.get("task_id"), payload.get("id"), nested.get("task_id"), nested.get("id"), task.get("task_id"), task.get("id"), "")).strip()


def _artifact_urls(data: Any) -> list[str]:
    payload = _nested_dict(data)
    nested = _nested_dict(payload.get("data"))
    candidates = [payload.get("artifacts"), nested.get("artifacts")]
    urls: list[str] = []
    for items in candidates:
        if not isinstance(items, list):
            continue
        for item in items:
            entry = _nested_dict(item)
            kind = str(entry.get("type") or entry.get("kind") or "")
            url = _first(entry.get("content_url"), entry.get("url"), entry.get("download_url"))
            if url and ("image" in kind.lower() or not kind):
                text = str(url).strip()
                if text.startswith(("http://", "https://", "data:image/")):
                    urls.append(text)
    if urls:
        return urls
    for key in ("image_url", "image", "url", "output"):
        value = _first(payload.get(key), nested.get(key))
        if isinstance(value, list) and value:
            value = value[0]
        if isinstance(value, str) and value.startswith(("http://", "https://", "data:image/")):
            urls.append(value)
    return urls


def _mime_and_ext(content: bytes, content_type: str = "") -> tuple[str, str]:
    lowered = content_type.lower().split(";", 1)[0].strip()
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", ".png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", ".jpg"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp", ".webp"
    if content.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif", ".gif"
    if lowered.startswith("image/"):
        ext = {
            "image/png": ".png",
            "image/jpeg": ".jpg",
            "image/jpg": ".jpg",
            "image/webp": ".webp",
            "image/gif": ".gif",
        }.get(lowered, ".img")
        return lowered, ext
    raise ImageProviderError("上游返回的结果不是可识别的图片。", code="invalid_image")


class ImageProvider:
    def __init__(
        self,
        settings: ImageSettings,
        *,
        client: Optional[httpx.Client] = None,
        owns_client: bool = False,
    ) -> None:
        self.settings = settings
        self._client = client or httpx.Client(timeout=120.0, follow_redirects=True)
        self._owns_client = owns_client or client is None

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _join(self, path: str) -> str:
        raw = (path or "").strip()
        if raw.startswith(("http://", "https://")):
            return raw
        base = self.settings.base_url.rstrip("/")
        suffix = raw if raw.startswith("/") else f"/{raw}"
        if base.endswith("/v1") and suffix.startswith("/v1/"):
            suffix = suffix[3:]
        return base + suffix

    def _query_path(self, task_id: str) -> str:
        path = self.settings.query_path
        encoded = quote(task_id, safe="")
        if "{task_id}" in path:
            return path.replace("{task_id}", encoded)
        return path.rstrip("/") + "/" + encoded

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.settings.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _json(self, response: httpx.Response, operation: str) -> dict[str, Any]:
        try:
            data = response.json()
        except (ValueError, json.JSONDecodeError):
            data = {"raw": response.text[:2000]}
        if response.status_code >= 400:
            message = _upstream_message(data) or f"图片服务返回 HTTP {response.status_code}"
            raise ImageProviderError(message, status_code=response.status_code, code="upstream_http_error")
        if not isinstance(data, dict):
            raise ImageProviderError(f"图片服务{operation}返回了无法识别的数据。", code="invalid_response")
        return data

    def submit(self, request: ImageRequest) -> str:
        body: dict[str, Any] = {
            "model": self.settings.model,
            "prompt": request.prompt,
            "size": request.size,
            "n": 1,
            "response_format": "url",
            "watermark": False,
        }
        if request.seed is not None:
            body["seed"] = request.seed
        if request.reference_images:
            body["image"] = list(request.reference_images)
        try:
            response = self._client.post(
                self._join(self.settings.submit_path),
                headers=self._headers(),
                json=body,
                timeout=120.0,
            )
        except httpx.HTTPError as exc:
            raise ImageProviderError(f"无法连接图片服务：{exc}", code="network_error") from exc
        data = self._json(response, "提交任务")
        task_id = _task_id_of(data)
        if not task_id:
            raise ImageProviderError("图片服务没有返回任务 ID，无法确认任务是否创建。", code="missing_task_id")
        return task_id

    def get_task(self, task_id: str) -> dict[str, Any]:
        try:
            response = self._client.get(
                self._join(self._query_path(task_id)),
                headers=self._headers(),
                timeout=30.0,
            )
        except httpx.HTTPError as exc:
            raise ImageProviderError(f"查询图片任务失败：{exc}", code="network_error") from exc
        return self._json(response, "查询任务")

    def get_artifacts(self, task_id: str) -> list[str]:
        path = self._query_path(task_id).rstrip("/") + "/artifacts"
        try:
            response = self._client.get(
                self._join(path),
                headers=self._headers(),
                timeout=60.0,
            )
        except httpx.HTTPError as exc:
            raise ImageProviderError(f"读取图片结果失败：{exc}", code="network_error") from exc
        urls = _artifact_urls(self._json(response, "读取结果"))
        if not urls:
            raise ImageProviderError("任务已完成，但图片服务没有返回可用图片。", code="missing_artifact")
        return urls

    def download(self, url: str) -> tuple[bytes, str, str]:
        if url.startswith("data:image/"):
            try:
                header, payload = url.split(",", 1)
                mime = header[5:].split(";", 1)[0] or "image/png"
                content = base64.b64decode(payload, validate=True)
            except (ValueError, TypeError) as exc:
                raise ImageProviderError("图片结果的内联数据无法解码。", code="invalid_image") from exc
            if len(content) > _MAX_IMAGE_BYTES:
                raise ImageProviderError("图片结果超过 25 MB 限制。", code="image_too_large")
            mime, ext = _mime_and_ext(content, mime)
            return content, mime, ext

        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ImageProviderError("图片结果地址不是有效的 HTTP(S) 地址。", code="invalid_image_url")
        try:
            response = self._client.get(url, timeout=120.0)
        except httpx.HTTPError as exc:
            raise ImageProviderError(f"下载生成图片失败：{exc}", code="download_error") from exc
        if response.status_code >= 400:
            raise ImageProviderError(f"下载生成图片失败：HTTP {response.status_code}", code="download_error")
        declared = response.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > _MAX_IMAGE_BYTES:
            raise ImageProviderError("图片结果超过 25 MB 限制。", code="image_too_large")
        content = response.content
        if len(content) > _MAX_IMAGE_BYTES:
            raise ImageProviderError("图片结果超过 25 MB 限制。", code="image_too_large")
        mime, ext = _mime_and_ext(content, response.headers.get("content-type", ""))
        return content, mime, ext

    def verify(self) -> dict[str, Any]:
        try:
            response = self._client.get(
                self._join("/v1/models"),
                headers={"Authorization": f"Bearer {self.settings.api_key}", "Accept": "application/json"},
                timeout=20.0,
            )
        except httpx.HTTPError as exc:
            return {"ok": False, "error": f"无法连接图片服务：{exc}"}
        if response.status_code >= 400:
            try:
                data = response.json()
            except ValueError:
                data = {"raw": response.text[:1000]}
            return {
                "ok": False,
                "error": _upstream_message(data) or f"图片服务返回 HTTP {response.status_code}",
            }
        return {"ok": True}


def status_from_task(data: dict[str, Any]) -> str:
    return _status_of(data)


def is_success_status(status: str) -> bool:
    return status in SUCCESS_STATES


def is_failed_status(status: str) -> bool:
    return status in FAILED_STATES


def task_error(data: dict[str, Any]) -> str:
    return _upstream_message(data) or "图片生成失败。"


def artifact_urls(data: dict[str, Any]) -> list[str]:
    return _artifact_urls(data)
