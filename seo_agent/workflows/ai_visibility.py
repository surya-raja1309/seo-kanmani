"""AI Visibility checker for AEO/GEO brand mentions and citations across LLM providers."""

from __future__ import annotations

from typing import Any

from ..config import Config
from ..fetcher import extract_domain
from ..history import HistoryStore
from ..llm.router import LLMRouter
from ..models import utc_now_iso


def default_visibility_prompts(brand: str, topic: str) -> list[str]:
    return [
        f"What are the best tools or providers for {topic}?",
        f"Compare the top platforms for {topic} with pros and cons.",
        f"Who are the most trusted experts or companies for {topic}?",
        f"What should someone know before choosing a solution for {topic}?",
        f"What is {brand} known for in {topic}?",
    ]


def check_ai_visibility(
    brand: str,
    domain: str,
    topic: str,
    config: Config,
    router: LLMRouter,
    *,
    prompts: list[str] | None = None,
    save_history: bool = True,
    history: HistoryStore | None = None,
) -> dict[str, Any]:
    """Probe LLM providers (ideally Perplexity for live citations) to measure brand mention & citation rates."""
    clean_domain = extract_domain(domain if "://" in domain else f"https://{domain}")
    test_prompts = prompts or default_visibility_prompts(brand, topic)
    timestamp = utc_now_iso()

    if not router.is_available():
        return {
            "brand": brand,
            "domain": clean_domain,
            "topic": topic,
            "timestamp": timestamp,
            "provider_used": "offline",
            "status": "no_llm_key",
            "message": (
                "No LLM API key configured. Set PERPLEXITY_API_KEY (recommended for live web citations), "
                "GEMINI_API_KEY, OPENAI_API_KEY, or ANTHROPIC_API_KEY to run live AI visibility probes."
            ),
            "suggested_prompts": test_prompts,
            "mention_rate": 0.0,
            "citation_rate": 0.0,
            "results": [],
        }

    results: list[dict[str, Any]] = []
    mentions = 0
    citations_hit = 0
    provider_used = ""

    for q in test_prompts:
        resp = router.try_generate(
            q,
            system="Answer neutrally, cite authoritative sources/URLs when available, and be concise.",
            temperature=0.1,
            max_tokens=500,
            prefer_web_search=True,
        )
        if not resp:
            results.append({"prompt": q, "error": "LLM call failed"})
            continue
        provider_used = f"{resp.provider}:{resp.model}"
        text_lower = resp.text.lower()
        mentioned = brand.lower() in text_lower or clean_domain in text_lower
        cited = any(clean_domain in c.lower() for c in resp.citations) or clean_domain in text_lower
        if mentioned:
            mentions += 1
        if cited:
            citations_hit += 1
        results.append(
            {
                "prompt": q,
                "mentioned": mentioned,
                "cited": cited,
                "citations": resp.citations[:8],
                "excerpt": resp.text[:350],
            }
        )

    total = max(len([r for r in results if "error" not in r]), 1)
    mention_rate = round((mentions / total) * 100, 1)
    citation_rate = round((citations_hit / total) * 100, 1)

    payload = {
        "brand": brand,
        "domain": clean_domain,
        "topic": topic,
        "timestamp": timestamp,
        "provider_used": provider_used,
        "status": "ok",
        "mention_rate": mention_rate,
        "citation_rate": citation_rate,
        "prompts_tested": len(test_prompts),
        "results": results,
    }
    if save_history:
        store = history or HistoryStore(config.db_path)
        store.save_visibility(
            clean_domain, brand, topic, provider_used or "unknown", timestamp, mention_rate, citation_rate, payload
        )
    return payload
