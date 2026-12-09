"""Settings read from the environment or a .env file at the repo root."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    llm_mode: str = "mock"
    anthropic_api_key: str | None = None
    careloop_model: str = "claude-opus-5-5"
    database_url: str = f"sqlite:///{REPO_ROOT / 'backend' / 'careloop.db'}"
    frontend_url: str = "http://localhost:3000"
    clinic_name: str = "Sample ENT Clinic"
    clinic_phone: str = "+15550100100"
    staff_user: str = "staff-demo"
    fixtures_dir: Path = REPO_ROOT / "fixtures"


settings = Settings()
