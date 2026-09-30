import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from .config import get_settings

# Sem 0/O, 1/I/L, para o código ser fácil de ditar
_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


# Hash fixo usado quando o e-mail não existe, para o tempo de resposta
# do login não revelar quais e-mails estão cadastrados.
DUMMY_HASH = hash_password(secrets.token_hex(16))


def create_token(user_id: int, session_version: int) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "sv": session_version,
        "iat": now,
        "exp": now + timedelta(hours=s.token_ttl_hours),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_token(token: str) -> tuple[int, int] | None:
    """Retorna (user_id, session_version) ou None se o token for inválido."""
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
        if "purpose" in payload:  # token de link de e-mail não serve como sessão
            return None
        # Tokens anteriores à versão de sessão contam como versão 0
        return int(payload["sub"]), int(payload.get("sv", 0))
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        return None


def create_link_token(user_id: int, purpose: str, ttl: timedelta, **claims) -> str:
    """Token dos links enviados por e-mail (redefinir senha, confirmar e-mail)."""
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "purpose": purpose, "iat": now, "exp": now + ttl, **claims}
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_link_token(token: str, purpose: str) -> dict | None:
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
    except jwt.PyJWTError:
        return None
    if payload.get("purpose") != purpose or not str(payload.get("sub", "")).isdigit():
        return None
    return payload


def generate_invite_code() -> str:
    """Formato XXXX-XXXX: 31^8 ≈ 850 bilhões de combinações."""
    raw = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(8))
    return f"{raw[:4]}-{raw[4:]}"


def normalize_invite_code(code: str) -> str:
    raw = "".join(ch for ch in code.upper() if ch.isalnum())
    return f"{raw[:4]}-{raw[4:]}" if len(raw) == 8 else raw
