"""Keyword research, search-intent classification, pillar/cluster mapping & AEO question generation."""

from __future__ import annotations

from typing import Any

from ..llm.base import extract_json_object
from ..llm.router import LLMRouter

_TRANSACTIONAL_TERMS = ("buy", "price", "pricing", "cost", "hire", "agency", "service", "services", "discount", "demo", "free trial", "software", "tool", "near me", "quote")
_COMMERCIAL_TERMS = ("best", "top", "vs", "versus", "compare", "comparison", "review", "reviews", "alternative", "alternatives", "recommended")
_NAVIGATIONAL_TERMS = ("login", "sign in", "dashboard", "docs", "documentation", "support", "contact", "official")


def classify_intent(keyword: str) -> str:
    k = keyword.strip().lower()
    if any(t in k for t in _NAVIGATIONAL_TERMS):
        return "navigational"
    if k.startswith(("what is ", "what are ", "how does ", "how do ", "how to ", "why is ", "why are ", "when should ")):
        return "informational"
    if "best practices" in k:
        return "informational"
    if any(t in k for t in _COMMERCIAL_TERMS):
        return "commercial"
    if any(t in k for t in _TRANSACTIONAL_TERMS):
        return "transactional"
    return "informational"


def _deterministic_keyword_plan(seed: str, market: str, count: int) -> dict[str, Any]:
    s = seed.strip()
    s_low = s.lower()
    best_label = f"best {s}" if ("tool" in s_low or "software" in s_low) else f"best {s} tools"
    svc_label = s if "service" in s_low else f"{s} services"
    candidates = [
        (f"{s}", "pillar"),
        (f"what is {s}", "aeo_question"),
        (f"how does {s} work", "aeo_question"),
        (f"how to get started with {s}", "how_to"),
        (f"{s} best practices", "guide"),
        (f"{s} checklist", "template"),
        (best_label, "commercial"),
        (f"{s} vs traditional approach", "comparison"),
        (f"{s} pricing and ROI", "commercial"),
        (svc_label, "transactional"),
        (f"{s} for beginners", "guide"),
        (f"{s} for small business", "segment"),
        (f"{s} for enterprise", "segment"),
        (f"{s} metrics and KPIs", "measurement"),
        (f"{s} common mistakes", "troubleshooting"),
        (f"{s} examples and case studies", "proof"),
        (f"{s} statistics 2026", "geo_data"),
        (f"why is {s} important", "aeo_question"),
        (f"{s} strategy template", "template"),
        (f"{s} alternatives", "commercial"),
    ]
    keywords = []
    for kw, angle in candidates[: max(5, min(count, len(candidates)))]:
        intent = classify_intent(kw)
        priority = "high" if angle in ("pillar", "aeo_question", "commercial", "geo_data") else "medium"
        keywords.append(
            {
                "keyword": kw,
                "intent": intent,
                "angle": angle,
                "priority": priority,
                "recommended_format": (
                    "Direct-answer FAQ + concise 50-word intro"
                    if angle == "aeo_question"
                    else "Comparison table + pros/cons"
                    if angle in ("commercial", "comparison")
                    else "Data-backed research post with citations"
                    if angle == "geo_data"
                    else "Comprehensive guide / pillar page"
                ),
            }
        )

    clusters = {
        "Pillar & Core Foundations": [k["keyword"] for k in keywords if k["angle"] in ("pillar", "guide", "template", "measurement")],
        "AEO / Conversational Questions": [k["keyword"] for k in keywords if k["angle"] in ("aeo_question", "how_to", "troubleshooting")],
        "Commercial & Conversion": [k["keyword"] for k in keywords if k["intent"] in ("commercial", "transactional")],
        "GEO Citation & Proof Assets": [k["keyword"] for k in keywords if k["angle"] in ("geo_data", "proof", "segment")],
    }
    return {
        "seed": s,
        "market": market,
        "provider_used": "offline:deterministic",
        "keywords": keywords,
        "clusters": {k: v for k, v in clusters.items() if v},
        "aeo_questions": [k["keyword"] for k in keywords if k["angle"] == "aeo_question"],
    }


def research_keywords(
    seed: str,
    *,
    market: str = "global",
    count: int = 18,
    router: LLMRouter | None = None,
) -> dict[str, Any]:
    """Generate keyword ideas, search-intent labels, topic clusters, and AEO/GEO query angles."""
    if router and router.is_available():
        prompt = (
            f"You are an SEO, AEO, and GEO keyword strategist. Build a keyword cluster plan for seed topic '{seed}' "
            f"(target market: {market}). Return JSON strictly matching this schema:\n"
            "{\n"
            '  "seed": "...",\n'
            '  "market": "...",\n'
            '  "keywords": [\n'
            '    {"keyword": "...", "intent": "informational|commercial|transactional|navigational", '
            '"priority": "high|medium|low", "difficulty_estimate": "low|medium|high", '
            '"recommended_format": "...", "angle": "pillar|aeo_question|commercial|comparison|geo_data|guide"}\n'
            "  ],\n"
            '  "clusters": {"Cluster Name": ["kw1", "kw2"]},\n'
            '  "aeo_questions": ["conversational question 1", "..."],\n'
            '  "geo_prompts_to_track": ["prompt users ask ChatGPT/Perplexity/Gemini about this topic"]\n'
            "}\n"
            f"Generate roughly {count} high-value keywords including conversational AEO questions and GEO citation topics."
        )
        resp = router.try_generate(prompt, temperature=0.35, max_tokens=1600, json_mode=True, prefer_web_search=True)
        if resp:
            parsed = extract_json_object(resp.text)
            if isinstance(parsed, dict) and parsed.get("keywords"):
                parsed["provider_used"] = f"{resp.provider}:{resp.model}"
                if resp.citations:
                    parsed["citations"] = resp.citations
                return parsed

    return _deterministic_keyword_plan(seed, market, count)
