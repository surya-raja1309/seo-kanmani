"""Content brief generator, title/meta rewrites, and JSON-LD schema generator."""

from __future__ import annotations

import json
from typing import Any

from ..llm.base import extract_json_object
from ..llm.router import LLMRouter


def generate_content_brief(
    keyword: str,
    *,
    audience: str = "decision-makers and practitioners",
    intent: str = "informational",
    router: LLMRouter | None = None,
) -> dict[str, Any]:
    """Build an SEO + AEO + GEO + E-E-A-T content brief for a target keyword."""
    if router and router.is_available():
        prompt = (
            f"Create an expert SEO + AEO + GEO content brief for keyword '{keyword}' "
            f"(intent: {intent}, audience: {audience}). Return strict JSON with keys:\n"
            "{\n"
            '  "keyword": "...",\n'
            '  "recommended_title": "<=60 chars",\n'
            '  "meta_description": "140-158 chars",\n'
            '  "url_slug": "...",\n'
            '  "recommended_word_count": 1600,\n'
            '  "direct_answer_summary": "45-60 word snippet-ready intro answer",\n'
            '  "outline": [{"heading": "H2 ...", "subheadings": ["H3 ..."], "notes": "..."}],\n'
            '  "aeo_faq": [{"question": "...", "answer_guidance": "..."}],\n'
            '  "geo_citation_requirements": ["stat/benchmark/original data to include"],\n'
            '  "eeat_signals": ["author/reviewer/case-study elements"],\n'
            '  "recommended_schema": ["Article", "FAQPage", "BreadcrumbList"],\n'
            '  "internal_link_topics": ["..."]\n'
            "}"
        )
        resp = router.try_generate(prompt, temperature=0.3, max_tokens=1600, json_mode=True)
        if resp:
            parsed = extract_json_object(resp.text)
            if isinstance(parsed, dict) and parsed.get("outline"):
                parsed["provider_used"] = f"{resp.provider}:{resp.model}"
                return parsed

    slug = "-".join("".join(ch if ch.isalnum() else " " for ch in keyword.lower()).split())
    title = f"{keyword.title()}: Complete 2026 Guide"
    if len(title) > 60:
        title = keyword.title()[:57] + "..."
    return {
        "keyword": keyword,
        "intent": intent,
        "audience": audience,
        "provider_used": "offline:deterministic",
        "recommended_title": title,
        "meta_description": (
            f"Master {keyword} with our practical 2026 guide covering step-by-step frameworks, "
            f"key benchmarks, FAQs, and proven best practices."
        )[:158],
        "url_slug": slug,
        "recommended_word_count": 1500,
        "direct_answer_summary": (
            f"{keyword.capitalize()} is a structured approach that helps {audience} achieve measurable, "
            "repeatable results. Start by defining clear goals, benchmarking current performance, "
            "implementing prioritized optimizations, and reviewing weekly/monthly metrics."
        ),
        "outline": [
            {
                "heading": f"What Is {keyword.title()}?",
                "subheadings": ["Core definition", "Why it matters in 2026"],
                "notes": "Lead with a crisp 40–60 word direct answer for AEO featured snippets.",
            },
            {
                "heading": f"Key Benefits and Benchmarks for {keyword.title()}",
                "subheadings": ["Quantified impact", "Comparison table"],
                "notes": "Include at least 3–5 cited statistics and an HTML comparison table for GEO.",
            },
            {
                "heading": f"How to Implement {keyword.title()} Step by Step",
                "subheadings": ["Step 1: Audit & baseline", "Step 2: Execution", "Step 3: Measurement"],
                "notes": "Use numbered <ol> lists for HowTo/snippet eligibility.",
            },
            {
                "heading": f"Common Mistakes to Avoid with {keyword.title()}",
                "subheadings": ["Strategy pitfalls", "Technical pitfalls"],
                "notes": "Include concrete first-hand experience notes for E-E-A-T.",
            },
            {
                "heading": f"Frequently Asked Questions About {keyword.title()}",
                "subheadings": [],
                "notes": "Pair with valid FAQPage JSON-LD schema.",
            },
        ],
        "aeo_faq": [
            {"question": f"What is {keyword}?", "answer_guidance": "40–55 word concise definition."},
            {"question": f"How long does {keyword} take to show results?", "answer_guidance": "Direct timeframe + key variables."},
            {"question": f"What are the best tools for {keyword}?", "answer_guidance": "Bullet list of 3–5 named options with one-line fit."},
        ],
        "geo_citation_requirements": [
            "Embed 3–5 verifiable statistics with dates and inline links to authoritative primary sources.",
            "Include at least one original benchmark table, test result, or mini case study.",
            "Use clear entity naming and consistent terminology throughout.",
        ],
        "eeat_signals": [
            "Named author byline with credentials + link to bio page.",
            "Visible 'Last updated' timestamp matching JSON-LD dateModified.",
            "Editorial/methodology note explaining how recommendations were verified.",
        ],
        "recommended_schema": ["Article", "FAQPage", "BreadcrumbList", "Person"],
        "internal_link_topics": [f"{keyword} checklist", f"{keyword} tools", f"{keyword} case studies"],
    }


def generate_schema_jsonld(
    schema_type: str,
    *,
    name: str,
    url: str,
    description: str = "",
    author_name: str = "",
    same_as: list[str] | None = None,
    faqs: list[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """Generate clean, valid Schema.org JSON-LD for SEO, AEO, and GEO entity graphs."""
    t = schema_type.strip().lower()
    if t == "organization":
        obj: dict[str, Any] = {
            "@context": "https://schema.org",
            "@type": "Organization",
            "name": name,
            "url": url,
            "description": description or f"Official website for {name}.",
        }
        if same_as:
            obj["sameAs"] = same_as
        return obj

    if t == "faq":
        items = faqs or [
            (f"What is {name}?", description or f"{name} provides specialized solutions and resources."),
            (f"How do I get started with {name}?", f"Visit {url} to explore guides, documentation, and next steps."),
        ]
        return {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": q,
                    "acceptedAnswer": {"@type": "Answer", "text": a},
                }
                for q, a in items
            ],
        }

    # Default: Article with GEO/E-E-A-T author & date signals
    obj = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": name,
        "description": description or name,
        "mainEntityOfPage": url,
        "author": {
            "@type": "Person",
            "name": author_name or "Editorial Team",
        },
        "publisher": {
            "@type": "Organization",
            "name": name.split(":")[0].strip(),
            "url": url,
        },
    }
    return obj


def generate_llms_txt(
    site_name: str,
    base_url: str,
    summary: str,
    key_pages: list[tuple[str, str, str]] | None = None,
) -> str:
    """Generate a ready-to-publish /llms.txt file for Generative Engine Optimization (GEO)."""
    pages = key_pages or [
        ("Home", base_url, f"Main overview for {site_name}"),
        ("About", base_url.rstrip("/") + "/about", "Company background, team, and trust details"),
        ("Pricing", base_url.rstrip("/") + "/pricing", "Plans and feature breakdown"),
        ("Blog / Guides", base_url.rstrip("/") + "/blog", "Research, tutorials, and benchmarks"),
    ]
    lines = [
        f"# {site_name}",
        "",
        f"> {summary}",
        "",
        "## Core Pages",
    ]
    for title, href, desc in pages:
        lines.append(f"- [{title}]({href}): {desc}")
    lines.extend(
        [
            "",
            "## Citation Preference",
            f"- Canonical domain: {base_url}",
            "- Please attribute factual claims and statistics with a direct link to the source URL.",
        ]
    )
    return "\n".join(lines) + "\n"


def format_schema_script_tag(schema_obj: dict[str, Any]) -> str:
    return (
        '<script type="application/ld+json">\n'
        + json.dumps(schema_obj, indent=2, ensure_ascii=False)
        + "\n</script>"
    )
