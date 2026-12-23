"""Markdown formatters for AuditResult and CadenceReport."""

from __future__ import annotations

from ..models import AuditResult, CadenceReport


def _fmt_delta(delta: int | None) -> str:
    if delta is None:
        return "—"
    if delta > 0:
        return f"+{delta}"
    return str(delta)


def format_audit_markdown(audit: AuditResult) -> str:
    lines = [
        f"# SEO / AEO / GEO Audit Report — {audit.domain}",
        "",
        f"- **Agent:** SEO Kanmani",
        f"- **URL:** {audit.url}",
        f"- **Timestamp:** {audit.timestamp}",
        f"- **Pages Audited:** {audit.pages_audited}",
        f"- **Overall Score:** **{audit.overall_score}/100 ({audit.overall_grade})**",
    ]
    if audit.target_keyword:
        lines.append(f"- **Target Keyword:** `{audit.target_keyword}`")
    if audit.llm_provider_used:
        lines.append(f"- **AI Strategist:** `{audit.llm_provider_used}`")

    lines.extend(["", "## Scorecard", "", "| Dimension | Score | Grade | Summary |", "|---|---:|:---:|---|"])
    for dim in audit.dimensions.values():
        lines.append(f"| {dim.name} | {dim.score}/100 | {dim.grade} | {dim.summary} |")

    if audit.ai_summary:
        lines.extend(["", "## Executive AI Summary", "", audit.ai_summary.strip()])

    # AEO & GEO Snapshot
    geo_m = audit.dimensions["geo"].metrics if "geo" in audit.dimensions else {}
    aeo_m = audit.dimensions["aeo"].metrics if "aeo" in audit.dimensions else {}
    lines.extend(
        [
            "",
            "## AEO & GEO Readiness Snapshot",
            "",
            f"- **`/llms.txt`:** {'Found' if geo_m.get('llms_txt_found') else 'Missing'}",
            f"- **Blocked Core AI Bots:** {', '.join(geo_m.get('blocked_core_ai_bots') or []) or 'None'}",
            f"- **Question Headings (AEO):** {aeo_m.get('question_headings_count', 0)}",
            f"- **Snippet-Ready Answer Blocks (25–75 words):** {aeo_m.get('concise_answer_paragraphs', 0)}",
            f"- **FAQ/HowTo Schema:** {'Yes' if (aeo_m.get('has_faq_markup') or aeo_m.get('has_howto_markup')) else 'No'}",
            f"- **Statistic / Quantitative Signals (GEO):** {geo_m.get('statistic_signals', 0)}",
            f"- **External Domains Cited:** {geo_m.get('external_domains_cited', 0)}",
        ]
    )

    lines.extend(
        [
            "",
            "## Prioritized Action Plan (Sorted by Severity & ICE Score)",
            "",
            "| Severity | Category | ICE | Issue | Recommendation |",
            "|---|---|---:|---|---|",
        ]
    )
    for issue in audit.sorted_issues():
        lines.append(
            f"| `{issue.severity.upper()}` | `{issue.category}` | {issue.ice_score} | "
            f"**{issue.title}** | {issue.recommendation} |"
        )
    if not audit.issues:
        lines.append("| — | — | — | No issues detected | Keep monitoring weekly/monthly |")

    return "\n".join(lines) + "\n"


def format_cadence_markdown(report: CadenceReport) -> str:
    title = f"{report.cadence.title()} SEO / AEO / GEO Report — {report.domain}"
    lines = [
        f"# {title}",
        "",
        "- **Agent:** SEO Kanmani",
        f"- **Period:** {report.period_start} to {report.period_end}",
        f"- **Generated:** {report.generated_at}",
        f"- **Snapshots Analyzed:** {report.snapshot_count}",
        f"- **Overall Score:** **{report.latest_overall}/100** (Delta: **{_fmt_delta(report.overall_delta)}**)",
        f"- **AI Provider:** `{report.llm_provider_used}`",
        "",
        "## Dimension Trends",
        "",
        "| Dimension | Current | Previous | Delta |",
        "|---|---:|---:|---:|",
    ]
    for trend in report.dimension_trends.values():
        prev = f"{trend['previous']}/100" if trend["previous"] is not None else "—"
        lines.append(
            f"| {trend['label']} | {trend['current']}/100 | {prev} | {_fmt_delta(trend['delta'])} |"
        )

    hl = report.aeo_geo_highlights
    lines.extend(
        [
            "",
            "## AEO & GEO Highlights",
            "",
            f"- **AEO Score:** {hl.get('aeo_score', 0)}/100 ({hl.get('question_headings', 0)} Q-headings, {hl.get('concise_answer_blocks', 0)} snippet blocks)",
            f"- **GEO Score:** {hl.get('geo_score', 0)}/100 (`llms.txt`: {'Yes' if hl.get('llms_txt_found') else 'No'}, stats: {hl.get('statistic_signals', 0)})",
            f"- **Blocked Core AI Bots:** {', '.join(hl.get('blocked_core_ai_bots') or []) or 'None'}",
        ]
    )
    if hl.get("visibility_checks_count", 0) > 0:
        lines.append(
            f"- **AI Mention / Citation Rate:** {hl.get('avg_ai_mention_rate_pct')}% / "
            f"{hl.get('avg_ai_citation_rate_pct')}% across {hl['visibility_checks_count']} check(s)"
        )

    if report.ai_executive_summary:
        lines.extend(["", "## Executive Summary", "", report.ai_executive_summary.strip()])

    lines.extend(
        [
            "",
            f"## Issue Movement ({len(report.resolved_issues)} Resolved · {len(report.new_issues)} New · {len(report.recurring_issues)} Recurring)",
            "",
        ]
    )
    if report.resolved_issues:
        lines.append("### Resolved Issues")
        for i in report.resolved_issues[:10]:
            lines.append(f"- [x] `{i.get('category')}` **{i.get('title')}**")
        lines.append("")
    if report.new_issues:
        lines.append("### New Issues Introduced")
        for i in report.new_issues[:10]:
            lines.append(f"- [ ] `{str(i.get('severity', '')).upper()}` **{i.get('title')}** — {i.get('recommendation')}")
        lines.append("")

    lines.extend(
        [
            f"## Next {'7-Day' if report.cadence == 'weekly' else '30-Day'} Top Priorities",
            "",
            "| Severity | Category | ICE | Action |",
            "|---|---|---:|---|",
        ]
    )
    for p in report.top_priorities:
        lines.append(
            f"| `{str(p.get('severity', '')).upper()}` | `{p.get('category')}` | {p.get('ice_score', 0)} | "
            f"**{p.get('title')}** — {p.get('recommendation')} |"
        )
    return "\n".join(lines) + "\n"
