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
    # soapnote service: a separate repo, reached over HTTP only.
    # mock replays fixtures/soap_responses/.
    soap_mode: str = "mock"
    soapnote_url: str = "http://localhost:8020"
    soap_generate: bool = True  # ask the service for FLAN-T5 section text
    soap_timeout_s: float = 60.0
    # Visit agent. In mock LLM mode it replays fixtures/agent_runs/ with this pause per step.
    agent_max_steps: int = 10
    agent_replay_delay: float = 0.6
    # How long one events request streams. Keep under the host's function timeout (300 s on Vercel).
    agent_stream_timeout_s: float = 280.0


settings = Settings()
