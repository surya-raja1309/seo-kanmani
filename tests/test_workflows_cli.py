import http.server
import json
import tempfile
import threading
import unittest
from pathlib import Path

from seo_agent import cli
from seo_agent.agent import SEOAgent
from seo_agent.config import Config, ProviderSettings
from seo_agent.history import HistoryStore
from seo_agent.llm.router import LLMRouter
from seo_agent.workflows import compare_competitors, generate_content_brief, research_keywords, run_crawl_audit


_PAGES = {
    "/": """<!doctype html><html lang="en"><head><meta charset="utf-8">
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <title>Home - Acme Analytics Platform</title>
        <meta name="description" content="Acme Analytics delivers 35% faster reporting for SaaS teams with verified benchmarks and AI-ready guides.">
        <link rel="canonical" href="http://127.0.0.1/">
        </head><body>
        <h1>Acme Analytics Platform</h1>
        <p>Key Takeaways: Acme Analytics is a cloud analytics platform helping 1,200 teams boost conversion by 28% with clear dashboards.</p>
        <h2>What Is Acme Analytics?</h2>
        <p>Acme Analytics is a unified analytics workspace designed to make SEO, AEO, and GEO insights actionable within minutes.</p>
        <a href="/guide">Read the Guide</a> <a href="/about">About</a> <a href="/contact">Contact</a>
        <a href="/privacy">Privacy</a> <a href="/terms">Terms</a>
        </body></html>""",
    "/guide": """<!doctype html><html lang="en"><head><meta charset="utf-8">
        <title>SEO and GEO Guide</title></head><body>
        <h1>SEO and GEO Guide</h1>
        <h2>How does GEO improve citations?</h2>
        <p>GEO improves citations by publishing structured statistics, llms.txt discovery files, and clear authoritative references across every key page.</p>
        <ul><li>Add statistics</li><li>Cite primary sources</li></ul>
        <a href="/">Back home</a>
        </body></html>""",
    "/robots.txt": "User-agent: *\nAllow: /\nSitemap: http://127.0.0.1/sitemap.xml\n",
    "/sitemap.xml": '<?xml version="1.0" encoding="UTF-8"?><urlset><url><loc>http://127.0.0.1/</loc></url></urlset>',
    "/llms.txt": "# Acme Analytics\n> Cloud analytics platform.\n",
}


class _FixtureHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = _PAGES.get(self.path, "")
        if not body:
            self.send_response(404)
            self.end_headers()
            return
        ctype = "application/xml" if self.path.endswith(".xml") else "text/plain" if self.path.endswith(".txt") else "text/html"
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", f"{ctype}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format: str, *args) -> None:
        return


class TestWorkflowsAndCLI(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _FixtureHandler)
        cls.port = cls.server.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def test_crawl_competitors_keywords_brief_and_cli(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = str(Path(td) / "seo.db")
            html_out = str(Path(td) / "audit.html")
            weekly_out = str(Path(td) / "weekly.md")
            cfg = Config(db_path=Path(db), timeout=5)
            store = HistoryStore(db)

            crawl_res = run_crawl_audit(self.base + "/", cfg, max_pages=3, history=store, allow_private=True)
            self.assertEqual(crawl_res.pages_audited, 3)
            self.assertTrue(any(i.code == "TECH_HTTP_ERROR" for i in crawl_res.issues))
            self.assertTrue(crawl_res.site_signals["llms_txt_found"])

            comp = compare_competitors(self.base + "/", [self.base + "/guide"], cfg, allow_private=True)
            self.assertEqual(len(comp["matrix"]), 2)

            kw = research_keywords("seo automation")
            self.assertGreaterEqual(len(kw["keywords"]), 10)
            self.assertIn("aeo_questions", kw)

            brief = generate_content_brief("answer engine optimization")
            self.assertTrue(brief["outline"])
            self.assertTrue(brief["aeo_faq"])

            # CLI smoke tests end-to-end
            self.assertEqual(cli.main(["providers"]), 0)
            self.assertEqual(
                cli.main(["audit", self.base + "/", "-k", "acme analytics", "-f", "html", "-o", html_out, "--db", db, "--allow-private"]),
                0,
            )
            self.assertIn("<svg", Path(html_out).read_text(encoding="utf-8"))

            self.assertEqual(
                cli.main(["report", "127.0.0.1", "--cadence", "weekly", "-f", "md", "-o", weekly_out, "--db", db]),
                0,
            )
            self.assertIn("Weekly SEO / AEO / GEO Report", Path(weekly_out).read_text(encoding="utf-8"))

            self.assertEqual(cli.main(["schema", "faq", "--name", "Acme", "--url", self.base, "--script-tag"]), 0)
            self.assertEqual(cli.main(["llms-txt", "--site-name", "Acme", "--url", self.base, "--summary", "Test"]), 0)

    def test_autonomous_agent_react_loop(self) -> None:
        turns = [
            json.dumps({"action": "tool", "tool": "audit_url", "args": {"url": self.base + "/"}, "thought": "Audit first"}),
            json.dumps({"action": "final", "answer": "Audit completed with actionable AEO/GEO steps."}),
        ]
        idx = {"i": 0}

        def fake_post(url: str, headers: dict, payload: dict, timeout: int) -> dict:
            text = turns[min(idx["i"], len(turns) - 1)]
            idx["i"] += 1
            return {"model": "gemini-2.5-flash", "candidates": [{"content": {"parts": [{"text": text}]}}]}

        with tempfile.TemporaryDirectory() as td:
            cfg = Config(
                db_path=Path(td) / "agent.db",
                gemini=ProviderSettings("gemini", "key", "gemini-2.5-flash", "https://gemini.mock"),
            )
            router = LLMRouter(cfg, preferred="gemini", transport=fake_post)
            agent = SEOAgent(cfg, router, allow_private=True)
            result = agent.run(f"Audit {self.base}/ and suggest GEO fixes")
            self.assertEqual(result["trace"][0]["tool"], "audit_url")
            self.assertIn("actionable AEO/GEO steps", result["answer"])
            self.assertEqual(result["provider_used"], "gemini:gemini-2.5-flash")


if __name__ == "__main__":
    unittest.main()
