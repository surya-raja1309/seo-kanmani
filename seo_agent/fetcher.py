"""HTTP fetcher, stdlib HTML parser, robots.txt AI crawler analyzer, sitemap & llms.txt detector."""

from __future__ import annotations

import ipaddress
import json
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from typing import Any

from .models import HeadingInfo, ImageInfo, LinkInfo, PageData, SiteSignals

AI_BOTS = [
    "GPTBot",
    "OAI-SearchBot",
    "ChatGPT-User",
    "ClaudeBot",
    "anthropic-ai",
    "PerplexityBot",
    "Google-Extended",
    "CCBot",
    "Applebot-Extended",
    "Bytespider",
]

_SKIP_TAGS = {"script", "style", "noscript", "svg", "template"}


def normalize_url(url: str) -> str:
    raw = url.strip()
    if not raw:
        return ""
    if not raw.startswith(("http://", "https://")):
        raw = "https://" + raw
    parsed = urllib.parse.urlparse(raw)
    if not parsed.netloc:
        raise ValueError(f"Invalid URL: {url}")
    return urllib.parse.urlunparse(
        (parsed.scheme.lower(), parsed.netloc.lower(), parsed.path or "/", parsed.params, parsed.query, "")
    )


def extract_domain(url: str) -> str:
    parsed = urllib.parse.urlparse(normalize_url(url))
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return host.split(":")[0]


def _is_safe_public_url(url: str, allow_private: bool = False) -> tuple[bool, str]:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return False, f"Unsupported scheme: {parsed.scheme}"
    host = parsed.hostname
    if not host:
        return False, "Missing hostname"
    if allow_private:
        return True, ""
    try:
        infos = socket.getaddrinfo(host, None)
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
                return False, f"Refusing non-public address {ip} for {host}"
    except socket.gaierror:
        # Let urlopen raise the DNS error naturally
        pass
    return True, ""


def _count_syllables(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    groups = re.findall(r"[aeiouy]{1,2}", w)
    return max(1, len(groups))


def compute_readability(text: str) -> tuple[int, int, float, float]:
    """Return (word_count, sentence_count, avg_sentence_length, flesch_reading_ease)."""
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9'-]*", text)
    sentences = [s.strip() for s in re.split(r"[.!?]+", text) if s.strip() and len(s.split()) >= 2]
    word_count = len(words)
    sentence_count = max(len(sentences), 1) if word_count > 0 else 0
    if word_count == 0 or sentence_count == 0:
        return 0, 0, 0.0, 0.0
    avg_len = round(word_count / sentence_count, 2)
    syllables = sum(_count_syllables(w) for w in words)
    flesch = 206.835 - 1.015 * (word_count / sentence_count) - 84.6 * (syllables / word_count)
    return word_count, sentence_count, avg_len, round(max(0.0, min(100.0, flesch)), 1)


class _SEOHtmlParser(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.base_domain = extract_domain(base_url)
        self.skip_depth = 0
        self.in_title = False
        self.in_heading: int | None = None
        self.in_link = False
        self.in_p = False
        self.in_jsonld = False
        self.in_time = False
        self.current_link: dict[str, Any] | None = None
        self.current_buf: list[str] = []
        self.p_buf: list[str] = []
        self.jsonld_buf: list[str] = []
        self.title_buf: list[str] = []
        self.body_chunks: list[str] = []
        self.time_buf: list[str] = []
        self.time_datetime: str = ""

        self.lang = ""
        self.charset = ""
        self.viewport = ""
        self.meta_description = ""
        self.meta_robots = ""
        self.canonical = ""
        self.open_graph: dict[str, str] = {}
        self.twitter_cards: dict[str, str] = {}
        self.meta_dates: dict[str, str] = {}
        self.authors: list[str] = []
        self.headings: list[HeadingInfo] = []
        self.links: list[LinkInfo] = []
        self.images: list[ImageInfo] = []
        self.json_ld: list[dict[str, Any]] = []
        self.json_ld_errors: list[str] = []
        self.microdata_types: list[str] = []
        self.paragraphs: list[str] = []
        self.list_count = 0
        self.table_count = 0
        self.time_elements: list[str] = []

    def handle_starttag(self, tag: str, attrs_list: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attrs = {k.lower(): (v or "") for k, v in attrs_list}

        if t == "html" and attrs.get("lang"):
            self.lang = attrs["lang"].strip()
        if "itemtype" in attrs and attrs["itemtype"].strip():
            self.microdata_types.append(attrs["itemtype"].strip())

        if t == "script":
            stype = attrs.get("type", "").lower()
            if "ld+json" in stype:
                self.in_jsonld = True
                self.jsonld_buf = []
                return
            self.skip_depth += 1
            return

        if t in _SKIP_TAGS:
            self.skip_depth += 1
            return

        if t == "title":
            self.in_title = True
            self.title_buf = []
        elif t == "meta":
            self._handle_meta(attrs)
        elif t == "link":
            rel = attrs.get("rel", "").lower().split()
            href = attrs.get("href", "").strip()
            if "canonical" in rel and href and not self.canonical:
                self.canonical = urllib.parse.urljoin(self.base_url, href)
        elif t in ("h1", "h2", "h3", "h4", "h5", "h6") and self.skip_depth == 0:
            self.in_heading = int(t[1])
            self.current_buf = []
        elif t == "a" and self.skip_depth == 0:
            href = attrs.get("href", "").strip()
            rel = [r.lower() for r in attrs.get("rel", "").split() if r.strip()]
            self.in_link = True
            self.current_link = {"href": href, "rel": rel, "text": []}
        elif t == "img" and self.skip_depth == 0:
            alt = None
            for k, v in attrs_list:
                if k.lower() == "alt":
                    alt = v if v is not None else ""
                    break
            src = attrs.get("src") or attrs.get("data-src") or ""
            self.images.append(
                ImageInfo(
                    src=urllib.parse.urljoin(self.base_url, src) if src else "",
                    alt=alt,
                    width=attrs.get("width") or None,
                    height=attrs.get("height") or None,
                    loading=attrs.get("loading") or None,
                )
            )
        elif t == "p" and self.skip_depth == 0:
            self.in_p = True
            self.p_buf = []
        elif t in ("ul", "ol") and self.skip_depth == 0:
            self.list_count += 1
        elif t == "table" and self.skip_depth == 0:
            self.table_count += 1
        elif t == "time" and self.skip_depth == 0:
            self.in_time = True
            self.time_datetime = attrs.get("datetime", "").strip()
            self.time_buf = []

        if self.skip_depth == 0 and t in ("br", "p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "td", "th"):
            self.body_chunks.append(" ")

    def _handle_meta(self, attrs: dict[str, str]) -> None:
        if attrs.get("charset"):
            self.charset = attrs["charset"].strip()
        name = attrs.get("name", "").lower().strip()
        prop = attrs.get("property", "").lower().strip()
        content = attrs.get("content", "").strip()
        http_equiv = attrs.get("http-equiv", "").lower().strip()

        if http_equiv == "content-type" and "charset=" in content.lower() and not self.charset:
            self.charset = content.lower().split("charset=", 1)[1].split(";")[0].strip()

        if name == "description" and content and not self.meta_description:
            self.meta_description = content
        elif name == "robots" and content:
            self.meta_robots = content
        elif name == "viewport" and content:
            self.viewport = content
        elif name == "author" and content:
            self.authors.append(content)
        elif prop.startswith("og:") and content:
            self.open_graph[prop] = content
        elif name.startswith("twitter:") and content:
            self.twitter_cards[name] = content

        for date_key in (
            "article:published_time",
            "article:modified_time",
            "og:updated_time",
            "date",
            "dc.date",
            "last-modified",
            "publish-date",
        ):
            if (name == date_key or prop == date_key) and content:
                self.meta_dates[date_key] = content

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "script" and self.in_jsonld:
            raw = "".join(self.jsonld_buf).strip()
            self.in_jsonld = False
            if raw:
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, list):
                        for item in parsed:
                            if isinstance(item, dict):
                                self.json_ld.append(item)
                    elif isinstance(parsed, dict):
                        self.json_ld.append(parsed)
                except json.JSONDecodeError as exc:
                    self.json_ld_errors.append(str(exc))
            return

        if t in _SKIP_TAGS and self.skip_depth > 0:
            self.skip_depth -= 1
            return

        if t == "title" and self.in_title:
            self.in_title = False
        elif t in ("h1", "h2", "h3", "h4", "h5", "h6") and self.in_heading == int(t[1]):
            text = " ".join("".join(self.current_buf).split())
            if text:
                self.headings.append(HeadingInfo(level=self.in_heading, text=text))
            self.in_heading = None
        elif t == "a" and self.in_link and self.current_link is not None:
            raw_href = self.current_link["href"]
            text = " ".join("".join(self.current_link["text"]).split())
            rel = self.current_link["rel"]
            if raw_href and not raw_href.startswith(("javascript:", "mailto:", "tel:", "#")):
                abs_href = urllib.parse.urljoin(self.base_url, raw_href)
                try:
                    is_internal = extract_domain(abs_href) == self.base_domain
                except ValueError:
                    is_internal = False
                self.links.append(
                    LinkInfo(
                        href=abs_href,
                        text=text,
                        rel=rel,
                        is_internal=is_internal,
                        is_nofollow="nofollow" in rel,
                        is_empty_anchor=(len(text) == 0),
                    )
                )
            self.in_link = False
            self.current_link = None
        elif t == "p" and self.in_p:
            para = " ".join("".join(self.p_buf).split())
            if len(para) >= 20:
                self.paragraphs.append(para)
            self.in_p = False
        elif t == "time" and self.in_time:
            label = self.time_datetime or " ".join("".join(self.time_buf).split())
            if label:
                self.time_elements.append(label)
            self.in_time = False

    def handle_data(self, data: str) -> None:
        if self.in_jsonld:
            self.jsonld_buf.append(data)
            return
        if self.skip_depth > 0:
            return
        if self.in_title:
            self.title_buf.append(data)
        if self.in_heading is not None:
            self.current_buf.append(data)
        if self.in_link and self.current_link is not None:
            self.current_link["text"].append(data)
        if self.in_p:
            self.p_buf.append(data)
        if self.in_time:
            self.time_buf.append(data)
        self.body_chunks.append(data)


def _extract_schema_types(json_ld: list[dict[str, Any]]) -> set[str]:
    types: set[str] = set()

    def _walk(node: Any) -> None:
        if isinstance(node, dict):
            t = node.get("@type")
            if isinstance(t, str):
                types.add(t.strip())
            elif isinstance(t, list):
                for item in t:
                    if isinstance(item, str):
                        types.add(item.strip())
            for v in node.values():
                _walk(v)
        elif isinstance(node, list):
            for item in node:
                _walk(item)

    _walk(json_ld)
    return types


def parse_html_page(
    html: str,
    url: str,
    *,
    final_url: str | None = None,
    status_code: int = 200,
    response_time_ms: int = 0,
    content_bytes: int | None = None,
    content_type: str = "text/html",
    headers: dict[str, str] | None = None,
) -> PageData:
    """Parse an HTML string into structured PageData (works offline and in tests)."""
    parser = _SEOHtmlParser(final_url or url)
    parser.feed(html)
    parser.close()

    title = " ".join("".join(parser.title_buf).split())
    body_text = " ".join("".join(parser.body_chunks).split())
    word_count, sentence_count, avg_sent, readability = compute_readability(body_text)
    schema_types = _extract_schema_types(parser.json_ld)

    # Also pull authors from JSON-LD if present
    authors = list(dict.fromkeys(parser.authors))
    for block in parser.json_ld:
        nodes = block.get("@graph") if isinstance(block.get("@graph"), list) else [block]
        for node in nodes:
            if not isinstance(node, dict):
                continue
            auth = node.get("author")
            if isinstance(auth, dict) and auth.get("name"):
                name = str(auth["name"]).strip()
                if name and name not in authors:
                    authors.append(name)
            elif isinstance(auth, list):
                for a in auth:
                    if isinstance(a, dict) and a.get("name"):
                        name = str(a["name"]).strip()
                        if name and name not in authors:
                            authors.append(name)
            for k in ("datePublished", "dateModified"):
                if node.get(k) and k not in parser.meta_dates:
                    parser.meta_dates[k] = str(node[k])

    return PageData(
        url=url,
        final_url=final_url or url,
        status_code=status_code,
        response_time_ms=response_time_ms,
        content_bytes=content_bytes if content_bytes is not None else len(html.encode("utf-8")),
        content_type=content_type,
        headers={k.lower(): v for k, v in (headers or {}).items()},
        html=html,
        title=title,
        meta_description=parser.meta_description,
        meta_robots=parser.meta_robots,
        canonical=parser.canonical,
        lang=parser.lang,
        viewport=parser.viewport,
        charset=parser.charset,
        open_graph=parser.open_graph,
        twitter_cards=parser.twitter_cards,
        headings=parser.headings,
        links=parser.links,
        images=parser.images,
        json_ld=parser.json_ld,
        json_ld_errors=parser.json_ld_errors,
        microdata_types=parser.microdata_types,
        body_text=body_text,
        paragraphs=parser.paragraphs,
        list_count=parser.list_count,
        table_count=parser.table_count,
        word_count=word_count,
        sentence_count=sentence_count,
        avg_sentence_length=avg_sent,
        readability_score=readability,
        meta_dates=parser.meta_dates,
        authors=authors,
        time_elements=parser.time_elements,
        has_faq_markup=("FAQPage" in schema_types or "Question" in schema_types),
        has_howto_markup=("HowTo" in schema_types),
    )


def fetch_url_raw(
    url: str,
    *,
    user_agent: str = "SEOKanmaniBot/1.0",
    timeout: int = 15,
    max_bytes: int = 2_500_000,
    allow_private: bool = False,
) -> tuple[int, str, dict[str, str], str, int, int, str]:
    """Fetch URL and return (status, final_url, headers, text, elapsed_ms, byte_len, error)."""
    norm = normalize_url(url)
    safe, reason = _is_safe_public_url(norm, allow_private=allow_private)
    if not safe:
        return 0, norm, {}, "", 0, 0, reason

    req = urllib.request.Request(
        norm,
        headers={
            "User-Agent": user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,text/plain;q=0.8,*/*;q=0.5",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(max_bytes)
            elapsed = int((time.perf_counter() - start) * 1000)
            headers = {k.lower(): v for k, v in resp.headers.items()}
            ctype = headers.get("content-type", "")
            charset = "utf-8"
            if "charset=" in ctype.lower():
                charset = ctype.lower().split("charset=", 1)[1].split(";")[0].strip() or "utf-8"
            try:
                text = raw.decode(charset, errors="replace")
            except LookupError:
                text = raw.decode("utf-8", errors="replace")
            return int(resp.status), resp.geturl(), headers, text, elapsed, len(raw), ""
    except urllib.error.HTTPError as exc:
        elapsed = int((time.perf_counter() - start) * 1000)
        body = exc.read(65536).decode("utf-8", errors="replace")
        headers = {k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])}
        return int(exc.code), exc.geturl() or norm, headers, body, elapsed, len(body), f"HTTP {exc.code}"
    except Exception as exc:
        elapsed = int((time.perf_counter() - start) * 1000)
        return 0, norm, {}, "", elapsed, 0, str(exc)


def fetch_page(
    url: str,
    *,
    user_agent: str = "SEOKanmaniBot/1.0",
    timeout: int = 15,
    max_bytes: int = 2_500_000,
    allow_private: bool = False,
) -> PageData:
    status, final_url, headers, text, elapsed, byte_len, error = fetch_url_raw(
        url,
        user_agent=user_agent,
        timeout=timeout,
        max_bytes=max_bytes,
        allow_private=allow_private,
    )
    if not text and error:
        return PageData(
            url=url,
            final_url=final_url,
            status_code=status,
            response_time_ms=elapsed,
            content_bytes=byte_len,
            content_type=headers.get("content-type", ""),
            headers=headers,
            html="",
            error=error,
        )
    page = parse_html_page(
        text,
        url,
        final_url=final_url,
        status_code=status,
        response_time_ms=elapsed,
        content_bytes=byte_len,
        content_type=headers.get("content-type", "text/html"),
        headers=headers,
    )
    page.error = error
    return page


def parse_robots_ai_rules(robots_txt: str) -> tuple[dict[str, str], list[str]]:
    """Parse robots.txt for AI crawler permissions and Sitemap URLs."""
    sitemaps: list[str] = []
    groups: list[tuple[list[str], list[tuple[str, str]]]] = []
    current_agents: list[str] = []
    current_rules: list[tuple[str, str]] = []

    for raw_line in robots_txt.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        directive, value = line.split(":", 1)
        d = directive.strip().lower()
        v = value.strip()
        if d == "sitemap" and v:
            sitemaps.append(v)
        elif d == "user-agent":
            if current_agents and current_rules:
                groups.append((current_agents, current_rules))
                current_agents = []
                current_rules = []
            current_agents.append(v.lower())
        elif d in ("allow", "disallow") and current_agents:
            current_rules.append((d, v))

    if current_agents:
        groups.append((current_agents, current_rules))

    def _bot_status(bot: str) -> str:
        b = bot.lower()
        # Check exact bot match first, then wildcard *
        matched_rules: list[tuple[str, str]] | None = None
        for agents, rules in groups:
            if b in agents:
                matched_rules = rules
                break
        if matched_rules is None:
            for agents, rules in groups:
                if "*" in agents:
                    matched_rules = rules
                    break
        if matched_rules is None:
            return "unspecified"

        allows_root = any(d == "allow" and (v == "/" or v == "") for d, v in matched_rules)
        disallows_root = any(d == "disallow" and v == "/" for d, v in matched_rules)
        if disallows_root and not allows_root:
            return "disallowed"
        if allows_root or not disallows_root:
            return "allowed"
        return "unspecified"

    bot_rules = {bot: _bot_status(bot) for bot in AI_BOTS}
    return bot_rules, list(dict.fromkeys(sitemaps))


def count_sitemap_urls(xml_text: str) -> int:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return 0
    return sum(1 for el in root.iter() if el.tag.endswith("loc"))


def fetch_site_signals(
    url: str,
    *,
    user_agent: str = "SEOKanmaniBot/1.0",
    timeout: int = 10,
    allow_private: bool = False,
) -> SiteSignals:
    """Inspect robots.txt, sitemap.xml, llms.txt, and llms-full.txt for a site."""
    norm = normalize_url(url)
    parsed = urllib.parse.urlparse(norm)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    domain = extract_domain(norm)

    signals = SiteSignals(
        domain=domain,
        scheme=parsed.scheme,
        robots_txt_url=f"{origin}/robots.txt",
        llms_txt_url=f"{origin}/llms.txt",
    )

    # robots.txt
    st, _, _, body, _, _, _ = fetch_url_raw(
        signals.robots_txt_url, user_agent=user_agent, timeout=timeout, allow_private=allow_private
    )
    if st == 200 and body.strip():
        signals.robots_txt_found = True
        signals.robots_txt_content = body[:20000]
        bot_rules, sitemaps = parse_robots_ai_rules(body)
        signals.ai_bot_rules = bot_rules
        signals.sitemap_urls = sitemaps
    else:
        signals.ai_bot_rules = {bot: "unspecified" for bot in AI_BOTS}

    # sitemap.xml (either declared in robots.txt or default location)
    sitemap_candidates = list(signals.sitemap_urls) or [f"{origin}/sitemap.xml"]
    for sm_url in sitemap_candidates[:3]:
        sm_st, _, _, sm_body, _, _, _ = fetch_url_raw(
            sm_url, user_agent=user_agent, timeout=timeout, allow_private=allow_private
        )
        if sm_st == 200 and ("<urlset" in sm_body or "<sitemapindex" in sm_body):
            signals.sitemap_found = True
            signals.sitemap_url_count += count_sitemap_urls(sm_body)
            if sm_url not in signals.sitemap_urls:
                signals.sitemap_urls.append(sm_url)

    # llms.txt & llms-full.txt (emerging GEO/AEO standard)
    llms_st, _, _, llms_body, _, _, _ = fetch_url_raw(
        signals.llms_txt_url, user_agent=user_agent, timeout=timeout, allow_private=allow_private
    )
    if llms_st == 200 and llms_body.strip() and "<html" not in llms_body.lower()[:200]:
        signals.llms_txt_found = True
        signals.llms_txt_content = llms_body[:10000]

    full_st, _, _, full_body, _, _, _ = fetch_url_raw(
        f"{origin}/llms-full.txt", user_agent=user_agent, timeout=timeout, allow_private=allow_private
    )
    if full_st == 200 and full_body.strip() and "<html" not in full_body.lower()[:200]:
        signals.llms_full_txt_found = True

    return signals
