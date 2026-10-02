import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.passwords import password_problem


@pytest.mark.parametrize(
    "weak",
    ["12345678", "password", "qwertyuiop", "aaaaaaaa", "senha123", "abcdefgh", "11111111", "01012000"],
)
def test_weak_passwords_are_rejected(weak):
    assert password_problem(weak) is not None


@pytest.mark.parametrize("strong", ["cafe com pao de queijo", "senha-forte-123", "gato azul pula muro", "Tr0ub4dor&3x"])
def test_strong_passwords_are_accepted(strong):
    assert password_problem(strong) is None


def test_name_and_email_count_as_guessable():
    assert password_problem("marcelinho77") is None  # sozinha passa...
    assert password_problem("marcelinho77", "Marcelinho Souza", "marcelo@ufba.br") is not None  # ...com o nome, não


def test_message_explains_what_to_avoid():
    assert "senhas conhecidas" in password_problem("12345678")
    assert "sequências" in password_problem("ghijklmnopq")
    assert "repetições" in password_problem("xyzxyzxyzxyz")


def test_register_rejects_weak_password():
    r = TestClient(app).post("/api/auth/register", json={"name": "Lu", "email": "lu@ufba.br", "password": "12345678"})
    assert r.status_code == 400
    assert "fácil de adivinhar" in r.json()["detail"]


def test_change_password_rejects_weak_password(make_user):
    c = make_user("Nina")
    r = c.post("/api/auth/password", json={"current_password": "senha-forte-123", "new_password": "abcdefgh"})
    assert r.status_code == 400
    assert c.post("/api/auth/login", json={"email": c.me["email"], "password": "senha-forte-123"}).status_code == 200
