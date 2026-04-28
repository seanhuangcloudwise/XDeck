"""Model router for quality-first image replication pipeline."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

from workflows.image_replication.vision_provider import create_vision_provider


@dataclass
class StageModelConfig:
    provider: str
    model: str
    temperature: float = 0.0


@dataclass
class ModelProfile:
    name: str
    primary: StageModelConfig
    reviewer: StageModelConfig
    repair: StageModelConfig


_PROFILES: dict[str, ModelProfile] = {
    "quality": ModelProfile(
        name="quality",
        primary=StageModelConfig(provider="openai", model="gpt-5.4"),
        reviewer=StageModelConfig(provider="claude", model="claude-opus-4-1-20250805"),
        repair=StageModelConfig(provider="claude", model="claude-haiku-4-5-20251001"),
    ),
    "balanced": ModelProfile(
        name="balanced",
        primary=StageModelConfig(provider="openai", model="gpt-5.4"),
        reviewer=StageModelConfig(provider="claude", model="claude-sonnet-4-20250514"),
        repair=StageModelConfig(provider="claude", model="claude-haiku-4-5-20251001"),
    ),
}


class ModelRouter:
    """Routes each stage to its configured model/provider."""

    def __init__(self, profile_name: str = "quality", llm_mode: str = "copilot") -> None:
        self.profile = _PROFILES.get(profile_name, _PROFILES["quality"])
        self.llm_mode = llm_mode

    def for_stage(self, stage_name: str) -> StageModelConfig:
        if stage_name in {"qualification", "unified_extraction", "schema_repair"}:
            return self.profile.primary
        if stage_name in {"cross_review", "regression_review"}:
            return self.profile.reviewer
        if stage_name in {"targeted_repair"}:
            return self.profile.repair
        return self.profile.primary

    def create_provider(self, stage_name: str):
        if self.llm_mode != "external":
            raise ValueError(f"LLM provider is managed by mode={self.llm_mode}, no direct external provider available")

        cfg = self.for_stage(stage_name)
        kwargs: dict[str, Any] = {"model": cfg.model}
        if cfg.provider == "openai":
            api_key = os.environ.get("OPENAI_API_KEY", "")
            if not api_key:
                raise ValueError("OPENAI_API_KEY not set")
            kwargs["api_key"] = api_key
        elif cfg.provider == "claude":
            api_key = os.environ.get("ANTHROPIC_API_KEY", "")
            if not api_key:
                raise ValueError("ANTHROPIC_API_KEY not set")
            kwargs["api_key"] = api_key
        return create_vision_provider(cfg.provider, **kwargs)

    def describe_stage(self, stage_name: str) -> dict[str, Any]:
        cfg = self.for_stage(stage_name)
        return {
            "mode": self.llm_mode,
            "provider": cfg.provider,
            "model": cfg.model,
            "temperature": cfg.temperature,
        }
