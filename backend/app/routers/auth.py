from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import current_user
from ..models import User
from ..ratelimit import limiter
from ..schemas import LoginIn, RegisterIn, UserOut
from ..security import DUMMY_HASH, create_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_session(response: Response, user_id: int) -> None:
    s = get_settings()
    response.set_cookie(
        s.cookie_name,
        create_token(user_id),
        max_age=s.token_ttl_hours * 3600,
        httponly=True,  # JavaScript não lê o token (protege contra XSS)
        samesite="lax",  # não vai em POSTs de outros sites (protege contra CSRF)
        secure=s.cookie_secure,
        path="/",
    )


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(data: RegisterIn, response: Response, db: Session = Depends(get_db)):
    email = data.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Já existe uma conta com esse e-mail.")
    user = User(name=data.name, email=email, password_hash=hash_password(data.password))
    db.add(user)
    db.commit()
    _set_session(response, user.id)
    return user


@router.post("/login", response_model=UserOut)
def login(data: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    s = get_settings()
    email = data.email.lower()
    ip = request.client.host if request.client else "?"
    n, window = s.login_attempts_per_window, s.rate_window_seconds
    # Por e-mail+IP (limite apertado) e só por e-mail (bem mais folgado): assim
    # alguém errando a senha de outra pessoa não bloqueia o login dela
    allowed = (
        limiter.hit(f"login:{email}:{ip}", n, window)
        and limiter.hit(f"login-ip:{ip}", n * 5, window)
        and limiter.hit(f"login:{email}", n * 10, window)
    )
    if not allowed:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Muitas tentativas. Espere alguns minutos.")
    user = db.scalar(select(User).where(User.email == email))
    # Sempre roda o bcrypt, para o tempo de resposta não revelar se o e-mail existe
    ok = verify_password(data.password, user.password_hash if user else DUMMY_HASH)
    if not user or not ok:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou senha incorretos.")
    limiter.reset(f"login:{email}:{ip}")
    _set_session(response, user.id)
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response):
    response.delete_cookie(get_settings().cookie_name, path="/")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user
