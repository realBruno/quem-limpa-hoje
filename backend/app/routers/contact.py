"""Sugestões, problemas e comentários sobre o app, enviados por e-mail a quem o mantém."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from .. import captcha, mailer
from ..config import get_settings
from ..db import get_db
from ..deps import optional_user
from ..models import User
from ..ratelimit import limiter
from ..schemas import ContactIn, ContactStatus

router = APIRouter(prefix="/api/contact", tags=["contato"])

KINDS = {"sugestao": "Sugestão", "problema": "Problema", "outro": "Comentário"}


@router.get("", response_model=ContactStatus)
def contact_status():
    """O formulário só aparece se houver para onde mandar."""
    return ContactStatus(enabled=bool(get_settings().feedback_to))


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def send_contact(
    data: ContactIn,
    request: Request,
    tasks: BackgroundTasks,
    user: User | None = Depends(optional_user),
    db: Session = Depends(get_db),
):
    s = get_settings()
    if not s.feedback_to:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "O formulário de sugestões não está disponível.")
    ip = request.client.host if request.client else "?"
    if user is None:  # sem login, prova que não é robô
        captcha.require(data.captcha, ip)
    # Anti-spam: poucos envios por hora, por pessoa e por IP
    who = f"user:{user.id}" if user else f"ip:{ip}"
    if not limiter.hit(f"contact:{who}", 5, 3600) or not limiter.hit(f"contact-ip:{ip}", 20, 3600):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Você já mandou várias mensagens. Tente de novo mais tarde.")

    reply_to = data.reply_to or (user.email if user else None)
    sender = f"{user.name} <{user.email}>" if user else "alguém sem login"
    body = (
        f"{KINDS[data.kind]} enviado pelo app, por {sender}.\n"
        f"Responder para: {reply_to or 'não informado'}\n\n"
        f"{data.message}\n"
    )
    tasks.add_task(mailer.send, s.feedback_to, f"[Quem limpa hoje?] {KINDS[data.kind]}", body, reply_to)
    return {"message": "Mensagem enviada. Obrigado!"}
