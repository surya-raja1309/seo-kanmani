"""Configuration management and lightweight .env loader."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def load_dotenv_file(dotenv_path: str | Path | None = None) -> None:
    """Load key=value pairs from a .env file into os.environ without overriding existing vars."""
    candidates: list[Path] = []
    if dotenv_path:
        candidates.append(Path(dotenv_path))
    else:
        candidates.append(Path.cwd() / ".env")
        candidates.append(Path(__file__).resolve().parent.parent / ".env")

    for path in candidates:
        if not path.is_file():
            continue
        try:
            for raw_line in path.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                if line.startswith("export "):
                    line = line[len("export ") :].strip()
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
                    value = value[1:-1]
                if key and key not in os.environ:
                    os.environ[key] = value
            break
        except OSError:
            continue


@dataclass
class ProviderSettings:
    name: str
    api_key: str
    model: str
    base_url: str


@dataclass
class Config:
    default_provider: str = "auto"
    db_path: Path = field(default_factory=lambda: Path.home() / ".seo_agent" / "history.db")
    user_agent: str = "SEOKanmaniBot/1.0 (+https://example.com/seo-kanmani)"
    timeout: int = 15
    max_bytes: int = 2_500_000
    max_crawl_pages: int = 15
    gemini: ProviderSettings = field(
        default_factory=lambda: ProviderSettings(
            name="gemini",
            api_key="",
            model="gemini-2.5-flash",
            base_url="https://generativelanguage.googleapis.com/v1beta",
        )
    )
    openai: ProviderSettings = field(
        default_factory=lambda: ProviderSettings(
            name="openai",
            api_key="",
            model="gpt-4.1-mini",
            base_url="https://api.openai.com/v1",
        )
    )
    perplexity: ProviderSettings = field(
        default_factory=lambda: ProviderSettings(
            name="perplexity",
            api_key="",
            model="sonar-pro",
            base_url="https://api.perplexity.ai",
        )
    )
    claude: ProviderSettings = field(
        default_factory=lambda: ProviderSettings(
            name="claude",
            api_key="",
            model="claude-sonnet-4-5",
            base_url="https://api.anthropic.com/v1",
        )
    )

    @classmethod
    def from_env(cls, dotenv_path: str | Path | None = None) -> "Config":
        load_dotenv_file(dotenv_path)
        db_raw = os.getenv("SEO_AGENT_DB_PATH", "~/.seo_agent/history.db")
        return cls(
            default_provider=os.getenv("SEO_AGENT_DEFAULT_PROVIDER", "auto").strip().lower(),
            db_path=Path(os.path.expanduser(db_raw)),
            user_agent=os.getenv(
                "SEO_AGENT_USER_AGENT", "SEOKanmaniBot/1.0 (+https://example.com/seo-kanmani)"
            ),
            timeout=int(os.getenv("SEO_AGENT_TIMEOUT", "15")),
            max_bytes=int(os.getenv("SEO_AGENT_MAX_BYTES", "2500000")),
            gemini=ProviderSettings(
                name="gemini",
                api_key=os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "",
                model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
                base_url=os.getenv(
                    "GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
                ).rstrip("/"),
            ),
            openai=ProviderSettings(
                name="openai",
                api_key=os.getenv("OPENAI_API_KEY", ""),
                model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
                base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
            ),
            perplexity=ProviderSettings(
                name="perplexity",
                api_key=os.getenv("PERPLEXITY_API_KEY", ""),
                model=os.getenv("PERPLEXITY_MODEL", "sonar-pro"),
                base_url=os.getenv("PERPLEXITY_BASE_URL", "https://api.perplexity.ai").rstrip("/"),
            ),
            claude=ProviderSettings(
                name="claude",
                api_key=os.getenv("ANTHROPIC_API_KEY", ""),
                model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5"),
                base_url=os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1").rstrip("/"),
            ),
        )

    def get_provider_settings(self, name: str) -> ProviderSettings:
        normalized = name.strip().lower()
        if normalized in ("anthropic", "claude"):
            return self.claude
        if normalized in ("google", "gemini"):
            return self.gemini
        if normalized == "openai":
            return self.openai
        if normalized in ("perplexity", "pplx"):
            return self.perplexity
        raise ValueError(f"Unknown LLM provider: {name}")

    def configured_providers(self) -> list[str]:
        order = ["gemini", "openai", "perplexity", "claude"]
        return [p for p in order if bool(self.get_provider_settings(p).api_key.strip())]
