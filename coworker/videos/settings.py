"""Independent MetaOntic AI credentials for the video surface.

The repository no longer ships the product-video workflow, but the unified settings page
still needs a safe place for a video-only key. Keeping this store separate from chat and
image credentials means a later video provider can be added without sharing or migrating
another surface's secret.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Optional

from ..secrets import SecretStore, mask_secret

DEFAULT_BASE_URL = "https://ai.bileego.com"
PROFILE = "videos:default"
ENV_KEYS = ("NEWAPI_VIDEO_API_KEY",)


def _clean_str(value: Any, default: str = "") -> str:
    return str(value).strip() if value is not None else default


def _env_api_key() -> str:
    for key in ENV_KEYS:
        value = os.environ.get(key, "").strip()
        if value:
            return value
    return ""


@dataclass(frozen=True)
class VideoSettings:
    base_url: str = DEFAULT_BASE_URL
    api_key: str = ""
    model: str = ""
    key_source: Optional[str] = None

    @classmethod
    def from_profile(cls, profile: Optional[dict[str, Any]]) -> "VideoSettings":
        profile = profile or {}
        stored_key = _clean_str(profile.get("api_key"))
        env_key = "" if stored_key else _env_api_key()
        return cls(
            base_url=_clean_str(profile.get("base_url")) or DEFAULT_BASE_URL,
            api_key=stored_key or env_key,
            model=_clean_str(profile.get("model")),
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
            "has_key": bool(self.api_key),
            "key_hint": mask_secret(self.api_key),
            "key_source": self.key_source,
            "default_base_url": DEFAULT_BASE_URL,
        }


class VideoSettingsService:
    def __init__(self, secrets: SecretStore) -> None:
        self.secrets = secrets

    def settings(self) -> VideoSettings:
        return VideoSettings.from_profile(self.secrets.get(PROFILE))

    def public_settings(self) -> dict[str, Any]:
        return self.settings().public()

    def save_settings(self, fields: Optional[dict[str, Any]]) -> dict[str, Any]:
        fields = fields or {}
        base_url = str(fields.get("base_url", "")).strip() or self.settings().base_url
        if not base_url.startswith(("http://", "https://")):
            return {"ok": False, "error": "服务地址必须以 http:// 或 https:// 开头。"}
        profile = dict(self.secrets.get(PROFILE) or {})
        profile["base_url"] = base_url
        if "model" in fields:
            model = str(fields.get("model") or "").strip()
            if model:
                profile["model"] = model
            else:
                profile.pop("model", None)
        api_key = str(fields.get("api_key", "")).strip()
        if fields.get("clear_api_key"):
            profile.pop("api_key", None)
        elif api_key:
            profile["api_key"] = api_key
        self.secrets.put(PROFILE, profile)
        return {"ok": True, **self.public_settings()}
