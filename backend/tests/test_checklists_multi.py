"""Uma tarefa com várias checklists (ex.: Cozinha + Banheiro no mesmo dia)."""


def setup(make_user):
    admin = make_user("Ana")
    apt = admin.post("/api/apartments", json={"name": "Casa", "preset": "vazio"}).json()
    base = f"/api/apartments/{apt['id']}"
    me = admin.get(base).json()["me"]["id"]
    coz = admin.post(f"{base}/checklists", json={"name": "Cozinha", "items": [{"text": "Pia"}, {"text": "Fogão"}]}).json()
    ban = admin.post(f"{base}/checklists", json={"name": "Banheiro", "items": [{"text": "Box"}]}).json()
    rule = admin.post(f"{base}/rules", json={
        "name": "Faxina", "template_ids": [coz["id"], ban["id"]], "mode": "rotation",
        "days_of_week": [2], "slots": [{"membership_id": me}],
    })
    assert rule.status_code == 201, rule.text
    return admin, base, rule.json(), coz, ban


def test_rule_with_two_checklists(make_user):
    admin, base, rule, coz, ban = setup(make_user)
    assert [t["name"] for t in rule["templates"]] == ["Cozinha", "Banheiro"]
    detail = admin.get(f"{base}/duties/{rule['id']}/2026-09-30").json()
    assert [(i["template_name"], i["text"]) for i in detail["items"]] == [
        ("Cozinha", "Pia"), ("Cozinha", "Fogão"), ("Banheiro", "Box")]
    assert detail["duty"]["total"] == 3
    assert detail["duty"]["template_names"] == ["Cozinha", "Banheiro"]
    # Marcar um item da segunda checklist conta no progresso
    box = detail["items"][2]["id"]
    r = admin.put(f"{base}/duties/{rule['id']}/2026-09-30/items/{box}", json={"checked": True})
    assert r.status_code == 200 and r.json()["duty"]["checked"] == 1


def test_checklist_in_use_cannot_be_deleted(make_user):
    admin, base, rule, coz, ban = setup(make_user)
    assert admin.delete(f"{base}/checklists/{ban['id']}").status_code == 400


def test_edit_checklists_of_a_rule(make_user):
    admin, base, rule, coz, ban = setup(make_user)
    r = admin.patch(f"{base}/rules/{rule['id']}", json={"template_ids": [ban["id"]]})
    assert r.status_code == 200 and [t["name"] for t in r.json()["templates"]] == ["Banheiro"]
    assert admin.patch(f"{base}/rules/{rule['id']}", json={"template_ids": []}).status_code == 422
    dup = admin.patch(f"{base}/rules/{rule['id']}", json={"template_ids": [ban["id"], ban["id"]]})
    assert dup.status_code == 400
