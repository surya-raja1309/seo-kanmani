"""Anthropic Claude Messages REST API client."""

from __future__ import annotations

from typing import Any

from .base import BaseLLMClient, LLMError, LLMResponse


class ClaudeClient(BaseLLMClient):
    provider_name = "claude"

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
            raise LLMError("ANTHROPIC_API_KEY is not configured.")

        api_messages: list[dict[str, str]] = []
        if messages:
            for msg in messages:
                role = "assistant" if msg.get("role") == "assistant" else "user"
                api_messages.append({"role": role, "content": str(msg.get("content", ""))})
        else:
            api_messages.append({"role": "user", "content": prompt})

        sys_text = system
        if json_mode:
            suffix = "Respond strictly with valid JSON only (no markdown fences or extra prose)."
            sys_text = f"{sys_text}\n\n{suffix}".strip()

        payload: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": api_messages,
        }
        if sys_text:
            payload["system"] = sys_text

        url = f"{self.base_url}/messages"
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
        }
        data = self._post(url, headers, payload, self.timeout)

        text_parts: list[str] = []
        for block in data.get("content") or []:
            if isinstance(block, dict) and block.get("type") == "text":
                text_parts.append(str(block.get("text", "")))

        return LLMResponse(
            provider=self.provider_name,
            model=str(data.get("model") or self.model),
            text="\n".join(text_parts).strip(),
            usage=data.get("usage") or {},
        )
