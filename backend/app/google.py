"""Login com Google (OpenID Connect, fluxo authorization code com PKCE).

Liga só com GOOGLE_CLIENT_ID e GOOGLE_CLIENT_SECRET. O endereço de retorno
cadastrado no Google precisa ser {APP_URL}/api/auth/google/callback.
"""

import base64
import hashlib
import json
import logging
import secrets
import time
import urllib.parse
import urllib.request

import jwt

from .config import get_settings

log = logging.getLogger("qlh.google")

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = {"https://accounts.google.com", "accounts.google.com"}


class GoogleError(Exception):
    """Algo deu errado do lado do Google ou o token não é válido."""


def enabled() -> bool:
    s = get_settings()
    return bool(s.google_client_id and s.google_client_secret)


def redirect_uri() -> str:
    return f"{get_settings().app_url.rstrip('/')}/api/auth/google/callback"


def new_pkce() -> tuple[str, str]:
    """(verifier, challenge S256)."""
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def authorization_url(state: str, challenge: str) -> str:
    params = {
        "client_id": get_settings().google_client_id,
        "redirect_uri": redirect_uri(),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return f"{AUTH_URL}?{urllib.parse.urlencode(params)}"


def exchange(code: str, verifier: str) -> str:
    """Troca o código pelo id_token, direto com o Google (por TLS)."""
    s = get_settings()
    data = urllib.parse.urlencode({
        "client_id": s.google_client_id,
        "client_secret": s.google_client_secret,
        "code": code,
        "code_verifier": verifier,
        "grant_type": "authorization_code",
        "redirect_uri": redirect_uri(),
    }).encode()
    try:
        req = urllib.request.Request(TOKEN_URL, data=data, method="POST")
        with urllib.request.urlopen(req, timeout=10) as resp:
            token = json.load(resp).get("id_token")
    except (OSError, ValueError) as e:
        log.exception("Falha ao trocar o código com o Google.")
        raise GoogleError("Não consegui falar com o Google.") from e
    if not token:
        raise GoogleError("O Google não devolveu a identidade.")
    return token


def validate(id_token: str) -> dict:
    """Confere o id_token e devolve os dados da pessoa.

    A assinatura não é conferida: o token veio direto do endpoint de token do
    Google, numa conexão TLS iniciada pelo servidor, o que a especificação do
    OpenID Connect aceita como validação (Core 1.0, seção 3.1.3.7, item 6).
    Os demais campos são conferidos aqui.
    """
    try:
        claims = jwt.decode(id_token, options={"verify_signature": False})
    except jwt.PyJWTError as e:
        raise GoogleError("Identidade do Google inválida.") from e
    if claims.get("iss") not in ISSUERS:
        raise GoogleError("Identidade de outro emissor.")
    aud = claims.get("aud")
    if get_settings().google_client_id not in (aud if isinstance(aud, list) else [aud]):
        raise GoogleError("Identidade emitida para outro app.")
    if not isinstance(claims.get("exp"), (int, float)) or claims["exp"] < time.time():
        raise GoogleError("Identidade expirada.")
    if not claims.get("sub") or not claims.get("email"):
        raise GoogleError("O Google não informou o e-mail.")
    if claims.get("email_verified") is not True:
        raise GoogleError("Esse e-mail não está confirmado no Google.")
    return claims
