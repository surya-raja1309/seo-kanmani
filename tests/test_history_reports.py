import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from seo_agent.history import HistoryStore
from seo_agent.models import AuditResult, DimensionScore, Issue
from seo_agent.reporting import (
    build_cadence_report,
    format_cadence_html,
    format_cadence_markdown,
    format_json,
)


def _make_audit(ts: str, tech: int, onp: int, aeo: int, geo: int, eeat: int, issues: list[Issue]) -> AuditResult:
    overall = round(tech * 0.25 + onp * 0.25 + aeo * 0.20 + geo * 0.20 + eeat * 0.10)
    return AuditResult(
        url="https://acme.example/",
        domain="acme.example",
        timestamp=ts,
        overall_score=overall,
        overall_grade="B" if overall >= 80 else "C",
        dimensions={
            "technical": DimensionScore("Technical SEO", tech, "B", "tech"),
            "on_page": DimensionScore("On-Page SEO", onp, "B", "onp"),
            "aeo": DimensionScore("AEO (Answer Engine)", aeo, "C", "aeo", {"question_headings_count": 3}),
            "geo": DimensionScore("GEO (Generative Engine)", geo, "C", "geo", {"llms_txt_found": True, "statistic_signals": 6}),
            "eeat": DimensionScore("E-E-A-T Trust", eeat, "B", "eeat"),
        },
        issues=issues,
    )


class TestHistoryAndReports(unittest.TestCase):
    def test_weekly_and_monthly_deltas_and_exports(self) -> None:
        now = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as td:
            store = HistoryStore(Path(td) / "history.db")

            i_old = Issue("GEO_MISSING_LLMS_TXT", "geo", "medium", "Missing llms.txt", "d", "Add llms.txt")
            i_keep = Issue("AEO_NO_SUMMARY_BLOCK", "aeo", "low", "No summary", "d", "Add TL;DR")
            i_new = Issue("ONPAGE_IMAGE_ALT", "on_page", "medium", "Missing alt", "d", "Add alt text")

            # Baseline 20 days ago (inside monthly, outside weekly)
            store.save_audit(_make_audit((now - timedelta(days=20)).isoformat(), 60, 62, 50, 45, 55, [i_old, i_keep]))
            # 3 days ago (inside weekly)
            store.save_audit(_make_audit((now - timedelta(days=3)).isoformat(), 75, 72, 68, 70, 70, [i_keep]))
            # Today (latest)
            store.save_audit(_make_audit((now - timedelta(hours=2)).isoformat(), 85, 80, 78, 84, 80, [i_keep, i_new]))

            store.save_visibility(
                "acme.example", "Acme", "analytics", "perplexity:sonar-pro",
                (now - timedelta(days=1)).isoformat(), 60.0, 40.0, {"ok": True},
            )

            weekly = build_cadence_report("acme.example", "weekly", store, end_time=now)
            self.assertEqual(weekly.snapshot_count, 2)
            self.assertEqual(weekly.previous_overall, 55)
            self.assertGreater(weekly.overall_delta, 0)
            self.assertEqual(len(weekly.resolved_issues), 1)
            self.assertEqual(weekly.resolved_issues[0]["code"], "GEO_MISSING_LLMS_TXT")
            self.assertEqual(len(weekly.new_issues), 1)
            self.assertEqual(weekly.new_issues[0]["code"], "ONPAGE_IMAGE_ALT")
            self.assertEqual(weekly.aeo_geo_highlights["avg_ai_mention_rate_pct"], 60.0)
            self.assertEqual(weekly.aeo_geo_highlights["avg_ai_citation_rate_pct"], 40.0)

            monthly = build_cadence_report("acme.example", "monthly", store, end_time=now)
            self.assertEqual(monthly.snapshot_count, 3)

            md = format_cadence_markdown(weekly)
            self.assertIn("Weekly SEO / AEO / GEO Report — acme.example", md)
            self.assertIn("Resolved Issues", md)

            html_doc = format_cadence_html(weekly)
            self.assertIn("<svg", html_doc)
            self.assertIn("Overall Score Trend", html_doc)

            parsed = json.loads(format_json(monthly.to_dict()))
            self.assertEqual(parsed["cadence"], "monthly")


if __name__ == "__main__":
    unittest.main()
