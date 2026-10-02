"""Captcha (Cloudflare Turnstile).

Liga só com TURNSTILE_SITE_KEY e TURNSTILE_SECRET_KEY. Para desenvolvimento,
a Cloudflare tem chaves de teste que sempre passam:
site 1x00000000000000000000AA, segredo 1x0000000000000000000000000000000AA.
"""

import json
import logging
import urllib.parse
import urllib.request

from fastapi import HTTPException, status

from .config import get_settings

log = logging.getLogger("qlh.captcha")

VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"

# Depois de quantas senhas erradas (por e-mail ou por IP) o login pede captcha
LOGIN_FAILURES_BEFORE_CAPTCHA = 3


def enabled() -> bool:
    s = get_settings()
    return bool(s.turnstile_site_key and s.turnstile_secret_key)


def verify(token: str | None, ip: str | None) -> bool:
    """Confere o token na Cloudflare. Sem resposta dela, recusa (falha fechada)."""
    if not token:
        return False
    data = {"secret": get_settings().turnstile_secret_key, "response": token}
    if ip:
        data["remoteip"] = ip
    try:
        req = urllib.request.Request(VERIFY_URL, data=urllib.parse.urlencode(data).encode(), method="POST")
        with urllib.request.urlopen(req, timeout=5) as resp:
            return bool(json.load(resp).get("success"))
    except (OSError, ValueError):
        log.exception("Não consegui verificar o captcha na Cloudflare.")
        return False


def require(token: str | None, ip: str | None) -> None:
    """Exige captcha válido, se o captcha estiver ligado. 428 = mostre o captcha e tente de novo."""
    if enabled() and not verify(token, ip):
        raise HTTPException(status.HTTP_428_PRECONDITION_REQUIRED, "Confirme que você não é um robô.")
