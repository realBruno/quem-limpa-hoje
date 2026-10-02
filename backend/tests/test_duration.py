"""Duração livre (1 a 7 dias) e vezes que não se sobrepõem."""


def setup(make_user):
    ana = make_user("Ana")
    apt = ana.post("/api/apartments", json={"name": "Casa"}).json()
    base = f"/api/apartments/{apt['id']}"
    tpl = ana.get(f"{base}/checklists").json()[0]["id"]
    return ana, base, tpl, apt["me"]["id"]


def rule(name, days, duration, tpl, me):
    return {"name": name, "template_ids": [tpl], "mode": "rotation", "days_of_week": days,
            "duration_days": duration, "slots": [{"membership_id": me}]}


def test_any_duration_from_1_to_7(make_user):
    ana, base, tpl, me = setup(make_user)
    r = ana.post(f"{base}/rules", json=rule("Cozinha", [0], 4, tpl, me))  # seg a qui
    assert r.status_code == 201
    s = ana.get(f"{base}/schedule", params={"start": "2026-10-05", "end": "2026-10-11"}).json()
    d = next(x for x in s if x["rule_name"] == "Cozinha")
    assert (d["date"], d["end_date"]) == ("2026-10-05", "2026-10-08")


def test_overlapping_turns_are_rejected(make_user):
    ana, base, tpl, me = setup(make_user)
    assert ana.post(f"{base}/rules", json=rule("Sala", [0, 1], 3, tpl, me)).status_code == 400  # seg+ter, 3 dias
    assert ana.post(f"{base}/rules", json=rule("Sala", [0, 3], 3, tpl, me)).status_code == 201  # seg e qui, 3 dias cabe
    assert ana.post(f"{base}/rules", json=rule("Varanda", [6, 0], 2, tpl, me)).status_code == 400  # dom invade a seg
