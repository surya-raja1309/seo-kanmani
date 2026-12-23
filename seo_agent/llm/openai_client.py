"""OpenAI Chat Completions REST API client."""

from __future__ import annotations

from typing import Any

from .base import BaseLLMClient, LLMError, LLMResponse


class OpenAIClient(BaseLLMClient):
    provider_name = "openai"

    def generate(
        self,
        prompt: str,
        *,
        system: str = "",
        temperature: float = 0.2,
        max_tokens: int = 2048,
        json_mode: bool = False,
        messages: list[dict[str, str]] | None = None,
    ) -> LLMResponse:
        if not self.api_key:
            raise LLMError("OPENAI_API_KEY is not configured.")

        api_messages: list[dict[str, str]] = []
        if system:
            api_messages.append({"role": "system", "content": system})
        if messages:
            for msg in messages:
                api_messages.append(
                    {"role": str(msg.get("role", "user")), "content": str(msg.get("content", ""))}
                )
        else:
            api_messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": api_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        url = f"{self.base_url}/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        data = self._post(url, headers, payload, self.timeout)

        choices = data.get("choices") or []
        text = ""
        if choices:
            message = choices[0].get("message") or {}
            text = str(message.get("content") or "").strip()

        return LLMResponse(
            provider=self.provider_name,
            model=str(data.get("model") or self.model),
            text=text,
            usage=data.get("usage") or {},
        )
