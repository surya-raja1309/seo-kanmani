"""Weekly (7-day) and Monthly (30-day) SEO, AEO, GEO & E-E-A-T cadence reporting engine."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from ..history import HistoryStore
from ..llm.router import LLMRouter
from ..models import CadenceReport, utc_now_iso


def _issue_key(issue: dict[str, Any]) -> str:
    return f"{issue.get('code', '')}:{issue.get('title', '')}"


def build_cadence_report(
    domain: str,
    cadence: str,
    history: HistoryStore,
    *,
    router: LLMRouter | None = None,
    end_time: datetime | None = None,
) -> CadenceReport:
    """Aggregate audit history over trailing 7 days (weekly) or 30 days (monthly) with deltas."""
    c = cadence.strip().lower()
    if c not in ("weekly", "monthly"):
        raise ValueError("cadence must be 'weekly' or 'monthly'")
    days = 7 if c == "weekly" else 30

    end = (end_time or datetime.now(timezone.utc)).astimezone(timezone.utc)
    start = end - timedelta(days=days)
    window_snaps, baseline = history.get_window_audits(domain, days=days, end_time=end)

    if not window_snaps:
        # Fallback: check if any snapshot exists at all so we can give a helpful message
        latest_all = history.get_audits(domain, limit=1)
        if not latest_all:
            raise ValueError(
                f"No audit snapshots found for domain '{domain}'. Run `seo-agent audit <url>` first."
            )
        window_snaps = latest_all

    latest = window_snaps[-1]
    prev = baseline if baseline else (window_snaps[0] if len(window_snaps) > 1 else None)

    latest_overall = int(latest["overall_score"])
    prev_overall = int(prev["overall_score"]) if prev else None
    overall_delta = (latest_overall - prev_overall) if prev_overall is not None else None

    dim_fields = {
        "technical": ("Technical SEO", "technical_score"),
        "on_page": ("On-Page SEO", "on_page_score"),
        "aeo": ("AEO (Answer Engine)", "aeo_score"),
        "geo": ("GEO (Generative Engine)", "geo_score"),
        "eeat": ("E-E-A-T Trust", "eeat_score"),
    }
    dimension_trends: dict[str, dict[str, Any]] = {}
    for key, (label, col) in dim_fields.items():
        cur_val = int(latest[col])
        prev_val = int(prev[col]) if prev else None
        dimension_trends[key] = {
            "label": label,
            "current": cur_val,
            "previous": prev_val,
            "delta": (cur_val - prev_val) if prev_val is not None else None,
        }

    latest_issues = latest["payload"].get("issues") or []
    prev_issues = prev["payload"].get("issues") or [] if prev else []
    latest_map = {_issue_key(i): i for i in latest_issues}
    prev_map = {_issue_key(i): i for i in prev_issues}

    new_issues = [latest_map[k] for k in latest_map if k not in prev_map] if prev else []
    resolved_issues = [prev_map[k] for k in prev_map if k not in latest_map] if prev else []
    recurring_issues = [latest_map[k] for k in latest_map if k in prev_map] if prev else latest_issues

    severity_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    top_priorities = sorted(
        latest_issues,
        key=lambda i: (severity_rank.get(i.get("severity", "low"), 9), -float(i.get("ice_score", 0))),
    )[:10]

    score_series = [
        {
            "timestamp": s["timestamp"],
            "overall": s["overall_score"],
            "technical": s["technical_score"],
            "on_page": s["on_page_score"],
            "aeo": s["aeo_score"],
            "geo": s["geo_score"],
            "eeat": s["eeat_score"],
            "issue_count": s["issue_count"],
        }
        for s in window_snaps
    ]

    latest_dims = latest["payload"].get("dimensions") or {}
    aeo_m = (latest_dims.get("aeo") or {}).get("metrics") or {}
    geo_m = (latest_dims.get("geo") or {}).get("metrics") or {}
    vis_checks = history.get_visibility_checks(domain, since=start, limit=20)
    avg_mention = (
        round(sum(v["mention_rate"] for v in vis_checks) / len(vis_checks), 1)
        if vis_checks
        else None
    )
    avg_citation = (
        round(sum(v["citation_rate"] for v in vis_checks) / len(vis_checks), 1)
        if vis_checks
        else None
    )

    aeo_geo_highlights = {
        "aeo_score": int(latest["aeo_score"]),
        "geo_score": int(latest["geo_score"]),
        "llms_txt_found": bool(geo_m.get("llms_txt_found")),
        "blocked_core_ai_bots": geo_m.get("blocked_core_ai_bots", []),
        "question_headings": aeo_m.get("question_headings_count", 0),
        "concise_answer_blocks": aeo_m.get("concise_answer_paragraphs", 0),
        "has_faq_or_howto_schema": bool(aeo_m.get("has_faq_markup") or aeo_m.get("has_howto_markup")),
        "statistic_signals": geo_m.get("statistic_signals", 0),
        "authoritative_domains_cited": geo_m.get("authoritative_domains_cited", []),
        "visibility_checks_count": len(vis_checks),
        "avg_ai_mention_rate_pct": avg_mention,
        "avg_ai_citation_rate_pct": avg_citation,
    }

    ai_exec = ""
    provider_used = ""
    if router and router.is_available():
        delta_str = f"{overall_delta:+d}" if overall_delta is not None else "N/A (baseline)"
        prompt = (
            f"Write an executive {c.upper()} SEO, AEO & GEO stakeholder report summary for {domain}.\n"
            f"Period: {start.date().isoformat()} to {end.date().isoformat()} ({len(window_snaps)} snapshot(s)).\n"
            f"Overall Score: {latest_overall}/100 (delta: {delta_str}).\n"
            f"Dimension trends: {dimension_trends}\n"
            f"Resolved issues: {len(resolved_issues)}, New issues: {len(new_issues)}, Open priorities: {len(top_priorities)}.\n"
            f"AEO/GEO highlights: {aeo_geo_highlights}\n"
            f"Top priorities: {[p.get('title') for p in top_priorities[:5]]}\n\n"
            f"Structure with: 1) Headline Outcome, 2) Wins & Progress, 3) Risks/Regressions, "
            f"4) Next {'7-Day' if c == 'weekly' else '30-Day'} SEO/AEO/GEO Focus Plan."
        )
        resp = router.try_generate(prompt, temperature=0.25, max_tokens=750)
        if resp:
            ai_exec = resp.text
            provider_used = f"{resp.provider}:{resp.model}"

    return CadenceReport(
        domain=domain.lower(),
        cadence=c,
        period_start=start.date().isoformat(),
        period_end=end.date().isoformat(),
        generated_at=utc_now_iso(),
        snapshot_count=len(window_snaps),
        latest_overall=latest_overall,
        previous_overall=prev_overall,
        overall_delta=overall_delta,
        dimension_trends=dimension_trends,
        new_issues=new_issues,
        resolved_issues=resolved_issues,
        recurring_issues=recurring_issues,
        top_priorities=top_priorities,
        score_series=score_series,
        aeo_geo_highlights=aeo_geo_highlights,
        ai_executive_summary=ai_exec,
        llm_provider_used=provider_used or "offline:deterministic",
    )
