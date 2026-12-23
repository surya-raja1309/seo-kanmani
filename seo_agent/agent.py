"""Autonomous SEO/AEO/GEO Agent orchestrator using ReAct JSON tool-calling across all 4 LLM providers."""

from __future__ import annotations

import json
import re
from typing import Any

from .config import Config
from .history import HistoryStore
from .llm.base import extract_json_object
from .llm.router import LLMRouter
from .reporting import build_cadence_report
from .workflows import (
    check_ai_visibility,
    compare_competitors,
    generate_content_brief,
    generate_llms_txt,
    generate_schema_jsonld,
    research_keywords,
    run_audit,
    run_crawl_audit,
)

TOOL_DESCRIPTIONS = """Available tools:
1. audit_url(url, target_keyword?) — Full Technical SEO, On-Page, E-E-A-T, AEO, and GEO audit of a URL.
2. crawl_site(url, max_pages?) — Crawl up to N internal pages and aggregate site health.
3. research_keywords(seed, market?, count?) — Keyword expansion, search intent clustering, AEO questions.
4. compare_competitors(target_url, competitor_urls, target_keyword?) — Side-by-side SEO/AEO/GEO gap matrix.
5. generate_brief(keyword, audience?, intent?) — SEO/AEO/GEO content brief with FAQ & citation plan.
6. generate_schema(schema_type, name, url, description?) — JSON-LD schema (article|organization|faq).
7. generate_llms_txt(site_name, base_url, summary) — Ready-to-publish /llms.txt for GEO.
8. check_ai_visibility(brand, domain, topic) — Probe LLM citations/mentions (uses Perplexity if available).
9. cadence_report(domain, cadence) — Generate weekly or monthly delta report from SQLite history.
"""

SYSTEM_PROMPT = (
    "You are SEO Kanmani, an autonomous Principal SEO, AEO (Answer Engine Optimization), and GEO "
    "(Generative Engine Optimization) AI Agent.\n"
    "At each turn respond with STRICT JSON in one of two shapes:\n"
    '  {"action": "tool", "tool": "<tool_name>", "args": {...}, "thought": "..."}\n'
    '  {"action": "final", "answer": "<comprehensive markdown answer>", "thought": "..."}\n'
    "Use real tool outputs — never fabricate metrics.\n\n" + TOOL_DESCRIPTIONS
)


class SEOAgent:
    """Executes multi-step natural-language SEO/AEO/GEO missions using real Python tools."""

    def __init__(
        self,
        config: Config,
        router: LLMRouter,
        *,
        history: HistoryStore | None = None,
        max_steps: int = 5,
        allow_private: bool = False,
    ) -> None:
        self.config = config
        self.router = router
        self.history = history or HistoryStore(config.db_path)
        self.max_steps = max_steps
        self.allow_private = allow_private

    def _execute_tool(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        if tool == "audit_url":
            res = run_audit(
                str(args["url"]),
                self.config,
                target_keyword=str(args.get("target_keyword", "")),
                router=None,
                history=self.history,
                allow_private=self.allow_private,
            )
            return res.to_dict()
        if tool == "crawl_site":
            res = run_crawl_audit(
                str(args["url"]),
                self.config,
                max_pages=int(args.get("max_pages", 5)),
                router=None,
                history=self.history,
                allow_private=self.allow_private,
            )
            return res.to_dict()
        if tool == "research_keywords":
            return research_keywords(
                str(args["seed"]),
                market=str(args.get("market", "global")),
                count=int(args.get("count", 15)),
                router=self.router,
            )
        if tool == "compare_competitors":
            return compare_competitors(
                str(args["target_url"]),
                [str(u) for u in (args.get("competitor_urls") or [])],
                self.config,
                target_keyword=str(args.get("target_keyword", "")),
                router=None,
                allow_private=self.allow_private,
            )
        if tool == "generate_brief":
            return generate_content_brief(
                str(args["keyword"]),
                audience=str(args.get("audience", "decision-makers and practitioners")),
                intent=str(args.get("intent", "informational")),
                router=self.router,
            )
        if tool == "generate_schema":
            return generate_schema_jsonld(
                str(args.get("schema_type", "article")),
                name=str(args["name"]),
                url=str(args["url"]),
                description=str(args.get("description", "")),
            )
        if tool == "generate_llms_txt":
            return {
                "llms_txt": generate_llms_txt(
                    str(args["site_name"]),
                    str(args["base_url"]),
                    str(args["summary"]),
                )
            }
        if tool == "check_ai_visibility":
            return check_ai_visibility(
                str(args["brand"]),
                str(args["domain"]),
                str(args["topic"]),
                self.config,
                self.router,
                history=self.history,
            )
        if tool == "cadence_report":
            rep = build_cadence_report(
                str(args["domain"]),
                str(args.get("cadence", "weekly")),
                self.history,
                router=None,
            )
            return rep.to_dict()
        return {"error": f"Unknown tool: {tool}"}

    def _offline_fallback(self, goal: str) -> dict[str, Any]:
        """Deterministic intent router when no LLM API key is configured."""
        urls = re.findall(r"https?://[^\s,]+", goal)
        low = goal.lower()
        trace: list[dict[str, Any]] = []

        if "monthly" in low and urls:
            domain = urls[0].split("/")[2].replace("www.", "")
            out = self._execute_tool("cadence_report", {"domain": domain, "cadence": "monthly"})
            trace.append({"tool": "cadence_report", "args": {"domain": domain, "cadence": "monthly"}})
            return {"answer": json.dumps(out, indent=2), "trace": trace, "provider_used": "offline:router"}
        if "weekly" in low and urls:
            domain = urls[0].split("/")[2].replace("www.", "")
            out = self._execute_tool("cadence_report", {"domain": domain, "cadence": "weekly"})
            trace.append({"tool": "cadence_report", "args": {"domain": domain, "cadence": "weekly"}})
            return {"answer": json.dumps(out, indent=2), "trace": trace, "provider_used": "offline:router"}
        if len(urls) >= 2 and ("compare" in low or "competitor" in low or "gap" in low):
            out = self._execute_tool(
                "compare_competitors", {"target_url": urls[0], "competitor_urls": urls[1:]}
            )
            trace.append({"tool": "compare_competitors", "args": {"target_url": urls[0], "competitor_urls": urls[1:]}})
            return {"answer": json.dumps(out, indent=2), "trace": trace, "provider_used": "offline:router"}
        if urls:
            out = self._execute_tool("audit_url", {"url": urls[0]})
            trace.append({"tool": "audit_url", "args": {"url": urls[0]}})
            return {"answer": json.dumps(out, indent=2), "trace": trace, "provider_used": "offline:router"}
        if "brief" in low or "outline" in low:
            seed = re.sub(r"\b(create|make|write|generate|content|brief|outline|for|a|an|the|seo|aeo|geo)\b", "", goal, flags=re.I).strip() or "SEO strategy"
            out = self._execute_tool("generate_brief", {"keyword": seed})
            trace.append({"tool": "generate_brief", "args": {"keyword": seed}})
            return {"answer": json.dumps(out, indent=2), "trace": trace, "provider_used": "offline:router"}

        seed = re.sub(r"\b(keyword|keywords|research|ideas|cluster|for|me|find|seo|aeo|geo)\b", "", goal, flags=re.I).strip() or goal.strip()
        out = self._execute_tool("research_keywords", {"seed": seed})
        trace.append({"tool": "research_keywords", "args": {"seed": seed}})
        return {"answer": json.dumps(out, indent=2), "trace": trace, "provider_used": "offline:router"}

    def run(self, goal: str) -> dict[str, Any]:
        if not self.router.is_available():
            return self._offline_fallback(goal)

        messages: list[dict[str, str]] = [
            {"role": "user", "content": f"Mission: {goal}"}
        ]
        trace: list[dict[str, Any]] = []
        provider_used = ""

        for _ in range(self.max_steps):
            try:
                resp = self.router.generate(
                    goal if len(messages) == 1 else "",
                    system=SYSTEM_PROMPT,
                    temperature=0.15,
                    max_tokens=1600,
                    json_mode=True,
                    messages=messages if len(messages) > 1 else None,
                )
            except Exception as exc:
                if trace:
                    return {
                        "answer": f"LLM call failed after {len(trace)} tool step(s): {exc}",
                        "trace": trace,
                        "provider_used": provider_used or "error",
                    }
                return self._offline_fallback(goal)
            provider_used = f"{resp.provider}:{resp.model}"

            parsed = extract_json_object(resp.text)
            if not isinstance(parsed, dict):
                return {"answer": resp.text, "trace": trace, "provider_used": provider_used}

            action = str(parsed.get("action", "")).lower()
            if action == "final":
                return {
                    "answer": str(parsed.get("answer", "")),
                    "trace": trace,
                    "provider_used": provider_used,
                }
            if action == "tool":
                tool_name = str(parsed.get("tool", ""))
                tool_args = parsed.get("args") if isinstance(parsed.get("args"), dict) else {}
                try:
                    output = self._execute_tool(tool_name, tool_args)
                except Exception as exc:
                    output = {"error": str(exc)}
                compact = json.dumps(output, ensure_ascii=False)
                if len(compact) > 6500:
                    compact = compact[:6500] + "... [truncated]"
                trace.append({"tool": tool_name, "args": tool_args, "thought": parsed.get("thought", "")})
                messages.append({"role": "assistant", "content": resp.text})
                messages.append(
                    {
                        "role": "user",
                        "content": f"Tool result for {tool_name}:\n{compact}\n\nContinue with next tool or return final JSON answer.",
                    }
                )
            else:
                return {"answer": resp.text, "trace": trace, "provider_used": provider_used}

        return {
            "answer": "Reached max agent steps. Review executed tool trace above.",
            "trace": trace,
            "provider_used": provider_used,
        }
