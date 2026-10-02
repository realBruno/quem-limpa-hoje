from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import clock
from ..db import get_db
from ..deps import admin_membership, apartment_today, current_membership
from ..models import (
    ChecklistItem,
    Role,
    DutyCheck,
    DutyOverride,
    Feedback,
    JoinRequest,
    JoinStatus,
    Membership,
    ScheduleRule,
    SwapRequest,
    SwapStatus,
    TaskLog,
    utcnow,
)
from ..scheduling import Duty, compute_schedule, get_duty, move_options, rule_items
from ..schemas import (
    CheckIn,
    DutyDetailOut,
    DutyItemOut,
    DutyOut,
    MoveIn,
    OverrideIn,
    ScoreboardOut,
    ScoreOut,
    TodayOut,
)
from ..views import active_count, active_member, bad_request, duty_out, get_rule, member_names
from .feedback import feedback_out, is_about

router = APIRouter(prefix="/api/apartments/{apartment_id}", tags=["escala"])

MAX_RANGE_DAYS = 62
CHECK_GRACE_DAYS = 2  # pode marcar itens até 2 dias depois do fim
FEEDBACK_WINDOW_DAYS = 7  # pode apontar algo até 7 dias depois
# Com 2 moradores, quem é apontado sabe quem escreveu: o anonimato não existe
MIN_MEMBERS_FOR_FEEDBACK = 3


def can_check(duty: Duty, me: Membership, today: date) -> bool:
    return (
        me.id in duty.people  # em dupla, qualquer uma das pessoas marca
        and not duty.cancelled
        and duty.date <= today <= duty.end_date + timedelta(days=CHECK_GRACE_DAYS)
    )


def can_give_feedback(duty: Duty, me: Membership, today: date, members: int, anonymous: bool = True) -> bool:
    return (
        (members >= MIN_MEMBERS_FOR_FEEDBACK or not anonymous)
        and duty.membership_id is not None
        and me.id not in duty.people
        and not duty.cancelled
        and duty.date <= today <= duty.end_date + timedelta(days=FEEDBACK_WINDOW_DAYS)
    )


def can_move(duty: Duty, me: Membership, today: date) -> bool:
    """Quem está na vez (ou o admin) muda o dia, antes de começar a limpeza."""
    origin = duty.moved_from or duty.date
    return (
        (me.id in duty.people or me.role == Role.admin)
        and not duty.cancelled
        and not (duty.moved_from and duty.reassigned)  # já trocado/coberto no dia novo
        and duty.checked == 0
        and min(origin, duty.date) >= today
    )


def _options_with_undo(db: Session, duty: Duty, me: Membership, today: date) -> list[date]:
    """Dias para onde dá para mudar; num dia já mudado, inclui voltar para a data original."""
    if not can_move(duty, me, today):
        return []
    options = move_options(db, duty, today)
    if duty.moved_from is not None:
        options = sorted([*options, duty.moved_from])
    return options


def ensure_not_past(duty: Duty, today: date) -> None:
    """O ajuste do admin vale de hoje em diante: o passado (quem limpou, a quem se
    referem os apontamentos) não muda."""
    if duty.end_date < today:
        raise bad_request("Esse dia já passou. Dá para ajustar só de hoje em diante.")


def load_duty(db: Session, me: Membership, rule_id: int, d: date) -> Duty:
    rule = get_rule(db, me.apartment_id, rule_id)
    duty = get_duty(db, rule, d)
    if duty is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Não há limpeza dessa regra nessa data.")
    return duty


@router.get("/schedule", response_model=list[DutyOut])
def schedule(
    start: date | None = Query(None),
    end: date | None = Query(None),
    me: Membership = Depends(current_membership),
    db: Session = Depends(get_db),
):
    today = apartment_today(me.apartment)
    start = start or today
    end = end or start + timedelta(days=27)
    if end < start or (end - start).days > MAX_RANGE_DAYS:
        raise bad_request(f"Intervalo inválido (máximo de {MAX_RANGE_DAYS} dias).")
    names = member_names(db, me.apartment_id)
    return [duty_out(d, names, me) for d in compute_schedule(db, me.apartment_id, start, end)]


@router.get("/today", response_model=TodayOut)
def today_view(me: Membership = Depends(current_membership), db: Session = Depends(get_db)):
    apt = me.apartment
    today = apartment_today(apt)
    names = member_names(db, apt.id)
    # Olha 6 dias para trás para pegar ocorrências de vários dias (fim de semana) em andamento
    window = compute_schedule(db, apt.id, today - timedelta(days=6), today + timedelta(days=45))
    current = [d for d in window if d.date <= today <= d.end_date]
    week_end = today + timedelta(days=6)
    week = [d for d in window if today <= d.date <= week_end]
    my_next = next(
        (d for d in window if me.id in d.people and not d.cancelled and d.end_date >= today),
        None,
    )
    pending = len(
        db.scalars(
            select(SwapRequest.id).where(
                SwapRequest.apartment_id == apt.id,
                SwapRequest.status == SwapStatus.pending,
                SwapRequest.requester_id != me.id,
                (SwapRequest.target_id == me.id) | (SwapRequest.target_id.is_(None)),
                SwapRequest.date >= today,
            )
        ).all()
    )
    # Apontamentos publicados sobre dias meus, sem resposta, na última semana
    fb = db.scalars(
        select(Feedback).where(
            Feedback.apartment_id == apt.id,
            Feedback.publish_at <= clock.utcnow_naive(),
            Feedback.publish_at >= clock.utcnow_naive() - timedelta(days=7),
            Feedback.hidden.is_(False),
            Feedback.reply.is_(None),
        )
    ).all()
    new_feedback = sum(1 for f in fb if is_about(db, f, me.id))
    join_requests = 0
    if me.role == Role.admin:
        join_requests = db.scalar(
            select(func.count()).where(
                JoinRequest.apartment_id == apt.id, JoinRequest.status == JoinStatus.pending
            )
        )
    return TodayOut(
        today=today,
        duties=[duty_out(d, names, me) for d in current],
        my_next=duty_out(my_next, names, me) if my_next else None,
        week=[duty_out(d, names, me) for d in week],
        pending_swaps_for_me=pending,
        new_feedback=new_feedback,
        pending_join_requests=join_requests,
    )


SCOREBOARD_DAYS = 30


@router.get("/scoreboard", response_model=ScoreboardOut)
def scoreboard(me: Membership = Depends(current_membership), db: Session = Depends(get_db)):
    """Placar dos últimos 30 dias: pontos (peso das tarefas) das limpezas concluídas.

    Concluída = checklist todo marcado (ou tarefa sem itens). Só conta o que já
    terminou; quem está fora não é escalado, então não perde pontos. Tarefas sem
    dia marcado contam cada "eu fiz" dos últimos 30 dias.
    """
    today = apartment_today(me.apartment)
    names = member_names(db, me.apartment_id)
    active = {
        m.id for m in db.scalars(
            select(Membership).where(Membership.apartment_id == me.apartment_id, Membership.active.is_(True))
        )
    }
    scores = {mid: ScoreOut(membership_id=mid, name=names.get(mid, "?"), points=0, done=0, missed=0) for mid in active}
    start = today - timedelta(days=SCOREBOARD_DAYS)
    for d in compute_schedule(db, me.apartment_id, start, today - timedelta(days=1)):
        if d.cancelled or d.end_date >= today:
            continue
        for mid in d.people:  # em dupla, as duas pessoas pontuam
            if mid not in scores:
                continue
            s = scores[mid]
            if d.total == 0 or d.checked >= d.total:
                s.done += 1
                s.points += d.rule.weight or 1
            else:
                s.missed += 1
    # Tarefas sem dia marcado: cada "eu fiz" conta como uma limpeza feita
    logs = db.execute(
        select(TaskLog.membership_id, ScheduleRule.weight)
        .join(ScheduleRule, ScheduleRule.id == TaskLog.rule_id)
        .where(ScheduleRule.apartment_id == me.apartment_id, TaskLog.done_at >= utcnow() - timedelta(days=SCOREBOARD_DAYS))
    )
    for mid, weight in logs:
        if mid in scores:
            scores[mid].done += 1
            scores[mid].points += weight or 1
    ordered = sorted(scores.values(), key=lambda s: (-s.points, s.name))
    return ScoreboardOut(days=SCOREBOARD_DAYS, scores=ordered)


@router.get("/duties/{rule_id}/{day}", response_model=DutyDetailOut)
def duty_detail(
    rule_id: int, day: date, me: Membership = Depends(current_membership), db: Session = Depends(get_db)
):
    today = apartment_today(me.apartment)
    duty = load_duty(db, me, rule_id, day)
    names = member_names(db, me.apartment_id)
    checks = {
        c.item_id: c
        for c in db.scalars(select(DutyCheck).where(DutyCheck.rule_id == rule_id, DutyCheck.date == day))
    }
    items = [
        DutyItemOut(
            id=i.id,
            template_id=t.id,
            template_name=t.name,
            text=i.text,
            checked=i.id in checks,
            checked_by=names.get(checks[i.id].membership_id) if i.id in checks else None,
        )
        for t, i in rule_items(db, duty.rule)
    ]
    fbs = db.scalars(
        select(Feedback).where(
            Feedback.rule_id == rule_id,
            Feedback.date == day,
            Feedback.publish_at <= clock.utcnow_naive(),
            Feedback.hidden.is_(False),
        )
    ).all()
    return DutyDetailOut(
        duty=duty_out(duty, names, me),
        items=items,
        can_check=can_check(duty, me, today),
        can_give_feedback=can_give_feedback(
            duty, me, today, active_count(db, me.apartment_id), me.apartment.feedback_anonymous
        ),
        feedback=[feedback_out(db, f, names) for f in fbs],
        move_options=_options_with_undo(db, duty, me, today),
    )


@router.put("/duties/{rule_id}/{day}/items/{item_id}", response_model=DutyDetailOut)
def check_item(
    rule_id: int,
    day: date,
    item_id: int,
    data: CheckIn,
    me: Membership = Depends(current_membership),
    db: Session = Depends(get_db),
):
    today = apartment_today(me.apartment)
    duty = load_duty(db, me, rule_id, day)
    if not can_check(duty, me, today):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Só quem está na vez pode marcar os itens, no dia da limpeza.")
    item = db.get(ChecklistItem, item_id)
    if item is None or item.template_id not in duty.rule.template_ids or not item.active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Item não encontrado.")
    existing = db.scalar(
        select(DutyCheck).where(DutyCheck.rule_id == rule_id, DutyCheck.date == day, DutyCheck.item_id == item_id)
    )
    if data.checked and existing is None:
        db.add(DutyCheck(rule_id=rule_id, date=day, item_id=item_id, membership_id=me.id))
    elif not data.checked and existing is not None:
        db.delete(existing)
    db.commit()
    return duty_detail(rule_id, day, me, db)


@router.put("/duties/{rule_id}/{day}/override", response_model=DutyOut)
def set_override(
    rule_id: int,
    day: date,
    data: OverrideIn,
    me: Membership = Depends(admin_membership),
    db: Session = Depends(get_db),
):
    """Ajuste manual do admin: passar o dia para outra pessoa ou cancelar (ex.: feriado)."""
    duty = load_duty(db, me, rule_id, day)
    ensure_not_past(duty, apartment_today(me.apartment))
    if duty.moved_to is not None or duty.moved_from is not None:
        raise bad_request("Esse dia foi mudado de data. Desfaça a mudança antes de ajustar.")
    if data.membership_id is not None:
        active_member(db, me.apartment_id, data.membership_id)
    ov = db.scalar(select(DutyOverride).where(DutyOverride.rule_id == rule_id, DutyOverride.date == day))
    if ov is None:
        ov = DutyOverride(rule_id=rule_id, date=day)
        db.add(ov)
    ov.membership_id = data.membership_id
    ov.cancelled = data.cancelled
    ov.note = data.note
    ov.swap_id = None
    db.commit()
    duty = get_duty(db, duty.rule, day)
    return duty_out(duty, member_names(db, me.apartment_id), me)


@router.delete("/duties/{rule_id}/{day}/override", response_model=DutyOut)
def clear_override(
    rule_id: int, day: date, me: Membership = Depends(admin_membership), db: Session = Depends(get_db)
):
    duty = load_duty(db, me, rule_id, day)
    ensure_not_past(duty, apartment_today(me.apartment))
    ov = db.scalar(select(DutyOverride).where(DutyOverride.rule_id == rule_id, DutyOverride.date == day))
    if ov is not None:
        db.delete(ov)
        db.commit()
    duty = get_duty(db, duty.rule, day)
    return duty_out(duty, member_names(db, me.apartment_id), me)


@router.put("/duties/{rule_id}/{day}/move", response_model=DutyOut)
def move_duty(
    rule_id: int,
    day: date,
    data: MoveIn,
    me: Membership = Depends(current_membership),
    db: Session = Depends(get_db),
):
    """Muda a limpeza para outro dia livre da mesma semana, só naquela semana.

    Funciona também a partir do dia já mudado (muda de novo). Escolher a data
    original desfaz a mudança.
    """
    today = apartment_today(me.apartment)
    duty = load_duty(db, me, rule_id, day)
    if not can_move(duty, me, today):
        raise bad_request("Só dá para mudar um dia seu, de hoje em diante, antes de marcar algum item.")
    origin = duty.moved_from or duty.date
    ov = db.scalar(select(DutyOverride).where(DutyOverride.rule_id == rule_id, DutyOverride.date == origin))

    if data.to == origin:  # desfazer
        if ov is not None:
            ov.moved_to = None
            if ov.membership_id in (None, duty.original_membership_id) and not ov.cancelled and not ov.note:
                db.delete(ov)
    else:
        if data.to not in move_options(db, duty, today):
            raise bad_request("Escolha um dia livre desta mesma semana, de hoje em diante.")
        if ov is None:
            ov = DutyOverride(rule_id=rule_id, date=origin)
            db.add(ov)
        ov.membership_id = duty.membership_id
        ov.moved_to = data.to
    # Pedidos de troca pendentes sobre o dia antigo deixam de fazer sentido
    for s in db.scalars(
        select(SwapRequest).where(
            SwapRequest.apartment_id == me.apartment_id,
            SwapRequest.status == SwapStatus.pending,
            SwapRequest.rule_id == rule_id,
            SwapRequest.date == duty.date,
        )
    ):
        s.status = SwapStatus.cancelled
    db.commit()
    moved = get_duty(db, duty.rule, data.to)
    return duty_out(moved, member_names(db, me.apartment_id), me)
