"""E-E-A-T (Experience, Expertise, Authoritativeness, Trustworthiness) analyzer."""

from __future__ import annotations

import re

from ..models import DimensionScore, Issue, PageData, score_to_grade

_EXPERIENCE_RE = re.compile(
    r"\b(in my experience|i tested|we tested|hands-on|real-world|case study|step-by-step|screenshots?|our team built|lessons learned)\b",
    re.IGNORECASE,
)
_BIO_RE = re.compile(
    r"\b(written by|reviewed by|fact-checked by|edited by|author|founder|ceo|phd|md|certified|specialist|years of experience)\b",
    re.IGNORECASE,
)


def analyze_eeat(page: PageData) -> tuple[DimensionScore, list[Issue]]:
    """Evaluate visible E-E-A-T trust, authority, expertise, and experience signals."""
    issues: list[Issue] = []
    url = page.final_url or page.url

    link_blobs = " ".join(f"{l.text} {l.href}".lower() for l in page.links)
    has_about = "about" in link_blobs
    has_contact = "contact" in link_blobs or any(l.href.startswith("mailto:") for l in page.links)
    has_privacy = "privacy" in link_blobs
    has_terms = "terms" in link_blobs or "disclaimer" in link_blobs or "editorial" in link_blobs

    has_author = bool(page.authors)
    has_dates = bool(page.meta_dates) or bool(page.time_elements)
    experience_hits = len(_EXPERIENCE_RE.findall(page.body_text))
    bio_hits = len(_BIO_RE.findall(page.body_text))
    external_links = sum(1 for l in page.links if not l.is_internal)

    score = 0
    if url.startswith("https://"):
        score += 15
    if has_author or bio_hits >= 1:
        score += 20
    else:
        issues.append(
            Issue(
                code="EEAT_MISSING_AUTHOR",
                category="eeat",
                severity="high",
                title="No clear author or reviewer attribution",
                detail="Author identity and credentials are core E-E-A-T signals for both rankings and AI trust.",
                recommendation="Add a visible author/reviewer byline with credentials and link to an author bio page.",
                impact=7,
                confidence=9,
                effort=2,
                url=url,
            )
        )

    if has_dates:
        score += 15
    else:
        issues.append(
            Issue(
                code="EEAT_NO_DATES",
                category="eeat",
                severity="medium",
                title="No publish or last-updated date detected",
                detail="Missing date metadata weakens freshness and editorial transparency.",
                recommendation="Display visible published/updated dates using <time datetime='...'> and schema.",
                impact=5,
                confidence=9,
                effort=1,
                url=url,
            )
        )

    trust_links_score = (8 if has_about else 0) + (8 if has_contact else 0) + (7 if has_privacy else 0) + (7 if has_terms else 0)
    score += trust_links_score
    missing_trust = [
        name
        for name, ok in (("About", has_about), ("Contact", has_contact), ("Privacy Policy", has_privacy), ("Terms/Editorial Policy", has_terms))
        if not ok
    ]
    if missing_trust:
        issues.append(
            Issue(
                code="EEAT_MISSING_TRUST_PAGES",
                category="eeat",
                severity="medium" if len(missing_trust) >= 3 else "low",
                title=f"Missing trust navigation links: {', '.join(missing_trust)}",
                detail="Key transparency pages reinforce site legitimacy for users, quality raters, and LLMs.",
                recommendation="Link About, Contact, Privacy Policy, and Editorial/Terms pages cleanly from header or footer.",
                impact=5,
                confidence=8,
                effort=2,
                url=url,
            )
        )

    if experience_hits >= 1:
        score += 10
    else:
        issues.append(
            Issue(
                code="EEAT_WEAK_FIRST_HAND",
                category="eeat",
                severity="low",
                title="Few first-hand experience markers",
                detail="Content lacks explicit hands-on testing, case studies, or original insights.",
                recommendation="Incorporate original examples, screenshots, test notes, or case study outcomes.",
                impact=6,
                confidence=7,
                effort=4,
                url=url,
            )
        )

    if external_links >= 2:
        score += 10

    score = max(0, min(100, score))
    metrics = {
        "has_author": has_author,
        "authors": page.authors,
        "has_dates": has_dates,
        "meta_dates": page.meta_dates,
        "has_about_link": has_about,
        "has_contact_link": has_contact,
        "has_privacy_link": has_privacy,
        "has_terms_link": has_terms,
        "experience_signals": experience_hits,
        "credential_signals": bio_hits,
    }
    dim = DimensionScore(
        name="E-E-A-T Trust",
        score=score,
        grade=score_to_grade(score),
        summary=f"author={'yes' if has_author else 'no'}, dates={'yes' if has_dates else 'no'}, trust links={4 - len(missing_trust)}/4.",
        metrics=metrics,
    )
    return dim, issues
