"""Google Gemini REST API client (generateContent)."""

from __future__ import annotations

from typing import Any

from .base import BaseLLMClient, LLMError, LLMResponse


class GeminiClient(BaseLLMClient):
    provider_name = "gemini"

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
            raise LLMError("GEMINI_API_KEY is not configured.")

        contents: list[dict[str, Any]] = []
        if messages:
            for msg in messages:
                role = "model" if msg.get("role") == "assistant" else "user"
                contents.append({"role": role, "parts": [{"text": str(msg.get("content", ""))}]})
        else:
            contents.append({"role": "user", "parts": [{"text": prompt}]})

        gen_cfg: dict[str, Any] = {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
        }
        if json_mode:
            gen_cfg["responseMimeType"] = "application/json"

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": gen_cfg,
        }
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}

        url = f"{self.base_url}/models/{self.model}:generateContent"
        headers = {"x-goog-api-key": self.api_key}
        data = self._post(url, headers, payload, self.timeout)

        candidates = data.get("candidates") or []
        text_parts: list[str] = []
        citations: list[str] = []
        if candidates:
            content = candidates[0].get("content") or {}
            for part in content.get("parts") or []:
                if isinstance(part, dict) and part.get("text"):
                    text_parts.append(str(part["text"]))
            grounding = candidates[0].get("groundingMetadata") or {}
            for chunk in grounding.get("groundingChunks") or []:
                web = chunk.get("web") or {}
                if web.get("uri"):
                    citations.append(str(web["uri"]))

        return LLMResponse(
            provider=self.provider_name,
            model=self.model,
            text="\n".join(text_parts).strip(),
            citations=citations,
            usage=data.get("usageMetadata") or {},
        )
