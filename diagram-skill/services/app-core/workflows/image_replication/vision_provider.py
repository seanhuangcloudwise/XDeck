"""Vision provider abstraction for image replication.

Supports pluggable LLM backends (Claude, GPT-4o, etc.) via a common interface.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any


class VisionProvider(ABC):
    """Base class for multi-modal vision providers."""

    @abstractmethod
    def analyze_image(self, image_path: str, prompt: str) -> dict[str, Any]:
        """Send image + prompt to the vision model, return parsed JSON."""
        ...


class ClaudeVisionProvider(VisionProvider):
    """Anthropic Claude vision provider."""

    def __init__(self, api_key: str | None = None, model: str = "claude-sonnet-4-20250514"):
        import os
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        self.model = model
        if not self.api_key:
            raise ValueError("ANTHROPIC_API_KEY not set. Provide api_key or set env var.")

    def analyze_image(self, image_path: str, prompt: str) -> dict[str, Any]:
        import anthropic
        import base64

        path = Path(image_path)
        media_type = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
        with open(path, "rb") as f:
            image_data = base64.standard_b64encode(f.read()).decode("utf-8")

        client = anthropic.Anthropic(api_key=self.api_key)
        message = client.messages.create(
            model=self.model,
            max_tokens=8192,
            messages=[{
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {"type": "base64", "media_type": media_type, "data": image_data},
                    },
                    {"type": "text", "text": prompt},
                ],
            }],
        )

        raw_text = message.content[0].text
        return _extract_json(raw_text)


class OpenAIVisionProvider(VisionProvider):
    """OpenAI GPT-4o vision provider."""

    def __init__(self, api_key: str | None = None, model: str = "gpt-4o"):
        import os
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.model = model
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY not set. Provide api_key or set env var.")

    def analyze_image(self, image_path: str, prompt: str) -> dict[str, Any]:
        import openai
        import base64

        path = Path(image_path)
        media_type = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
        with open(path, "rb") as f:
            image_data = base64.standard_b64encode(f.read()).decode("utf-8")

        client = openai.OpenAI(api_key=self.api_key)
        response = client.chat.completions.create(
            model=self.model,
            max_tokens=8192,
            messages=[{
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{media_type};base64,{image_data}"},
                    },
                    {"type": "text", "text": prompt},
                ],
            }],
        )

        raw_text = response.choices[0].message.content
        return _extract_json(raw_text)


def create_vision_provider(provider: str = "claude", **kwargs) -> VisionProvider:
    """Factory to create a vision provider by name."""
    providers = {
        "claude": ClaudeVisionProvider,
        "openai": OpenAIVisionProvider,
    }
    cls = providers.get(provider)
    if cls is None:
        raise ValueError(f"Unknown vision provider: {provider}. Available: {list(providers.keys())}")
    return cls(**kwargs)


def _extract_json(text: str) -> dict[str, Any]:
    """Extract JSON from LLM response text, handling markdown fences."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        start = 1
        end = len(lines)
        for i in range(1, len(lines)):
            if lines[i].strip() == "```":
                end = i
                break
        text = "\n".join(lines[start:end])
    return json.loads(text)
