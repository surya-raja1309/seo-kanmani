"""Generative Engine Optimization (GEO) analyzer for LLM citations, AI crawlers, llms.txt & factual density."""

from __future__ import annotations

import re

from ..fetcher import extract_domain
from ..models import DimensionScore, Issue, PageData, SiteSignals, score_to_grade

_STATS_RE = re.compile(
    r"(\b\d+(?:\.\d+)?%\b|\$\d[\d,.]*(?:\s?(?:million|billion|thousand|k|m|b))?\b|\b\d{4}\s+(?:study|report|survey|benchmark)\b|\b\d[\d,.]*\s+(?:users|customers|companies|sites|pages|hours|days|percent|x\s+faster)\b)",
    re.IGNORECASE,
)
_ORIGINAL_DATA_RE = re.compile(
    r"\b(we analyzed|our research|our study|our survey|we tested|we found|original data|case study|benchmark data|proprietary)\b",
    re.IGNORECASE,
)
_QUOTE_RE = re.compile(r'["“][^"”]{25,240}["”]')
_TRUST_DOMAINS = (
    ".gov",
    ".edu",
    "wikipedia.org",
    "nature.com",
    "who.int",
    "arxiv.org",
    "w3.org",
    "schema.org",
    "developers.google.com",
    "mozilla.org",
    "harvard.edu",
    "mit.edu",
    "stanford.edu",
    "nytimes.com",
    "reuters.com",
    "bbc.com",
)
_CORE_AI_BOTS = ("GPTBot", "OAI-SearchBot", "ClaudeBot", "PerplexityBot", "Google-Extended")


def _extract_same_as_and_entities(page: PageData) -> tuple[bool, bool, bool]:
    has_org_or_person = False
    has_same_as = False
    has_date_modified = bool(page.meta_dates.get("dateModified") or page.meta_dates.get("article:modified_time"))

    def _walk(node: object) -> None:
        nonlocal has_org_or_person, has_same_as, has_date_modified
        if isinstance(node, dict):
            t = str(node.get("@type", ""))
            if any(k in t for k in ("Organization", "Person", "Corporation", "LocalBusiness", "Brand")):
                has_org_or_person = True
            if node.get("sameAs"):
                has_same_as = True
            if node.get("dateModified"):
                has_date_modified = True
            for v in node.values():
                _walk(v)
        elif isinstance(node, list):
            for x in node:
                _walk(x)

    _walk(page.json_ld)
    return has_org_or_person, has_same_as, has_date_modified


def analyze_geo(
    page: PageData, site_signals: SiteSignals | None = None
) -> tuple[DimensionScore, list[Issue]]:
    """Score how ready a site/page is to be crawled, understood, and cited by generative AI engines."""
    issues: list[Issue] = []
    url = page.final_url or page.url

    stat_matches = _STATS_RE.findall(page.body_text)
    original_data_hits = _ORIGINAL_DATA_RE.findall(page.body_text)
    quote_hits = _QUOTE_RE.findall(page.body_text)

    external_links = [lnk for lnk in page.links if not lnk.is_internal]
    ext_domains = {extract_domain(lnk.href) for lnk in external_links if lnk.href.startswith("http")}
    authoritative_citations = [
        d for d in ext_domains if any(d.endswith(td) or td in d for td in _TRUST_DOMAINS)
    ]

    has_org_person, has_same_as, has_date_modified = _extract_same_as_and_entities(page)
    has_author = bool(page.authors)

    score = 0

    # 1. AI Crawler Accessibility in robots.txt (20 pts)
    blocked_bots: list[str] = []
    if site_signals and site_signals.ai_bot_rules:
        for bot in _CORE_AI_BOTS:
            if site_signals.ai_bot_rules.get(bot) == "disallowed":
                blocked_bots.append(bot)
        if not blocked_bots:
            score += 20
        elif len(blocked_bots) <= 2:
            score += 10
            issues.append(
                Issue(
                    code="GEO_AI_BOTS_PARTIAL_BLOCK",
                    category="geo",
                    severity="high",
                    title=f"AI search crawlers blocked: {', '.join(blocked_bots)}",
                    detail="Blocking AI bots reduces visibility in ChatGPT Search, Claude, Perplexity, and Gemini AI Overviews.",
                    recommendation="Review robots.txt and allow OAI-SearchBot, PerplexityBot, ClaudeBot, and Google-Extended if AI citation traffic is a goal.",
                    impact=8,
                    confidence=9,
                    effort=1,
                    url=site_signals.robots_txt_url,
                )
            )
        else:
            issues.append(
                Issue(
                    code="GEO_AI_BOTS_BLOCKED",
                    category="geo",
                    severity="critical",
                    title=f"Major AI crawlers disallowed ({len(blocked_bots)}/{len(_CORE_AI_BOTS)})",
                    detail=f"Blocked bots: {', '.join(blocked_bots)}",
                    recommendation="Update robots.txt to permit retrieval bots (OAI-SearchBot, PerplexityBot, ClaudeBot, GPTBot) for generative engine indexing.",
                    impact=9,
                    confidence=10,
                    effort=1,
                    url=site_signals.robots_txt_url,
                )
            )
    else:
        score += 12  # neutral baseline when site signals unavailable

    # 2. llms.txt presence (15 pts)
    llms_found = bool(site_signals and site_signals.llms_txt_found)
    llms_full_found = bool(site_signals and site_signals.llms_full_txt_found)
    if llms_found:
        score += 12 + (3 if llms_full_found else 0)
    else:
        issues.append(
            Issue(
                code="GEO_MISSING_LLMS_TXT",
                category="geo",
                severity="medium",
                title="Missing /llms.txt AI discovery file",
                detail="Publishing /llms.txt gives LLMs a clean, markdown map of your authoritative pages and facts.",
                recommendation="Create /llms.txt (and optionally /llms-full.txt) summarizing brand identity, core docs, products, and canonical URLs.",
                impact=6,
                confidence=8,
                effort=2,
                url=site_signals.llms_txt_url if site_signals else url,
            )
        )

    # 3. Quantitative facts & statistics (20 pts — proven GEO citation lever)
    if len(stat_matches) >= 5:
        score += 20
    elif len(stat_matches) >= 2:
        score += 12
    else:
        issues.append(
            Issue(
                code="GEO_LOW_STAT_DENSITY",
                category="geo",
                severity="high",
                title=f"Low verifiable statistics / numeric evidence ({len(stat_matches)} found)",
                detail="Generative engines strongly prefer citing pages containing concrete numbers, percentages, benchmarks, and dates.",
                recommendation="Add specific statistics, measured outcomes, pricing/benchmark tables, and dated research findings.",
                impact=8,
                confidence=8,
                effort=3,
                url=url,
            )
        )

    # 4. Outbound authoritative citations (15 pts)
    if len(authoritative_citations) >= 2 or len(ext_domains) >= 4:
        score += 15
    elif len(ext_domains) >= 1:
        score += 8
    else:
        issues.append(
            Issue(
                code="GEO_NO_EXTERNAL_CITATIONS",
                category="geo",
                severity="medium",
                title="No outbound source citations detected",
                detail="Backing claims with authoritative external references increases LLM trust and citation probability.",
                recommendation="Cite primary studies, official docs, standards bodies, or .gov/.edu/.org sources inline.",
                impact=6,
                confidence=8,
                effort=2,
                url=url,
            )
        )

    # 5. Entity schema & sameAs corroboration (15 pts)
    if has_org_person and has_same_as:
        score += 15
    elif has_org_person:
        score += 8
        issues.append(
            Issue(
                code="GEO_MISSING_SAME_AS",
                category="geo",
                severity="low",
                title="Entity schema lacks sameAs corroboration links",
                detail="Adding sameAs URLs (Wikipedia, Wikidata, LinkedIn, GitHub, X) helps LLMs resolve your brand entity.",
                recommendation="Add sameAs profile URLs inside Organization/Person JSON-LD schema.",
                impact=5,
                confidence=8,
                effort=1,
                url=url,
            )
        )
    else:
        issues.append(
            Issue(
                code="GEO_NO_ENTITY_SCHEMA",
                category="geo",
                severity="medium",
                title="Missing Organization/Person entity JSON-LD",
                detail="LLMs rely on clear entity graphs to attribute facts accurately to your brand.",
                recommendation="Embed Organization and Author/Person JSON-LD with name, url, logo, description, and sameAs links.",
                impact=7,
                confidence=9,
                effort=2,
                url=url,
            )
        )

    # 6. Original research markers, quotes & freshness (15 pts)
    if original_data_hits:
        score += 5
    if quote_hits:
        score += 5
    if has_date_modified or has_author:
        score += 5
    else:
        issues.append(
            Issue(
                code="GEO_WEAK_ATTRIBUTION_FRESHNESS",
                category="geo",
                severity="medium",
                title="Missing author or dateModified freshness signals",
                detail="Generative engines prioritize fresh, attributed content over anonymous undated pages.",
                recommendation="Show visible 'Last updated' dates, author bylines, and matching JSON-LD dateModified/author fields.",
                impact=6,
                confidence=9,
                effort=2,
                url=url,
            )
        )

    score = max(0, min(100, score))
    metrics = {
        "ai_bot_rules": site_signals.ai_bot_rules if site_signals else {},
        "blocked_core_ai_bots": blocked_bots,
        "llms_txt_found": llms_found,
        "llms_full_txt_found": llms_full_found,
        "statistic_signals": len(stat_matches),
        "original_data_signals": len(original_data_hits),
        "quote_signals": len(quote_hits),
        "external_domains_cited": len(ext_domains),
        "authoritative_domains_cited": authoritative_citations,
        "has_entity_schema": has_org_person,
        "has_same_as": has_same_as,
        "has_date_modified": has_date_modified,
    }
    dim = DimensionScore(
        name="GEO (Generative Engine)",
        score=score,
        grade=score_to_grade(score),
        summary=(
            f"llms.txt={'yes' if llms_found else 'no'}, blocked AI bots={len(blocked_bots)}, "
            f"stats={len(stat_matches)}, citations={len(ext_domains)}."
        ),
        metrics=metrics,
    )
    return dim, issues
