"""Envio de e-mail por SMTP (Gmail com senha de app, Brevo, e-mail da faculdade...).

Sem SMTP_HOST configurado, nada é enviado: em desenvolvimento a mensagem vai
para o log, para dar para clicar no link; em produção (COOKIE_SECURE=true) só
um aviso, porque o link dá acesso à conta e não pode ficar em log.
"""

import logging
import smtplib
from email.message import EmailMessage
from urllib.parse import urlparse

from .config import get_settings

log = logging.getLogger("qlh.mail")

# Domínios reservados para testes e exemplos (RFC 2606/6761): nunca são de ninguém
_RESERVED = ("example.com", "example.org", "example.net")
_RESERVED_TLDS = (".example", ".test", ".invalid", ".localhost")


def is_reserved(address: str) -> bool:
    domain = address.rsplit("@", 1)[-1].lower()
    return domain in _RESERVED or domain.endswith(_RESERVED_TLDS)


def _local_dev() -> bool:
    """Rodando só nesta máquina (APP_URL em localhost): aí dá para mostrar o e-mail no log."""
    return urlparse(get_settings().app_url).hostname in ("localhost", "127.0.0.1", "::1")


def send(to: str, subject: str, body: str, reply_to: str | None = None) -> None:
    s = get_settings()
    if not s.smtp_host or is_reserved(to):
        why = "endereço de teste" if s.smtp_host else "SMTP não configurado"
        if _local_dev():
            log.warning("%s. E-mail para %s:\n%s\n\n%s", why, to, subject, body)
        else:
            # Fora da máquina local, nem destinatário nem conteúdo (links dão acesso à conta)
            log.warning("%s: e-mail \"%s\" não foi enviado.", why, subject)
        return

    msg = EmailMessage()
    msg["From"] = s.smtp_from
    msg["To"] = to
    msg["Subject"] = subject
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(body)
    try:
        if s.smtp_port == 465:
            smtp = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=15)
        else:
            smtp = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15)
            smtp.starttls()
        with smtp:
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
    except (smtplib.SMTPException, OSError):
        # Roda em segundo plano: a falha não chega a quem pediu, fica no log
        log.exception("Falha ao enviar o e-mail \"%s\".", subject)
