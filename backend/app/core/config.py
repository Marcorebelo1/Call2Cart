"""App config — env-driven, no hard-coded providers or secrets.

Iteration 1 only reads backend-relevant vars. Provider vars
(STT_PROVIDER, etc.) are documented in .env.example and consumed
by voice-agent later, never by the domain.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Mechanicall API"
    backend_port: int = 8000
    database_url: str = "postgresql+psycopg://mechanic:mechanic@localhost:5432/mechanicall"


settings = Settings()
