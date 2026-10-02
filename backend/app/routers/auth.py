import secrets
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import captcha, clock, mailer
from ..config import get_settings
from ..db import get_db
from ..deps import apartment_today, current_user
from ..models import Membership, Role, User
from ..passwords import password_problem
from ..ratelimit import limiter
from ..services import remove_member
from ..schemas import (
    AccountDeleteIn,
    CaptchaConfig,
    ForgotIn,
    LoginIn,
    PasswordChangeIn,
    RegisterIn,
    ResetIn,
    UserOut,
    VerifyIn,
)
from ..security import (
    DUMMY_HASH,
    create_link_token,
    create_token,
    decode_link_token,
    hash_password,
    verify_password,
)
from ..views import active_count, admin_count

router = APIRouter(prefix="/api/auth", tags=["auth"])

RESET_TTL = timedelta(hours=1)
VERIFY_TTL = timedelta(days=2)


def _too_many() -> HTTPException:
    return HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Muitas tentativas. Espere alguns minutos.")


def _ensure_strong(password: str, name: str, email: str) -> None:
    problem = password_problem(password, name, email)
    if problem:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, problem)


def _send_verification(tasks: BackgroundTasks, user: User) -> None:
    token = create_link_token(user.id, "verify", VERIFY_TTL, email=user.email)
    link = f"{get_settings().app_url}/verificar-email?token={token}"
    tasks.add_task(
        mailer.send,
        user.email,
        "Confirme seu e-mail no Quem limpa hoje?",
        f"Oi, {user.name}!\n\nPara confirmar este e-mail, abra o link abaixo:\n\n{link}\n\n"
        "O link vale por 2 dias. Se não foi você que criou a conta, ignore esta mensagem.",
    )


def _set_session(response: Response, user: User) -> None:
    s = get_settings()
    response.set_cookie(
        s.cookie_name,
        create_token(user.id, user.session_version),
        max_age=s.token_ttl_hours * 3600,
        httponly=True,  # JavaScript não lê o token (protege contra XSS)
        samesite="lax",  # não vai em POSTs de outros sites (protege contra CSRF)
        secure=s.cookie_secure,
        path="/",
    )


@router.get("/captcha", response_model=CaptchaConfig)
def captcha_config():
    s = get_settings()
    return CaptchaConfig(site_key=s.turnstile_site_key if captcha.enabled() else None)


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(
    data: RegisterIn, request: Request, response: Response, tasks: BackgroundTasks, db: Session = Depends(get_db)
):
    captcha.require(data.captcha, request.client.host if request.client else None)
    email = data.email.lower()
    _ensure_strong(data.password, data.name, email)
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Já existe uma conta com esse e-mail.")
    user = User(name=data.name, email=email, password_hash=hash_password(data.password))
    db.add(user)
    db.commit()
    _send_verification(tasks, user)
    _set_session(response, user)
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
    # Depois de algumas senhas erradas (no e-mail ou no IP), pede captcha ANTES de
    # conferir a senha: sem resolver, não dá para continuar testando senhas
    fails = max(limiter.count(f"login-fail:{email}", window), limiter.count(f"login-fail-ip:{ip}", window))
    if fails >= captcha.LOGIN_FAILURES_BEFORE_CAPTCHA:
        captcha.require(data.captcha, ip)
    user = db.scalar(select(User).where(User.email == email))
    # Sempre roda o bcrypt, para o tempo de resposta não revelar se o e-mail existe
    ok = verify_password(data.password, user.password_hash if user else DUMMY_HASH)
    if not user or not ok:
        limiter.hit(f"login-fail:{email}", 10**6, window)
        limiter.hit(f"login-fail-ip:{ip}", 10**6, window)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou senha incorretos.")
    limiter.reset(f"login:{email}:{ip}")
    limiter.reset(f"login-fail:{email}")
    _set_session(response, user)
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response):
    response.delete_cookie(get_settings().cookie_name, path="/")


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    data: PasswordChangeIn, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    """Troca a senha e derruba as outras sessões; esta continua aberta com um token novo."""
    s = get_settings()
    if not limiter.hit(f"password:{user.id}", s.login_attempts_per_window, s.rate_window_seconds):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Muitas tentativas. Espere alguns minutos.")
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A senha atual não confere.")
    _ensure_strong(data.new_password, user.name, user.email)
    user.password_hash = hash_password(data.new_password)
    user.session_version += 1
    db.commit()
    limiter.reset(f"password:{user.id}")
    _set_session(response, user)


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_all(response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Encerra a sessão em todos os aparelhos (ex.: celular perdido)."""
    user.session_version += 1
    db.commit()
    response.delete_cookie(get_settings().cookie_name, path="/")


@router.post("/forgot", status_code=status.HTTP_204_NO_CONTENT)
def forgot_password(data: ForgotIn, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Manda o link para redefinir a senha.

    Responde igual exista ou não a conta, e o envio roda depois da resposta:
    nem o conteúdo nem o tempo de resposta revelam quais e-mails estão cadastrados.
    """
    s = get_settings()
    email = data.email.lower()
    ip = request.client.host if request.client else "?"
    if not limiter.hit(f"forgot:{email}", 3, s.rate_window_seconds) or not limiter.hit(
        f"forgot-ip:{ip}", 20, s.rate_window_seconds
    ):
        raise _too_many()
    captcha.require(data.captcha, ip)
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        return
    # sv: o link deixa de valer quando a senha muda (inclusive por ele mesmo)
    token = create_link_token(user.id, "reset", RESET_TTL, sv=user.session_version, email=user.email)
    link = f"{s.app_url}/redefinir-senha?token={token}"
    tasks.add_task(
        mailer.send,
        user.email,
        "Redefinir sua senha no Quem limpa hoje?",
        f"Oi, {user.name}!\n\nPara criar uma senha nova, abra o link abaixo:\n\n{link}\n\n"
        "O link vale por 1 hora e só pode ser usado uma vez. "
        "Se não foi você que pediu, ignore esta mensagem: sua senha continua a mesma.",
    )


@router.post("/reset", response_model=UserOut)
def reset_password(data: ResetIn, response: Response, db: Session = Depends(get_db)):
    """Define a senha nova pelo link do e-mail, derruba as outras sessões e já entra."""
    claims = decode_link_token(data.token, "reset")
    user = db.get(User, int(claims["sub"])) if claims else None
    if user is None or claims.get("sv") != user.session_version or claims.get("email") != user.email:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Esse link é inválido ou já expirou. Peça outro.")
    _ensure_strong(data.new_password, user.name, user.email)
    user.password_hash = hash_password(data.new_password)
    user.session_version += 1
    if user.email_verified_at is None:  # quem recebeu o link é dono do e-mail
        user.email_verified_at = clock.utcnow_naive()
    db.commit()
    _set_session(response, user)
    return user


@router.post("/verify", status_code=status.HTTP_204_NO_CONTENT)
def verify_email(data: VerifyIn, db: Session = Depends(get_db)):
    """Confirma o e-mail pelo link. Não exige login: dá para abrir em outro aparelho."""
    claims = decode_link_token(data.token, "verify")
    user = db.get(User, int(claims["sub"])) if claims else None
    if user is None or claims.get("email") != user.email:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Esse link é inválido ou já expirou.")
    if user.email_verified_at is None:
        user.email_verified_at = clock.utcnow_naive()
        db.commit()


@router.post("/verify/resend", status_code=status.HTTP_204_NO_CONTENT)
def resend_verification(tasks: BackgroundTasks, user: User = Depends(current_user)):
    if user.email_verified:
        return
    if not limiter.hit(f"verify:{user.id}", 3, get_settings().rate_window_seconds):
        raise _too_many()
    _send_verification(tasks, user)


@router.post("/account/delete", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    data: AccountDeleteIn, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    """Exclui a conta (LGPD): sai de todos os apartamentos e apaga nome, e-mail e senha.

    A linha do usuário fica, anonimizada, para o histórico da escala continuar
    fazendo sentido ("Conta excluída" limpou em 12/09).
    """
    s = get_settings()
    if not limiter.hit(f"password:{user.id}", s.login_attempts_per_window, s.rate_window_seconds):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Muitas tentativas. Espere alguns minutos.")
    if not verify_password(data.password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A senha não confere.")
    memberships = db.scalars(
        select(Membership).where(Membership.user_id == user.id, Membership.active.is_(True))
    ).all()
    blocked = [
        m.apartment.name
        for m in memberships
        if m.role == Role.admin
        and admin_count(db, m.apartment_id) == 1
        and active_count(db, m.apartment_id) > 1
    ]
    if blocked:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Antes de excluir a conta, passe a administração para outra pessoa em: {', '.join(blocked)}.",
        )
    for m in memberships:
        remove_member(db, m, apartment_today(m.apartment))
    user.name = "Conta excluída"
    user.email = f"excluida-{user.id}-{secrets.token_hex(4)}@conta-excluida.invalid"
    user.password_hash = hash_password(secrets.token_urlsafe(32))
    user.session_version += 1
    db.commit()
    response.delete_cookie(s.cookie_name, path="/")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user
