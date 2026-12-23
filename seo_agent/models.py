"""Shared typed dataclasses for SEO, AEO, GEO, E-E-A-T, and reporting."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class Issue:
    code: str
    category: str  # technical | on_page | aeo | geo | eeat | schema | performance
    severity: str  # critical | high | medium | low
    title: str
    detail: str
    recommendation: str
    impact: int = 5  # 1-10
    confidence: int = 8  # 1-10
    effort: int = 4  # 1-10 (lower = easier)
    url: str = ""

    @property
    def ice_score(self) -> float:
        """Prioritization score: higher means higher impact & easier win."""
        return round((self.impact * self.confidence) / max(self.effort, 1), 2)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["ice_score"] = self.ice_score
        return data


@dataclass
class LinkInfo:
    href: str
    text: str
    rel: list[str] = field(default_factory=list)
    is_internal: bool = False
    is_nofollow: bool = False
    is_empty_anchor: bool = False


@dataclass
class ImageInfo:
    src: str
    alt: str | None = None
    width: str | None = None
    height: str | None = None
    loading: str | None = None


@dataclass
class HeadingInfo:
    level: int
    text: str


@dataclass
class PageData:
    url: str
    final_url: str
    status_code: int
    response_time_ms: int
    content_bytes: int
    content_type: str
    headers: dict[str, str]
    html: str
    title: str = ""
    meta_description: str = ""
    meta_robots: str = ""
    canonical: str = ""
    lang: str = ""
    viewport: str = ""
    charset: str = ""
    open_graph: dict[str, str] = field(default_factory=dict)
    twitter_cards: dict[str, str] = field(default_factory=dict)
    headings: list[HeadingInfo] = field(default_factory=list)
    links: list[LinkInfo] = field(default_factory=list)
    images: list[ImageInfo] = field(default_factory=list)
    json_ld: list[dict[str, Any]] = field(default_factory=list)
    json_ld_errors: list[str] = field(default_factory=list)
    microdata_types: list[str] = field(default_factory=list)
    body_text: str = ""
    paragraphs: list[str] = field(default_factory=list)
    list_count: int = 0
    table_count: int = 0
    word_count: int = 0
    sentence_count: int = 0
    avg_sentence_length: float = 0.0
    readability_score: float = 0.0
    meta_dates: dict[str, str] = field(default_factory=dict)
    authors: list[str] = field(default_factory=list)
    time_elements: list[str] = field(default_factory=list)
    has_faq_markup: bool = False
    has_howto_markup: bool = False
    error: str = ""


@dataclass
class SiteSignals:
    domain: str
    scheme: str
    robots_txt_url: str
    robots_txt_found: bool = False
    robots_txt_content: str = ""
    sitemap_urls: list[str] = field(default_factory=list)
    sitemap_found: bool = False
    sitemap_url_count: int = 0
    llms_txt_url: str = ""
    llms_txt_found: bool = False
    llms_txt_content: str = ""
    llms_full_txt_found: bool = False
    ai_bot_rules: dict[str, str] = field(default_factory=dict)  # bot -> allowed | disallowed | unspecified


@dataclass
class DimensionScore:
    name: str
    score: int  # 0-100
    grade: str
    summary: str
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def score_to_grade(score: int) -> str:
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 60:
        return "D"
    return "F"


@dataclass
class AuditResult:
    url: str
    domain: str
    timestamp: str
    target_keyword: str = ""
    overall_score: int = 0
    overall_grade: str = "F"
    dimensions: dict[str, DimensionScore] = field(default_factory=dict)
    issues: list[Issue] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    site_signals: dict[str, Any] = field(default_factory=dict)
    ai_summary: str = ""
    llm_provider_used: str = ""
    pages_audited: int = 1
    page_scores: list[dict[str, Any]] = field(default_factory=list)

    def sorted_issues(self) -> list[Issue]:
        severity_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        return sorted(
            self.issues,
            key=lambda i: (severity_rank.get(i.severity, 9), -i.ice_score, i.title),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "domain": self.domain,
            "timestamp": self.timestamp,
            "target_keyword": self.target_keyword,
            "overall_score": self.overall_score,
            "overall_grade": self.overall_grade,
            "pages_audited": self.pages_audited,
            "dimensions": {k: v.to_dict() for k, v in self.dimensions.items()},
            "issues": [i.to_dict() for i in self.sorted_issues()],
            "metrics": self.metrics,
            "site_signals": self.site_signals,
            "ai_summary": self.ai_summary,
            "llm_provider_used": self.llm_provider_used,
            "page_scores": self.page_scores,
        }


@dataclass
class CadenceReport:
    domain: str
    cadence: str  # weekly | monthly
    period_start: str
    period_end: str
    generated_at: str
    snapshot_count: int
    latest_overall: int
    previous_overall: int | None
    overall_delta: int | None
    dimension_trends: dict[str, dict[str, Any]] = field(default_factory=dict)
    new_issues: list[dict[str, Any]] = field(default_factory=list)
    resolved_issues: list[dict[str, Any]] = field(default_factory=list)
    recurring_issues: list[dict[str, Any]] = field(default_factory=list)
    top_priorities: list[dict[str, Any]] = field(default_factory=list)
    score_series: list[dict[str, Any]] = field(default_factory=list)
    aeo_geo_highlights: dict[str, Any] = field(default_factory=dict)
    ai_executive_summary: str = ""
    llm_provider_used: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
