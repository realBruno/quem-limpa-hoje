"""Apontamentos anônimos.

Garantias de anonimato:
- a tabela não tem coluna de autor, então nem o admin nem quem acessa o banco sabe quem escreveu;
- o horário de criação não é guardado, só o horário de publicação (em lote, no horário do apartamento);
- o id é um UUID aleatório, então a ordem de criação também não vaza;
- a resposta da API é a mesma para todo mundo, inclusive para quem escreveu.
"""

from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import clock
from ..config import get_settings
from ..db import get_db
from ..deps import admin_membership, apartment_today, current_membership
from ..models import Apartment, ChecklistItem, Feedback, Membership, Role, ScheduleRule
from ..scheduling import get_duty
from ..schemas import FeedbackCreated, FeedbackIn, FeedbackOut, HideIn, ReplyIn
from ..ratelimit import limiter
from ..views import active_count, bad_request, get_rule, member_names, person

router = APIRouter(prefix="/api/apartments/{apartment_id}/feedback", tags=["apontamentos"])


def next_publish_time(apt: Apartment) -> datetime:
    """Próximo horário de publicação em lote (UTC, sem fuso)."""
    tz = ZoneInfo(apt.timezone)
    now_local = clock.now().astimezone(tz)
    candidate = datetime.combine(now_local.date(), time(apt.feedback_publish_hour), tzinfo=tz)
    if candidate <= now_local:
        candidate += timedelta(days=1)
    return candidate.astimezone(timezone.utc).replace(tzinfo=None)


def about_id(db: Session, f: Feedback) -> int | None:
    """De quem era a vez. Apontamentos antigos, sem about_id, caem no cálculo pela escala."""
    if f.about_id is not None:
        return f.about_id
    duty = get_duty(db, db.get(ScheduleRule, f.rule_id), f.date)
    return duty.membership_id if duty else None


def is_about(db: Session, f: Feedback, membership_id: int) -> bool:
    """O apontamento é sobre uma vez desta pessoa (sozinha ou junto, em dupla)?"""
    if about_id(db, f) == membership_id:
        return True
    rule = db.get(ScheduleRule, f.rule_id)
    if (rule.team_size or 1) == 1:
        return False
    duty = get_duty(db, rule, f.date)
    return duty is not None and membership_id in duty.partners


def feedback_out(db: Session, f: Feedback, names: dict[int, str]) -> FeedbackOut:
    rule = db.get(ScheduleRule, f.rule_id)
    item = db.get(ChecklistItem, f.item_id) if f.item_id else None
    apt = db.get(Apartment, f.apartment_id)
    published = f.publish_at.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(apt.timezone)).date()
    return FeedbackOut(
        id=f.id,
        rule_id=f.rule_id,
        rule_name=rule.name,
        date=f.date,
        item_text=item.text if item else None,
        text=f.text,
        published_on=published,
        reply=f.reply,
        hidden=f.hidden,
        about=person(names, about_id(db, f)),
        author=person(names, f.author_id),
    )


@router.post("", response_model=FeedbackCreated, status_code=status.HTTP_201_CREATED)
def create_feedback(
    data: FeedbackIn, me: Membership = Depends(current_membership), db: Session = Depends(get_db)
):
    # Import local para evitar import circular com duties
    from .duties import MIN_MEMBERS_FOR_FEEDBACK, can_give_feedback

    apt = me.apartment
    anonymous = apt.feedback_anonymous
    members = active_count(db, apt.id)
    if anonymous and members < MIN_MEMBERS_FOR_FEEDBACK:
        raise bad_request(
            f"Apontamentos anônimos só existem com {MIN_MEMBERS_FOR_FEEDBACK} moradores ou mais: "
            "com menos, daria para saber quem escreveu."
        )
    rule = get_rule(db, apt.id, data.rule_id)
    duty = get_duty(db, rule, data.date)
    if duty is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Não há limpeza dessa regra nessa data.")
    if not can_give_feedback(duty, me, apartment_today(apt), members, anonymous):
        raise bad_request("Dá para apontar algo só sobre limpezas de outras pessoas, da última semana.")
    if data.item_id is not None:
        item = db.get(ChecklistItem, data.item_id)
        if item is None or item.template_id not in rule.template_ids:
            raise bad_request("Item inválido.")
    # Limite contra enxurrada de apontamentos. Fica só em memória (nunca no banco
    # nem em log) e some sozinho: não serve para descobrir quem escreveu depois.
    s = get_settings()
    if not limiter.hit(f"feedback:{me.id}", s.feedback_per_day, 24 * 3600):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Você já fez muitos apontamentos hoje.")
    # Anônimo: em lote, no horário do apartamento. Com nome: na hora.
    publish_at = next_publish_time(apt) if anonymous else clock.utcnow_naive()
    db.add(
        Feedback(
            apartment_id=apt.id,
            rule_id=rule.id,
            date=data.date,
            item_id=data.item_id,
            about_id=duty.membership_id,
            author_id=None if anonymous else me.id,
            text=data.text,
            publish_at=publish_at,
        )
    )
    db.commit()
    return FeedbackCreated(
        publish_at=publish_at,
        message=(
            f"Recebido. Ele aparece para todos junto com os outros apontamentos, às {apt.feedback_publish_hour}h."
            if anonymous
            else "Publicado, com o seu nome."
        ),
    )


@router.get("", response_model=list[FeedbackOut])
def list_feedback(me: Membership = Depends(current_membership), db: Session = Depends(get_db)):
    now = clock.utcnow_naive()
    stmt = select(Feedback).where(
        Feedback.apartment_id == me.apartment_id,
        Feedback.publish_at <= now,
        Feedback.publish_at >= now - timedelta(days=60),
    )
    if me.role != Role.admin:
        stmt = stmt.where(Feedback.hidden.is_(False))
    # Ordena por publicação e depois pelo UUID aleatório: dentro do lote, a ordem não diz nada
    stmt = stmt.order_by(Feedback.publish_at.desc(), Feedback.id)
    names = member_names(db, me.apartment_id)
    return [feedback_out(db, f, names) for f in db.scalars(stmt)]


def _get_published(db: Session, me: Membership, feedback_id) -> Feedback:
    f = db.get(Feedback, feedback_id)
    if f is None or f.apartment_id != me.apartment_id or f.publish_at > clock.utcnow_naive():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Apontamento não encontrado.")
    return f


@router.post("/{feedback_id}/reply", response_model=FeedbackOut)
def reply(
    feedback_id: str,
    data: ReplyIn,
    me: Membership = Depends(current_membership),
    db: Session = Depends(get_db),
):
    """Quem foi apontado pode responder (explicar ou contestar)."""
    import uuid

    try:
        fid = uuid.UUID(feedback_id)
    except ValueError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Apontamento não encontrado.") from e
    f = _get_published(db, me, fid)
    if not is_about(db, f, me.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Só quem estava na vez pode responder.")
    f.reply = data.text
    f.replied_at = clock.utcnow_naive()
    db.commit()
    return feedback_out(db, f, member_names(db, me.apartment_id))


@router.post("/{feedback_id}/hide", response_model=FeedbackOut)
def hide(
    feedback_id: str,
    data: HideIn,
    me: Membership = Depends(admin_membership),
    db: Session = Depends(get_db),
):
    """Moderação: o admin pode esconder apontamentos ofensivos."""
    import uuid

    try:
        fid = uuid.UUID(feedback_id)
    except ValueError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Apontamento não encontrado.") from e
    f = _get_published(db, me, fid)
    f.hidden = data.hidden
    db.commit()
    return feedback_out(db, f, member_names(db, me.apartment_id))
