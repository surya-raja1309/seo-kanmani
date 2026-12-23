"""Full single-page and multi-page crawl SEO/AEO/GEO/E-E-A-T audit workflows."""

from __future__ import annotations

from collections import deque
from dataclasses import asdict
from typing import Any

from ..analyzers import (
    analyze_aeo,
    analyze_eeat,
    analyze_geo,
    analyze_on_page,
    analyze_technical,
)
from ..config import Config
from ..fetcher import extract_domain, fetch_page, fetch_site_signals, normalize_url
from ..history import HistoryStore
from ..llm.router import LLMRouter
from ..models import (
    AuditResult,
    DimensionScore,
    Issue,
    PageData,
    SiteSignals,
    score_to_grade,
    utc_now_iso,
)

# Weighted composite score: balanced across classic SEO, AEO, GEO, and E-E-A-T
DIMENSION_WEIGHTS = {
    "technical": 0.25,
    "on_page": 0.25,
    "aeo": 0.20,
    "geo": 0.20,
    "eeat": 0.10,
}


def compute_overall_score(dimensions: dict[str, DimensionScore]) -> int:
    total_w = 0.0
    weighted = 0.0
    for key, weight in DIMENSION_WEIGHTS.items():
        if key in dimensions:
            weighted += dimensions[key].score * weight
            total_w += weight
    return int(round(weighted / total_w)) if total_w > 0 else 0


def audit_page_data(
    page: PageData,
    site_signals: SiteSignals | None = None,
    *,
    target_keyword: str = "",
) -> AuditResult:
    """Run all five analyzers on an already-fetched/parsed PageData object."""
    tech_dim, tech_issues = analyze_technical(page, site_signals)
    onpage_dim, onpage_issues = analyze_on_page(page, target_keyword=target_keyword)
    aeo_dim, aeo_issues = analyze_aeo(page)
    geo_dim, geo_issues = analyze_geo(page, site_signals)
    eeat_dim, eeat_issues = analyze_eeat(page)

    dimensions = {
        "technical": tech_dim,
        "on_page": onpage_dim,
        "aeo": aeo_dim,
        "geo": geo_dim,
        "eeat": eeat_dim,
    }
    issues: list[Issue] = tech_issues + onpage_issues + aeo_issues + geo_issues + eeat_issues
    overall = compute_overall_score(dimensions)

    return AuditResult(
        url=page.final_url or page.url,
        domain=extract_domain(page.final_url or page.url),
        timestamp=utc_now_iso(),
        target_keyword=target_keyword,
        overall_score=overall,
        overall_grade=score_to_grade(overall),
        dimensions=dimensions,
        issues=issues,
        metrics={
            "status_code": page.status_code,
            "response_time_ms": page.response_time_ms,
            "word_count": page.word_count,
            "readability_flesch": page.readability_score,
            "title": page.title,
            "meta_description": page.meta_description,
            "h1_count": sum(1 for h in page.headings if h.level == 1),
            "internal_links": sum(1 for l in page.links if l.is_internal),
            "external_links": sum(1 for l in page.links if not l.is_internal),
            "images": len(page.images),
            "json_ld_blocks": len(page.json_ld),
        },
        site_signals=asdict(site_signals) if site_signals else {},
        pages_audited=1,
        page_scores=[
            {
                "url": page.final_url or page.url,
                "overall": overall,
                "technical": tech_dim.score,
                "on_page": onpage_dim.score,
                "aeo": aeo_dim.score,
                "geo": geo_dim.score,
                "eeat": eeat_dim.score,
                "word_count": page.word_count,
                "issues": len(issues),
            }
        ],
    )


def _generate_ai_summary(audit: AuditResult, router: LLMRouter | None) -> tuple[str, str]:
    if not router or not router.is_available():
        return "", ""
    top_issues = [
        f"[{i.severity.upper()}] {i.title} (ICE {i.ice_score}) — {i.recommendation}"
        for i in audit.sorted_issues()[:10]
    ]
    dim_lines = [f"- {d.name}: {d.score}/100 ({d.grade})" for d in audit.dimensions.values()]
    prompt = (
        f"You are a senior Principal SEO, AEO, and GEO strategist.\n"
        f"Summarize this audit for {audit.url} (overall {audit.overall_score}/100, grade {audit.overall_grade}):\n"
        f"Dimensions:\n" + "\n".join(dim_lines) + "\n\n"
        f"Top prioritized issues:\n" + "\n".join(top_issues) + "\n\n"
        "Deliver:\n"
        "1) 3-sentence executive diagnosis.\n"
        "2) Top 3 quick wins for traditional SEO.\n"
        "3) Top 3 actions specifically to improve AEO (Answer Engine Optimization) & GEO (LLM citations).\n"
        "Keep it crisp, actionable, and executive-ready."
    )
    resp = router.try_generate(prompt, temperature=0.25, max_tokens=700)
    if not resp:
        return "", ""
    return resp.text, f"{resp.provider}:{resp.model}"


def run_audit(
    url: str,
    config: Config,
    *,
    target_keyword: str = "",
    router: LLMRouter | None = None,
    save_history: bool = True,
    history: HistoryStore | None = None,
    allow_private: bool = False,
) -> AuditResult:
    """Fetch a single URL plus site-level signals (robots.txt, sitemap, llms.txt), audit, and persist."""
    norm = normalize_url(url)
    page = fetch_page(
        norm,
        user_agent=config.user_agent,
        timeout=config.timeout,
        max_bytes=config.max_bytes,
        allow_private=allow_private,
    )
    signals = fetch_site_signals(
        page.final_url or norm,
        user_agent=config.user_agent,
        timeout=min(config.timeout, 10),
        allow_private=allow_private,
    )
    result = audit_page_data(page, signals, target_keyword=target_keyword)
    summary, used = _generate_ai_summary(result, router)
    result.ai_summary = summary
    result.llm_provider_used = used

    if save_history:
        store = history or HistoryStore(config.db_path)
        store.save_audit(result)
    return result


def run_crawl_audit(
    start_url: str,
    config: Config,
    *,
    max_pages: int = 8,
    router: LLMRouter | None = None,
    save_history: bool = True,
    history: HistoryStore | None = None,
    allow_private: bool = False,
) -> AuditResult:
    """Crawl up to max_pages internal URLs, audit each, aggregate scores and deduplicated issues."""
    norm_start = normalize_url(start_url)
    domain = extract_domain(norm_start)
    signals = fetch_site_signals(
        norm_start,
        user_agent=config.user_agent,
        timeout=min(config.timeout, 10),
        allow_private=allow_private,
    )

    queue: deque[str] = deque([norm_start])
    visited: set[str] = set()
    page_audits: list[AuditResult] = []
    limit = max(1, min(max_pages, 50))

    while queue and len(page_audits) < limit:
        current = queue.popleft()
        if current in visited:
            continue
        visited.add(current)

        page = fetch_page(
            current,
            user_agent=config.user_agent,
            timeout=config.timeout,
            max_bytes=config.max_bytes,
            allow_private=allow_private,
        )
        if page.content_type and "html" not in page.content_type.lower() and page.status_code == 200:
            continue

        pa = audit_page_data(page, signals)
        page_audits.append(pa)

        for link in page.links:
            if not link.is_internal or not link.href.startswith("http"):
                continue
            cand = normalize_url(link.href)
            if extract_domain(cand) != domain:
                continue
            if any(
                cand.lower().endswith(ext)
                for ext in (".pdf", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".zip", ".css", ".js", ".xml")
            ):
                continue
            if cand not in visited and cand not in queue:
                queue.append(cand)

    if not page_audits:
        raise RuntimeError(f"Unable to crawl any HTML pages from {norm_start}")

    # Aggregate dimension scores by mean across crawled pages
    dim_keys = ["technical", "on_page", "aeo", "geo", "eeat"]
    agg_dims: dict[str, DimensionScore] = {}
    for key in dim_keys:
        avg_score = int(round(sum(pa.dimensions[key].score for pa in page_audits) / len(page_audits)))
        agg_dims[key] = DimensionScore(
            name=page_audits[0].dimensions[key].name,
            score=avg_score,
            grade=score_to_grade(avg_score),
            summary=f"Average across {len(page_audits)} crawled page(s).",
            metrics=page_audits[0].dimensions[key].metrics,
        )

    # Deduplicate issues by (code, title), tracking affected URLs
    dedup: dict[str, Issue] = {}
    counts: dict[str, int] = {}
    for pa in page_audits:
        for issue in pa.issues:
            key = f"{issue.code}:{issue.title}"
            counts[key] = counts.get(key, 0) + 1
            if key not in dedup:
                dedup[key] = issue
            else:
                if counts[key] > 1:
                    dedup[key].detail = f"Seen on {counts[key]}/{len(page_audits)} page(s). Example: {issue.url}"

    overall = compute_overall_score(agg_dims)
    avg_words = int(round(sum(pa.metrics.get("word_count", 0) for pa in page_audits) / len(page_audits)))
    avg_ttfb = int(round(sum(pa.metrics.get("response_time_ms", 0) for pa in page_audits) / len(page_audits)))

    aggregate = AuditResult(
        url=norm_start,
        domain=domain,
        timestamp=utc_now_iso(),
        overall_score=overall,
        overall_grade=score_to_grade(overall),
        dimensions=agg_dims,
        issues=list(dedup.values()),
        metrics={
            "pages_crawled": len(page_audits),
            "avg_word_count": avg_words,
            "avg_response_time_ms": avg_ttfb,
            "unique_issues": len(dedup),
            "total_issue_occurrences": sum(counts.values()),
        },
        site_signals=asdict(signals),
        pages_audited=len(page_audits),
        page_scores=[pa.page_scores[0] for pa in page_audits if pa.page_scores],
    )

    summary, used = _generate_ai_summary(aggregate, router)
    aggregate.ai_summary = summary
    aggregate.llm_provider_used = used

    if save_history:
        store = history or HistoryStore(config.db_path)
        store.save_audit(aggregate)
    return aggregate
