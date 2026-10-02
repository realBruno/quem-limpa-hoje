from datetime import datetime, timezone

from sqlalchemy import inspect

from app import clock
from app.db import engine


def names(duties):
    return [(d["rule_name"], d["date"], d["assignee"]["name"] if d["assignee"] else None) for d in duties]


def rule_id(client, base, name):
    return next(r["id"] for r in client.get(f"{base}/rules").json() if r["name"] == name)


# ---------- Escala ----------


def test_republica_schedule(republica):
    base, p = republica["base"], republica["people"]
    s = p["Bob"].get(f"{base}/schedule", params={"start": "2026-09-28", "end": "2026-10-25"}).json()
    got = names(s)
    weekend = [(d, who) for r, d, who in got if r == "Fim de semana"]
    bath = [(d, who) for r, d, who in got if r == "Banheiro"]
    weekly = [(d, who) for r, d, who in got if r == "Limpeza da semana"]

    # Regras começam hoje (quarta 30/09)
    assert weekend == [
        ("2026-10-03", "Aline"),
        ("2026-10-10", "Lucas"),
        ("2026-10-17", "Bob"),
        ("2026-10-24", "Carla"),
    ]
    # Banheiro de quarta = quem pega o fim de semana seguinte
    assert bath[:3] == [("2026-09-30", "Lucas"), ("2026-10-07", "Bob"), ("2026-10-14", "Carla")]
    assert weekly[:4] == [
        ("2026-10-01", "Bob"),
        ("2026-10-02", "Carla"),
        ("2026-10-05", "Aline"),
        ("2026-10-06", "Lucas"),
    ]
    fds = next(d for d in s if d["rule_name"] == "Fim de semana")
    assert fds["end_date"] == "2026-10-04"  # sábado + domingo


def test_today_view(republica):
    base, p = republica["base"], republica["people"]
    t = p["Lucas"].get(f"{base}/today").json()
    assert t["today"] == "2026-09-30"
    assert names(t["duties"]) == [("Banheiro", "2026-09-30", "Lucas")]
    assert t["duties"][0]["is_mine"] is True
    assert t["my_next"]["rule_name"] == "Banheiro"
    assert len(t["week"]) >= 5


def test_cannot_pick_a_day_already_taken(republica):
    base, p = republica["base"], republica["people"]
    rid = rule_id(p["Bob"], base, "Limpeza da semana")
    r = p["Bob"].put(f"{base}/rules/{rid}/my-day", json={"weekday": 0})
    assert r.status_code == 400


def test_changing_rules_does_not_rewrite_the_past(republica):
    base, p = republica["base"], republica["people"]
    rid = rule_id(p["Aline"], base, "Limpeza da semana")

    clock.set_now(datetime(2026, 10, 13, 13, 0, tzinfo=timezone.utc))  # terça seguinte
    r = p["Bob"].put(f"{base}/rules/{rid}/my-day", json={"weekday": 2})
    assert r.status_code == 200
    assert r.json()["id"] != rid  # nova versão da regra

    s = p["Bob"].get(f"{base}/schedule", params={"start": "2026-10-01", "end": "2026-10-16"}).json()
    bob = [d["date"] for d in s if d["rule_name"] == "Limpeza da semana" and d["assignee"]["name"] == "Bob"]
    assert bob == ["2026-10-01", "2026-10-08", "2026-10-14"]  # quintas passadas + quarta nova


# ---------- Isolamento entre apartamentos e permissões ----------


def test_outsider_cannot_see_apartment(republica, make_user):
    intruso = make_user("Intruso")
    base = republica["base"]
    for path in ("", "/schedule", "/today", "/rules", "/checklists", "/swaps", "/feedback"):
        assert intruso.get(base + path).status_code == 404, path


def test_apartment_ids_are_random_and_user_ids_are_hidden(republica, make_user):
    import re

    apt = republica["apt"]
    assert re.fullmatch(r"[A-Za-z0-9_-]{12}", apt["id"])
    outro = make_user("Outro").post("/api/apartments", json={"name": "Apto 101"}).json()
    assert outro["id"] != apt["id"]
    # O id numérico interno não abre nada, nem para quem é membro
    aline = republica["people"]["Aline"]
    assert aline.get("/api/apartments/1").status_code == 404
    assert aline.get(f"/api/apartments/{apt['id']}").status_code == 200
    # Ninguém vê o id de usuário de ninguém
    assert "id" not in aline.get("/api/auth/me").json()
    assert all("user_id" not in m for m in aline.get(f"/api/apartments/{apt['id']}").json()["members"])


def test_only_admin_sees_invite_code_and_edits(republica):
    base, p = republica["base"], republica["people"]
    assert p["Aline"].get(base).json()["invite_code"]
    assert p["Bob"].get(base).json()["invite_code"] is None
    rid = rule_id(p["Bob"], base, "Banheiro")
    assert p["Bob"].patch(f"{base}/rules/{rid}", json={"name": "x"}).status_code == 403
    assert p["Bob"].post(f"{base}/invite-code").status_code == 403


def test_regenerated_code_invalidates_old(republica, make_user):
    base, p = republica["base"], republica["people"]
    old = republica["apt"]["invite_code"]
    new = p["Aline"].post(f"{base}/invite-code").json()["invite_code"]
    assert new != old
    novo = make_user("Novo")
    assert novo.post("/api/apartments/join", json={"code": old}).status_code == 404
    assert novo.post("/api/apartments/join", json={"code": new}).status_code == 200


def test_join_is_rate_limited(make_user):
    c = make_user("Curioso")
    codes = [c.post("/api/apartments/join", json={"code": f"AAAA-AAA{i}"}).status_code for i in range(12)]
    assert codes[:10] == [404] * 10
    assert codes[10:] == [429, 429]


def test_login_does_not_reveal_which_emails_exist(make_user):
    c = make_user("Maria")
    r1 = c.post("/api/auth/login", json={"email": "naoexiste@ufba.br", "password": "x"})
    r2 = c.post("/api/auth/login", json={"email": c.me["email"], "password": "errada"})
    assert r1.status_code == r2.status_code == 401
    assert r1.json() == r2.json()


def _second_device(client):
    from fastapi.testclient import TestClient

    from app.main import app

    other = TestClient(app)
    r = other.post("/api/auth/login", json={"email": client.me["email"], "password": "senha-forte-123"})
    assert r.status_code == 200
    return other


def test_changing_password_ends_other_sessions(make_user):
    c = make_user("Rita")
    celular = _second_device(c)
    wrong = c.post("/api/auth/password", json={"current_password": "errada", "new_password": "outra-senha-456"})
    assert wrong.status_code == 400
    r = c.post("/api/auth/password", json={"current_password": "senha-forte-123", "new_password": "outra-senha-456"})
    assert r.status_code == 204
    assert c.get("/api/auth/me").status_code == 200  # quem trocou continua logado
    assert celular.get("/api/auth/me").status_code == 401
    old = celular.post("/api/auth/login", json={"email": c.me["email"], "password": "senha-forte-123"})
    assert old.status_code == 401


def test_logout_all_ends_every_session(make_user):
    c = make_user("Davi")
    celular = _second_device(c)
    from fastapi.testclient import TestClient

    from app.main import app

    stolen = {"Cookie": f"qlh_session={c.cookies.get('qlh_session')}"}
    assert TestClient(app).get("/api/auth/me", headers=stolen).status_code == 200
    assert c.post("/api/auth/logout-all").status_code == 204
    assert c.get("/api/auth/me").status_code == 401
    assert celular.get("/api/auth/me").status_code == 401
    # Mesmo quem guardou o token antigo não entra mais
    assert TestClient(app).get("/api/auth/me", headers=stolen).status_code == 401


def test_failed_logins_from_one_ip_do_not_lock_out_others(make_user):
    from fastapi.testclient import TestClient

    from app.main import app

    vitima = make_user("Vitima")
    email = vitima.me["email"]
    atacante = TestClient(app, client=("10.0.0.66", 50000))
    codes = [atacante.post("/api/auth/login", json={"email": email, "password": "chute-errado"}).status_code for _ in range(12)]
    assert codes[:10] == [401] * 10
    assert codes[10:] == [429, 429]
    # A dona da conta, de outro IP, continua entrando
    dona = TestClient(app, client=("10.0.0.7", 50000))
    assert dona.post("/api/auth/login", json={"email": email, "password": "senha-forte-123"}).status_code == 200


def test_delete_account_anonymizes_and_keeps_history(republica, make_user):
    base, p = republica["base"], republica["people"]
    bob = p["Bob"]
    email = bob.me["email"]
    wrong = bob.post("/api/auth/account/delete", json={"password": "errada"})
    assert wrong.status_code == 400
    assert bob.post("/api/auth/account/delete", json={"password": "senha-forte-123"}).status_code == 204

    assert bob.get("/api/auth/me").status_code == 401
    assert bob.post("/api/auth/login", json={"email": email, "password": "senha-forte-123"}).status_code == 401
    # Saiu do apartamento e o nome sumiu
    names = [m["name"] for m in p["Aline"].get(base).json()["members"]]
    assert "Bob" not in names
    s = p["Aline"].get(f"{base}/schedule", params={"start": "2026-09-30", "end": "2026-11-30"}).json()
    assert all(d["assignee"] is None or d["assignee"]["name"] != "Bob" for d in s)
    # O e-mail fica livre para uma conta nova
    from fastapi.testclient import TestClient

    from app.main import app

    r = TestClient(app).post("/api/auth/register", json={"name": "Bob", "email": email, "password": "senha-nova-123"})
    assert r.status_code == 201


def test_last_admin_cannot_delete_account_without_successor(republica):
    aline = republica["people"]["Aline"]
    r = aline.post("/api/auth/account/delete", json={"password": "senha-forte-123"})
    assert r.status_code == 400
    assert "Apto 302" in r.json()["detail"]
    assert aline.get("/api/auth/me").status_code == 200


# ---------- Checklist ----------


def test_only_assignee_checks_items(republica):
    base, p = republica["base"], republica["people"]
    rid = rule_id(p["Lucas"], base, "Banheiro")
    detail = p["Lucas"].get(f"{base}/duties/{rid}/2026-09-30").json()
    assert detail["can_check"] is True
    item = detail["items"][0]["id"]

    r = p["Lucas"].put(f"{base}/duties/{rid}/2026-09-30/items/{item}", json={"checked": True})
    assert r.status_code == 200
    assert r.json()["duty"]["checked"] == 1
    assert r.json()["items"][0]["checked_by"] == "Lucas"

    assert p["Bob"].put(f"{base}/duties/{rid}/2026-09-30/items/{item}", json={"checked": True}).status_code == 403
    # Não dá para marcar um dia futuro
    assert p["Bob"].put(f"{base}/duties/{rid}/2026-10-07/items/{item}", json={"checked": True}).status_code == 403


# ---------- Trocas ----------


def test_open_cover_request(republica):
    base, p = republica["base"], republica["people"]
    rid = rule_id(p["Aline"], base, "Fim de semana")
    r = p["Aline"].post(
        f"{base}/swaps",
        json={"kind": "cover", "rule_id": rid, "date": "2026-10-03", "reason": "Vou viajar"},
    )
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    assert p["Carla"].get(f"{base}/today").json()["pending_swaps_for_me"] == 1

    r = p["Carla"].post(f"{base}/swaps/{sid}/accept")
    assert r.status_code == 200, r.text
    s = p["Aline"].get(f"{base}/schedule", params={"start": "2026-10-03", "end": "2026-10-03"}).json()
    fds = next(d for d in s if d["rule_name"] == "Fim de semana")
    assert fds["assignee"]["name"] == "Carla"
    assert fds["original_assignee"]["name"] == "Aline"
    assert fds["reassigned"] is True

    members = {m["name"]: m for m in p["Aline"].get(base).json()["members"]}
    assert members["Carla"]["covered_for_others"] == 1
    assert members["Aline"]["was_covered"] == 1

    # Aceitar de novo não funciona
    assert p["Bob"].post(f"{base}/swaps/{sid}/accept").status_code == 400


def test_direct_swap_exchanges_both_days(republica):
    base, p = republica["base"], republica["people"]
    weekly = rule_id(p["Bob"], base, "Limpeza da semana")
    r = p["Bob"].post(
        f"{base}/swaps",
        json={
            "kind": "swap",
            "rule_id": weekly,
            "date": "2026-10-01",
            "target_id": p["Carla"].get(base).json()["me"]["id"],
            "counter_rule_id": weekly,
            "counter_date": "2026-10-02",
            "reason": "Prova na quinta",
        },
    )
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    # Só a Carla pode aceitar, e a justificativa não aparece para quem não está envolvido
    assert p["Lucas"].post(f"{base}/swaps/{sid}/accept").status_code == 403
    lucas_view = next(s for s in p["Lucas"].get(f"{base}/swaps").json() if s["id"] == sid)
    assert lucas_view["reason"] is None

    assert p["Carla"].post(f"{base}/swaps/{sid}/accept").status_code == 200
    s = p["Bob"].get(f"{base}/schedule", params={"start": "2026-10-01", "end": "2026-10-02"}).json()
    assert names(s) == [
        ("Limpeza da semana", "2026-10-01", "Carla"),
        ("Limpeza da semana", "2026-10-02", "Bob"),
    ]


def test_cannot_request_swap_for_someone_elses_day(republica):
    base, p = republica["base"], republica["people"]
    rid = rule_id(p["Bob"], base, "Fim de semana")
    r = p["Bob"].post(f"{base}/swaps", json={"kind": "cover", "rule_id": rid, "date": "2026-10-03"})
    assert r.status_code == 400


def test_stale_swap_is_rejected(republica):
    """Se a escala muda depois do pedido, aceitar não pode passar o dia errado adiante."""
    base, p = republica["base"], republica["people"]
    rid = rule_id(p["Aline"], base, "Fim de semana")
    sid = p["Aline"].post(f"{base}/swaps", json={"kind": "cover", "rule_id": rid, "date": "2026-10-03"}).json()["id"]
    lucas = p["Lucas"].get(base).json()["me"]["id"]
    # Admin passa o dia para o Lucas manualmente
    assert p["Aline"].put(f"{base}/duties/{rid}/2026-10-03/override", json={"membership_id": lucas}).status_code == 200
    r = p["Bob"].post(f"{base}/swaps/{sid}/accept")
    assert r.status_code == 400


# ---------- Apontamentos anônimos ----------


def test_feedback_table_has_no_creation_time():
    cols = {c["name"] for c in inspect(engine).get_columns("feedback")}
    assert not cols & {"membership_id", "user_id", "created_at"}


def test_anonymous_feedback_never_stores_the_author(republica):
    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import Feedback

    base, p = republica["base"], republica["people"]
    rid = rule_id(p["Bob"], base, "Banheiro")
    p["Bob"].post(f"{base}/feedback", json={"rule_id": rid, "date": "2026-09-30", "text": "Faltou o box"})
    with SessionLocal() as db:
        assert [f.author_id for f in db.scalars(select(Feedback))] == [None]


def test_named_feedback(make_user):
    ana, beto = make_user("Ana"), make_user("Beto")
    apt = ana.post("/api/apartments", json={"name": "Casa", "feedback_anonymous": False}).json()
    assert apt["feedback_anonymous"] is False
    base = f"/api/apartments/{apt['id']}"
    assert beto.post("/api/apartments/join", json={"code": apt["invite_code"]}).status_code == 200
    rid = rule_id(ana, base, "Banheiro")
    on_duty = ana.get(f"{base}/duties/{rid}/2026-09-30").json()["duty"]["assignee"]["name"]
    writer = ana if on_duty == "Beto" else beto
    # Com nome vale mesmo com 2 moradores, e aparece na hora, com o autor
    assert writer.get(f"{base}/duties/{rid}/2026-09-30").json()["can_give_feedback"] is True
    r = writer.post(f"{base}/feedback", json={"rule_id": rid, "date": "2026-09-30", "text": "Faltou o box"})
    assert r.status_code == 201 and "nome" in r.json()["message"]
    fb = ana.get(f"{base}/feedback").json()
    assert len(fb) == 1 and fb[0]["author"]["name"] == writer.me["name"]

    # Voltar para anônimo vale só para os próximos; o já feito continua com nome
    assert ana.patch(base, json={"feedback_anonymous": True}).json()["feedback_anonymous"] is True
    assert ana.get(f"{base}/feedback").json()[0]["author"]["name"] == writer.me["name"]
    assert writer.get(f"{base}/duties/{rid}/2026-09-30").json()["can_give_feedback"] is False  # 2 moradores




def test_anonymous_feedback_is_published_in_batch(republica):
    base, p = republica["base"], republica["people"]
    rid = rule_id(p["Bob"], base, "Banheiro")
    detail = p["Bob"].get(f"{base}/duties/{rid}/2026-09-30").json()
    assert detail["can_give_feedback"] is True
    item = detail["items"][4]["id"]  # espelho

    r = p["Bob"].post(
        f"{base}/feedback",
        json={"rule_id": rid, "date": "2026-09-30", "item_id": item, "text": "O espelho ficou manchado"},
    )
    assert r.status_code == 201, r.text
    # Publicação às 20h de Salvador = 23h UTC
    assert r.json()["publish_at"].startswith("2026-09-30T23:00")

    # Antes do horário ninguém vê, nem quem escreveu
    assert p["Bob"].get(f"{base}/feedback").json() == []
    assert p["Lucas"].get(f"{base}/feedback").json() == []

    clock.set_now(datetime(2026, 9, 30, 23, 30, tzinfo=timezone.utc))
    seen_by_bob = p["Bob"].get(f"{base}/feedback").json()
    seen_by_lucas = p["Lucas"].get(f"{base}/feedback").json()
    assert seen_by_bob == seen_by_lucas  # resposta idêntica: nada indica o autor
    fb = seen_by_lucas[0]
    assert fb["about"]["name"] == "Lucas"
    assert fb["item_text"] == "Limpar o espelho"
    assert fb["author"] is None  # anônimo: ninguém, nem a API, sabe quem escreveu

    # Lucas vê o aviso e pode responder; outros não
    assert p["Lucas"].get(f"{base}/today").json()["new_feedback"] == 1
    assert p["Bob"].post(f"{base}/feedback/{fb['id']}/reply", json={"text": "x"}).status_code == 403
    r = p["Lucas"].post(f"{base}/feedback/{fb['id']}/reply", json={"text": "Limpei de novo hoje cedo"})
    assert r.status_code == 200
    assert r.json()["reply"] == "Limpei de novo hoje cedo"


def test_feedback_stays_with_who_was_on_duty(republica):
    base, p = republica["base"], republica["people"]
    rid = rule_id(p["Bob"], base, "Banheiro")
    r = p["Bob"].post(f"{base}/feedback", json={"rule_id": rid, "date": "2026-09-30", "text": "Faltou o box"})
    assert r.status_code == 201
    # Depois do apontamento, o admin passa o dia de Lucas para Carla
    carla = next(m["id"] for m in p["Aline"].get(base).json()["members"] if m["name"] == "Carla")
    r = p["Aline"].put(f"{base}/duties/{rid}/2026-09-30/override", json={"membership_id": carla})
    assert r.status_code == 200

    clock.set_now(datetime(2026, 9, 30, 23, 30, tzinfo=timezone.utc))
    fb = p["Aline"].get(f"{base}/feedback").json()[0]
    assert fb["about"]["name"] == "Lucas"
    assert p["Carla"].post(f"{base}/feedback/{fb['id']}/reply", json={"text": "x"}).status_code == 403
    assert p["Lucas"].post(f"{base}/feedback/{fb['id']}/reply", json={"text": "Vou refazer"}).status_code == 200


def test_admin_cannot_rewrite_past_duties(republica):
    base, p = republica["base"], republica["people"]
    rid = rule_id(p["Aline"], base, "Banheiro")
    bob = next(m["id"] for m in p["Aline"].get(base).json()["members"] if m["name"] == "Bob")
    clock.set_now(datetime(2026, 10, 7, 13, 0, tzinfo=timezone.utc))  # quarta seguinte
    past = p["Aline"].put(f"{base}/duties/{rid}/2026-09-30/override", json={"membership_id": bob})
    assert past.status_code == 400
    assert p["Aline"].delete(f"{base}/duties/{rid}/2026-09-30/override").status_code == 400
    today = p["Aline"].put(f"{base}/duties/{rid}/2026-10-07/override", json={"cancelled": True})
    assert today.status_code == 200


def test_cannot_give_feedback_on_own_or_future_duty(republica):
    base, p = republica["base"], republica["people"]
    rid = rule_id(p["Lucas"], base, "Banheiro")
    own = p["Lucas"].post(f"{base}/feedback", json={"rule_id": rid, "date": "2026-09-30", "text": "teste"})
    future = p["Bob"].post(f"{base}/feedback", json={"rule_id": rid, "date": "2026-10-07", "text": "teste"})
    assert own.status_code == future.status_code == 400


def test_no_anonymous_feedback_with_two_members(make_user):
    ana, beto = make_user("Ana"), make_user("Beto")
    apt = ana.post("/api/apartments", json={"name": "Apto 101", "preset": "republica"}).json()
    base = f"/api/apartments/{apt['id']}"
    assert beto.post("/api/apartments/join", json={"code": apt["invite_code"]}).status_code == 200
    rid = rule_id(ana, base, "Banheiro")
    # Quem não está na vez tenta apontar sobre a outra pessoa
    on_duty = ana.get(f"{base}/duties/{rid}/2026-09-30").json()["duty"]["assignee"]["name"]
    other = ana if on_duty == "Beto" else beto
    assert other.get(f"{base}/duties/{rid}/2026-09-30").json()["can_give_feedback"] is False
    r = other.post(f"{base}/feedback", json={"rule_id": rid, "date": "2026-09-30", "text": "Faltou o box"})
    assert r.status_code == 400
    assert "3 moradores" in r.json()["detail"]


def test_feedback_is_rate_limited_per_day(republica):
    base, p = republica["base"], republica["people"]
    rid = rule_id(p["Bob"], base, "Banheiro")
    body = {"rule_id": rid, "date": "2026-09-30", "text": "Faltou o box"}
    codes = [p["Bob"].post(f"{base}/feedback", json=body).status_code for _ in range(6)]
    assert codes == [201] * 5 + [429]
    assert p["Carla"].post(f"{base}/feedback", json=body).status_code == 201


def test_feedback_posts_are_not_access_logged(republica):
    import logging
    import pathlib
    import re

    from app.main import HideFeedbackPosts

    apt_id = republica["apt"]["id"]  # id público de verdade (ex.: k3Xq9vB2mTzA), não um número

    def record(method, path):
        return logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
                                 ("10.0.0.7:5000", method, path, "1.1", 201), None)

    f = HideFeedbackPosts()
    assert not f.filter(record("POST", f"/api/apartments/{apt_id}/feedback"))
    assert f.filter(record("GET", f"/api/apartments/{apt_id}/feedback"))
    assert f.filter(record("POST", f"/api/apartments/{apt_id}/feedback/abc/reply"))
    assert f.filter(record("POST", "/api/auth/login"))

    # O filtro do nginx precisa casar o mesmo caminho
    conf = (pathlib.Path(__file__).parents[2] / "frontend" / "nginx.conf").read_text(encoding="utf-8")
    pattern = re.search(r'"~(\^POST [^"]+)" 0;', conf).group(1)
    assert re.search(pattern, f"POST /api/apartments/{apt_id}/feedback")
    assert not re.search(pattern, f"GET /api/apartments/{apt_id}/feedback")


def test_admin_can_hide_feedback(republica):
    base, p = republica["base"], republica["people"]
    rid = rule_id(p["Bob"], base, "Banheiro")
    p["Bob"].post(f"{base}/feedback", json={"rule_id": rid, "date": "2026-09-30", "text": "texto ofensivo"})
    clock.set_now(datetime(2026, 10, 1, 0, 0, tzinfo=timezone.utc))
    fid = p["Aline"].get(f"{base}/feedback").json()[0]["id"]
    assert p["Bob"].post(f"{base}/feedback/{fid}/hide", json={"hidden": True}).status_code == 403
    assert p["Aline"].post(f"{base}/feedback/{fid}/hide", json={"hidden": True}).status_code == 200
    assert p["Bob"].get(f"{base}/feedback").json() == []
    assert p["Aline"].get(f"{base}/feedback").json()[0]["hidden"] is True


# ---------- Membros ----------


def test_leaving_removes_from_future_rotation(republica):
    base, p = republica["base"], republica["people"]
    assert p["Bob"].post(f"{base}/leave").status_code == 204
    s = p["Aline"].get(f"{base}/schedule", params={"start": "2026-09-30", "end": "2026-11-30"}).json()
    assert all(d["assignee"] is None or d["assignee"]["name"] != "Bob" for d in s)
    assert p["Bob"].get(base).status_code == 404


def test_removed_member_cannot_rejoin_with_old_code(republica):
    base, p = republica["base"], republica["people"]
    old = republica["apt"]["invite_code"]
    bob_id = next(m["id"] for m in p["Aline"].get(base).json()["members"] if m["name"] == "Bob")
    assert p["Aline"].delete(f"{base}/members/{bob_id}").status_code == 204
    assert p["Bob"].post("/api/apartments/join", json={"code": old}).status_code == 404
    new = p["Aline"].get(base).json()["invite_code"]
    assert new != old
    assert p["Bob"].post("/api/apartments/join", json={"code": new}).status_code == 200


def test_leaving_changes_invite_code(republica):
    base, p = republica["base"], republica["people"]
    old = republica["apt"]["invite_code"]
    assert p["Bob"].post(f"{base}/leave").status_code == 204
    assert p["Bob"].post("/api/apartments/join", json={"code": old}).status_code == 404
    assert p["Aline"].get(base).json()["invite_code"] != old


def test_last_admin_cannot_leave_without_successor(republica):
    base, p = republica["base"], republica["people"]
    assert p["Aline"].post(f"{base}/leave").status_code == 400


def test_set_current_person_keeps_linked_rules_in_sync(republica):
    base, p = republica["base"], republica["people"]
    fds = rule_id(p["Aline"], base, "Fim de semana")
    bath = rule_id(p["Aline"], base, "Banheiro")
    carla = p["Carla"].get(base).json()["me"]["id"]

    clock.set_now(datetime(2026, 10, 1, 13, 0, tzinfo=timezone.utc))  # quinta
    r = p["Aline"].post(f"{base}/rules/{fds}/current-person", json={"membership_id": carla, "linked_rule_ids": [bath]})
    assert r.status_code == 200, r.text
    assert r.json()["next_person"] == "Carla"

    s = p["Aline"].get(f"{base}/schedule", params={"start": "2026-10-01", "end": "2026-10-31"}).json()
    weekend = [d["assignee"]["name"] for d in s if d["rule_name"] == "Fim de semana"]
    bath_p = [d["assignee"]["name"] for d in s if d["rule_name"] == "Banheiro"]
    assert weekend[:3] == ["Carla", "Aline", "Lucas"]
    assert bath_p[0] == weekend[2]  # banheiro de 07/10 = fim de semana de 17/10
    # O passado (banheiro de 30/09, Lucas) continua igual
    past = p["Aline"].get(f"{base}/schedule", params={"start": "2026-09-30", "end": "2026-09-30"}).json()
    assert names(past) == [("Banheiro", "2026-09-30", "Lucas")]


def test_old_preset_name_still_works_and_timezone_comes_from_client(make_user):
    c = make_user("Fuso")
    apt = c.post("/api/apartments", json={"name": "Casa", "preset": "republica", "timezone": "America/Manaus"}).json()
    assert apt["timezone"] == "America/Manaus"
    assert {r["name"] for r in c.get(f"/api/apartments/{apt['id']}/rules").json()} == {
        "Limpeza da semana", "Fim de semana", "Banheiro"}
    bad = c.post("/api/apartments", json={"name": "Casa", "timezone": "Lua/Base"})
    assert bad.status_code == 422
