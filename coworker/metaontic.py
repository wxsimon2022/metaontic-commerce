"""Fixed MetaOntic AI service endpoints and model discovery."""

from __future__ import annotations

from typing import Any

import httpx

from .providers.live_models import parse_listing

BASE_URL = "https://ai.bileego.com"
API_BASE_URL = f"{BASE_URL}/v1"
CHANNEL_KINDS: dict[str, set[str]] = {
    "chat": {"chat"},
    "image": {"image", "hybrid_image"},
    "video": {"video"},
}


def list_models(api_key: str, channel: str = "chat") -> dict[str, Any]:
    """List the models this key can use for one channel.

    New API's ``/models`` answer is a flat, key-scoped list. Its rows are filtered through the
    shared live-model classifier so each settings field only offers models for that channel;
    rows retired or explicitly disabled by the service are left out.
    """
    key = (api_key or "").strip()
    if not key:
        return {"ok": False, "models": [], "error": "请先填写 API 密钥。"}
    channel = (channel or "chat").strip().lower()
    kinds = CHANNEL_KINDS.get(channel)
    if kinds is None:
        return {"ok": False, "models": [], "error": "不支持的模型类型。"}
    try:
        response = httpx.get(
            f"{API_BASE_URL}/models",
            headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
            timeout=10.0,
        )
    except Exception as exc:  # noqa: BLE001 - listing errors belong in the form
        return {"ok": False, "models": [], "error": f"无法连接 MetaOntic AI：{exc.__class__.__name__}。"}
    if response.status_code >= 300:
        return {"ok": False, "models": [], "error": f"MetaOntic AI 返回 HTTP {response.status_code}。"}
    try:
        data = response.json()
    except ValueError:
        return {"ok": False, "models": [], "error": "MetaOntic AI 返回了无法识别的模型列表。"}
    items = data.get("data") if isinstance(data, dict) else data
    if not isinstance(items, list):
        return {"ok": True, "models": []}
    listed = [
        str(item.get("id"))
        for item in items
        if isinstance(item, dict) and item.get("id")
    ]
    matched = {row.id for row in parse_listing("newapi", data) if row.kind in kinds}
    return {"ok": True, "models": list(dict.fromkeys(model for model in listed if model in matched))}
