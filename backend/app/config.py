from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://qlh:qlh@localhost:5432/qlh"
    jwt_secret: str = "dev-only-troque-este-segredo-em-producao-0000"
    jwt_algorithm: str = "HS256"
    token_ttl_hours: int = 24 * 7
    cookie_name: str = "qlh_session"
    cookie_secure: bool = False  # True em produção (HTTPS)
    cors_origins: list[str] = ["http://localhost:5173"]

    # Limites de tentativas (em memória; em produção, mover para Redis)
    join_attempts_per_window: int = 10
    login_attempts_per_window: int = 10
    feedback_per_day: int = 5
    rate_window_seconds: int = 15 * 60


@lru_cache
def get_settings() -> Settings:
    return Settings()
