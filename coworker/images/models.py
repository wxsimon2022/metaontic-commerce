"""Typed values shared by the image provider, service, routes and tools."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any, Optional

from ..secrets import mask_secret

DEFAULT_BASE_URL = "https://ai.bileego.com"
DEFAULT_SUBMIT_PATH = "/v1/tasks/doubao"
DEFAULT_QUERY_PATH = "/v1/tasks/{task_id}"
DEFAULT_IMAGE_MODEL = "doubao-seedream-5-0-pro-260628"
DEFAULT_TIMEOUT_SECONDS = 300

IMAGE_RATIOS: dict[str, str] = {
    "1:1": "1:1",
    "4:3": "4:3",
    "3:2": "3:2",
    "16:9": "16:9",
    "3:4": "3:4",
    "2:3": "2:3",
    "9:16": "9:16",
}

# Seedream's documented output sizes. Preview is the cheaper iteration pass; high is the
# final 2K pass. Keep the table explicit so the tool and UI agree on what will be billed.
IMAGE_SIZES: dict[str, dict[str, str]] = {
    "preview": {
        "1:1": "1024x1024",
        "4:3": "1152x864",
        "3:2": "1248x832",
        "16:9": "1424x800",
        "3:4": "864x1152",
        "2:3": "832x1248",
        "9:16": "800x1424",
    },
    "high": {
        "1:1": "2048x2048",
        "4:3": "2368x1776",
        "3:2": "2496x1664",
        "16:9": "2816x1584",
        "3:4": "1776x2368",
        "2:3": "1664x2496",
        "9:16": "1584x2816",
    },
}

IMAGE_QUALITIES = tuple(IMAGE_SIZES)

SUCCESS_STATES = frozenset({"succeeded", "success", "completed", "complete", "done", "finished"})
FAILED_STATES = frozenset({"failed", "failure", "error", "cancelled", "canceled", "expired"})
TERMINAL_STATES = SUCCESS_STATES | FAILED_STATES

ENV_KEYS = ("NEWAPI_IMAGE_API_KEY", "NEWAPI_API_KEY")


class ImageProviderError(RuntimeError):
    """An upstream image error that is safe to show to the user."""

    def __init__(self, message: str, *, status_code: int = 0, code: str = "image_provider_error"):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


def image_size(ratio: str, quality: str) -> str:
    if quality not in IMAGE_SIZES:
        raise ValueError(f"quality must be one of: {', '.join(IMAGE_QUALITIES)}")
    if ratio not in IMAGE_SIZES[quality]:
        raise ValueError(f"ratio must be one of: {', '.join(IMAGE_RATIOS)}")
    return IMAGE_SIZES[quality][ratio]


def _clean_str(value: Any, default: str = "") -> str:
    return str(value).strip() if value is not None else default


def _env_api_key() -> str:
    for key in ENV_KEYS:
        value = os.environ.get(key, "").strip()
        if value:
            return value
    return ""


@dataclass(frozen=True)
class ImageSettings:
    base_url: str = DEFAULT_BASE_URL
    api_key: str = ""
    model: str = DEFAULT_IMAGE_MODEL
    submit_path: str = DEFAULT_SUBMIT_PATH
    query_path: str = DEFAULT_QUERY_PATH
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS
    key_source: Optional[str] = None

    @classmethod
    def from_profile(cls, profile: Optional[dict[str, Any]]) -> "ImageSettings":
        profile = profile or {}
        stored_key = _clean_str(profile.get("api_key"))
        env_key = "" if stored_key else _env_api_key()
        timeout = profile.get("timeout_seconds", DEFAULT_TIMEOUT_SECONDS)
        try:
            timeout_seconds = max(30, min(900, int(timeout)))
        except (TypeError, ValueError):
            timeout_seconds = DEFAULT_TIMEOUT_SECONDS
        return cls(
            base_url=_clean_str(profile.get("base_url")) or DEFAULT_BASE_URL,
            api_key=stored_key or env_key,
            model=_clean_str(profile.get("model")) or DEFAULT_IMAGE_MODEL,
            submit_path=_clean_str(profile.get("submit_path")) or DEFAULT_SUBMIT_PATH,
            query_path=_clean_str(profile.get("query_path")) or DEFAULT_QUERY_PATH,
            timeout_seconds=timeout_seconds,
            key_source="store" if stored_key else ("env" if env_key else None),
        )

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.base_url and self.model)

    def public(self) -> dict[str, Any]:
        return {
            "configured": self.configured,
            "base_url": self.base_url,
            "model": self.model,
            "submit_path": self.submit_path,
            "query_path": self.query_path,
            "timeout_seconds": self.timeout_seconds,
            "has_key": bool(self.api_key),
            "key_hint": mask_secret(self.api_key),
            "key_source": self.key_source,
            "ratios": list(IMAGE_RATIOS),
            "qualities": list(IMAGE_QUALITIES),
            "default_model": DEFAULT_IMAGE_MODEL,
            "default_base_url": DEFAULT_BASE_URL,
        }


@dataclass(frozen=True)
class ImageRequest:
    prompt: str
    ratio: str = "1:1"
    quality: str = "preview"
    seed: Optional[int] = None
    reference_images: tuple[str, ...] = field(default_factory=tuple)

    @property
    def size(self) -> str:
        return image_size(self.ratio, self.quality)


@dataclass
class ImageTask:
    id: str
    upstream_task_id: str
    status: str
    model: str
    prompt: str
    ratio: str
    quality: str
    size: str
    seed: Optional[int] = None
    reference_image_count: int = 0
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None
    image_url: str = ""
    local_path: str = ""
    mime: str = ""
    error: str = ""

    def public(self) -> dict[str, Any]:
        out = {
            "id": self.id,
            "task_id": self.upstream_task_id,
            "status": self.status,
            "model": self.model,
            "prompt": self.prompt,
            "ratio": self.ratio,
            "quality": self.quality,
            "size": self.size,
            "seed": self.seed,
            "reference_image_count": self.reference_image_count,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "completed_at": self.completed_at,
            "image_url": self.image_url,
            "local_path": self.local_path,
            "mime": self.mime,
            "error": self.error,
        }
        return out

    def to_dict(self) -> dict[str, Any]:
        return self.public()

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ImageTask":
        return cls(
            id=str(data.get("id", "")),
            upstream_task_id=str(data.get("task_id", "")),
            status=str(data.get("status", "submitted")),
            model=str(data.get("model", DEFAULT_IMAGE_MODEL)),
            prompt=str(data.get("prompt", "")),
            ratio=str(data.get("ratio", "1:1")),
            quality=str(data.get("quality", "preview")),
            size=str(data.get("size", "")),
            seed=data.get("seed") if isinstance(data.get("seed"), int) else None,
            reference_image_count=int(data.get("reference_image_count") or 0),
            created_at=float(data.get("created_at") or time.time()),
            updated_at=float(data.get("updated_at") or time.time()),
            completed_at=float(data["completed_at"]) if data.get("completed_at") else None,
            image_url=str(data.get("image_url", "")),
            local_path=str(data.get("local_path", "")),
            mime=str(data.get("mime", "")),
            error=str(data.get("error", "")),
        )
