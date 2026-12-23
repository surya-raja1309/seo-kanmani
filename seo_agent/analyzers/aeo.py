"""Answer Engine Optimization (AEO) analyzer for Featured Snippets, PAA, Voice & AI Answer extraction."""

from __future__ import annotations

import re

from ..models import DimensionScore, Issue, PageData, score_to_grade

_QUESTION_START_RE = re.compile(
    r"^(who|what|when|where|why|how|which|can|does|do|is|are|will|should|could)\b",
    re.IGNORECASE,
)
_DEFINITION_RE = re.compile(
    r"\b(is a|is an|is the|refers to|means|is defined as|are defined as)\b",
    re.IGNORECASE,
)


def _schema_types(page: PageData) -> set[str]:
    found: set[str] = set()

    def _walk(node: object) -> None:
        if isinstance(node, dict):
            t = node.get("@type")
            if isinstance(t, str):
                found.add(t)
            elif isinstance(t, list):
                found.update(str(x) for x in t)
            for v in node.values():
                _walk(v)
        elif isinstance(node, list):
            for x in node:
                _walk(x)

    _walk(page.json_ld)
    return found


def analyze_aeo(page: PageData) -> tuple[DimensionScore, list[Issue]]:
    """Score how well a page is structured to win direct answers, PAA boxes, voice & AI summaries."""
    issues: list[Issue] = []
    url = page.final_url or page.url

    q_headings = [
        h.text for h in page.headings if h.text.endswith("?") or _QUESTION_START_RE.match(h.text.strip())
    ]
    concise_answer_paras = [
        p for p in page.paragraphs if 25 <= len(p.split()) <= 75
    ]
    definition_paras = [p for p in page.paragraphs if _DEFINITION_RE.search(p)]
    schema_types = _schema_types(page)
    has_speakable = "SpeakableSpecification" in schema_types or any(
        "speakable" in str(block).lower() for block in page.json_ld
    )
    has_faq_text = bool(re.search(r"\b(faq|frequently asked questions)\b", page.body_text, re.IGNORECASE))
    has_summary_box = bool(
        re.search(r"\b(tl;dr|key takeaways|quick answer|in short|summary)\b", page.body_text, re.IGNORECASE)
    )

    score = 0
    # 1. Question-based headings (20 pts)
    if len(q_headings) >= 3:
        score += 20
    elif len(q_headings) >= 1:
        score += 12
    else:
        issues.append(
            Issue(
                code="AEO_NO_QUESTION_HEADINGS",
                category="aeo",
                severity="medium",
                title="No question-based headings for AEO / PAA",
                detail="Answer engines match conversational queries directly against H2/H3 questions.",
                recommendation="Add 3–5 H2/H3 headings phrased as real user questions (What, How, Why, When).",
                impact=7,
                confidence=9,
                effort=2,
                url=url,
            )
        )

    # 2. Concise direct-answer paragraphs (25 pts)
    if len(concise_answer_paras) >= 3:
        score += 25
    elif len(concise_answer_paras) >= 1:
        score += 15
    else:
        issues.append(
            Issue(
                code="AEO_NO_CONCISE_ANSWERS",
                category="aeo",
                severity="high",
                title="Lack of snippet-ready direct answer blocks (25–75 words)",
                detail="Long walls of text or ultra-short fragments rarely get extracted as direct answers.",
                recommendation="Immediately after each H2/H3 question, place a self-contained 40–60 word direct answer.",
                impact=8,
                confidence=9,
                effort=2,
                url=url,
            )
        )

    # 3. Definition / entity clarity sentences (10 pts)
    if definition_paras:
        score += 10
    else:
        issues.append(
            Issue(
                code="AEO_MISSING_DEFINITIONS",
                category="aeo",
                severity="low",
                title="No crisp definition statement detected",
                detail="Clear 'X is Y' sentences help answer engines synthesize unambiguous definitions.",
                recommendation="Lead key concepts with a direct one-sentence definition near the top of the section.",
                impact=4,
                confidence=8,
                effort=1,
                url=url,
            )
        )

    # 4. Structured formatting: lists & tables (15 pts)
    if page.list_count >= 1 and page.table_count >= 1:
        score += 15
    elif page.list_count >= 1 or page.table_count >= 1:
        score += 9
    else:
        issues.append(
            Issue(
                code="AEO_NO_LISTS_OR_TABLES",
                category="aeo",
                severity="medium",
                title="No HTML lists or comparison tables found",
                detail="Bullet lists, numbered steps, and tables win list/table featured snippets and AI extractions.",
                recommendation="Add structured <ol>/<ul> step lists or comparison <table> blocks for key facts.",
                impact=6,
                confidence=9,
                effort=2,
                url=url,
            )
        )

    # 5. FAQ / HowTo / Speakable schema (20 pts)
    if page.has_faq_markup or page.has_howto_markup:
        score += 15
    else:
        sev = "high" if has_faq_text else "medium"
        issues.append(
            Issue(
                code="AEO_MISSING_QA_SCHEMA",
                category="aeo",
                severity=sev,
                title="Missing FAQPage or HowTo JSON-LD schema",
                detail=(
                    "FAQ content appears on page without FAQPage schema."
                    if has_faq_text
                    else "No FAQPage/HowTo structured data detected for answer extraction."
                ),
                recommendation="Add valid FAQPage (or HowTo) JSON-LD matching visible Q&A content on the page.",
                impact=7,
                confidence=9,
                effort=2,
                url=url,
            )
        )
    if has_speakable:
        score += 5

    # 6. Summary / Key Takeaways / TL;DR block + Readability (10 pts)
    if has_summary_box:
        score += 5
    else:
        issues.append(
            Issue(
                code="AEO_NO_SUMMARY_BLOCK",
                category="aeo",
                severity="low",
                title="No TL;DR / Key Takeaways summary block",
                detail="A concise upfront summary makes extraction trivial for AI Overviews and voice assistants.",
                recommendation="Add a 'Key Takeaways' or 'Quick Answer' callout directly beneath the H1/intro.",
                impact=5,
                confidence=8,
                effort=1,
                url=url,
            )
        )
    if 45.0 <= page.readability_score <= 85.0 or (page.avg_sentence_length > 0 and page.avg_sentence_length <= 22):
        score += 5

    score = max(0, min(100, score))
    metrics = {
        "question_headings_count": len(q_headings),
        "question_headings_sample": q_headings[:5],
        "concise_answer_paragraphs": len(concise_answer_paras),
        "definition_paragraphs": len(definition_paras),
        "list_count": page.list_count,
        "table_count": page.table_count,
        "has_faq_markup": page.has_faq_markup,
        "has_howto_markup": page.has_howto_markup,
        "has_speakable_schema": has_speakable,
        "has_summary_block": has_summary_box,
        "readability_flesch": page.readability_score,
        "schema_types": sorted(schema_types),
    }
    dim = DimensionScore(
        name="AEO (Answer Engine)",
        score=score,
        grade=score_to_grade(score),
        summary=(
            f"{len(q_headings)} Q-headings, {len(concise_answer_paras)} snippet-ready blocks, "
            f"FAQ/HowTo schema={'yes' if (page.has_faq_markup or page.has_howto_markup) else 'no'}."
        ),
        metrics=metrics,
    )
    return dim, issues
