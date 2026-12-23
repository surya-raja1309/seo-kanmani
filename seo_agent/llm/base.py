"""Unified multi-provider LLM interface and HTTP transport helper."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable


class LLMError(RuntimeError):
    """Raised when an LLM provider call fails."""


@dataclass
class LLMResponse:
    provider: str
    model: str
    text: str
    citations: list[str] = field(default_factory=list)
    search_results: list[dict[str, Any]] = field(default_factory=list)
    usage: dict[str, Any] = field(default_factory=dict)


TransportFn = Callable[[str, dict[str, str], dict[str, Any], int], dict[str, Any]]


def default_json_post(
    url: str, headers: dict[str, str], payload: dict[str, Any], timeout: int = 45
) -> dict[str, Any]:
    """Send a JSON POST request with retries on transient status codes."""
    body = json.dumps(payload).encode("utf-8")
    req_headers = {"Content-Type": "application/json", "Accept": "application/json", **headers}

    last_error: Exception | None = None
    for attempt in range(3):
        req = urllib.request.Request(url, data=body, headers=req_headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            if exc.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(0.8 * (2**attempt))
                last_error = LLMError(f"HTTP {exc.code}: {err_body[:400]}")
                continue
            raise LLMError(f"HTTP {exc.code} from {url}: {err_body[:400]}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(0.8 * (2**attempt))
                continue
            raise LLMError(f"Request error for {url}: {exc}") from exc

    raise LLMError(f"Request failed after retries: {last_error}")


def extract_json_object(text: str) -> dict[str, Any] | list[Any] | None:
    """Best-effort extraction of a JSON object or array from an LLM text response."""
    stripped = text.strip()
    if not stripped:
        return None
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass

    # Strip markdown code fences if present
    if "```" in stripped:
        parts = stripped.split("```")
        for part in parts:
            candidate = part.strip()
            if candidate.lower().startswith("json"):
                candidate = candidate[4:].strip()
            if candidate.startswith("{") or candidate.startswith("["):
                try:
                    return json.loads(candidate)
                except json.JSONDecodeError:
                    continue

    # Scan for outermost JSON delimiters
    for open_ch, close_ch in (("{", "}"), ("[", "]")):
        start = stripped.find(open_ch)
        end = stripped.rfind(close_ch)
        if start != -1 and end > start:
            try:
                return json.loads(stripped[start : end + 1])
            except json.JSONDecodeError:
                continue
    return None


class BaseLLMClient(ABC):
    provider_name: str = ""

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str,
        timeout: int = 45,
        transport: TransportFn | None = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._post: TransportFn = transport or default_json_post

    @abstractmethod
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
        """Generate a completion from the provider."""
