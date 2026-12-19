"""Resolve a Strands model from env keys. Optional dependency."""

from __future__ import annotations

import os
from typing import Any

from energy.settings import LLM_MODEL, LLM_PROVIDER


class ModelUnavailable(RuntimeError):
    pass


def strands_available() -> bool:
    try:
        import strands  # noqa: F401
    except ImportError:
        return False
    return True


def resolve_provider() -> str | None:
    if LLM_PROVIDER:
        return LLM_PROVIDER
    if os.getenv("OPENAI_API_KEY"):
        return "openai"
    if os.getenv("ANTHROPIC_API_KEY"):
        return "anthropic"
    if os.getenv("GEMINI_API_KEY"):
        return "gemini"
    if os.getenv("AWS_BEARER_TOKEN_BEDROCK") or os.getenv("AWS_ACCESS_KEY_ID"):
        return "bedrock"
    if os.getenv("LITELLM_API_KEY"):
        return "litellm"
    return None


def build_model(provider: str | None = None, model_id: str | None = None) -> Any:
    if not strands_available():
        raise ModelUnavailable("strands-agents is not installed")
    name = (provider or resolve_provider() or "").lower()
    chosen = model_id or LLM_MODEL
    if name == "openai":
        from strands.models.openai import OpenAIModel

        return OpenAIModel(model_id=chosen or "gpt-5.4")
    if name == "anthropic":
        from strands.models.anthropic import AnthropicModel

        return AnthropicModel(model_id=chosen or "claude-sonnet-5", max_tokens=4096)
    if name == "gemini":
        from strands.models.gemini import GeminiModel

        return GeminiModel(model_id=chosen or "gemini-2.5-flash")
    if name == "bedrock":
        from strands.models.bedrock import BedrockModel

        kwargs = {}
        if chosen:
            kwargs["model_id"] = chosen
        token = os.getenv("AWS_BEARER_TOKEN_BEDROCK")
        if token:
            kwargs["api_key"] = token
        return BedrockModel(**kwargs)
    if name == "ollama":
        from strands.models.ollama import OllamaModel

        return OllamaModel(host=os.getenv("OLLAMA_HOST", "http://localhost:11434"), model_id=chosen or "llama3.1")
    if name == "litellm":
        from strands.models.litellm import LiteLLMModel

        return LiteLLMModel(model_id=chosen or "gpt-5.4")
    raise ModelUnavailable(
        "no LLM provider configured; set ENERGY_LLM_PROVIDER and the matching API key"
    )
