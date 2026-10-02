"""Tarefas de dia fixo: uma pessoa pode ter mais de um dia.

Modelo pronto: Aline seg, Lucas ter, Bob qui, Carla sex. Quarta, sábado e
domingo estão livres. Hoje é quarta, 30/09/2026.
"""


def weekly(client, base):
    return next(r for r in client.get(f"{base}/rules").json() if r["name"] == "Limpeza da semana")


def days_of(rule, name):
    return sorted(s["weekday"] for s in rule["slots"] if s["name"] == name and s["weekday"] is not None)


def test_pick_more_than_one_day(republica):
    base, p = republica["base"], republica["people"]
    rid = weekly(p["Bob"], base)["id"]
    r = p["Bob"].put(f"{base}/rules/{rid}/my-day", json={"weekdays": [3, 5]})  # qui + sáb
    assert r.status_code == 200
    assert days_of(r.json(), "Bob") == [3, 5]
    s = p["Bob"].get(f"{base}/schedule", params={"start": "2026-10-05", "end": "2026-10-11"}).json()
    bob = [d["date"] for d in s if d["rule_name"] == "Limpeza da semana" and d["assignee"]["name"] == "Bob"]
    assert bob == ["2026-10-08", "2026-10-10"]


def test_cannot_take_someone_elses_day(republica):
    base, p = republica["base"], republica["people"]
    rid = weekly(p["Bob"], base)["id"]
    assert p["Bob"].put(f"{base}/rules/{rid}/my-day", json={"weekdays": [3, 4]}).status_code == 400  # sex é da Carla


def test_clear_all_days(republica):
    base, p = republica["base"], republica["people"]
    rid = weekly(p["Bob"], base)["id"]
    r = p["Bob"].put(f"{base}/rules/{rid}/my-day", json={"weekdays": []}).json()
    assert days_of(r, "Bob") == []
    assert any(s["name"] == "Bob" and s["weekday"] is None for s in r["slots"])  # continua na tarefa, sem dia


def test_old_single_day_format_still_works(republica):
    base, p = republica["base"], republica["people"]
    rid = weekly(p["Bob"], base)["id"]
    r = p["Bob"].put(f"{base}/rules/{rid}/my-day", json={"weekday": 2}).json()
    assert days_of(r, "Bob") == [2]


def test_admin_sets_several_days_but_never_the_same_day_twice(republica):
    base, p = republica["base"], republica["people"]
    rule = weekly(p["Aline"], base)
    ids = {s["name"]: s["membership_id"] for s in rule["slots"]}
    slots = [
        {"membership_id": ids["Aline"], "weekday": 0}, {"membership_id": ids["Aline"], "weekday": 2},
        {"membership_id": ids["Lucas"], "weekday": 1}, {"membership_id": ids["Bob"], "weekday": 3},
        {"membership_id": ids["Carla"], "weekday": 4},
    ]
    r = p["Aline"].patch(f"{base}/rules/{rule['id']}", json={"slots": slots})
    assert r.status_code == 200 and days_of(r.json(), "Aline") == [0, 2]
    clash = slots + [{"membership_id": ids["Bob"], "weekday": 0}]
    assert p["Aline"].patch(f"{base}/rules/{rule['id']}", json={"slots": clash}).status_code == 400


def test_rotation_still_has_each_person_once(republica):
    base, p = republica["base"], republica["people"]
    rule = next(r for r in p["Aline"].get(f"{base}/rules").json() if r["name"] == "Fim de semana")
    slots = [{"membership_id": s["membership_id"]} for s in rule["slots"]]
    r = p["Aline"].patch(f"{base}/rules/{rule['id']}", json={"slots": slots + slots[:1]})
    assert r.status_code == 400
