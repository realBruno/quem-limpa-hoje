from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev-only-troque-este-segredo-em-producao-0000"
# Valores de exemplo que aparecem no repositório: quem tem o código conhece
_PUBLIC_SECRETS = {DEV_JWT_SECRET, "troque-por-um-segredo-longo-e-aleatorio"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://qlh:qlh@localhost:5432/qlh"
    jwt_secret: str = DEV_JWT_SECRET
    jwt_algorithm: str = "HS256"
    token_ttl_hours: int = 24 * 7
    cookie_name: str = "qlh_session"
    cookie_secure: bool = False  # True em produção (HTTPS)
    cors_origins: list[str] = ["http://localhost:5173"]
    # Endereço público do site, usado nos links dos e-mails
    app_url: str = "http://localhost:5173"

    # E-mail (SMTP). Sem SMTP_HOST, os e-mails vão para o log (ver mailer.py)
    smtp_host: str = ""
    smtp_port: int = 587  # 587 = STARTTLS; 465 = SSL direto
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "Quem limpa hoje? <nao-responda@localhost>"
    # Para onde vão as sugestões do formulário do app. Vazio = formulário escondido
    feedback_to: str = ""

    # Login com Google. Vazio = desligado (ver google.py)
    google_client_id: str = ""
    google_client_secret: str = ""

    # Captcha (Cloudflare Turnstile). Vazio = desligado (ver captcha.py)
    turnstile_site_key: str = ""
    turnstile_secret_key: str = ""

    # Limites de tentativas (em memória; em produção, mover para Redis)
    join_attempts_per_window: int = 10
    login_attempts_per_window: int = 10
    feedback_per_day: int = 5
    rate_window_seconds: int = 15 * 60

    @model_validator(mode="after")
    def secret_is_safe_in_production(self) -> "Settings":
        """Em produção (COOKIE_SECURE=true), recusa subir com um segredo conhecido
        ou curto: com ele, qualquer um geraria um token de qualquer usuário."""
        if self.cookie_secure and (self.jwt_secret in _PUBLIC_SECRETS or len(self.jwt_secret) < 32):
            raise ValueError(
                "JWT_SECRET inseguro. Gere um com: "
                'python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
