"""CLI entrypoint for the SEO / AEO / GEO AI Agent."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .agent import SEOAgent
from .config import Config
from .fetcher import extract_domain
from .history import HistoryStore
from .llm.router import LLMRouter
from .reporting import (
    build_cadence_report,
    format_audit_html,
    format_audit_markdown,
    format_cadence_html,
    format_cadence_markdown,
    format_json,
)
from .workflows import (
    check_ai_visibility,
    compare_competitors,
    format_schema_script_tag,
    generate_content_brief,
    generate_llms_txt,
    generate_schema_jsonld,
    research_keywords,
    run_audit,
    run_crawl_audit,
)


def _write_or_print(content: str, output_path: str | None) -> None:
    if output_path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        print(f"Saved output to {path}")
    else:
        print(content, end="" if content.endswith("\n") else "\n")


def _add_common_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--provider",
        default=None,
        choices=["auto", "gemini", "openai", "perplexity", "claude", "offline"],
        help="LLM provider override (default: env SEO_AGENT_DEFAULT_PROVIDER or auto).",
    )
    p.add_argument("--model", default=None, help="Explicit model override for the selected provider.")
    p.add_argument("--db", default=None, help="Path to SQLite history database.")
    p.add_argument(
        "--allow-private",
        action="store_true",
        help="Allow auditing localhost / private network URLs (useful for staging/local dev).",
    )


def _make_ctx(args: argparse.Namespace) -> tuple[Config, LLMRouter, HistoryStore]:
    cfg = Config.from_env()
    if getattr(args, "db", None):
        cfg.db_path = Path(args.db)
    router = LLMRouter(cfg, preferred=getattr(args, "provider", None), model_override=getattr(args, "model", None))
    store = HistoryStore(cfg.db_path)
    return cfg, router, store


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="seo-kanmani",
        description="SEO Kanmani — Autonomous AI Agent for Technical SEO, On-Page, E-E-A-T, AEO, GEO, and Weekly/Monthly Reporting.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # audit
    p_audit = sub.add_parser("audit", help="Run a full SEO + AEO + GEO + E-E-A-T audit on a URL.")
    p_audit.add_argument("url", help="Target URL to audit.")
    p_audit.add_argument("--keyword", "-k", default="", help="Primary target keyword to verify placement.")
    p_audit.add_argument("--format", "-f", choices=["md", "html", "json"], default="md")
    p_audit.add_argument("--output", "-o", default=None, help="Write report to a file.")
    p_audit.add_argument("--no-save", action="store_true", help="Do not persist snapshot to history DB.")
    _add_common_flags(p_audit)

    # crawl
    p_crawl = sub.add_parser("crawl", help="Crawl multiple internal pages and produce an aggregated site audit.")
    p_crawl.add_argument("url", help="Starting URL.")
    p_crawl.add_argument("--max-pages", type=int, default=8, help="Max internal pages to crawl (1-50).")
    p_crawl.add_argument("--format", "-f", choices=["md", "html", "json"], default="md")
    p_crawl.add_argument("--output", "-o", default=None)
    p_crawl.add_argument("--no-save", action="store_true")
    _add_common_flags(p_crawl)

    # keywords
    p_kw = sub.add_parser("keywords", help="Research keywords, classify search intent, cluster topics & AEO questions.")
    p_kw.add_argument("seed", help="Seed topic or keyword.")
    p_kw.add_argument("--market", default="global", help="Target market/region (e.g. 'India', 'US', 'global').")
    p_kw.add_argument("--count", type=int, default=18)
    p_kw.add_argument("--output", "-o", default=None)
    _add_common_flags(p_kw)

    # competitors
    p_comp = sub.add_parser("competitors", help="Compare your URL vs competitor URLs across SEO, AEO, and GEO.")
    p_comp.add_argument("target_url", help="Your page URL.")
    p_comp.add_argument("competitor_urls", nargs="+", help="One or more competitor URLs.")
    p_comp.add_argument("--keyword", "-k", default="")
    p_comp.add_argument("--output", "-o", default=None)
    _add_common_flags(p_comp)

    # brief
    p_brief = sub.add_parser("brief", help="Generate an SEO/AEO/GEO content brief.")
    p_brief.add_argument("keyword", help="Target keyword.")
    p_brief.add_argument("--audience", default="decision-makers and practitioners")
    p_brief.add_argument("--intent", default="informational")
    p_brief.add_argument("--output", "-o", default=None)
    _add_common_flags(p_brief)

    # schema
    p_schema = sub.add_parser("schema", help="Generate valid JSON-LD schema markup (article|organization|faq).")
    p_schema.add_argument("schema_type", choices=["article", "organization", "faq"])
    p_schema.add_argument("--name", required=True)
    p_schema.add_argument("--url", required=True)
    p_schema.add_argument("--description", default="")
    p_schema.add_argument("--author", default="")
    p_schema.add_argument("--same-as", nargs="*", default=[])
    p_schema.add_argument("--script-tag", action="store_true", help="Wrap output in <script type='application/ld+json'>.")
    p_schema.add_argument("--output", "-o", default=None)

    # llms-txt
    p_llms = sub.add_parser("llms-txt", help="Generate a ready-to-publish /llms.txt file for GEO.")
    p_llms.add_argument("--site-name", required=True)
    p_llms.add_argument("--url", required=True)
    p_llms.add_argument("--summary", required=True)
    p_llms.add_argument("--output", "-o", default=None)

    # visibility
    p_vis = sub.add_parser("visibility", help="Probe AI engines (Perplexity/Gemini/OpenAI/Claude) for brand mentions & citations.")
    p_vis.add_argument("--brand", required=True)
    p_vis.add_argument("--domain", required=True)
    p_vis.add_argument("--topic", required=True)
    p_vis.add_argument("--output", "-o", default=None)
    _add_common_flags(p_vis)

    # report (weekly/monthly)
    p_rep = sub.add_parser("report", help="Generate a Weekly (7d) or Monthly (30d) SEO/AEO/GEO delta report from history.")
    p_rep.add_argument("domain", help="Domain name or URL previously audited.")
    p_rep.add_argument("--cadence", "-c", choices=["weekly", "monthly"], default="weekly")
    p_rep.add_argument("--format", "-f", choices=["md", "html", "json"], default="md")
    p_rep.add_argument("--output", "-o", default=None)
    _add_common_flags(p_rep)

    # history
    p_hist = sub.add_parser("history", help="List tracked domains or past audit snapshots.")
    p_hist.add_argument("domain", nargs="?", default=None)
    p_hist.add_argument("--limit", type=int, default=20)
    p_hist.add_argument("--db", default=None)

    # ask (autonomous agent)
    p_ask = sub.add_parser("ask", help="Run an autonomous natural-language SEO/AEO/GEO mission.")
    p_ask.add_argument("goal", help="Instruction for the SEO agent.")
    p_ask.add_argument("--max-steps", type=int, default=5)
    p_ask.add_argument("--output", "-o", default=None)
    _add_common_flags(p_ask)

    # providers
    p_prov = sub.add_parser("providers", help="Show configuration status for Gemini, OpenAI, Perplexity, and Claude.")
    _add_common_flags(p_prov)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cmd = args.command

    if cmd == "providers":
        _, router, _ = _make_ctx(args)
        rows = router.status_table()
        print("LLM Provider Status:")
        for r in rows:
            status = "CONFIGURED" if r["configured"] else "missing key"
            cite = " [live citations]" if r["web_search_citations"] else ""
            print(f"  - {r['provider']:<11} {status:<12} model={r['model']}{cite}")
        print(f"Active order (auto): {router.candidate_order(prefer_web_search=False) or ['offline']}")
        return 0

    if cmd == "history":
        cfg = Config.from_env()
        if args.db:
            cfg.db_path = Path(args.db)
        store = HistoryStore(cfg.db_path)
        if not args.domain:
            domains = store.list_domains()
            print("Tracked domains:" if domains else "No audit snapshots stored yet.")
            for d in domains:
                print(f"  - {d}")
            return 0
        dom = extract_domain(args.domain if "://" in args.domain else f"https://{args.domain}")
        rows = store.get_audits(dom, limit=args.limit)
        if not rows:
            print(f"No snapshots found for {dom}.")
            return 0
        print(f"Audit history for {dom} ({len(rows)} snapshot(s)):")
        for r in rows:
            print(
                f"  {r['timestamp']}  overall={r['overall_score']:>3}  "
                f"tech={r['technical_score']:>3} onp={r['on_page_score']:>3} "
                f"aeo={r['aeo_score']:>3} geo={r['geo_score']:>3} eeat={r['eeat_score']:>3}  "
                f"issues={r['issue_count']} ({r['url']})"
            )
        return 0

    if cmd == "schema":
        obj = generate_schema_jsonld(
            args.schema_type,
            name=args.name,
            url=args.url,
            description=args.description,
            author_name=args.author,
            same_as=args.same_as or None,
        )
        out = format_schema_script_tag(obj) if args.script_tag else format_json(obj)
        _write_or_print(out, args.output)
        return 0

    if cmd == "llms-txt":
        out = generate_llms_txt(args.site_name, args.url, args.summary)
        _write_or_print(out, args.output)
        return 0

    cfg, router, store = _make_ctx(args)

    if cmd == "audit":
        res = run_audit(
            args.url,
            cfg,
            target_keyword=args.keyword,
            router=router,
            save_history=not args.no_save,
            history=store,
            allow_private=args.allow_private,
        )
        out = (
            format_audit_html(res)
            if args.format == "html"
            else format_json(res.to_dict())
            if args.format == "json"
            else format_audit_markdown(res)
        )
        _write_or_print(out, args.output)
        return 0

    if cmd == "crawl":
        res = run_crawl_audit(
            args.url,
            cfg,
            max_pages=args.max_pages,
            router=router,
            save_history=not args.no_save,
            history=store,
            allow_private=args.allow_private,
        )
        out = (
            format_audit_html(res)
            if args.format == "html"
            else format_json(res.to_dict())
            if args.format == "json"
            else format_audit_markdown(res)
        )
        _write_or_print(out, args.output)
        return 0

    if cmd == "keywords":
        data = research_keywords(args.seed, market=args.market, count=args.count, router=router)
        _write_or_print(format_json(data), args.output)
        return 0

    if cmd == "competitors":
        data = compare_competitors(
            args.target_url,
            args.competitor_urls,
            cfg,
            target_keyword=args.keyword,
            router=router,
            allow_private=args.allow_private,
        )
        _write_or_print(format_json(data), args.output)
        return 0

    if cmd == "brief":
        data = generate_content_brief(args.keyword, audience=args.audience, intent=args.intent, router=router)
        _write_or_print(format_json(data), args.output)
        return 0

    if cmd == "visibility":
        data = check_ai_visibility(args.brand, args.domain, args.topic, cfg, router, history=store)
        _write_or_print(format_json(data), args.output)
        return 0

    if cmd == "report":
        dom = extract_domain(args.domain if "://" in args.domain else f"https://{args.domain}")
        try:
            rep = build_cadence_report(dom, args.cadence, store, router=router)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        out = (
            format_cadence_html(rep)
            if args.format == "html"
            else format_json(rep.to_dict())
            if args.format == "json"
            else format_cadence_markdown(rep)
        )
        _write_or_print(out, args.output)
        return 0

    if cmd == "ask":
        agent = SEOAgent(cfg, router, history=store, max_steps=args.max_steps, allow_private=args.allow_private)
        out_data = agent.run(args.goal)
        lines = [f"Provider: {out_data.get('provider_used', 'unknown')}"]
        if out_data.get("trace"):
            lines.append("Tools executed: " + ", ".join(t["tool"] for t in out_data["trace"]))
        lines.append("")
        lines.append(str(out_data.get("answer", "")))
        _write_or_print("\n".join(lines) + "\n", args.output)
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
