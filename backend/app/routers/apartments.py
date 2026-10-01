from fastapi import APIRouter, Depends, HTTPException, status
from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import admin_membership, apartment_today, current_membership, current_user
from ..models import Absence, Apartment, DutyOverride, Membership, Role, SwapKind, SwapRequest, SwapStatus, User
from ..presets import apply_preset
from ..ratelimit import limiter
from ..schemas import (
    AbsenceIn,
    AbsenceOut,
    ApartmentCreate,
    ApartmentOut,
    ApartmentSummary,
    ApartmentUpdate,
    JoinIn,
    MemberOut,
    RoleIn,
)
from ..security import normalize_invite_code
from ..services import add_member_to_rules, remove_member, unique_invite_code
from ..views import active_count, admin_count, bad_request

router = APIRouter(prefix="/api/apartments", tags=["apartamentos"])


def _members(db: Session, apartment_id: int, today) -> list[MemberOut]:
    covers = db.execute(
        select(SwapRequest.requester_id, SwapRequest.resolved_by_id).where(
            SwapRequest.apartment_id == apartment_id,
            SwapRequest.kind == SwapKind.cover,
            SwapRequest.status == SwapStatus.accepted,
        )
    ).all()
    rows = db.execute(
        select(Membership, User.name)
        .join(User, User.id == Membership.user_id)
        .where(Membership.apartment_id == apartment_id, Membership.active.is_(True))
        .order_by(Membership.joined_at)
    ).all()
    absences: dict[int, list[AbsenceOut]] = {}
    for ab in db.scalars(
        select(Absence)
        .join(Membership, Membership.id == Absence.membership_id)
        .where(
            Membership.apartment_id == apartment_id,
            or_(Absence.end_date.is_(None), Absence.end_date >= today),
        )
        .order_by(Absence.start_date)
    ):
        absences.setdefault(ab.membership_id, []).append(AbsenceOut(id=ab.id, start=ab.start_date, end=ab.end_date))
    return [
        MemberOut(
            id=m.id,
            name=name,
            absences=absences.get(m.id, []),
            role=m.role,
            covered_for_others=sum(1 for _, by in covers if by == m.id),
            was_covered=sum(1 for req, _ in covers if req == m.id),
        )
        for m, name in rows
    ]


def _apartment_out(db: Session, apt: Apartment, me: Membership) -> ApartmentOut:
    members = _members(db, apt.id, apartment_today(apt))
    return ApartmentOut(
        id=apt.public_id,
        name=apt.name,
        timezone=apt.timezone,
        feedback_publish_hour=apt.feedback_publish_hour,
        feedback_anonymous=apt.feedback_anonymous,
        invite_code=apt.invite_code if me.role == Role.admin else None,
        me=next(m for m in members if m.id == me.id),
        members=members,
        today=apartment_today(apt),
    )


@router.get("", response_model=list[ApartmentSummary])
def list_apartments(user: User = Depends(current_user), db: Session = Depends(get_db)):
    counts = (
        select(Membership.apartment_id, func.count().label("n"))
        .where(Membership.active.is_(True))
        .group_by(Membership.apartment_id)
        .subquery()
    )
    rows = db.execute(
        select(Apartment, Membership.role, counts.c.n)
        .join(Membership, Membership.apartment_id == Apartment.id)
        .join(counts, counts.c.apartment_id == Apartment.id)
        .where(Membership.user_id == user.id, Membership.active.is_(True))
        .order_by(Apartment.name)
    ).all()
    return [ApartmentSummary(id=a.public_id, name=a.name, role=role, members=n) for a, role, n in rows]


@router.post("", response_model=ApartmentOut, status_code=status.HTTP_201_CREATED)
def create_apartment(
    data: ApartmentCreate, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    apt = Apartment(
        name=data.name,
        timezone=data.timezone,
        feedback_anonymous=data.feedback_anonymous,
        invite_code=unique_invite_code(db),
    )
    db.add(apt)
    db.flush()
    me = Membership(user_id=user.id, apartment_id=apt.id, role=Role.admin)
    db.add(me)
    db.flush()
    apply_preset(db, data.preset, apt.id, me, apartment_today(apt))
    db.commit()
    return _apartment_out(db, apt, me)


@router.post("/join", response_model=ApartmentSummary)
def join_apartment(data: JoinIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = get_settings()
    # Limita tentativas por usuário: impede adivinhar códigos por força bruta
    if not limiter.hit(f"join:{user.id}", s.join_attempts_per_window, s.rate_window_seconds):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Muitas tentativas. Espere alguns minutos.")
    apt = db.scalar(select(Apartment).where(Apartment.invite_code == normalize_invite_code(data.code)))
    if apt is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Código inválido.")
    m = db.scalar(
        select(Membership).where(Membership.apartment_id == apt.id, Membership.user_id == user.id)
    )
    if m is not None and m.active:
        raise HTTPException(status.HTTP_409_CONFLICT, "Você já está nesse apartamento.")
    if m is None:
        m = Membership(user_id=user.id, apartment_id=apt.id, role=Role.member)
        db.add(m)
    else:
        m.active = True
        m.role = Role.member
    db.flush()
    add_member_to_rules(db, m, apartment_today(apt))
    try:
        db.commit()
    except IntegrityError as e:  # duas requisições simultâneas
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Você já está nesse apartamento.") from e
    limiter.reset(f"join:{user.id}")
    n = db.scalar(
        select(func.count()).where(Membership.apartment_id == apt.id, Membership.active.is_(True))
    )
    return ApartmentSummary(id=apt.public_id, name=apt.name, role=m.role, members=n)


@router.get("/{apartment_id}", response_model=ApartmentOut)
def get_apartment(me: Membership = Depends(current_membership), db: Session = Depends(get_db)):
    return _apartment_out(db, me.apartment, me)


@router.patch("/{apartment_id}", response_model=ApartmentOut)
def update_apartment(
    data: ApartmentUpdate, me: Membership = Depends(admin_membership), db: Session = Depends(get_db)
):
    apt = me.apartment
    for field, value in data.model_dump(exclude_none=True).items():
        setattr(apt, field, value)
    db.commit()
    return _apartment_out(db, apt, me)


@router.post("/{apartment_id}/invite-code", response_model=ApartmentOut)
def regenerate_code(me: Membership = Depends(admin_membership), db: Session = Depends(get_db)):
    """Gera um código novo; o antigo deixa de funcionar."""
    me.apartment.invite_code = unique_invite_code(db)
    db.commit()
    return _apartment_out(db, me.apartment, me)


@router.post("/{apartment_id}/leave", status_code=status.HTTP_204_NO_CONTENT)
def leave(me: Membership = Depends(current_membership), db: Session = Depends(get_db)):
    if me.role == Role.admin and admin_count(db, me.apartment_id) == 1 and active_count(db, me.apartment_id) > 1:
        raise bad_request("Promova outra pessoa a admin antes de sair.")
    remove_member(db, me, apartment_today(me.apartment))
    db.commit()


@router.delete("/{apartment_id}/members/{membership_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove(membership_id: int, me: Membership = Depends(admin_membership), db: Session = Depends(get_db)):
    target = db.get(Membership, membership_id)
    if target is None or target.apartment_id != me.apartment_id or not target.active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Membro não encontrado.")
    if target.id == me.id:
        raise bad_request("Para sair, use a opção de sair do apartamento.")
    remove_member(db, target, apartment_today(me.apartment))  # troca o código de convite
    db.commit()


@router.put("/{apartment_id}/members/{membership_id}/role", response_model=ApartmentOut)
def set_role(
    membership_id: int,
    data: RoleIn,
    me: Membership = Depends(admin_membership),
    db: Session = Depends(get_db),
):
    target = db.get(Membership, membership_id)
    if target is None or target.apartment_id != me.apartment_id or not target.active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Membro não encontrado.")
    if target.role == Role.admin and data.role == Role.member and admin_count(db, me.apartment_id) == 1:
        raise bad_request("O apartamento precisa de pelo menos um admin.")
    target.role = data.role
    db.commit()
    return _apartment_out(db, me.apartment, me)


def _absence_target(db: Session, me: Membership, membership_id: int) -> Membership:
    target = db.get(Membership, membership_id)
    if target is None or target.apartment_id != me.apartment_id or not target.active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Membro não encontrado.")
    if target.id != me.id and me.role != Role.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Só o próprio morador ou quem administra pode fazer isso.")
    return target


@router.post("/{apartment_id}/members/{membership_id}/absences", response_model=ApartmentOut)
def add_absence(
    membership_id: int,
    data: AbsenceIn,
    me: Membership = Depends(current_membership),
    db: Session = Depends(get_db),
):
    """Suspende os dias de limpeza de alguém por um período (viagem, férias)."""
    today = apartment_today(me.apartment)
    target = _absence_target(db, me, membership_id)
    if data.start < today:
        raise bad_request("A ausência começa de hoje em diante: o passado da escala não muda.")
    if data.end is not None and data.end < data.start:
        raise bad_request("A volta precisa ser depois da saída.")
    for other in db.scalars(select(Absence).where(Absence.membership_id == target.id)):
        if (other.end_date is None or other.end_date >= data.start) and (
            data.end is None or other.start_date <= data.end
        ):
            raise bad_request("Já existe uma ausência nesse período.")
    db.add(Absence(membership_id=target.id, start_date=data.start, end_date=data.end))

    # Compromissos que a pessoa tinha no período (dias assumidos por troca,
    # mudanças de dia, pedidos pendentes) deixam de valer
    in_period = [DutyOverride.date >= data.start]
    if data.end is not None:
        in_period.append(DutyOverride.date <= data.end)
    for ov in db.scalars(select(DutyOverride).where(DutyOverride.membership_id == target.id, *in_period)):
        db.delete(ov)
    swaps_in_period = [SwapRequest.date >= data.start]
    if data.end is not None:
        swaps_in_period.append(SwapRequest.date <= data.end)
    for s in db.scalars(
        select(SwapRequest).where(
            SwapRequest.apartment_id == me.apartment_id,
            SwapRequest.status == SwapStatus.pending,
            or_(SwapRequest.requester_id == target.id, SwapRequest.target_id == target.id),
            *swaps_in_period,
        )
    ):
        s.status = SwapStatus.cancelled
    db.commit()
    return _apartment_out(db, me.apartment, me)


@router.delete("/{apartment_id}/members/{membership_id}/absences/{absence_id}", response_model=ApartmentOut)
def end_absence(
    membership_id: int,
    absence_id: int,
    me: Membership = Depends(current_membership),
    db: Session = Depends(get_db),
):
    """Cancela uma ausência futura, ou encerra a atual (a pessoa voltou hoje)."""
    today = apartment_today(me.apartment)
    target = _absence_target(db, me, membership_id)
    ab = db.get(Absence, absence_id)
    if ab is None or ab.membership_id != target.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ausência não encontrada.")
    if ab.end_date is not None and ab.end_date < today:
        raise bad_request("Essa ausência já terminou.")
    if ab.start_date >= today:
        db.delete(ab)
    else:
        ab.end_date = today - timedelta(days=1)  # o que passou fica como foi
    db.commit()
    return _apartment_out(db, me.apartment, me)
