from datetime import date

from fastapi import Depends, HTTPException, Path, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import clock
from .config import get_settings
from .db import get_db
from .models import Apartment, Membership, Role, User
from .security import decode_token


def optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    """Quem está logado, ou None (para rotas que funcionam com e sem login)."""
    token = request.cookies.get(get_settings().cookie_name)
    claims = decode_token(token) if token else None
    user = db.get(User, claims[0]) if claims else None
    if user is None or user.session_version != claims[1]:
        return None
    return user


def current_user(user: User | None = Depends(optional_user)) -> User:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Faça login para continuar.")
    return user


def current_membership(
    apartment_id: str = Path(..., max_length=32),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Membership:
    """Garante que o usuário é membro ativo do apartamento da URL.

    Responde 404 (e não 403) para não revelar se um apartamento existe.
    """
    m = db.scalar(
        select(Membership)
        .join(Apartment, Apartment.id == Membership.apartment_id)
        .where(
            Apartment.public_id == apartment_id,
            Membership.user_id == user.id,
            Membership.active.is_(True),
        )
    )
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Apartamento não encontrado.")
    return m


def admin_membership(m: Membership = Depends(current_membership)) -> Membership:
    if m.role != Role.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Só quem administra o apartamento pode fazer isso.")
    return m


def apartment_today(apartment: Apartment) -> date:
    return clock.today_in(apartment.timezone)
