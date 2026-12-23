"""SQLite persistence layer for audit snapshots, visibility checks, and historical deltas."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .models import AuditResult


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS audit_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    url TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    overall_score INTEGER NOT NULL,
    technical_score INTEGER NOT NULL DEFAULT 0,
    on_page_score INTEGER NOT NULL DEFAULT 0,
    aeo_score INTEGER NOT NULL DEFAULT 0,
    geo_score INTEGER NOT NULL DEFAULT 0,
    eeat_score INTEGER NOT NULL DEFAULT 0,
    pages_audited INTEGER NOT NULL DEFAULT 1,
    issue_count INTEGER NOT NULL DEFAULT 0,
    critical_count INTEGER NOT NULL DEFAULT 0,
    payload_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_domain_ts
    ON audit_snapshots (domain, timestamp);

CREATE TABLE IF NOT EXISTS visibility_checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    brand TEXT NOT NULL,
    topic TEXT NOT NULL,
    provider TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    mention_rate REAL NOT NULL DEFAULT 0.0,
    citation_rate REAL NOT NULL DEFAULT 0.0,
    payload_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_visibility_domain_ts
    ON visibility_checks (domain, timestamp);
"""


def _parse_iso(ts: str) -> datetime:
    cleaned = ts.replace("Z", "+00:00")
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class HistoryStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)

    def save_audit(self, audit: AuditResult) -> int:
        dims = audit.dimensions
        critical_count = sum(1 for i in audit.issues if i.severity == "critical")
        payload = json.dumps(audit.to_dict(), ensure_ascii=False)
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO audit_snapshots (
                    domain, url, timestamp, overall_score,
                    technical_score, on_page_score, aeo_score, geo_score, eeat_score,
                    pages_audited, issue_count, critical_count, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    audit.domain.lower(),
                    audit.url,
                    audit.timestamp,
                    int(audit.overall_score),
                    int(dims["technical"].score) if "technical" in dims else 0,
                    int(dims["on_page"].score) if "on_page" in dims else 0,
                    int(dims["aeo"].score) if "aeo" in dims else 0,
                    int(dims["geo"].score) if "geo" in dims else 0,
                    int(dims["eeat"].score) if "eeat" in dims else 0,
                    int(audit.pages_audited),
                    len(audit.issues),
                    critical_count,
                    payload,
                ),
            )
            return int(cur.lastrowid)

    def save_visibility(
        self,
        domain: str,
        brand: str,
        topic: str,
        provider: str,
        timestamp: str,
        mention_rate: float,
        citation_rate: float,
        payload: dict[str, Any],
    ) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO visibility_checks (
                    domain, brand, topic, provider, timestamp,
                    mention_rate, citation_rate, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    domain.lower(),
                    brand,
                    topic,
                    provider,
                    timestamp,
                    float(mention_rate),
                    float(citation_rate),
                    json.dumps(payload, ensure_ascii=False),
                ),
            )
            return int(cur.lastrowid)

    def list_domains(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT domain FROM audit_snapshots ORDER BY domain ASC"
            ).fetchall()
        return [str(r["domain"]) for r in rows]

    def get_audits(
        self,
        domain: str,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        domain_key = domain.lower()
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, domain, url, timestamp, overall_score,
                       technical_score, on_page_score, aeo_score, geo_score, eeat_score,
                       pages_audited, issue_count, critical_count, payload_json
                FROM audit_snapshots
                WHERE domain = ?
                ORDER BY timestamp ASC, id ASC
                """,
                (domain_key,),
            ).fetchall()

        results: list[dict[str, Any]] = []
        for row in rows:
            ts = _parse_iso(str(row["timestamp"]))
            if since and ts < since:
                continue
            if until and ts > until:
                continue
            payload = json.loads(str(row["payload_json"]))
            results.append(
                {
                    "id": int(row["id"]),
                    "domain": str(row["domain"]),
                    "url": str(row["url"]),
                    "timestamp": str(row["timestamp"]),
                    "overall_score": int(row["overall_score"]),
                    "technical_score": int(row["technical_score"]),
                    "on_page_score": int(row["on_page_score"]),
                    "aeo_score": int(row["aeo_score"]),
                    "geo_score": int(row["geo_score"]),
                    "eeat_score": int(row["eeat_score"]),
                    "pages_audited": int(row["pages_audited"]),
                    "issue_count": int(row["issue_count"]),
                    "critical_count": int(row["critical_count"]),
                    "payload": payload,
                }
            )
        if limit > 0:
            results = results[-limit:]
        return results

    def get_window_audits(
        self, domain: str, days: int, end_time: datetime | None = None
    ) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        """Return (snapshots inside window, most recent baseline snapshot before window)."""
        end = (end_time or datetime.now(timezone.utc)).astimezone(timezone.utc)
        start = end - timedelta(days=days)
        all_rows = self.get_audits(domain, limit=0)
        current: list[dict[str, Any]] = []
        baseline: dict[str, Any] | None = None
        for row in all_rows:
            ts = _parse_iso(row["timestamp"])
            if ts < start:
                baseline = row
            elif ts <= end:
                current.append(row)
        return current, baseline

    def get_visibility_checks(
        self, domain: str, since: datetime | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, domain, brand, topic, provider, timestamp,
                       mention_rate, citation_rate, payload_json
                FROM visibility_checks
                WHERE domain = ?
                ORDER BY timestamp ASC, id ASC
                """,
                (domain.lower(),),
            ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            ts = _parse_iso(str(row["timestamp"]))
            if since and ts < since:
                continue
            results.append(
                {
                    "id": int(row["id"]),
                    "domain": str(row["domain"]),
                    "brand": str(row["brand"]),
                    "topic": str(row["topic"]),
                    "provider": str(row["provider"]),
                    "timestamp": str(row["timestamp"]),
                    "mention_rate": float(row["mention_rate"]),
                    "citation_rate": float(row["citation_rate"]),
                    "payload": json.loads(str(row["payload_json"])),
                }
            )
        return results[-limit:] if limit > 0 else results
