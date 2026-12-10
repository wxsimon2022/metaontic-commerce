"""Persistent image-generation service used by both REST and agent tools."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Optional

from ..secrets import SecretStore, state_dir, write_private_text
from .models import (
    DEFAULT_BASE_URL,
    DEFAULT_IMAGE_MODEL,
    DEFAULT_QUERY_PATH,
    DEFAULT_SUBMIT_PATH,
    FAILED_STATES,
    SUCCESS_STATES,
    TERMINAL_STATES,
    ImageProviderError,
    ImageRequest,
    ImageSettings,
    ImageTask,
    image_size,
)
from .provider import ImageProvider, artifact_urls, is_failed_status, is_success_status, status_from_task, task_error

PROFILE = "images:default"
NEWAPI_PROVIDER = "provider:newapi"
_MAX_REFERENCE_IMAGES = 4


def _private_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        try:
            path.chmod(0o700)
        except OSError:
            pass
    return path


def _private_bytes(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        if os.name != "nt":
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


class ImageService:
    def __init__(
        self,
        secrets: SecretStore,
        root: Optional[str | Path] = None,
        *,
        provider_factory: Optional[Callable[[ImageSettings], ImageProvider]] = None,
    ) -> None:
        self.secrets = secrets
        self.root = _private_dir(Path(root).expanduser() if root else state_dir() / "images")
        self._tasks_path = self.root / "tasks.json"
        self._lock = threading.RLock()
        self._provider_factory = provider_factory or (lambda settings: ImageProvider(settings))
        self._tasks: dict[str, ImageTask] = self._load_tasks()

    # -- settings -------------------------------------------------------------
    def _profile(self) -> dict[str, Any]:
        """Image settings with MetaOntic AI chat credentials as a legacy fallback.

        An image-specific key/endpoint always wins, so Settings can give images their own
        API key. Profiles created before that option existed keep working by borrowing the
        chat provider's values until the user enters an image-only key.
        """
        profile = dict(self.secrets.get(PROFILE) or {})
        provider = dict(self.secrets.get(NEWAPI_PROVIDER) or {})
        if not profile.get("base_url") and provider.get("base_url"):
            profile["base_url"] = provider["base_url"]
        if not profile.get("api_key") and provider.get("api_key"):
            profile["api_key"] = provider["api_key"]
        return profile

    def settings(self) -> ImageSettings:
        return ImageSettings.from_profile(self._profile())

    def public_settings(self) -> dict[str, Any]:
        return self.settings().public()

    def save_settings(self, fields: Optional[dict[str, Any]]) -> dict[str, Any]:
        fields = fields or {}
        base_url = str(fields.get("base_url", "")).strip() or DEFAULT_BASE_URL
        if not base_url.startswith(("http://", "https://")):
            return {"ok": False, "error": "服务地址必须以 http:// 或 https:// 开头。"}
        model = str(fields.get("model", "")).strip() or DEFAULT_IMAGE_MODEL
        submit_path = str(fields.get("submit_path", "")).strip() or DEFAULT_SUBMIT_PATH
        query_path = str(fields.get("query_path", "")).strip() or DEFAULT_QUERY_PATH
        if not submit_path.startswith("/") or not query_path.startswith("/"):
            return {"ok": False, "error": "任务路径必须以 / 开头。"}
        try:
            timeout_seconds = max(30, min(900, int(fields.get("timeout_seconds", 300))))
        except (TypeError, ValueError):
            return {"ok": False, "error": "等待时间必须是 30–900 秒。"}

        profile = dict(self.secrets.get(PROFILE) or {})
        profile.update(
            {
                "base_url": base_url,
                "model": model,
                "submit_path": submit_path,
                "query_path": query_path,
                "timeout_seconds": timeout_seconds,
            }
        )
        api_key = str(fields.get("api_key", "")).strip()
        if fields.get("clear_api_key"):
            profile.pop("api_key", None)
        elif api_key:
            profile["api_key"] = api_key
            profile["key_set_at"] = time.time()
        self.secrets.put(PROFILE, profile)
        return {"ok": True, **self.public_settings()}

    def verify(self, fields: Optional[dict[str, Any]]) -> dict[str, Any]:
        fields = fields or {}
        current = self._profile()
        merged = dict(current)
        for key in ("base_url", "model", "submit_path", "query_path", "timeout_seconds"):
            if key in fields and fields.get(key) not in (None, ""):
                merged[key] = fields[key]
        candidate_key = str(fields.get("api_key", "")).strip()
        if candidate_key:
            merged["api_key"] = candidate_key
        settings = ImageSettings.from_profile(merged)
        if not settings.api_key:
            return {"ok": False, "error": "请先填写图片服务 API 密钥。"}
        provider = self._provider_factory(settings)
        try:
            return provider.verify()
        finally:
            provider.close()

    # -- generation -----------------------------------------------------------
    def submit(self, payload: Optional[dict[str, Any]]) -> dict[str, Any]:
        payload = payload or {}
        settings = self.settings()
        if not settings.configured:
            return {"ok": False, "error": "请先在设置中填写图片服务 API 密钥。"}
        prompt = str(payload.get("prompt", "")).strip()
        if not prompt:
            return {"ok": False, "error": "请填写图片描述。"}
        if len(prompt) > 5000:
            return {"ok": False, "error": "图片描述不能超过 5000 字。"}
        ratio = str(payload.get("ratio", "1:1")).strip() or "1:1"
        quality = str(payload.get("quality", "preview")).strip() or "preview"
        try:
            size = image_size(ratio, quality)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        seed_raw = payload.get("seed")
        seed: Optional[int]
        if seed_raw in (None, ""):
            seed = None
        else:
            try:
                seed = int(seed_raw)
            except (TypeError, ValueError):
                return {"ok": False, "error": "seed 必须是整数。"}
            if seed < 0 or seed > 2_147_483_647:
                return {"ok": False, "error": "seed 必须在 0–2147483647 之间。"}

        raw_refs = payload.get("reference_images") or []
        if not isinstance(raw_refs, list):
            return {"ok": False, "error": "reference_images 必须是数组。"}
        references: list[str] = []
        for item in raw_refs[:_MAX_REFERENCE_IMAGES]:
            text = str(item or "").strip()
            if not text:
                continue
            if not text.startswith(("http://", "https://", "data:image/")):
                return {"ok": False, "error": "参考图只支持公网 URL 或 data:image 内联数据。"}
            references.append(text)

        request = ImageRequest(
            prompt=prompt,
            ratio=ratio,
            quality=quality,
            seed=seed,
            reference_images=tuple(references),
        )
        provider = self._provider_factory(settings)
        try:
            upstream_task_id = provider.submit(request)
        except ImageProviderError as exc:
            return {"ok": False, "error": str(exc)}
        finally:
            provider.close()

        task = ImageTask(
            id="img_" + uuid.uuid4().hex[:16],
            upstream_task_id=upstream_task_id,
            status="processing",
            model=settings.model,
            prompt=prompt,
            ratio=ratio,
            quality=quality,
            size=size,
            seed=seed,
            reference_image_count=len(references),
        )
        with self._lock:
            self._tasks[task.id] = task
            self._save_tasks()
        return {"ok": True, "task": task.public()}

    def refresh(self, task_id: str) -> dict[str, Any]:
        task = self._get(task_id)
        if task is None:
            return {"ok": False, "error": "未找到该图片任务。"}
        if task.status in TERMINAL_STATES and (task.status in FAILED_STATES or task.local_path):
            return {"ok": True, "task": task.public()}

        provider = self._provider_factory(self.settings())
        try:
            data = provider.get_task(task.upstream_task_id)
            status = status_from_task(data)
            if is_failed_status(status):
                task.status = status
                task.error = task_error(data)
                task.updated_at = time.time()
                task.completed_at = task.updated_at
            elif is_success_status(status):
                urls = artifact_urls(data)
                if not urls:
                    urls = provider.get_artifacts(task.upstream_task_id)
                task.image_url = urls[0]
                content, mime, ext = provider.download(task.image_url)
                filename = f"{task.id}{ext}"
                path = self.root / filename
                _private_bytes(path, content)
                task.status = "succeeded"
                task.local_path = str(path)
                task.mime = mime
                task.error = ""
                task.updated_at = time.time()
                task.completed_at = task.updated_at
            else:
                task.status = status or "processing"
                task.updated_at = time.time()
        except ImageProviderError as exc:
            if exc.status_code in (408, 429, 500, 502, 503, 504):
                task.status = "processing"
                task.error = str(exc)
            else:
                task.status = "failed"
                task.error = str(exc)
                task.completed_at = time.time()
            task.updated_at = time.time()
        finally:
            provider.close()
        with self._lock:
            self._tasks[task.id] = task
            self._save_tasks()
        return {"ok": True, "task": task.public()}

    def wait(self, task_id: str, timeout_seconds: Optional[int] = None) -> dict[str, Any]:
        deadline = time.monotonic() + max(1, min(900, int(timeout_seconds or self.settings().timeout_seconds)))
        last: dict[str, Any] = {"ok": False, "error": "未找到该图片任务。"}
        while time.monotonic() < deadline:
            last = self.refresh(task_id)
            task = last.get("task") if isinstance(last, dict) else None
            if isinstance(task, dict) and task.get("status") in TERMINAL_STATES:
                return last
            time.sleep(2.0)
        task = self.get(task_id)
        if task and task.status in TERMINAL_STATES:
            return {"ok": True, "task": task.public()}
        if task:
            return {"ok": False, "error": f"图片生成等待超时（task_id={task.id}），可稍后查询状态。", "task": task.public()}
        return last

    def get(self, task_id: str) -> Optional[ImageTask]:
        with self._lock:
            return self._tasks.get(task_id)

    def list_tasks(self, limit: int = 20) -> list[dict[str, Any]]:
        try:
            size = max(1, min(100, int(limit)))
        except (TypeError, ValueError):
            size = 20
        with self._lock:
            tasks = sorted(self._tasks.values(), key=lambda item: item.created_at, reverse=True)
            return [item.public() for item in tasks[:size]]

    def image_file(self, task_id: str) -> tuple[Path, str] | None:
        task = self.get(task_id)
        if task is None or not task.local_path:
            return None
        path = Path(task.local_path).resolve()
        try:
            path.relative_to(self.root.resolve())
        except ValueError:
            return None
        if not path.is_file():
            return None
        return path, task.mime or "application/octet-stream"

    # -- persistence ----------------------------------------------------------
    def _get(self, task_id: str) -> Optional[ImageTask]:
        with self._lock:
            return self._tasks.get(task_id)

    def _load_tasks(self) -> dict[str, ImageTask]:
        try:
            raw = json.loads(self._tasks_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(raw, list):
            return {}
        out: dict[str, ImageTask] = {}
        for item in raw:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            task = ImageTask.from_dict(item)
            out[task.id] = task
        return out

    def _save_tasks(self) -> None:
        payload = [task.to_dict() for task in sorted(self._tasks.values(), key=lambda item: item.created_at)]
        write_private_text(self._tasks_path, json.dumps(payload, ensure_ascii=False, indent=2))
