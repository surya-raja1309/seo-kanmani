"""Competitor & SERP gap analysis across Technical SEO, On-Page, AEO, GEO, and E-E-A-T."""

from __future__ import annotations

from typing import Any

from ..config import Config
from ..fetcher import extract_domain
from ..llm.router import LLMRouter
from .audit import run_audit


def compare_competitors(
    target_url: str,
    competitor_urls: list[str],
    config: Config,
    *,
    target_keyword: str = "",
    router: LLMRouter | None = None,
    allow_private: bool = False,
) -> dict[str, Any]:
    """Audit your target URL alongside competitor URLs and calculate concrete SEO/AEO/GEO gaps."""
    target = run_audit(
        target_url,
        config,
        target_keyword=target_keyword,
        router=None,
        save_history=True,
        allow_private=allow_private,
    )
    competitors = [
        run_audit(
            u,
            config,
            target_keyword=target_keyword,
            router=None,
            save_history=False,
            allow_private=allow_private,
        )
        for u in competitor_urls
    ]

    matrix: list[dict[str, Any]] = []
    for label, res in [("TARGET", target), *[(f"COMP_{idx+1}", c) for idx, c in enumerate(competitors)]]:
        matrix.append(
            {
                "role": label,
                "url": res.url,
                "domain": res.domain,
                "overall": res.overall_score,
                "technical": res.dimensions["technical"].score,
                "on_page": res.dimensions["on_page"].score,
                "aeo": res.dimensions["aeo"].score,
                "geo": res.dimensions["geo"].score,
                "eeat": res.dimensions["eeat"].score,
                "word_count": res.metrics.get("word_count", 0),
                "json_ld_blocks": res.metrics.get("json_ld_blocks", 0),
                "llms_txt": bool(res.site_signals.get("llms_txt_found")),
                "stat_signals": res.dimensions["geo"].metrics.get("statistic_signals", 0),
                "q_headings": res.dimensions["aeo"].metrics.get("question_headings_count", 0),
                "external_citations": res.dimensions["geo"].metrics.get("external_domains_cited", 0),
            }
        )

    gaps: list[dict[str, Any]] = []
    if competitors:
        comp_avg = {
            k: round(sum(c.dimensions[k].score for c in competitors) / len(competitors), 1)
            for k in ("technical", "on_page", "aeo", "geo", "eeat")
        }
        avg_words = round(sum(c.metrics.get("word_count", 0) for c in competitors) / len(competitors))
        avg_stats = round(
            sum(c.dimensions["geo"].metrics.get("statistic_signals", 0) for c in competitors) / len(competitors), 1
        )
        avg_qh = round(
            sum(c.dimensions["aeo"].metrics.get("question_headings_count", 0) for c in competitors) / len(competitors), 1
        )

        for dim, c_score in comp_avg.items():
            diff = round(target.dimensions[dim].score - c_score, 1)
            if diff < 0:
                gaps.append(
                    {
                        "area": dim,
                        "target": target.dimensions[dim].score,
                        "competitor_avg": c_score,
                        "gap": diff,
                        "action": f"Close {abs(diff)}-point deficit in {dim.upper()} against competitor average.",
                    }
                )
        if target.metrics.get("word_count", 0) < avg_words * 0.8:
            gaps.append(
                {
                    "area": "content_depth",
                    "target": target.metrics.get("word_count", 0),
                    "competitor_avg": avg_words,
                    "gap": target.metrics.get("word_count", 0) - avg_words,
                    "action": f"Expand topic coverage toward ~{avg_words} words with deeper subtopics and examples.",
                }
            )
        if target.dimensions["geo"].metrics.get("statistic_signals", 0) < avg_stats:
            gaps.append(
                {
                    "area": "geo_stat_density",
                    "target": target.dimensions["geo"].metrics.get("statistic_signals", 0),
                    "competitor_avg": avg_stats,
                    "gap": round(target.dimensions["geo"].metrics.get("statistic_signals", 0) - avg_stats, 1),
                    "action": "Add verifiable data points, benchmark numbers, and source citations to beat competitors for LLM citations.",
                }
            )
        if target.dimensions["aeo"].metrics.get("question_headings_count", 0) < avg_qh:
            gaps.append(
                {
                    "area": "aeo_question_headings",
                    "target": target.dimensions["aeo"].metrics.get("question_headings_count", 0),
                    "competitor_avg": avg_qh,
                    "gap": round(target.dimensions["aeo"].metrics.get("question_headings_count", 0) - avg_qh, 1),
                    "action": "Add conversational question H2/H3 headings followed by 40–60 word direct answers.",
                }
            )

        if any(c.site_signals.get("llms_txt_found") for c in competitors) and not target.site_signals.get("llms_txt_found"):
            gaps.append(
                {
                    "area": "llms_txt",
                    "target": False,
                    "competitor_avg": True,
                    "gap": -1,
                    "action": "Competitor(s) already publish /llms.txt — deploy yours to maintain AI discoverability parity.",
                }
            )

    summary = ""
    provider_used = ""
    if router and router.is_available():
        prompt = (
            f"Analyze this SEO/AEO/GEO competitor benchmark for target {extract_domain(target_url)} "
            f"(keyword: '{target_keyword or 'general'}'):\nMatrix: {matrix}\nGaps: {gaps}\n"
            "Provide a sharp 5-bullet competitive strategy to outrank them in classic search AND AI answers."
        )
        resp = router.try_generate(prompt, temperature=0.25, max_tokens=600, prefer_web_search=True)
        if resp:
            summary = resp.text
            provider_used = f"{resp.provider}:{resp.model}"

    return {
        "target_url": target.url,
        "target_keyword": target_keyword,
        "matrix": matrix,
        "gaps": sorted(gaps, key=lambda g: g["gap"] if isinstance(g["gap"], (int, float)) else -1),
        "ai_strategy": summary,
        "provider_used": provider_used or "offline:deterministic",
    }
