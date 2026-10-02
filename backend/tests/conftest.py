import os
from datetime import datetime, timezone

# Banco de testes: SQLite por padrão (não precisa de nada instalado).
# Para testar no Postgres: TEST_DATABASE_URL=postgresql+psycopg://... pytest
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "sqlite:///./test.db")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import clock  # noqa: E402
from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.ratelimit import limiter  # noqa: E402

# Quarta-feira, 30/09/2026, 10h em Salvador (13h UTC)
DEFAULT_NOW = datetime(2026, 9, 30, 13, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    limiter.reset()
    clock.set_now(DEFAULT_NOW)
    yield
    clock.set_now(None)


@pytest.fixture
def make_user():
    """Cria um usuário logado com o próprio cliente (cookies separados)."""
    counter = {"n": 0}

    def _make(name: str) -> TestClient:
        counter["n"] += 1
        c = TestClient(app)
        r = c.post(
            "/api/auth/register",
            json={"name": name, "email": f"{name.lower()}{counter['n']}@ufba.br", "password": "senha-forte-123", "captcha": "ok"},
        )
        assert r.status_code == 201, r.text
        c.me = r.json()
        return c

    return _make


@pytest.fixture
def republica(make_user):
    """Apartamento com o modelo "república" e quatro moradores, cada um no seu dia."""
    aline = make_user("Aline")
    r = aline.post("/api/apartments", json={"name": "Apto 302", "preset": "pronto", "timezone": "America/Bahia"})
    assert r.status_code == 201, r.text
    apt = r.json()
    code = apt["invite_code"]

    people = {"Aline": aline}
    for name in ("Lucas", "Bob", "Carla"):
        c = make_user(name)
        r = c.post("/api/apartments/join", json={"code": code.lower().replace("-", "")})
        assert r.status_code == 200, r.text
        people[name] = c

    base = f"/api/apartments/{apt['id']}"
    rules = {r["name"]: r for r in aline.get(f"{base}/rules").json()}
    weekly = rules["Limpeza da semana"]["id"]
    for name, weekday in (("Aline", 0), ("Lucas", 1), ("Bob", 3), ("Carla", 4)):
        r = people[name].put(f"{base}/rules/{weekly}/my-day", json={"weekday": weekday})
        assert r.status_code == 200, r.text
        weekly = r.json()["id"]

    return {"apt": apt, "base": base, "people": people}


@pytest.fixture
def outbox(monkeypatch):
    """Captura os e-mails em vez de enviar: lista de (para, assunto, corpo)."""
    from app import mailer

    sent = []
    monkeypatch.setattr(mailer, "send", lambda to, subject, body, reply_to=None: sent.append((to, subject, body)))
    return sent
