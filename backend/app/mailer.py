"""Envio de e-mail por SMTP (Gmail com senha de app, Brevo, e-mail da faculdade...).

Sem SMTP_HOST configurado, nada é enviado: em desenvolvimento a mensagem vai
para o log, para dar para clicar no link; em produção (COOKIE_SECURE=true) só
um aviso, porque o link dá acesso à conta e não pode ficar em log.
"""

import logging
import smtplib
from email.message import EmailMessage

from .config import get_settings

log = logging.getLogger("qlh.mail")


def send(to: str, subject: str, body: str) -> None:
    s = get_settings()
    if not s.smtp_host:
        if s.cookie_secure:
            log.warning("SMTP não configurado: e-mail \"%s\" não foi enviado.", subject)
        else:
            log.warning("SMTP não configurado. E-mail para %s:\n%s\n\n%s", to, subject, body)
        return

    msg = EmailMessage()
    msg["From"] = s.smtp_from
    msg["To"] = to
    msg["Subject"] = subject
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
