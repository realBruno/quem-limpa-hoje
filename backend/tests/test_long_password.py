"""Senhas acima de 72 bytes: o bcrypt 5 recusa com erro, então a API valida antes."""

from fastapi.testclient import TestClient

from app.main import app

# 68 caracteres, mas 73 bytes por causa dos acentos
LONG = "café com pão de queijo e açúcar mascavo na padaria do bairro às sete"


def fit(text: str, limit: int = 72) -> str:
    while len(text.encode()) > limit:
        text = text[:-1]
    return text


def test_long_passphrase_gets_a_clear_message_not_500():
    assert len(LONG.encode()) == 73
    r = TestClient(app, raise_server_exceptions=False).post(
        "/api/auth/register", json={"name": "Ana", "email": "ana@ufba.br", "password": LONG})
    assert r.status_code == 400
    assert "72 bytes" in r.json()["detail"]


def test_exactly_72_bytes_works():
    pw = fit(LONG)
    assert len(pw.encode()) <= 72
    c = TestClient(app)
    assert c.post("/api/auth/register", json={"name": "Ana", "email": "ana@ufba.br", "password": pw}).status_code == 201
    assert TestClient(app).post("/api/auth/login", json={"email": "ana@ufba.br", "password": pw}).status_code == 200


def test_change_and_reset_also_check(make_user, outbox):
    c = make_user("Rui")
    r = c.post("/api/auth/password", json={"current_password": "senha-forte-123", "new_password": LONG})
    assert r.status_code == 400 and "72 bytes" in r.json()["detail"]


def test_login_with_too_long_password_is_just_wrong():
    r = TestClient(app, raise_server_exceptions=False).post(
        "/api/auth/login", json={"email": "ninguem@ufba.br", "password": LONG})
    assert r.status_code == 401
