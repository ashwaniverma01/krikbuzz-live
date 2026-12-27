from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    port: int = 8000
    instance_id: str = "api-1"

    database_url: str = "postgresql://krikbuzz:krikbuzz@127.0.0.1:5433/krikbuzz"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = "change-me-in-production-super-secret-key"
    jwt_expires_hours: int = 24

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    simulator_enabled: bool = True
    simulator_interval_sec: float = 2.5

    cors_origins: str = "http://localhost:5173,http://localhost:3000,http://localhost:8080"

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
