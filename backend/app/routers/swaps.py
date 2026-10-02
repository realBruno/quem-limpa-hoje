from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import clock
from ..db import get_db
from ..deps import apartment_today, current_membership
from ..models import DutyOverride, Membership, ScheduleRule, SwapKind, SwapRequest, SwapStatus
from ..scheduling import get_duty
from ..schemas import SwapIn, SwapOut
from ..views import active_member, bad_request, get_rule, member_names, person

router = APIRouter(prefix="/api/apartments/{apartment_id}/swaps", tags=["trocas"])


def _out(db: Session, s: SwapRequest, names: dict[int, str], me: Membership) -> SwapOut:
    rule = db.get(ScheduleRule, s.rule_id)
    counter = db.get(ScheduleRule, s.counter_rule_id) if s.counter_rule_id else None
    pending = s.status == SwapStatus.pending
    involved = me.id in (s.requester_id, s.target_id)
    return SwapOut(
        id=s.id,
        kind=s.kind,
        status=s.status,
        requester=person(names, s.requester_id),
        target=person(names, s.target_id),
        rule_name=rule.name,
        rule_id=s.rule_id,
        date=s.date,
        counter_rule_name=counter.name if counter else None,
        counter_rule_id=s.counter_rule_id,
        counter_date=s.counter_date,
        # A justificativa só aparece para os envolvidos (ou para todos, se o pedido é aberto)
        reason=s.reason if involved or s.target_id is None else None,
        created_at=s.created_at,
        resolved_by=person(names, s.resolved_by_id),
        can_accept=pending and s.requester_id != me.id and (s.target_id in (None, me.id)),
        can_cancel=pending and s.requester_id == me.id,
    )


def _set_assignee(db: Session, rule_id: int, day, membership_id: int, swap_id: int) -> None:
    ov = db.scalar(select(DutyOverride).where(DutyOverride.rule_id == rule_id, DutyOverride.date == day))
    if ov is None:
        ov = DutyOverride(rule_id=rule_id, date=day)
        db.add(ov)
    ov.membership_id = membership_id
    ov.cancelled = False
    ov.swap_id = swap_id


@router.get("", response_model=list[SwapOut])
def list_swaps(me: Membership = Depends(current_membership), db: Session = Depends(get_db)):
    today = apartment_today(me.apartment)
    swaps = db.scalars(
        select(SwapRequest)
        .where(
            SwapRequest.apartment_id == me.apartment_id,
            or_(
                SwapRequest.status == SwapStatus.pending,
                SwapRequest.date >= today - timedelta(days=60),
            ),
        )
        .order_by(SwapRequest.created_at.desc())
        .limit(100)
    )
    names = member_names(db, me.apartment_id)
    out = []
    for s in swaps:
        # Pedidos pendentes cuja data já passou deixam de fazer sentido
        if s.status == SwapStatus.pending and s.date < today:
            s.status = SwapStatus.cancelled
        out.append(_out(db, s, names, me))
    db.commit()
    return out


@router.post("", response_model=SwapOut, status_code=status.HTTP_201_CREATED)
def create_swap(data: SwapIn, me: Membership = Depends(current_membership), db: Session = Depends(get_db)):
    today = apartment_today(me.apartment)
    rule = get_rule(db, me.apartment_id, data.rule_id)
    duty = get_duty(db, rule, data.date)
    if duty is None or duty.cancelled:
        raise bad_request("Não há limpeza nessa data.")
    if me.id in duty.partners:
        raise bad_request("Em tarefas em dupla, quem pede a troca é a primeira pessoa da vez.")
    if duty.membership_id != me.id:
        raise bad_request("Você só pode pedir troca de um dia que é seu.")
    if data.date < today:
        raise bad_request("Esse dia já passou.")

    if data.target_id is not None:
        if data.target_id == me.id:
            raise bad_request("Escolha outra pessoa.")
        active_member(db, me.apartment_id, data.target_id)

    counter_rule_id = counter_date = None
    if data.kind == SwapKind.swap:
        if data.target_id is None or data.counter_rule_id is None or data.counter_date is None:
            raise bad_request("Para trocar, escolha a pessoa e o dia dela que você vai assumir.")
        counter_rule = get_rule(db, me.apartment_id, data.counter_rule_id)
        counter = get_duty(db, counter_rule, data.counter_date)
        if counter is None or counter.cancelled or counter.membership_id != data.target_id:
            raise bad_request("O dia escolhido não é dessa pessoa.")
        if data.counter_date < today:
            raise bad_request("O dia escolhido já passou.")
        counter_rule_id, counter_date = counter_rule.id, data.counter_date

    duplicate = db.scalar(
        select(SwapRequest.id).where(
            SwapRequest.rule_id == rule.id,
            SwapRequest.date == data.date,
            SwapRequest.requester_id == me.id,
            SwapRequest.status == SwapStatus.pending,
        )
    )
    if duplicate:
        raise bad_request("Você já tem um pedido pendente para esse dia.")

    swap = SwapRequest(
        apartment_id=me.apartment_id,
        kind=data.kind,
        requester_id=me.id,
        rule_id=rule.id,
        date=data.date,
        target_id=data.target_id,
        counter_rule_id=counter_rule_id,
        counter_date=counter_date,
        reason=data.reason or None,
    )
    db.add(swap)
    db.commit()
    return _out(db, swap, member_names(db, me.apartment_id), me)


def _get(db: Session, me: Membership, swap_id: int) -> SwapRequest:
    # FOR UPDATE: duas pessoas aceitando o mesmo pedido ao mesmo tempo não geram conflito
    s = db.scalar(select(SwapRequest).where(SwapRequest.id == swap_id).with_for_update())
    if s is None or s.apartment_id != me.apartment_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pedido não encontrado.")
    if s.status != SwapStatus.pending:
        raise bad_request("Esse pedido já foi resolvido.")
    return s


@router.post("/{swap_id}/accept", response_model=SwapOut)
def accept(swap_id: int, me: Membership = Depends(current_membership), db: Session = Depends(get_db)):
    today = apartment_today(me.apartment)
    s = _get(db, me, swap_id)
    if s.requester_id == me.id:
        raise bad_request("Você não pode aceitar o próprio pedido.")
    if s.target_id is not None and s.target_id != me.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Esse pedido é para outra pessoa.")
    if s.date < today or (s.counter_date is not None and s.counter_date < today):
        s.status = SwapStatus.cancelled
        db.commit()
        raise bad_request("A data desse pedido já passou.")

    # Revalida: a escala pode ter mudado desde o pedido
    duty = get_duty(db, db.get(ScheduleRule, s.rule_id), s.date)
    if duty is None or duty.cancelled or duty.membership_id != s.requester_id:
        s.status = SwapStatus.cancelled
        db.commit()
        raise bad_request("A escala mudou e esse pedido não vale mais.")
    if s.kind == SwapKind.swap:
        counter = get_duty(db, db.get(ScheduleRule, s.counter_rule_id), s.counter_date)
        if counter is None or counter.cancelled or counter.membership_id != me.id:
            s.status = SwapStatus.cancelled
            db.commit()
            raise bad_request("A escala mudou e esse pedido não vale mais.")

    _set_assignee(db, s.rule_id, s.date, me.id, s.id)
    if s.kind == SwapKind.swap:
        _set_assignee(db, s.counter_rule_id, s.counter_date, s.requester_id, s.id)

    s.status = SwapStatus.accepted
    s.resolved_by_id = me.id
    s.resolved_at = clock.utcnow_naive()

    # Outros pedidos pendentes sobre os mesmos dias deixam de valer
    days = [(s.rule_id, s.date)] + ([(s.counter_rule_id, s.counter_date)] if s.counter_rule_id else [])
    for other in db.scalars(
        select(SwapRequest).where(
            SwapRequest.apartment_id == s.apartment_id,
            SwapRequest.status == SwapStatus.pending,
            SwapRequest.id != s.id,
        )
    ):
        if (other.rule_id, other.date) in days or (other.counter_rule_id, other.counter_date) in days:
            other.status = SwapStatus.cancelled
    db.commit()
    return _out(db, s, member_names(db, me.apartment_id), me)


@router.post("/{swap_id}/decline", response_model=SwapOut)
def decline(swap_id: int, me: Membership = Depends(current_membership), db: Session = Depends(get_db)):
    s = _get(db, me, swap_id)
    if s.target_id != me.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Só a pessoa convidada pode recusar.")
    s.status = SwapStatus.declined
    s.resolved_by_id = me.id
    s.resolved_at = clock.utcnow_naive()
    db.commit()
    return _out(db, s, member_names(db, me.apartment_id), me)


@router.post("/{swap_id}/cancel", response_model=SwapOut)
def cancel(swap_id: int, me: Membership = Depends(current_membership), db: Session = Depends(get_db)):
    s = _get(db, me, swap_id)
    if s.requester_id != me.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Só quem pediu pode cancelar.")
    s.status = SwapStatus.cancelled
    s.resolved_at = clock.utcnow_naive()
    db.commit()
    return _out(db, s, member_names(db, me.apartment_id), me)
