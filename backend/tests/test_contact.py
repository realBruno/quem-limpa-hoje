"""Formulário de sugestões e comentários, enviado por e-mail."""

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


@pytest.fixture
def inbox(monkeypatch):
    from app import mailer

    sent = []
    monkeypatch.setattr(get_settings(), "feedback_to", "mantenedor@exemplo.com.br")
    monkeypatch.setattr(mailer, "send", lambda to, subject, body, reply_to=None: sent.append((to, subject, body, reply_to)))
    return sent


def test_hidden_without_destination(monkeypatch):
    monkeypatch.setattr(get_settings(), "feedback_to", "")
    c = TestClient(app)
    assert c.get("/api/contact").json() == {"enabled": False}
    assert c.post("/api/contact", json={"kind": "sugestao", "message": "Ideia boa"}).status_code == 404


def test_anonymous_visitor_can_send(inbox):
    c = TestClient(app)
    assert c.get("/api/contact").json() == {"enabled": True}
    r = c.post("/api/contact", json={"kind": "problema", "message": "O botão não funciona", "reply_to": "eu@exemplo.com.br"})
    assert r.status_code == 202
    to, subject, body, reply_to = inbox[0]
    assert to == "mantenedor@exemplo.com.br" and "Problema" in subject
    assert "O botão não funciona" in body and "alguém sem login" in body
    assert reply_to == "eu@exemplo.com.br"


def test_logged_in_user_is_identified(inbox, make_user):
    c = make_user("Lia")
    c.post("/api/contact", json={"kind": "sugestao", "message": "Modo escuro mais escuro"})
    _, _, body, reply_to = inbox[-1]  # o primeiro é a confirmação do cadastro
    assert "Lia" in body and reply_to == c.me["email"]


def test_rate_limited(inbox):
    c = TestClient(app)
    codes = [c.post("/api/contact", json={"kind": "outro", "message": f"mensagem {i}"}).status_code for i in range(6)]
    assert codes == [202] * 5 + [429]


def test_validation(inbox):
    c = TestClient(app)
    assert c.post("/api/contact", json={"kind": "outro", "message": "oi"}).status_code == 422
    assert c.post("/api/contact", json={"kind": "spam", "message": "mensagem longa"}).status_code == 422
