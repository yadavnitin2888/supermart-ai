from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

ROOT = Path(__file__).resolve().parents[2]
Provider = Literal["groq", "anthropic", "openai", "openrouter"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5442
    postgres_db: str = "supermart"
    postgres_superuser: str = "postgres"
    postgres_superpass: str = "postgres"
    app_db_user: str = "app_rw"
    app_db_pass: str
    ai_db_user: str = "ai_readonly"
    ai_db_pass: str
    jwt_secret: str
    jwt_expire_minutes: int = 720
    cors_origins: str = "http://localhost:5183"

    llm_provider: Provider = "groq"
    groq_api_key: str = ""
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    openrouter_api_key: str = ""
    llm_small_model: str = "openai/gpt-oss-20b"
    llm_large_model: str = "openai/gpt-oss-120b"
    # Used when a call to llm_provider fails (rate limit, outage). Empty: no fallback.
    llm_fallback_provider: Provider | Literal[""] = ""
    llm_fallback_small_model: str = "openai/gpt-oss-20b"
    llm_fallback_large_model: str = "openai/gpt-oss-120b"

    embedding_model: str = "paraphrase-multilingual-MiniLM-L12-v2"
    route_threshold: float = 0.60
    use_real_weather: bool = False
    tavily_api_key: str = ""

    allow_negative_stock: bool = False
    app_timezone: str = "Asia/Kolkata"
    seed_today: date = date(2026, 12, 7)
    app_today: date | None = None

    @field_validator("app_today", mode="before")
    @classmethod
    def _empty_is_none(cls, value: object) -> object:
        return value or None

    @property
    def llm_api_key(self) -> str:
        return self.api_key(self.llm_provider)

    def api_key(self, provider: Provider) -> str:
        return {
            "groq": self.groq_api_key,
            "anthropic": self.anthropic_api_key,
            "openai": self.openai_api_key,
            "openrouter": self.openrouter_api_key,
        }[provider].strip()

      def db_url(self, user: str, password: str) -> URL:
        query = {}
        if self.postgres_host.strip() not in ("127.0.0.1", "localhost"):
            query["sslmode"] = "require"
        return URL.create(
            "postgresql+psycopg",
            username=user.strip(),
            password=password.strip(),
            host=self.postgres_host.strip(),
            port=self.postgres_port,
            database=self.postgres_db.strip(),
            query=query,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


def now() -> datetime:
    """Current time in the shop's timezone, on the simulated day when APP_TODAY is set."""
    settings = get_settings()
    current = datetime.now(ZoneInfo(settings.app_timezone))
    if settings.app_today:
        day = settings.app_today
        current = current.replace(year=day.year, month=day.month, day=day.day)
    return current


def today() -> date:
    return now().date()
