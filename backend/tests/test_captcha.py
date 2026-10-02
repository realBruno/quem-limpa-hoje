"""Captcha (Turnstile): login depois de senhas erradas, cadastro, esqueci a senha e sugestões."""

import pytest
from fastapi.testclient import TestClient

from app import captcha
from app.config import get_settings
from app.main import app

PASSWORD = "senha-forte-123"


@pytest.fixture
def turnstile(monkeypatch):
    """Liga o captcha; o token "ok" é válido (sem chamar a Cloudflare)."""
    s = get_settings()
    monkeypatch.setattr(s, "turnstile_site_key", "site")
    monkeypatch.setattr(s, "turnstile_secret_key", "segredo")
    monkeypatch.setattr(captcha, "verify", lambda token, ip: token == "ok")


def login(c, email, password, token=None):
    return c.post("/api/auth/login", json={"email": email, "password": password, "captcha": token})


def test_off_by_default():
    c = TestClient(app)
    assert c.get("/api/auth/captcha").json() == {"site_key": None}
    r = c.post("/api/auth/register", json={"name": "Sem", "email": "sem@ufba.br", "password": PASSWORD})
    assert r.status_code == 201


def test_login_asks_for_captcha_after_three_wrong_passwords(turnstile, make_user):
    email = make_user("Rui").me["email"]
    c = TestClient(app)
    assert c.get("/api/auth/captcha").json() == {"site_key": "site"}
    assert [login(c, email, "errada").status_code for _ in range(3)] == [401, 401, 401]
    # Agora, sem captcha, nem confere a senha (mesmo a certa)
    assert login(c, email, PASSWORD).status_code == 428
    assert login(c, email, PASSWORD, "invalido").status_code == 428
    assert login(c, email, "errada", "ok").status_code == 401
    assert login(c, email, PASSWORD, "ok").status_code == 200


def test_correct_password_first_try_needs_no_captcha(turnstile, make_user):
    email = make_user("Ana").me["email"]
    assert login(TestClient(app), email, PASSWORD).status_code == 200


def test_register_and_forgot_require_captcha(turnstile):
    c = TestClient(app)
    body = {"name": "Bot", "email": "bot@ufba.br", "password": PASSWORD}
    assert c.post("/api/auth/register", json=body).status_code == 428
    assert c.post("/api/auth/register", json={**body, "captcha": "ok"}).status_code == 201
    assert c.post("/api/auth/forgot", json={"email": "bot@ufba.br"}).status_code == 428
    assert c.post("/api/auth/forgot", json={"email": "bot@ufba.br", "captcha": "ok"}).status_code == 204


def test_contact_requires_captcha_only_without_login(turnstile, monkeypatch, make_user):
    from app import mailer

    monkeypatch.setattr(get_settings(), "feedback_to", "mantenedor@exemplo.com.br")
    monkeypatch.setattr(mailer, "send", lambda *a, **k: None)
    body = {"kind": "sugestao", "message": "Uma ideia boa"}
    anon = TestClient(app)
    assert anon.post("/api/contact", json=body).status_code == 428
    assert anon.post("/api/contact", json={**body, "captcha": "ok"}).status_code == 202
    logged = make_user("Lia")
    assert logged.post("/api/contact", json=body).status_code == 202
