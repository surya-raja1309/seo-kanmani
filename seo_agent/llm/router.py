"""Multi-provider LLM router supporting Gemini, OpenAI, Perplexity, Claude, and offline mode."""

from __future__ import annotations

from typing import Any

from ..config import Config
from .base import BaseLLMClient, LLMError, LLMResponse, TransportFn
from .claude import ClaudeClient
from .gemini import GeminiClient
from .openai_client import OpenAIClient
from .perplexity import PerplexityClient

SUPPORTED_PROVIDERS = ("gemini", "openai", "perplexity", "claude")

_CLIENT_MAP = {
    "gemini": GeminiClient,
    "openai": OpenAIClient,
    "perplexity": PerplexityClient,
    "claude": ClaudeClient,
}


def normalize_provider(name: str) -> str:
    n = (name or "auto").strip().lower()
    if n in ("google", "gemini"):
        return "gemini"
    if n == "openai":
        return "openai"
    if n in ("perplexity", "pplx"):
        return "perplexity"
    if n in ("anthropic", "claude"):
        return "claude"
    if n in ("offline", "none", "local"):
        return "offline"
    if n == "auto":
        return "auto"
    raise ValueError(
        f"Unsupported provider '{name}'. Choose from: auto, gemini, openai, perplexity, claude, offline."
    )


class LLMRouter:
    """Routes prompts to the requested provider with optional automatic fallback."""

    def __init__(
        self,
        config: Config,
        preferred: str | None = None,
        model_override: str | None = None,
        transport: TransportFn | None = None,
    ) -> None:
        self.config = config
        self.preferred = normalize_provider(preferred or config.default_provider)
        self.model_override = model_override
        self.transport = transport

    def build_client(self, provider: str) -> BaseLLMClient:
        name = normalize_provider(provider)
        if name not in _CLIENT_MAP:
            raise ValueError(f"Cannot build client for provider: {provider}")
        settings = self.config.get_provider_settings(name)
        model = self.model_override or settings.model
        client_cls = _CLIENT_MAP[name]
        return client_cls(
            api_key=settings.api_key,
            model=model,
            base_url=settings.base_url,
            transport=self.transport,
        )

    def candidate_order(self, prefer_web_search: bool = False) -> list[str]:
        if self.preferred == "offline":
            return []
        configured = self.config.configured_providers()
        if self.preferred != "auto":
            rest = [p for p in configured if p != self.preferred]
            if self.preferred in configured:
                return [self.preferred, *rest]
            return [self.preferred]  # let call fail clearly if user explicitly asked for unconfigured provider

        if prefer_web_search and "perplexity" in configured:
            return ["perplexity", *[p for p in configured if p != "perplexity"]]
        return configured

    def is_available(self) -> bool:
        return bool(self.candidate_order())

    def status_table(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for p in SUPPORTED_PROVIDERS:
            settings = self.config.get_provider_settings(p)
            rows.append(
                {
                    "provider": p,
                    "configured": bool(settings.api_key.strip()),
                    "model": settings.model,
                    "base_url": settings.base_url,
                    "web_search_citations": p in ("perplexity",),
                }
            )
        return rows

    def generate(
        self,
        prompt: str,
        *,
        system: str = "",
        temperature: float = 0.2,
        max_tokens: int = 2048,
        json_mode: bool = False,
        messages: list[dict[str, str]] | None = None,
        prefer_web_search: bool = False,
        allow_fallback: bool = True,
    ) -> LLMResponse:
        candidates = self.candidate_order(prefer_web_search=prefer_web_search)
        if not candidates:
            raise LLMError(
                "No LLM provider API key configured (or offline mode selected). "
                "Set GEMINI_API_KEY, OPENAI_API_KEY, PERPLEXITY_API_KEY, or ANTHROPIC_API_KEY."
            )
        if not allow_fallback:
            candidates = candidates[:1]

        errors: list[str] = []
        for provider in candidates:
            client = self.build_client(provider)
            try:
                return client.generate(
                    prompt,
                    system=system,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    json_mode=json_mode,
                    messages=messages,
                )
            except LLMError as exc:
                errors.append(f"{provider}: {exc}")
                continue
        raise LLMError("All LLM providers failed -> " + " | ".join(errors))

    def try_generate(
        self,
        prompt: str,
        *,
        system: str = "",
        temperature: float = 0.2,
        max_tokens: int = 2048,
        json_mode: bool = False,
        prefer_web_search: bool = False,
    ) -> LLMResponse | None:
        if not self.is_available():
            return None
        try:
            return self.generate(
                prompt,
                system=system,
                temperature=temperature,
                max_tokens=max_tokens,
                json_mode=json_mode,
                prefer_web_search=prefer_web_search,
            )
        except LLMError:
            return None
