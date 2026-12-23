"""Technical SEO and On-Page SEO analyzers."""

from __future__ import annotations

import re
from typing import Any

from ..models import DimensionScore, Issue, PageData, SiteSignals, score_to_grade


def _penalty(issues: list[Issue], start: int = 100) -> int:
    weights = {"critical": 18, "high": 10, "medium": 5, "low": 2}
    score = start
    for issue in issues:
        score -= weights.get(issue.severity, 3)
    return max(0, min(100, score))


def analyze_technical(
    page: PageData, site_signals: SiteSignals | None = None
) -> tuple[DimensionScore, list[Issue]]:
    """Audit technical SEO health: status, HTTPS, canonical, robots, viewport, schema, speed, headers."""
    issues: list[Issue] = []
    url = page.final_url or page.url

    if page.error and page.status_code == 0:
        issues.append(
            Issue(
                code="TECH_FETCH_FAILED",
                category="technical",
                severity="critical",
                title="Page could not be fetched",
                detail=f"Fetching {url} failed: {page.error}",
                recommendation="Verify DNS, SSL certificates, firewall rules, and server uptime.",
                impact=10,
                confidence=10,
                effort=5,
                url=url,
            )
        )
    elif page.status_code >= 400:
        issues.append(
            Issue(
                code="TECH_HTTP_ERROR",
                category="technical",
                severity="critical",
                title=f"HTTP error status {page.status_code}",
                detail=f"Server returned HTTP {page.status_code} for {url}.",
                recommendation="Fix broken routes or configure a permanent 301 redirect to a live equivalent.",
                impact=10,
                confidence=10,
                effort=4,
                url=url,
            )
        )

    if not url.startswith("https://"):
        issues.append(
            Issue(
                code="TECH_NO_HTTPS",
                category="technical",
                severity="critical",
                title="Site is not served over HTTPS",
                detail=f"Final URL uses insecure HTTP: {url}",
                recommendation="Enable TLS/SSL and enforce 301 redirects from HTTP to HTTPS.",
                impact=9,
                confidence=10,
                effort=3,
                url=url,
            )
        )

    if "noindex" in page.meta_robots.lower():
        issues.append(
            Issue(
                code="TECH_NOINDEX",
                category="technical",
                severity="critical",
                title="Page contains noindex directive",
                detail=f"meta robots value is '{page.meta_robots}'.",
                recommendation="Remove 'noindex' if this page should rank in organic search and AI answers.",
                impact=10,
                confidence=9,
                effort=1,
                url=url,
            )
        )

    if not page.canonical:
        issues.append(
            Issue(
                code="TECH_MISSING_CANONICAL",
                category="technical",
                severity="medium",
                title="Missing canonical tag",
                detail="No <link rel='canonical'> tag detected.",
                recommendation="Add a self-referencing canonical URL to prevent duplicate-content dilution.",
                impact=6,
                confidence=9,
                effort=2,
                url=url,
            )
        )

    if not page.lang:
        issues.append(
            Issue(
                code="TECH_MISSING_LANG",
                category="technical",
                severity="low",
                title="Missing HTML lang attribute",
                detail="The <html> tag does not declare a language attribute.",
                recommendation="Add lang='en' (or the appropriate BCP-47 tag) to the <html> element.",
                impact=3,
                confidence=10,
                effort=1,
                url=url,
            )
        )

    if not page.viewport:
        issues.append(
            Issue(
                code="TECH_MISSING_VIEWPORT",
                category="technical",
                severity="high",
                title="Missing mobile viewport meta tag",
                detail="No <meta name='viewport'> tag found.",
                recommendation="Add <meta name='viewport' content='width=device-width, initial-scale=1'> for mobile-first indexing.",
                impact=8,
                confidence=10,
                effort=1,
                url=url,
            )
        )

    if not page.charset:
        issues.append(
            Issue(
                code="TECH_MISSING_CHARSET",
                category="technical",
                severity="low",
                title="Missing charset declaration",
                detail="No explicit <meta charset> declaration found.",
                recommendation="Add <meta charset='utf-8'> early in <head>.",
                impact=2,
                confidence=9,
                effort=1,
                url=url,
            )
        )

    if page.response_time_ms > 1800:
        issues.append(
            Issue(
                code="TECH_SLOW_TTFB",
                category="performance",
                severity="high",
                title=f"Slow server response ({page.response_time_ms} ms)",
                detail="Response time exceeded 1800 ms threshold.",
                recommendation="Enable CDN edge caching, compression (Brotli/Gzip), and optimize backend queries.",
                impact=8,
                confidence=8,
                effort=5,
                url=url,
            )
        )
    elif page.response_time_ms > 800:
        issues.append(
            Issue(
                code="TECH_MODERATE_TTFB",
                category="performance",
                severity="medium",
                title=f"Moderate server response time ({page.response_time_ms} ms)",
                detail="Aim for under 600–800 ms TTFB for optimal Core Web Vitals.",
                recommendation="Review caching headers, CDN TTL, and server-side rendering latency.",
                impact=5,
                confidence=8,
                effort=4,
                url=url,
            )
        )

    if page.content_bytes > 1_500_000:
        issues.append(
            Issue(
                code="TECH_HEAVY_HTML",
                category="performance",
                severity="medium",
                title=f"Large HTML document ({round(page.content_bytes / 1024)} KB)",
                detail="Oversized HTML slows parsing, mobile rendering, and crawl efficiency.",
                recommendation="Inline only critical CSS/JS, strip bloated state payloads, and paginate long lists.",
                impact=6,
                confidence=8,
                effort=5,
                url=url,
            )
        )

    if page.json_ld_errors:
        issues.append(
            Issue(
                code="SCHEMA_INVALID_JSONLD",
                category="schema",
                severity="high",
                title=f"Invalid JSON-LD structured data ({len(page.json_ld_errors)} error(s))",
                detail=f"JSON-LD parse error: {page.json_ld_errors[0]}",
                recommendation="Fix JSON syntax and validate with Schema.org / Rich Results validators.",
                impact=7,
                confidence=10,
                effort=2,
                url=url,
            )
        )
    elif not page.json_ld and not page.microdata_types:
        issues.append(
            Issue(
                code="SCHEMA_MISSING",
                category="schema",
                severity="medium",
                title="No structured data (JSON-LD / Microdata) found",
                detail="Structured data helps search engines and AI systems understand entities and rich results.",
                recommendation="Add relevant JSON-LD schema (Organization, WebPage, Article, Product, or FAQPage).",
                impact=7,
                confidence=9,
                effort=3,
                url=url,
            )
        )

    if site_signals:
        if not site_signals.robots_txt_found:
            issues.append(
                Issue(
                    code="TECH_NO_ROBOTS",
                    category="technical",
                    severity="medium",
                    title="robots.txt not found",
                    detail=f"Expected at {site_signals.robots_txt_url}.",
                    recommendation="Publish a robots.txt file declaring crawl rules, AI bot policy, and your XML sitemap.",
                    impact=5,
                    confidence=9,
                    effort=2,
                    url=site_signals.robots_txt_url,
                )
            )
        if not site_signals.sitemap_found:
            issues.append(
                Issue(
                    code="TECH_NO_SITEMAP",
                    category="technical",
                    severity="high",
                    title="XML sitemap not detected",
                    detail="No valid sitemap.xml found at robots.txt declarations or /sitemap.xml.",
                    recommendation="Generate and submit an XML sitemap listing canonical indexable URLs.",
                    impact=8,
                    confidence=9,
                    effort=3,
                    url=url,
                )
            )

    sec_headers_present = [
        h
        for h in ("strict-transport-security", "x-content-type-options", "content-security-policy")
        if h in page.headers
    ]
    if page.headers and len(sec_headers_present) == 0:
        issues.append(
            Issue(
                code="TECH_SECURITY_HEADERS",
                category="technical",
                severity="low",
                title="Key security headers missing",
                detail="Missing HSTS, X-Content-Type-Options, and Content-Security-Policy headers.",
                recommendation="Enable standard HTTP security headers at your CDN or web server.",
                impact=3,
                confidence=9,
                effort=2,
                url=url,
            )
        )

    score = _penalty(issues)
    metrics: dict[str, Any] = {
        "status_code": page.status_code,
        "https": url.startswith("https://"),
        "response_time_ms": page.response_time_ms,
        "html_kb": round(page.content_bytes / 1024, 1),
        "has_canonical": bool(page.canonical),
        "has_viewport": bool(page.viewport),
        "json_ld_blocks": len(page.json_ld),
        "json_ld_errors": len(page.json_ld_errors),
        "security_headers": sec_headers_present,
    }
    if site_signals:
        metrics["robots_txt_found"] = site_signals.robots_txt_found
        metrics["sitemap_found"] = site_signals.sitemap_found
        metrics["sitemap_url_count"] = site_signals.sitemap_url_count

    dim = DimensionScore(
        name="Technical SEO",
        score=score,
        grade=score_to_grade(score),
        summary=f"{len(issues)} technical issue(s) found; HTTP {page.status_code}, {page.response_time_ms} ms.",
        metrics=metrics,
    )
    return dim, issues


def analyze_on_page(
    page: PageData, target_keyword: str = ""
) -> tuple[DimensionScore, list[Issue]]:
    """Audit on-page SEO: title, meta description, H1/heading hierarchy, images, links, OG tags, keyword usage."""
    issues: list[Issue] = []
    url = page.final_url or page.url

    # Title
    tlen = len(page.title)
    if tlen == 0:
        issues.append(
            Issue(
                code="ONPAGE_MISSING_TITLE",
                category="on_page",
                severity="critical",
                title="Missing <title> tag",
                detail="Page has no title tag, hurting CTR and rankings.",
                recommendation="Write a compelling, unique 50–60 character title containing the primary keyword.",
                impact=10,
                confidence=10,
                effort=1,
                url=url,
            )
        )
    elif tlen < 30 or tlen > 65:
        issues.append(
            Issue(
                code="ONPAGE_TITLE_LENGTH",
                category="on_page",
                severity="medium",
                title=f"Title length outside ideal range ({tlen} chars)",
                detail=f"Title: '{page.title[:90]}'",
                recommendation="Keep titles between 50 and 60 characters to avoid truncation or weak relevance.",
                impact=5,
                confidence=9,
                effort=1,
                url=url,
            )
        )

    # Meta description
    dlen = len(page.meta_description)
    if dlen == 0:
        issues.append(
            Issue(
                code="ONPAGE_MISSING_META_DESC",
                category="on_page",
                severity="high",
                title="Missing meta description",
                detail="No meta description found for SERP snippet control.",
                recommendation="Add a clear 135–160 character meta description with a value proposition and CTA.",
                impact=7,
                confidence=10,
                effort=1,
                url=url,
            )
        )
    elif dlen < 70 or dlen > 165:
        issues.append(
            Issue(
                code="ONPAGE_META_DESC_LENGTH",
                category="on_page",
                severity="low",
                title=f"Meta description length suboptimal ({dlen} chars)",
                detail="Ideal range is 120–160 characters.",
                recommendation="Tune the description length to prevent truncation while staying persuasive.",
                impact=4,
                confidence=8,
                effort=1,
                url=url,
            )
        )

    # Headings
    h1s = [h for h in page.headings if h.level == 1]
    if len(h1s) == 0:
        issues.append(
            Issue(
                code="ONPAGE_MISSING_H1",
                category="on_page",
                severity="high",
                title="Missing H1 heading",
                detail="No <h1> heading found on the page.",
                recommendation="Add a single descriptive H1 reflecting the primary page topic.",
                impact=8,
                confidence=10,
                effort=1,
                url=url,
            )
        )
    elif len(h1s) > 1:
        issues.append(
            Issue(
                code="ONPAGE_MULTIPLE_H1",
                category="on_page",
                severity="medium",
                title=f"Multiple H1 headings ({len(h1s)})",
                detail="Pages generally perform best with one clear primary H1.",
                recommendation="Demote secondary H1 tags to H2/H3 for clean semantic hierarchy.",
                impact=4,
                confidence=8,
                effort=2,
                url=url,
            )
        )

    # Heading skip check
    skipped = False
    for prev, curr in zip(page.headings, page.headings[1:]):
        if curr.level > prev.level + 1:
            skipped = True
            break
    if skipped:
        issues.append(
            Issue(
                code="ONPAGE_HEADING_SKIP",
                category="on_page",
                severity="low",
                title="Skipped heading hierarchy levels",
                detail="Heading levels jump (e.g., H1 directly to H3 or H2 to H4).",
                recommendation="Structure headings sequentially (H1 -> H2 -> H3) for readability and extraction.",
                impact=3,
                confidence=9,
                effort=2,
                url=url,
            )
        )

    # Word count
    if page.word_count < 300:
        issues.append(
            Issue(
                code="ONPAGE_THIN_CONTENT",
                category="on_page",
                severity="high",
                title=f"Thin content ({page.word_count} words)",
                detail="Page has fewer than 300 readable words.",
                recommendation="Expand depth with intent-matched sections, examples, FAQs, and supporting data.",
                impact=8,
                confidence=8,
                effort=5,
                url=url,
            )
        )

    # Images
    missing_alt = [img for img in page.images if img.alt is None or img.alt.strip() == ""]
    if missing_alt:
        issues.append(
            Issue(
                code="ONPAGE_IMAGE_ALT",
                category="on_page",
                severity="medium",
                title=f"{len(missing_alt)} of {len(page.images)} image(s) missing alt text",
                detail="Missing alt attributes hurt accessibility, image search, and AI multimodal understanding.",
                recommendation="Add concise, descriptive alt text to all meaningful images.",
                impact=5,
                confidence=9,
                effort=2,
                url=url,
            )
        )

    # Internal links
    internal_links = [lnk for lnk in page.links if lnk.is_internal]
    external_links = [lnk for lnk in page.links if not lnk.is_internal]
    empty_anchors = [lnk for lnk in page.links if lnk.is_empty_anchor]
    if len(internal_links) < 2 and page.word_count > 150:
        issues.append(
            Issue(
                code="ONPAGE_LOW_INTERNAL_LINKS",
                category="on_page",
                severity="medium",
                title=f"Few internal links ({len(internal_links)})",
                detail="Weak internal linking reduces topical authority transfer and crawl discovery.",
                recommendation="Add 3–8 contextual internal links to related pillar and cluster pages.",
                impact=6,
                confidence=8,
                effort=2,
                url=url,
            )
        )
    if empty_anchors:
        issues.append(
            Issue(
                code="ONPAGE_EMPTY_ANCHORS",
                category="on_page",
                severity="low",
                title=f"{len(empty_anchors)} link(s) have empty anchor text",
                detail="Links without text provide poor topical and accessibility context.",
                recommendation="Provide descriptive anchor text or aria-labels for icon/image links.",
                impact=3,
                confidence=9,
                effort=2,
                url=url,
            )
        )

    # Open Graph
    if not page.open_graph.get("og:title") or not page.open_graph.get("og:description"):
        issues.append(
            Issue(
                code="ONPAGE_MISSING_OG",
                category="on_page",
                severity="low",
                title="Incomplete Open Graph tags",
                detail="Missing og:title and/or og:description metadata.",
                recommendation="Add og:title, og:description, og:image, and twitter:card tags for social/AI previews.",
                impact=3,
                confidence=10,
                effort=1,
                url=url,
            )
        )

    # Keyword placement check
    kw_metrics: dict[str, Any] = {}
    if target_keyword.strip():
        kw = target_keyword.strip().lower()
        body_lower = page.body_text.lower()
        occurrences = len(re.findall(re.escape(kw), body_lower))
        density = round((occurrences * max(len(kw.split()), 1) / max(page.word_count, 1)) * 100, 2)
        in_title = kw in page.title.lower()
        in_h1 = any(kw in h.text.lower() for h in h1s)
        in_meta = kw in page.meta_description.lower()
        in_url = kw.replace(" ", "-") in url.lower() or kw.replace(" ", "") in url.lower()
        kw_metrics = {
            "keyword": target_keyword,
            "occurrences": occurrences,
            "density_pct": density,
            "in_title": in_title,
            "in_h1": in_h1,
            "in_meta_description": in_meta,
            "in_url": in_url,
        }
        if not in_title:
            issues.append(
                Issue(
                    code="ONPAGE_KW_MISSING_TITLE",
                    category="on_page",
                    severity="high",
                    title=f"Target keyword missing from title: '{target_keyword}'",
                    detail="Primary keyword does not appear in the <title> tag.",
                    recommendation="Place the target keyword naturally near the front of the <title>.",
                    impact=8,
                    confidence=9,
                    effort=1,
                    url=url,
                )
            )
        if not in_h1:
            issues.append(
                Issue(
                    code="ONPAGE_KW_MISSING_H1",
                    category="on_page",
                    severity="medium",
                    title=f"Target keyword missing from H1: '{target_keyword}'",
                    detail="Primary keyword was not detected inside H1 heading(s).",
                    recommendation="Include the target keyword or close semantic match in the H1.",
                    impact=6,
                    confidence=9,
                    effort=1,
                    url=url,
                )
            )
        if density > 3.5:
            issues.append(
                Issue(
                    code="ONPAGE_KW_STUFFING",
                    category="on_page",
                    severity="medium",
                    title=f"Potential keyword over-optimization ({density}% density)",
                    detail=f"'{target_keyword}' appears {occurrences} times.",
                    recommendation="Reduce exact-match repetition and use natural synonyms/entities instead.",
                    impact=5,
                    confidence=8,
                    effort=2,
                    url=url,
                )
            )

    score = _penalty(issues)
    metrics = {
        "title_length": tlen,
        "meta_description_length": dlen,
        "h1_count": len(h1s),
        "heading_count": len(page.headings),
        "word_count": page.word_count,
        "readability_flesch": page.readability_score,
        "avg_sentence_length": page.avg_sentence_length,
        "image_count": len(page.images),
        "images_missing_alt": len(missing_alt),
        "internal_links": len(internal_links),
        "external_links": len(external_links),
        "list_count": page.list_count,
        "table_count": page.table_count,
    }
    if kw_metrics:
        metrics["keyword_analysis"] = kw_metrics

    dim = DimensionScore(
        name="On-Page SEO",
        score=score,
        grade=score_to_grade(score),
        summary=f"{page.word_count} words, Flesch {page.readability_score}, {len(issues)} issue(s).",
        metrics=metrics,
    )
    return dim, issues
