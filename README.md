# SEO Kanmani — SEO / AEO / GEO AI Agent

**SEO Kanmani** is a standalone, zero-runtime-dependency Python AI Agent that acts as your end-to-end **Technical SEO, On-Page, E-E-A-T, AEO (Answer Engine Optimization), and GEO (Generative Engine Optimization)** specialist — with **multi-provider LLM support (Gemini, OpenAI, Perplexity, Claude)**, deterministic offline checks, SQLite history tracking, and automated **Weekly & Monthly reports** exported in **Markdown, styled HTML (with inline SVG charts), and JSON**. Run it via `seo-kanmani` (or `seo-agent` / `python3 -m seo_agent`).

## Features

- **Technical SEO & On-Page Audits** (`audit`, `crawl`):
  - HTTP status, HTTPS, canonical, robots meta, viewport, charset, language tag, response time/TTFB, HTML size, security headers.
  - Title/meta description optimization, H1–H6 hierarchy, word count, Flesch readability, image alt coverage, internal/external links, Open Graph, target keyword placement & density.
  - `robots.txt` parsing & `sitemap.xml` discovery.
- **AEO (Answer Engine Optimization)** analyzer:
  - Question-based headings (H2/H3) for People Also Ask / conversational queries.
  - Snippet-ready direct-answer blocks (25–75 words) & crisp definition statements.
  - Structured lists/tables, `FAQPage` / `HowTo` / `SpeakableSpecification` schema, TL;DR / Key Takeaways summary blocks.
- **GEO (Generative Engine Optimization)** analyzer:
  - AI crawler policy audit in `robots.txt` (`GPTBot`, `OAI-SearchBot`, `ChatGPT-User`, `ClaudeBot`, `PerplexityBot`, `Google-Extended`, `CCBot`, `Applebot-Extended`, `Bytespider`).
  - `/llms.txt` and `/llms-full.txt` detection & generator (`llms-txt`).
  - Citation-worthiness checks: quantitative statistics, original research markers, quotes, authoritative outbound citations (`.gov`, `.edu`, standards, research), `Organization`/`Person` JSON-LD with `sameAs`, author & `dateModified` freshness.
- **E-E-A-T Trust Audit**:
  - Author/reviewer attribution, publish/updated dates, About/Contact/Privacy/Terms trust links, first-hand experience signals.
- **AI Visibility Probe** (`visibility`):
  - Queries **Perplexity** (preferred for live web citations), **Gemini**, **OpenAI**, or **Claude** to measure brand **mention rate** and **citation rate** over time.
- **Keyword Research & Clustering** (`keywords`), **Competitor Gap Matrix** (`competitors`), **Content Briefs** (`brief`), **JSON-LD Generator** (`schema`).
- **Autonomous ReAct Agent** (`ask`):
  - Natural-language SEO missions that autonomously plan and execute the Python tools above.
- **Weekly & Monthly Reporting** (`report --cadence weekly|monthly`):
  - SQLite snapshot history (`~/.seo_agent/history.db`), period-over-period score deltas, **resolved vs. new vs. recurring issues**, AEO/GEO highlights, AI visibility rollups, and prioritized next-period action plans.
- **4 LLM Providers + Automatic Fallback + Offline Mode**:
  - **Gemini** (`GEMINI_API_KEY`)
  - **OpenAI** (`OPENAI_API_KEY`)
  - **Perplexity** (`PERPLEXITY_API_KEY` — extracts live `citations` and `search_results`)
  - **Claude / Anthropic** (`ANTHROPIC_API_KEY`)
  - Works with **zero API keys** for deterministic SEO/AEO/GEO/E-E-A-T audits, reports, schemas, `llms.txt`, and fallback planning!

## Quick Start

```bash
cd /home/antigravity/seo-agent
cp .env.example .env
# Add any one or more API keys (GEMINI_API_KEY, OPENAI_API_KEY, PERPLEXITY_API_KEY, ANTHROPIC_API_KEY)

# Install editable (optional — also runs directly via `python3 -m seo_agent`)
python3 -m pip install -e .

# Check configured LLM providers
python3 -m seo_agent providers
```

## Common Commands

```bash
# Single-page SEO + AEO + GEO + E-E-A-T audit (Markdown / HTML / JSON)
python3 -m seo_agent audit https://example.com -k "your target keyword" -f html -o reports/audit.html

# Multi-page internal site crawl
python3 -m seo_agent crawl https://example.com --max-pages 10 -f md -o reports/site-crawl.md

# Keyword research, intent clustering & AEO questions (uses Perplexity citations if configured)
python3 -m seo_agent keywords "b2b saas analytics" --market India --provider perplexity

# Competitor SEO/AEO/GEO gap matrix
python3 -m seo_agent competitors https://yoursite.com https://comp1.com https://comp2.com -k "crm software"

# Content brief (SEO + AEO FAQ + GEO citation checklist)
python3 -m seo_agent brief "answer engine optimization" --provider claude

# Generate valid JSON-LD schema & /llms.txt
python3 -m seo_agent schema faq --name "Acme SaaS" --url https://acme.com --script-tag
python3 -m seo_agent llms-txt --site-name "Acme" --url https://acme.com --summary "AI analytics platform" -o llms.txt

# Live AI Visibility check (brand mentions & source citations)
python3 -m seo_agent visibility --brand "Acme" --domain acme.com --topic "cloud analytics" --provider perplexity

# Weekly & Monthly stakeholder reports (period-over-period deltas from SQLite history)
python3 -m seo_agent report example.com --cadence weekly -f html -o reports/weekly.html
python3 -m seo_agent report example.com --cadence monthly -f md -o reports/monthly.md

# View stored audit history
python3 -m seo_agent history example.com

# Autonomous agent mission
python3 -m seo_agent ask "Audit https://example.com and build a prioritized AEO and GEO improvement plan" --provider gemini
```

## Automating Weekly & Monthly Reports (cron)

```cron
# Run site crawl every Monday at 06:00 UTC and build a Weekly HTML report
0 6 * * 1 cd /home/antigravity/seo-agent && python3 -m seo_agent crawl https://example.com --max-pages 15 && python3 -m seo_agent report example.com --cadence weekly -f html -o reports/weekly-$(date +\%F).html

# Build a Monthly Executive Report on the 1st of every month at 07:00 UTC
0 7 1 * * cd /home/antigravity/seo-agent && python3 -m seo_agent report example.com --cadence monthly -f html -o reports/monthly-$(date +\%Y-\%m).html
```

## Provider Switching

Set `SEO_AGENT_DEFAULT_PROVIDER` in `.env` or pass `--provider`:
- `auto` (picks first configured; prefers `perplexity` for search/citation-heavy workflows like keyword research, competitor strategy, and AI visibility)
- `gemini` (default model: `gemini-2.5-flash`)
- `openai` (default model: `gpt-4.1-mini`)
- `perplexity` (default model: `sonar-pro`)
- `claude` (default model: `claude-sonnet-4-5`)
- `offline` (100% deterministic, no external LLM calls)

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```
