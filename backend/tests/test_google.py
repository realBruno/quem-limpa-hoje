"""Login com Google: o Google é simulado (troca de código devolve um id_token feito aqui)."""

import time
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from fastapi.testclient import TestClient

from app import google
from app.config import get_settings
from app.main import app

CLIENT_ID = "app-teste.apps.googleusercontent.com"


def id_token(**over):
    claims = {
        "iss": "https://accounts.google.com", "aud": CLIENT_ID, "exp": time.time() + 600,
        "sub": "g-123", "email": "Lia@Gmail.com", "email_verified": True, "name": "Lia Souza",
    }
    claims.update(over)
    return jwt.encode(claims, "chave-de-teste-com-mais-de-32-bytes!!", algorithm="HS256")


@pytest.fixture
def google_on(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "google_client_id", CLIENT_ID)
    monkeypatch.setattr(s, "google_client_secret", "segredo")
    token = {"value": id_token()}
    monkeypatch.setattr(google, "exchange", lambda code, verifier: token["value"])
    return token


def sign_in(c, next_path="/a/abc/escala", state=None):
    r = c.get("/api/auth/google/start", params={"next": next_path}, follow_redirects=False)
    assert r.status_code == 302
    url = urlparse(r.headers["location"])
    q = parse_qs(url.query)
    assert url.netloc == "accounts.google.com" and q["code_challenge_method"] == ["S256"]
    return c.get("/api/auth/google/callback", params={"code": "abc", "state": state or q["state"][0]}, follow_redirects=False)


def test_off_without_credentials():
    c = TestClient(app)
    assert c.get("/api/auth/providers").json() == {"google": False}
    assert c.get("/api/auth/google/start", follow_redirects=False).status_code == 404


def test_first_login_creates_verified_account(google_on):
    c = TestClient(app)
    assert c.get("/api/auth/providers").json() == {"google": True}
    r = sign_in(c)
    assert r.status_code == 302 and r.headers["location"].endswith("/a/abc/escala")
    me = c.get("/api/auth/me").json()
    assert me == {"name": "Lia Souza", "email": "lia@gmail.com", "email_verified": True, "google_linked": True}
    # Segunda vez entra na mesma conta
    c2 = TestClient(app)
    sign_in(c2)
    assert c2.get("/api/auth/me").json()["email"] == "lia@gmail.com"


def test_links_existing_verified_account_keeping_password(google_on, make_user, outbox):
    c = make_user("Ana")
    TestClient(app).post("/api/auth/verify", json={"token": __import__("re").search(r"token=([\w.-]+)", outbox[0][2]).group(1)})
    google_on["value"] = id_token(email=c.me["email"], sub="g-ana")
    g = TestClient(app)
    sign_in(g)
    assert g.get("/api/auth/me").json()["google_linked"] is True
    assert c.get("/api/auth/me").status_code == 200  # nada caiu
    ok = TestClient(app).post("/api/auth/login", json={"email": c.me["email"], "password": "senha-forte-123"})
    assert ok.status_code == 200


def test_unverified_account_loses_old_password(google_on, make_user):
    # Alguém cadastrou o e-mail da vítima antes, com senha própria, sem confirmar
    intruso = make_user("Intruso")
    email = intruso.me["email"]
    google_on["value"] = id_token(email=email, sub="g-dona")
    dona = TestClient(app)
    sign_in(dona)
    assert dona.get("/api/auth/me").json()["email_verified"] is True
    assert intruso.get("/api/auth/me").status_code == 401  # a sessão do intruso caiu
    r = TestClient(app).post("/api/auth/login", json={"email": email, "password": "senha-forte-123"})
    assert r.status_code == 401  # e a senha dele não vale mais


def test_rejects_tampered_flow(google_on):
    c = TestClient(app)
    r = sign_in(c, state="state-forjado")
    assert r.headers["location"].endswith("/?erro=google-sessao")
    assert c.get("/api/auth/me").status_code == 401
    # Sem o cookie do início (outro navegador)
    r = TestClient(app).get("/api/auth/google/callback", params={"code": "x", "state": "y"}, follow_redirects=False)
    assert r.headers["location"].endswith("/?erro=google-sessao")
    # Usuário cancelou no Google
    r = TestClient(app).get("/api/auth/google/callback", params={"error": "access_denied"}, follow_redirects=False)
    assert r.headers["location"].endswith("/?erro=google-cancelado")


@pytest.mark.parametrize("bad", [
    {"aud": "outro-app"}, {"iss": "https://malicioso.com"}, {"exp": time.time() - 10}, {"email_verified": False},
])
def test_rejects_invalid_identity(google_on, bad):
    google_on["value"] = id_token(**bad)
    c = TestClient(app)
    assert sign_in(c).headers["location"].endswith("/?erro=google")
    assert c.get("/api/auth/me").status_code == 401


def test_next_cannot_leave_the_site(google_on):
    for evil in ("https://malicioso.com", "//malicioso.com", r"/\malicioso.com"):
        r = sign_in(TestClient(app), next_path=evil)
        assert r.headers["location"] == get_settings().app_url.rstrip("/") + "/"
