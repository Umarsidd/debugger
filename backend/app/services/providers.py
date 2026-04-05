from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from backend.app.config import Settings


class BaseLLMProvider(ABC):
    provider_name = "base"

    @abstractmethod
    async def generate(self, prompt_messages: list[Any]) -> str:
        raise NotImplementedError


class OpenAIProvider(BaseLLMProvider):
    provider_name = "openai"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def generate(self, prompt_messages: list[Any]) -> str:
        from langchain_openai import ChatOpenAI

        client = ChatOpenAI(
            api_key=self._settings.openai_api_key,
            model=self._settings.openai_model,
            base_url=self._settings.openai_base_url,
            timeout=self._settings.request_timeout_seconds,
            temperature=0,
        )
        response = await client.ainvoke(prompt_messages)
        return getattr(response, "content", str(response))


class HuggingFaceProvider(BaseLLMProvider):
    provider_name = "huggingface"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def generate(self, prompt_messages: list[Any]) -> str:
        from langchain_huggingface import HuggingFaceEndpoint

        prompt = "\n\n".join(f"{message.type.upper()}: {message.content}" for message in prompt_messages)
        client = HuggingFaceEndpoint(
            repo_id=self._settings.huggingface_model,
            huggingfacehub_api_token=self._settings.huggingface_api_token,
            timeout=self._settings.request_timeout_seconds,
            temperature=0.1,
            max_new_tokens=1800,
        )
        return await client.ainvoke(prompt)


class RuleBasedFallbackProvider(BaseLLMProvider):
    provider_name = "fallback"

    async def generate(self, prompt_messages: list[Any]) -> str:
        _ = prompt_messages
        return """
{
  "summary": "Fallback analysis was used because no external LLM provider was configured.",
  "issues": [],
  "optimization_suggestions": [
    "Configure an OpenAI or Hugging Face provider to receive richer fixes and deeper explanations."
  ],
  "fixed_code": ""
}
""".strip()


def build_provider(settings: Settings, requested_provider: str | None = None) -> BaseLLMProvider:
    provider_name = (requested_provider or settings.default_llm_provider).lower().strip()
    if provider_name == "openai" and settings.openai_api_key:
        return OpenAIProvider(settings)
    if provider_name in {"huggingface", "hf"} and settings.huggingface_api_token:
        return HuggingFaceProvider(settings)
    return RuleBasedFallbackProvider()
