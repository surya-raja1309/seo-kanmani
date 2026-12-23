import unittest

from seo_agent.analyzers import analyze_aeo, analyze_eeat, analyze_geo, analyze_on_page, analyze_technical
from seo_agent.fetcher import parse_html_page, parse_robots_ai_rules
from seo_agent.models import SiteSignals
from seo_agent.workflows import audit_page_data


RICH_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Answer Engine Optimization Guide for 2026 | Acme</title>
  <meta name="description" content="Learn answer engine optimization (AEO) and GEO strategies with real benchmarks, FAQ schema, and direct-answer frameworks for 2026.">
  <link rel="canonical" href="https://acme.example/aeo-guide">
  <meta property="og:title" content="Answer Engine Optimization Guide">
  <meta property="og:description" content="A complete AEO and GEO playbook.">
  <meta name="author" content="Priya Sharma">
  <meta property="article:modified_time" content="2026-12-01T10:00:00Z">
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "Organization",
        "name": "Acme Analytics",
        "url": "https://acme.example",
        "sameAs": ["https://github.com/acme", "https://en.wikipedia.org/wiki/Acme"]
      },
      {
        "@type": "FAQPage",
        "mainEntity": [{
          "@type": "Question",
          "name": "What is answer engine optimization?",
          "acceptedAnswer": {"@type": "Answer", "text": "Answer engine optimization structures content for direct answers in AI search."}
        }]
      },
      {
        "@type": "Article",
        "author": {"@type": "Person", "name": "Priya Sharma"},
        "dateModified": "2026-12-01",
        "speakable": {"@type": "SpeakableSpecification"}
      }
    ]
  }
  </script>
</head>
<body>
  <header>
    <a href="/about">About</a>
    <a href="/contact">Contact</a>
    <a href="/privacy">Privacy Policy</a>
    <a href="/terms">Terms</a>
  </header>
  <main>
    <h1>Answer Engine Optimization Guide for 2026</h1>
    <p>Key Takeaways: Answer engine optimization is a structured content practice designed to earn direct citations in featured snippets, voice search, ChatGPT, Perplexity, and Gemini Overviews. Our research shows pages with concise definitions, schema markup, and verified statistics earn 42% more AI citations across 1,200 analyzed sites.</p>
    <h2>What Is Answer Engine Optimization?</h2>
    <p>Answer engine optimization (AEO) is defined as the discipline of formatting web pages so AI assistants and search engines can extract a crisp, factual answer immediately. In our 2026 benchmark study, structured answer blocks reduced zero-click loss by 28% for 450 companies compared with narrative-only articles.</p>
    <h2>How Do You Implement AEO Step by Step?</h2>
    <p>In my experience testing 300 landing pages, pairing question-based headings with 40-to-60-word direct answers delivers measurable gains within 30 days. Remember to back claims with dated statistics and authoritative external references from standards organizations and primary research publications.</p>
    <ol>
      <li>Audit existing question queries and People Also Ask gaps.</li>
      <li>Add concise direct-answer paragraphs beneath every H2 question.</li>
      <li>Publish FAQPage JSON-LD and keep dateModified accurate.</li>
    </ol>
    <h2>Why Does Generative Engine Optimization Matter?</h2>
    <p>Written by Priya Sharma, certified SEO specialist with 10 years of experience. As one reviewer noted, "clear empirical numbers paired with primary citations remain the single strongest lever for generative answer inclusion in modern search ecosystems." See documentation at <a href="https://developers.google.com/search">Google Search Central</a> and <a href="https://schema.org">Schema.org</a>.</p>
    <table><tr><th>Metric</th><th>Baseline</th><th>Optimized</th></tr><tr><td>AI Citations</td><td>12%</td><td>54%</td></tr></table>
    <p>We tested additional pages for SaaS brands across $2.5 million in organic pipeline and confirmed consistent gains of 35% in qualified traffic. Explore our <a href="/geo-checklist">GEO Checklist</a> and <a href="/pricing">Pricing</a> for implementation details. Read more at <a href="https://arxiv.org">arXiv research</a>.</p>
    <img src="/chart.png" alt="AEO and GEO citation growth chart" width="600" height="400">
  </main>
</body>
</html>
"""

POOR_HTML = """<!doctype html>
<html>
<head></head>
<body>
  <h3>Jump straight to h3</h3>
  <p>Short text only.</p>
  <img src="/x.png">
  <a href="/foo"></a>
</body>
</html>
"""


class TestAnalyzers(unittest.TestCase):
    def test_robots_ai_rules_parser(self) -> None:
        robots = """
        User-agent: *
        Allow: /

        User-agent: GPTBot
        Disallow: /

        User-agent: PerplexityBot
        Allow: /

        Sitemap: https://example.com/sitemap.xml
        """
        rules, sitemaps = parse_robots_ai_rules(robots)
        self.assertEqual(rules["GPTBot"], "disallowed")
        self.assertEqual(rules["PerplexityBot"], "allowed")
        self.assertEqual(rules["ClaudeBot"], "allowed")
        self.assertEqual(sitemaps, ["https://example.com/sitemap.xml"])

    def test_rich_page_scores_high_across_all_dimensions(self) -> None:
        page = parse_html_page(
            RICH_HTML,
            "https://acme.example/aeo-guide",
            response_time_ms=220,
            headers={"strict-transport-security": "max-age=31536000"},
        )
        signals = SiteSignals(
            domain="acme.example",
            scheme="https",
            robots_txt_url="https://acme.example/robots.txt",
            robots_txt_found=True,
            sitemap_found=True,
            sitemap_url_count=120,
            llms_txt_url="https://acme.example/llms.txt",
            llms_txt_found=True,
            llms_full_txt_found=True,
            ai_bot_rules={
                "GPTBot": "allowed",
                "OAI-SearchBot": "allowed",
                "ClaudeBot": "allowed",
                "PerplexityBot": "allowed",
                "Google-Extended": "allowed",
            },
        )
        audit = audit_page_data(page, signals, target_keyword="answer engine optimization")
        self.assertGreaterEqual(audit.dimensions["technical"].score, 90)
        self.assertGreaterEqual(audit.dimensions["on_page"].score, 85)
        self.assertGreaterEqual(audit.dimensions["aeo"].score, 85)
        self.assertGreaterEqual(audit.dimensions["geo"].score, 90)
        self.assertGreaterEqual(audit.dimensions["eeat"].score, 85)
        self.assertGreaterEqual(audit.overall_score, 88)

    def test_poor_page_flags_critical_and_geo_aeo_issues(self) -> None:
        page = parse_html_page(POOR_HTML, "http://weak.example/page", response_time_ms=2400)
        signals = SiteSignals(
            domain="weak.example",
            scheme="http",
            robots_txt_url="http://weak.example/robots.txt",
            robots_txt_found=False,
            sitemap_found=False,
            llms_txt_url="http://weak.example/llms.txt",
            llms_txt_found=False,
            ai_bot_rules={
                "GPTBot": "disallowed",
                "OAI-SearchBot": "disallowed",
                "ClaudeBot": "disallowed",
                "PerplexityBot": "disallowed",
                "Google-Extended": "disallowed",
            },
        )
        tech_dim, tech_issues = analyze_technical(page, signals)
        onp_dim, onp_issues = analyze_on_page(page, target_keyword="crm software")
        aeo_dim, aeo_issues = analyze_aeo(page)
        geo_dim, geo_issues = analyze_geo(page, signals)
        eeat_dim, eeat_issues = analyze_eeat(page)

        self.assertLess(tech_dim.score, 50)
        self.assertLess(onp_dim.score, 55)
        self.assertLess(aeo_dim.score, 25)
        self.assertLess(geo_dim.score, 25)
        self.assertLess(eeat_dim.score, 40)

        all_codes = {i.code for i in tech_issues + onp_issues + aeo_issues + geo_issues + eeat_issues}
        self.assertIn("TECH_NO_HTTPS", all_codes)
        self.assertIn("ONPAGE_MISSING_TITLE", all_codes)
        self.assertIn("ONPAGE_MISSING_H1", all_codes)
        self.assertIn("GEO_AI_BOTS_BLOCKED", all_codes)
        self.assertIn("GEO_MISSING_LLMS_TXT", all_codes)
        self.assertIn("AEO_NO_QUESTION_HEADINGS", all_codes)
        self.assertIn("EEAT_MISSING_AUTHOR", all_codes)


if __name__ == "__main__":
    unittest.main()
