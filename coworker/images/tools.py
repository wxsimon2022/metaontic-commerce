"""Agent-facing image tools. Generation is approval-gated; status reads are not."""

from __future__ import annotations

from typing import Any, Optional

import aisuite as ai

from .service import ImageService

_GENERATE_SCHEMA = {
    "type": "function",
    "function": {
        "name": "image_generate",
        "description": (
            "Generate an image through the user's configured image service. "
            "This is a paid call and requires approval. Call it exactly once for each image "
            "the user asks for: do not generate a preview and then call it again at higher "
            "quality unless the user explicitly asks for a second version. The default is "
            "high (final 2K); use preview only when the user explicitly asks for a quick "
            "draft. Returns the local file path when generation completes."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "Detailed image description, up to 5000 characters."},
                "ratio": {
                    "type": "string",
                    "enum": ["1:1", "4:3", "3:2", "16:9", "3:4", "2:3", "9:16"],
                    "description": "Output aspect ratio. Default 1:1.",
                },
                "quality": {
                    "type": "string",
                    "enum": ["preview", "high"],
                    "description": "Defaults to high (about 2K, final quality). preview is about 1K and cheaper, for drafts the user explicitly requested.",
                },
                "seed": {"type": "integer", "description": "Optional repeatable seed."},
                "wait_seconds": {
                    "type": "integer",
                    "description": "How long to wait for completion (default 300, max 900).",
                },
            },
            "required": ["prompt"],
        },
    },
}

_STATUS_SCHEMA = {
    "type": "function",
    "function": {
        "name": "image_status",
        "description": "Check an image-generation task without submitting another paid call.",
        "parameters": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "Task id returned by image_generate."},
                "wait_seconds": {
                    "type": "integer",
                    "description": "Optionally poll for up to this many seconds (default 0).",
                },
            },
            "required": ["task_id"],
        },
    },
}

_LIST_SCHEMA = {
    "type": "function",
    "function": {
        "name": "image_list",
        "description": "List recent image-generation tasks stored on this machine.",
        "parameters": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Maximum tasks to return (1-100, default 10)."}
            },
            "required": [],
        },
    },
}

_CONFIG_SCHEMA = {
    "type": "function",
    "function": {
        "name": "image_config",
        "description": "Show whether image generation is configured. Never returns the API key.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
}


def _meta(name: str, *, risk: str, approval: bool) -> ai.ToolMetadata:
    return ai.ToolMetadata(
        name=name,
        category="media",
        risk_level=risk,
        capabilities=["generate_image"] if name == "image_generate" else ["read"],
        requires_approval=approval,
    )


def image_tools(service: ImageService) -> list[Any]:
    def image_generate(
        prompt: str,
        ratio: str = "1:1",
        quality: str = "high",
        seed: Optional[int] = None,
        wait_seconds: int = 300,
    ) -> dict[str, Any]:
        result = service.submit(
            {"prompt": prompt, "ratio": ratio, "quality": quality, "seed": seed}
        )
        if not result.get("ok"):
            return result
        task = result["task"]
        return service.wait(str(task["id"]), wait_seconds)

    image_generate.__name__ = "image_generate"
    image_generate.__doc__ = _GENERATE_SCHEMA["function"]["description"]
    image_generate.__aisuite_tool_metadata__ = _meta("image_generate", risk="medium", approval=True)
    image_generate.__coworker_schema__ = _GENERATE_SCHEMA

    def image_status(task_id: str, wait_seconds: int = 0) -> dict[str, Any]:
        if wait_seconds and wait_seconds > 0:
            return service.wait(task_id, wait_seconds)
        return service.refresh(task_id)

    image_status.__name__ = "image_status"
    image_status.__doc__ = _STATUS_SCHEMA["function"]["description"]
    image_status.__aisuite_tool_metadata__ = _meta("image_status", risk="low", approval=False)
    image_status.__coworker_schema__ = _STATUS_SCHEMA

    def image_list(limit: int = 10) -> dict[str, Any]:
        return {"ok": True, "tasks": service.list_tasks(limit)}

    image_list.__name__ = "image_list"
    image_list.__doc__ = _LIST_SCHEMA["function"]["description"]
    image_list.__aisuite_tool_metadata__ = _meta("image_list", risk="low", approval=False)
    image_list.__coworker_schema__ = _LIST_SCHEMA

    def image_config() -> dict[str, Any]:
        return {"ok": True, **service.public_settings()}

    image_config.__name__ = "image_config"
    image_config.__doc__ = _CONFIG_SCHEMA["function"]["description"]
    image_config.__aisuite_tool_metadata__ = _meta("image_config", risk="low", approval=False)
    image_config.__coworker_schema__ = _CONFIG_SCHEMA

    return [image_generate, image_status, image_list, image_config]
