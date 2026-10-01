"""Aprovar pedidos de entrada e trancar o apartamento."""

from datetime import timedelta

from app import clock


def make_apt(make_user, **opts):
    admin = make_user("Admin")
    apt = admin.post("/api/apartments", json={"name": "Casa", **opts}).json()
    return admin, apt, f"/api/apartments/{apt['id']}"


def test_join_with_approval(make_user):
    admin, apt, base = make_apt(make_user, join_approval=True)
    assert apt["join_approval"] is True
    novo = make_user("Novo")
    r = novo.post("/api/apartments/join", json={"code": apt["invite_code"]})
    assert r.status_code == 202
    assert r.json() == {"status": "pending", "apartment_name": "Casa", "apartment": None}
    # Pendente não vê nada do apartamento
    assert novo.get(base).status_code == 404
    assert [x["apartment_name"] for x in novo.get("/api/apartments/requests/mine").json()] == ["Casa"]
    # Pedir de novo não duplica
    assert novo.post("/api/apartments/join", json={"code": apt["invite_code"]}).status_code == 202

    reqs = admin.get(f"{base}/requests").json()
    assert [r["name"] for r in reqs] == ["Novo"]
    assert admin.get(f"{base}/today").json()["pending_join_requests"] == 1
    r = admin.post(f"{base}/requests/{reqs[0]['id']}/approve")
    assert r.status_code == 200
    assert "Novo" in [m["name"] for m in r.json()["members"]]
    assert novo.get(base).status_code == 200
    assert novo.get("/api/apartments/requests/mine").json() == []


def test_only_admin_sees_and_resolves_requests(make_user):
    admin, apt, base = make_apt(make_user)
    membro = make_user("Membro")
    membro.post("/api/apartments/join", json={"code": apt["invite_code"]})
    admin.patch(base, json={"join_approval": True})
    novo = make_user("Novo")
    novo.post("/api/apartments/join", json={"code": admin.get(base).json()["invite_code"]})
    assert membro.get(f"{base}/requests").status_code == 403
    rid = admin.get(f"{base}/requests").json()[0]["id"]
    assert membro.post(f"{base}/requests/{rid}/approve").status_code == 403
    assert membro.get(f"{base}/today").json()["pending_join_requests"] == 0


def test_declined_can_ask_again_after_a_day(make_user):
    admin, apt, base = make_apt(make_user, join_approval=True)
    novo = make_user("Novo")
    novo.post("/api/apartments/join", json={"code": apt["invite_code"]})
    rid = admin.get(f"{base}/requests").json()[0]["id"]
    assert admin.post(f"{base}/requests/{rid}/decline").status_code == 200
    assert novo.get("/api/apartments/requests/mine").json() == []
    assert novo.post("/api/apartments/join", json={"code": apt["invite_code"]}).status_code == 429
    clock.set_now(clock.now() + timedelta(hours=25))
    assert novo.post("/api/apartments/join", json={"code": apt["invite_code"]}).status_code == 202


def test_cancel_my_request(make_user):
    admin, apt, base = make_apt(make_user, join_approval=True)
    novo = make_user("Novo")
    novo.post("/api/apartments/join", json={"code": apt["invite_code"]})
    mine = novo.get("/api/apartments/requests/mine").json()[0]["id"]
    assert novo.delete(f"/api/apartments/requests/mine/{mine}").status_code == 204
    assert admin.get(f"{base}/requests").json() == []


def test_locked_apartment_lets_nobody_in(make_user):
    admin, apt, base = make_apt(make_user)
    r = admin.patch(base, json={"locked": True})
    assert r.json()["locked"] is True
    novo = make_user("Novo")
    r = novo.post("/api/apartments/join", json={"code": apt["invite_code"]})
    assert r.status_code == 403
    assert r.json()["detail"] == "Este apartamento não está aceitando novos moradores."
    admin.patch(base, json={"locked": False})
    assert novo.post("/api/apartments/join", json={"code": apt["invite_code"]}).status_code == 200


def test_without_approval_joins_directly(make_user):
    admin, apt, base = make_apt(make_user)
    r = make_user("Novo").post("/api/apartments/join", json={"code": apt["invite_code"]})
    assert r.status_code == 200
    assert r.json()["status"] == "joined" and r.json()["apartment"]["id"] == apt["id"]
