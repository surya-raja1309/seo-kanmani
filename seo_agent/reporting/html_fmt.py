"""Self-contained styled HTML report exporters with inline SVG charts."""

from __future__ import annotations

import html

from ..models import AuditResult, CadenceReport


def _score_color(score: int) -> str:
    if score >= 85:
        return "#16a34a"
    if score >= 70:
        return "#2563eb"
    if score >= 55:
        return "#d97706"
    return "#dc2626"


def _bar_svg(items: list[tuple[str, int]]) -> str:
    bar_h = 26
    gap = 12
    height = max(60, len(items) * (bar_h + gap) + 16)
    rows = []
    for idx, (label, val) in enumerate(items):
        y = idx * (bar_h + gap) + 10
        w = max(4, int((max(0, min(100, val)) / 100) * 320))
        color = _score_color(val)
        rows.append(
            f'<text x="0" y="{y + 18}" fill="#cbd5e1" font-size="13" font-family="system-ui,sans-serif">{html.escape(label)}</text>'
            f'<rect x="180" y="{y}" width="320" height="{bar_h}" rx="6" fill="#1e293b"/>'
            f'<rect x="180" y="{y}" width="{w}" height="{bar_h}" rx="6" fill="{color}"/>'
            f'<text x="512" y="{y + 18}" fill="#f8fafc" font-size="13" font-weight="600" font-family="system-ui,sans-serif">{val}</text>'
        )
    return f'<svg viewBox="0 0 560 {height}" width="100%" role="img" aria-label="Dimension scores">{"".join(rows)}</svg>'


def _trend_svg(series: list[dict[str, object]]) -> str:
    if len(series) < 2:
        return ""
    vals = [int(p.get("overall", 0)) for p in series]
    n = len(vals)
    coords = []
    for i, v in enumerate(vals):
        x = 30 + (i / (n - 1)) * 500
        y = 140 - (max(0, min(100, v)) / 100) * 110
        coords.append((x, y, v, str(p_label := str(series[i].get("timestamp", ""))[:10])))
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y, _, _ in coords)
    circles = "".join(
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="#38bdf8" stroke="#0f172a" stroke-width="2">'
        f'<title>{lbl}: {v}/100</title></circle>'
        for x, y, v, lbl in coords
    )
    return (
        '<svg viewBox="0 0 560 165" width="100%" role="img" aria-label="Score trend">'
        '<line x1="30" y1="30" x2="530" y2="30" stroke="#334155" stroke-dasharray="4 4"/>'
        '<line x1="30" y1="85" x2="530" y2="85" stroke="#334155" stroke-dasharray="4 4"/>'
        '<line x1="30" y1="140" x2="530" y2="140" stroke="#475569"/>'
        f'<polyline fill="none" stroke="#38bdf8" stroke-width="3" points="{pts}"/>'
        f'{circles}'
        '<text x="0" y="34" fill="#94a3b8" font-size="11">100</text>'
        '<text x="6" y="89" fill="#94a3b8" font-size="11">50</text>'
        '<text x="12" y="144" fill="#94a3b8" font-size="11">0</text>'
        f'<text x="30" y="158" fill="#94a3b8" font-size="11">{html.escape(coords[0][3])}</text>'
        f'<text x="465" y="158" fill="#94a3b8" font-size="11">{html.escape(coords[-1][3])}</text>'
        '</svg>'
    )


_BASE_CSS = """
body{margin:0;background:#0b1120;color:#e2e8f0;font-family:system-ui,-apple-system,sans-serif;line-height:1.5}
.wrap{max-width:1040px;margin:0 auto;padding:32px 20px}
.card{background:#0f172a;border:1px solid #1e293b;border-radius:14px;padding:22px;margin-bottom:20px}
.hero{display:flex;justify-content:space-between;align-items:center;gap:20px;flex-wrap:wrap}
.score-pill{min-width:120px;text-align:center;padding:16px 20px;border-radius:14px;background:#1e293b;border:1px solid #334155}
.score-num{font-size:40px;font-weight:800;line-height:1}
.muted{color:#94a3b8;font-size:13px}
h1{margin:0 0 6px;font-size:26px;color:#f8fafc}
h2{margin:0 0 14px;font-size:18px;color:#f8fafc}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{padding:10px 8px;border-bottom:1px solid #1e293b;text-align:left;vertical-align:top}
th{color:#94a3b8;font-weight:600;font-size:12px;text-transform:uppercase;letter-spacing:.04em}
.badge{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;text-transform:uppercase}
.critical{background:#7f1d1d;color:#fecaca}.high{background:#7c2d12;color:#fed7aa}
.medium{background:#78350f;color:#fde68a}.low{background:#1e3a5f;color:#bae6fd}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:14px}
.kpi{background:#1e293b;padding:14px;border-radius:10px}.kpi .val{font-size:22px;font-weight:700;color:#f8fafc}
pre{white-space:pre-wrap;font-family:inherit;margin:0;color:#cbd5e1}
"""


def format_audit_html(audit: AuditResult) -> str:
    dim_items = [(d.name, d.score) for d in audit.dimensions.values()]
    color = _score_color(audit.overall_score)
    rows_html = []
    for i in audit.sorted_issues():
        rows_html.append(
            f"<tr><td><span class='badge {html.escape(i.severity)}'>{html.escape(i.severity)}</span></td>"
            f"<td>{html.escape(i.category)}</td><td>{i.ice_score}</td>"
            f"<td><strong>{html.escape(i.title)}</strong><div class='muted'>{html.escape(i.detail)}</div></td>"
            f"<td>{html.escape(i.recommendation)}</td></tr>"
        )
    ai_block = (
        f"<div class='card'><h2>AI Executive Diagnosis</h2><pre>{html.escape(audit.ai_summary)}</pre></div>"
        if audit.ai_summary
        else ""
    )
    geo_m = audit.dimensions["geo"].metrics if "geo" in audit.dimensions else {}
    aeo_m = audit.dimensions["aeo"].metrics if "aeo" in audit.dimensions else {}

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SEO/AEO/GEO Audit — {html.escape(audit.domain)}</title>
<style>{_BASE_CSS}</style></head>
<body><div class="wrap">
  <div class="card hero">
    <div>
      <div class="muted">SEO KANMANI · SEO / AEO / GEO / E-E-A-T AUDIT</div>
      <h1>{html.escape(audit.domain)}</h1>
      <div class="muted">{html.escape(audit.url)} · {html.escape(audit.timestamp)} · {audit.pages_audited} page(s)</div>
    </div>
    <div class="score-pill">
      <div class="score-num" style="color:{color}">{audit.overall_score}</div>
      <div class="muted">Grade {html.escape(audit.overall_grade)} / 100</div>
    </div>
  </div>
  <div class="card"><h2>Scorecard</h2>{_bar_svg(dim_items)}</div>
  <div class="card"><h2>AEO &amp; GEO Readiness</h2>
    <div class="grid">
      <div class="kpi"><div class="muted">/llms.txt</div><div class="val">{'Present' if geo_m.get('llms_txt_found') else 'Missing'}</div></div>
      <div class="kpi"><div class="muted">Blocked AI Bots</div><div class="val">{len(geo_m.get('blocked_core_ai_bots') or [])}</div></div>
      <div class="kpi"><div class="muted">Q-Headings (AEO)</div><div class="val">{aeo_m.get('question_headings_count', 0)}</div></div>
      <div class="kpi"><div class="muted">Answer Blocks</div><div class="val">{aeo_m.get('concise_answer_paragraphs', 0)}</div></div>
      <div class="kpi"><div class="muted">Stats Signals (GEO)</div><div class="val">{geo_m.get('statistic_signals', 0)}</div></div>
      <div class="kpi"><div class="muted">External Citations</div><div class="val">{geo_m.get('external_domains_cited', 0)}</div></div>
    </div>
  </div>
  {ai_block}
  <div class="card"><h2>Prioritized Action Plan ({len(audit.issues)} issues)</h2>
    <table><thead><tr><th>Severity</th><th>Category</th><th>ICE</th><th>Issue</th><th>Recommendation</th></tr></thead>
    <tbody>{''.join(rows_html) or '<tr><td colspan="5">No issues found.</td></tr>'}</tbody></table>
  </div>
</div></body></html>
"""


def format_cadence_html(report: CadenceReport) -> str:
    color = _score_color(report.latest_overall)
    delta_txt = (
        f"{report.overall_delta:+d} vs prior" if report.overall_delta is not None else "Baseline snapshot"
    )
    dim_items = [(t["label"], int(t["current"])) for t in report.dimension_trends.values()]
    trend_chart = _trend_svg(report.score_series)
    rows_html = []
    for p in report.top_priorities:
        sev = str(p.get("severity", "low"))
        rows_html.append(
            f"<tr><td><span class='badge {html.escape(sev)}'>{html.escape(sev)}</span></td>"
            f"<td>{html.escape(str(p.get('category', '')))}</td><td>{p.get('ice_score', 0)}</td>"
            f"<td><strong>{html.escape(str(p.get('title', '')))}</strong></td>"
            f"<td>{html.escape(str(p.get('recommendation', '')))}</td></tr>"
        )
    ai_block = (
        f"<div class='card'><h2>Executive Summary</h2><pre>{html.escape(report.ai_executive_summary)}</pre></div>"
        if report.ai_executive_summary
        else ""
    )
    hl = report.aeo_geo_highlights

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(report.cadence.title())} SEO/AEO/GEO Report — {html.escape(report.domain)}</title>
<style>{_BASE_CSS}</style></head>
<body><div class="wrap">
  <div class="card hero">
    <div>
      <div class="muted">SEO KANMANI · {html.escape(report.cadence.upper())} STAKEHOLDER REPORT</div>
      <h1>{html.escape(report.domain)}</h1>
      <div class="muted">{html.escape(report.period_start)} → {html.escape(report.period_end)} · {report.snapshot_count} snapshot(s)</div>
    </div>
    <div class="score-pill">
      <div class="score-num" style="color:{color}">{report.latest_overall}</div>
      <div class="muted">{html.escape(delta_txt)}</div>
    </div>
  </div>
  <div class="card"><h2>KPI Overview</h2>
    <div class="grid">
      <div class="kpi"><div class="muted">Resolved Issues</div><div class="val" style="color:#4ade80">{len(report.resolved_issues)}</div></div>
      <div class="kpi"><div class="muted">New Issues</div><div class="val" style="color:#f87171">{len(report.new_issues)}</div></div>
      <div class="kpi"><div class="muted">AEO Score</div><div class="val">{hl.get('aeo_score', 0)}/100</div></div>
      <div class="kpi"><div class="muted">GEO Score</div><div class="val">{hl.get('geo_score', 0)}/100</div></div>
      <div class="kpi"><div class="muted">/llms.txt</div><div class="val">{'Yes' if hl.get('llms_txt_found') else 'No'}</div></div>
      <div class="kpi"><div class="muted">Blocked AI Bots</div><div class="val">{len(hl.get('blocked_core_ai_bots') or [])}</div></div>
    </div>
  </div>
  {f"<div class='card'><h2>Overall Score Trend</h2>{trend_chart}</div>" if trend_chart else ""}
  <div class="card"><h2>Current Dimension Scores</h2>{_bar_svg(dim_items)}</div>
  {ai_block}
  <div class="card"><h2>Top Priorities for Next {'7 Days' if report.cadence == 'weekly' else '30 Days'}</h2>
    <table><thead><tr><th>Severity</th><th>Category</th><th>ICE</th><th>Action</th><th>Recommendation</th></tr></thead>
    <tbody>{''.join(rows_html) or '<tr><td colspan="5">No open priorities.</td></tr>'}</tbody></table>
  </div>
</div></body></html>
"""
