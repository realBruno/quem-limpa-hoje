import re

from fastapi.testclient import TestClient

from app.main import app

PASSWORD = "senha-forte-123"


def link_token(mail) -> str:
    return re.search(r"token=([\w.-]+)", mail[2]).group(1)


def register(name: str, email: str) -> TestClient:
    c = TestClient(app)
    r = c.post("/api/auth/register", json={"name": name, "email": email, "password": PASSWORD})
    assert r.status_code == 201, r.text
    return c


# ---------- Confirmação de e-mail ----------


def test_register_sends_verification_link(outbox):
    c = register("Lia", "lia@ufba.br")
    assert c.get("/api/auth/me").json()["email_verified"] is False
    assert [(to, "Confirme" in subject) for to, subject, _ in outbox] == [("lia@ufba.br", True)]

    # O link funciona mesmo sem estar logado (outro aparelho)
    assert TestClient(app).post("/api/auth/verify", json={"token": link_token(outbox[0])}).status_code == 204
    assert c.get("/api/auth/me").json()["email_verified"] is True
    # Já confirmado: reenviar não manda nada
    assert c.post("/api/auth/verify/resend").status_code == 204
    assert len(outbox) == 1


def test_resend_verification_is_rate_limited(outbox):
    c = register("Rui", "rui@ufba.br")
    codes = [c.post("/api/auth/verify/resend").status_code for _ in range(4)]
    assert codes == [204, 204, 204, 429]
    assert len(outbox) == 4  # cadastro + 3 reenvios


def test_invalid_verification_link(outbox):
    register("Ana", "ana@ufba.br")
    assert TestClient(app).post("/api/auth/verify", json={"token": "lixo"}).status_code == 400


# ---------- Esqueci minha senha ----------


def test_forgot_does_not_reveal_which_emails_exist(outbox):
    register("Eva", "eva@ufba.br")
    outbox.clear()
    anon = TestClient(app)
    r1 = anon.post("/api/auth/forgot", json={"email": "eva@ufba.br"})
    r2 = anon.post("/api/auth/forgot", json={"email": "ninguem@ufba.br"})
    assert r1.status_code == r2.status_code == 204
    assert r1.content == r2.content
    assert [to for to, _, _ in outbox] == ["eva@ufba.br"]


def test_reset_password_by_link(outbox):
    c = register("Ivo", "ivo@ufba.br")
    outbox.clear()
    anon = TestClient(app)
    anon.post("/api/auth/forgot", json={"email": "ivo@ufba.br"})
    token = link_token(outbox[0])

    r = anon.post("/api/auth/reset", json={"token": token, "new_password": "senha-nova-456"})
    assert r.status_code == 200
    assert r.json()["email_verified"] is True  # quem recebeu o link é dono do e-mail
    assert anon.get("/api/auth/me").status_code == 200  # já entra
    assert c.get("/api/auth/me").status_code == 401  # a sessão antiga caiu
    # O link só vale uma vez
    again = TestClient(app).post("/api/auth/reset", json={"token": token, "new_password": "outra-senha-789"})
    assert again.status_code == 400
    ok = TestClient(app).post("/api/auth/login", json={"email": "ivo@ufba.br", "password": "senha-nova-456"})
    assert ok.status_code == 200


def test_link_tokens_and_session_tokens_do_not_mix(outbox):
    c = register("Ada", "ada@ufba.br")
    session = c.cookies.get("qlh_session")
    # O cookie de sessão não serve como link de redefinição...
    r = TestClient(app).post("/api/auth/reset", json={"token": session, "new_password": "senha-nova-456"})
    assert r.status_code == 400
    # ...nem o link de confirmação serve como sessão ou como redefinição
    verify = link_token(outbox[0])
    assert TestClient(app).get("/api/auth/me", headers={"Cookie": f"qlh_session={verify}"}).status_code == 401
    r = TestClient(app).post("/api/auth/reset", json={"token": verify, "new_password": "senha-nova-456"})
    assert r.status_code == 400


def test_forgot_is_rate_limited(outbox):
    anon = TestClient(app)
    codes = [anon.post("/api/auth/forgot", json={"email": "eva@ufba.br"}).status_code for _ in range(4)]
    assert codes == [204, 204, 204, 429]


def test_mailer_without_smtp_logs_link_only_on_localhost(monkeypatch, caplog):
    from app import mailer
    from app.config import get_settings

    s = get_settings()
    monkeypatch.setattr(s, "smtp_host", "")
    monkeypatch.setattr(s, "app_url", "http://localhost:8080")
    mailer.send("x@ufba.br", "Assunto", "link secreto")
    assert "link secreto" in caplog.text
    caplog.clear()
    # Deploy em HTTP numa rede (sem COOKIE_SECURE): continua fora do log
    monkeypatch.setattr(s, "app_url", "http://192.168.0.10:8080")
    monkeypatch.setattr(s, "cookie_secure", False)
    mailer.send("x@ufba.br", "Assunto", "link secreto")
    assert "link secreto" not in caplog.text and "x@ufba.br" not in caplog.text
    assert "não foi enviado" in caplog.text


def test_email_links_carry_the_token_in_the_fragment(outbox):
    from fastapi.testclient import TestClient

    from app.main import app

    register("Eli", "eli@ufba.br")
    TestClient(app).post("/api/auth/forgot", json={"email": "eli@ufba.br"})
    for _, _, body in outbox:
        assert "#token=" in body and "?token=" not in body


def test_reserved_domains_never_reach_smtp(monkeypatch, caplog):
    import smtplib

    from app import mailer
    from app.config import get_settings

    s = get_settings()
    monkeypatch.setattr(s, "smtp_host", "smtp.exemplo.com.br")
    monkeypatch.setattr(s, "cookie_secure", False)

    def boom(*args, **kwargs):
        raise AssertionError("não deveria conectar no SMTP")

    monkeypatch.setattr(smtplib, "SMTP", boom)
    monkeypatch.setattr(smtplib, "SMTP_SSL", boom)
    for to in ("matheus@example.com", "x@EXAMPLE.org", "a@algo.test", "excluida-1@conta-excluida.invalid"):
        mailer.send(to, "Assunto", "corpo")
    assert "endereço de teste" in caplog.text
    assert mailer.is_reserved("bruno@ufba.br") is False
