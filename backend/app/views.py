"""Conversões de modelos para respostas da API e buscas usadas em vários routers."""

from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Membership, Role, ScheduleRule, User
from .scheduling import Duty
from .schemas import DutyOut, PersonRef


def member_names(db: Session, apartment_id: int) -> dict[int, str]:
    """membership_id → nome, incluindo quem já saiu (para o histórico)."""
    rows = db.execute(
        select(Membership.id, User.name)
        .join(User, User.id == Membership.user_id)
        .where(Membership.apartment_id == apartment_id)
    )
    return {mid: name for mid, name in rows}


def person(names: dict[int, str], membership_id: int | None) -> PersonRef | None:
    if membership_id is None:
        return None
    return PersonRef(membership_id=membership_id, name=names.get(membership_id, "?"))


def duty_out(d: Duty, names: dict[int, str], me: Membership) -> DutyOut:
    return DutyOut(
        rule_id=d.rule.id,
        rule_name=d.rule.name,
        template_names=d.template_names,
        date=d.date,
        end_date=d.end_date,
        assignee=person(names, d.membership_id),
        partners=[person(names, p) for p in d.partners],
        original_assignee=person(names, d.original_membership_id),
        reassigned=d.reassigned,
        cancelled=d.cancelled,
        note=d.override_note,
        checked=d.checked,
        total=d.total,
        is_mine=me.id in d.people and not d.cancelled,
        is_partner=me.id in d.partners and not d.cancelled,
        moved_to=d.moved_to,
        moved_from=d.moved_from,
    )


def active_count(db: Session, apartment_id: int) -> int:
    return db.scalar(
        select(func.count()).where(Membership.apartment_id == apartment_id, Membership.active.is_(True))
    )


def admin_count(db: Session, apartment_id: int) -> int:
    return db.scalar(
        select(func.count()).where(
            Membership.apartment_id == apartment_id,
            Membership.active.is_(True),
            Membership.role == Role.admin,
        )
    )


def get_rule(db: Session, apartment_id: int, rule_id: int) -> ScheduleRule:
    rule = db.get(ScheduleRule, rule_id)
    if rule is None or rule.apartment_id != apartment_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Regra não encontrada.")
    return rule


def active_member(db: Session, apartment_id: int, membership_id: int) -> Membership:
    m = db.get(Membership, membership_id)
    if m is None or m.apartment_id != apartment_id or not m.active:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Membro inválido.")
    return m


def bad_request(msg: str) -> HTTPException:
    return HTTPException(status.HTTP_400_BAD_REQUEST, msg)


def fmt_date(d: date) -> str:
    return d.strftime("%d/%m")
