"""Runtime configuration, read from environment variables (see .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv() -> None:
    """Minimal .env loader so judges don't need python-dotenv. Existing env vars win."""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _bool(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    database_url: str = ""
    cors_origins: list[str] = field(default_factory=list)
    public_mode: bool = False
    auto_seed_demo: bool = False
    codeforces_api_base: str = "https://codeforces.com/api"
    cf_min_interval_s: float = 2.0
    cf_timeout_s: float = 15.0
    cf_max_retries: int = 3
    max_submissions: int = 200
    max_contests: int = 10
    groq_api_key: str | None = None
    groq_model: str | None = None
    max_source_bytes: int = 64_000
    max_context_bytes: int = 16_000
    max_json_import_bytes: int = 2_000_000
    demo_dir: Path = ROOT / "demo_data"

    @property
    def llm_configured(self) -> bool:
        return bool(self.groq_api_key and self.groq_model)


def load_settings() -> Settings:
    _load_dotenv()
    default_db = f"sqlite:///{(ROOT / 'backend' / 'skill_issue.db').as_posix()}"
    return Settings(
        database_url=os.environ.get("DATABASE_URL", default_db),
        cors_origins=[o.strip() for o in os.environ.get(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()],
        public_mode=_bool("PUBLIC_MODE", False),
        auto_seed_demo=_bool("AUTO_SEED_DEMO", False),
        codeforces_api_base=os.environ.get("CODEFORCES_API_BASE", "https://codeforces.com/api"),
        cf_min_interval_s=float(os.environ.get("CF_MIN_INTERVAL_S", "2.0")),
        max_submissions=min(int(os.environ.get("IMPORT_MAX_SUBMISSIONS", "200")), 1000),
        max_contests=min(int(os.environ.get("IMPORT_MAX_CONTESTS", "10")), 50),
        groq_api_key=os.environ.get("GROQ_API_KEY") or None,
        groq_model=os.environ.get("GROQ_MODEL") or None,
    )


settings = load_settings()
