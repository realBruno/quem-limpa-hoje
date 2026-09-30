from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import admin_membership, apartment_today, current_membership, current_user
from ..models import Apartment, Membership, Role, SwapKind, SwapRequest, SwapStatus, User
from ..presets import apply_preset
from ..ratelimit import limiter
from ..schemas import (
    ApartmentCreate,
    ApartmentOut,
    ApartmentSummary,
    ApartmentUpdate,
    JoinIn,
    MemberOut,
    RoleIn,
)
from ..security import generate_invite_code, normalize_invite_code
from ..services import add_member_to_rules, remove_member
from ..views import bad_request

router = APIRouter(prefix="/api/apartments", tags=["apartamentos"])


def _unique_code(db: Session) -> str:
    while True:
        code = generate_invite_code()
        if not db.scalar(select(Apartment.id).where(Apartment.invite_code == code)):
            return code


def _members(db: Session, apartment_id: int) -> list[MemberOut]:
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
    return [
        MemberOut(
            id=m.id,
            user_id=m.user_id,
            name=name,
            role=m.role,
            covered_for_others=sum(1 for _, by in covers if by == m.id),
            was_covered=sum(1 for req, _ in covers if req == m.id),
        )
        for m, name in rows
    ]


def _apartment_out(db: Session, apt: Apartment, me: Membership) -> ApartmentOut:
    members = _members(db, apt.id)
    return ApartmentOut(
        id=apt.id,
        name=apt.name,
        timezone=apt.timezone,
        feedback_publish_hour=apt.feedback_publish_hour,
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
    return [ApartmentSummary(id=a.id, name=a.name, role=role, members=n) for a, role, n in rows]


@router.post("", response_model=ApartmentOut, status_code=status.HTTP_201_CREATED)
def create_apartment(
    data: ApartmentCreate, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    apt = Apartment(name=data.name, timezone=data.timezone, invite_code=_unique_code(db))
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
    return ApartmentSummary(id=apt.id, name=apt.name, role=m.role, members=n)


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
    me.apartment.invite_code = _unique_code(db)
    db.commit()
    return _apartment_out(db, me.apartment, me)


def _admins(db: Session, apartment_id: int) -> int:
    return db.scalar(
        select(func.count()).where(
            Membership.apartment_id == apartment_id,
            Membership.active.is_(True),
            Membership.role == Role.admin,
        )
    )


def _active_count(db: Session, apartment_id: int) -> int:
    return db.scalar(
        select(func.count()).where(
            Membership.apartment_id == apartment_id, Membership.active.is_(True)
        )
    )


@router.post("/{apartment_id}/leave", status_code=status.HTTP_204_NO_CONTENT)
def leave(me: Membership = Depends(current_membership), db: Session = Depends(get_db)):
    if me.role == Role.admin and _admins(db, me.apartment_id) == 1 and _active_count(db, me.apartment_id) > 1:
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
    remove_member(db, target, apartment_today(me.apartment))
    # Quem foi removido conhece o código: sem trocar, entraria de novo na hora
    me.apartment.invite_code = _unique_code(db)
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
    if target.role == Role.admin and data.role == Role.member and _admins(db, me.apartment_id) == 1:
        raise bad_request("O apartamento precisa de pelo menos um admin.")
    target.role = data.role
    db.commit()
    return _apartment_out(db, me.apartment, me)
