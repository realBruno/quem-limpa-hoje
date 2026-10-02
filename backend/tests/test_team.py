"""Tarefas em dupla: mais de uma pessoa por vez no revezamento."""

from datetime import date, datetime, timezone

from app import clock
from app.models import Recurrence, RotationUnit, RuleMode, RuleSlot, ScheduleRule
from app.scheduling import base_assignee, base_team, occurrence_dates


def rule(people, size, days=(5,)):
    r = ScheduleRule(
        id=1, apartment_id=1, name="r", template_ids=[1], mode=RuleMode.rotation, days_of_week=list(days),
        duration_days=1, recurrence=Recurrence.weekly, every=1, month_day=None, month_week=None,
        rotation_unit=RotationUnit.occurrence, period=1, offset=0, team_size=size,
        anchor_date=date(2026, 9, 28), valid_from=date(2026, 9, 28), valid_until=None,
    )
    r.slots = [RuleSlot(membership_id=m, position=i, weekday=None) for i, m in enumerate(people)]
    return r


def teams(r, n=4):
    ds = list(occurrence_dates(r, date(2026, 9, 28), date(2026, 12, 31)))[:n]
    return [tuple(base_team(r, d)) for d in ds]


def test_order_moves_in_steps_of_team_size():
    assert teams(rule([1, 2, 3, 4], 2)) == [(1, 2), (3, 4), (1, 2), (3, 4)]
    # Com 3 pessoas em dupla, todo mundo faz com todo mundo
    assert teams(rule([1, 2, 3], 2)) == [(1, 2), (3, 1), (2, 3), (1, 2)]
    # Mais pessoas por vez do que participantes: todo mundo, sem repetir (quem vem primeiro alterna)
    assert teams(rule([1, 2], 3)) == [(1, 2), (2, 1), (1, 2), (2, 1)]
    # Uma pessoa por vez continua igual
    r = rule([1, 2, 3], 1)
    assert teams(r) == [(1,), (2,), (3,), (1,)]
    assert base_assignee(r, date(2026, 10, 10)) == 2


def test_away_person_leaves_the_team():
    r = rule([1, 2, 3, 4], 2)
    away = lambda m, d: m == 2  # noqa: E731
    assert base_team(r, date(2026, 10, 3), away) == [1, 3]


def mid(client, base, name):
    return next(m["id"] for m in client.get(base).json()["members"] if m["name"] == name)


def setup(republica, size=2):
    """Só a tarefa em dupla no apartamento (as outras são encerradas antes de começar)."""
    base, p = republica["base"], republica["people"]
    rules = p["Aline"].get(f"{base}/rules").json()
    tpl = rules[0]["template_ids"]
    for r in rules:
        assert p["Aline"].delete(f"{base}/rules/{r['id']}").status_code == 204
    r = p["Aline"].post(f"{base}/rules", json={
        "name": "Faxina geral", "template_ids": tpl, "mode": "rotation", "days_of_week": [5],
        "rotation_unit": "occurrence", "team_size": size,
        "slots": [{"membership_id": mid(p["Aline"], base, n)} for n in ("Aline", "Lucas", "Bob", "Carla")],
    })
    assert r.status_code == 201, r.text
    return r.json()


def day(client, base, rule_id, d):
    return client.get(f"{base}/duties/{rule_id}/{d}").json()


def test_schedule_shows_everyone_of_the_turn(republica):
    base, p = republica["base"], republica["people"]
    rule = setup(republica)
    assert rule["team_size"] == 2 and rule["next_person"] == "Aline e Lucas"
    sched = p["Bob"].get(f"{base}/schedule?start=2026-10-03&end=2026-10-17").json()
    got = [(d["date"], d["assignee"]["name"], [x["name"] for x in d["partners"]]) for d in sched]
    assert got == [("2026-10-03", "Aline", ["Lucas"]), ("2026-10-10", "Bob", ["Carla"]), ("2026-10-17", "Aline", ["Lucas"])]
    lucas = p["Lucas"].get(f"{base}/schedule?start=2026-10-03&end=2026-10-03").json()[0]
    assert lucas["is_mine"] and lucas["is_partner"]
    # A próxima vez do Lucas aparece em Hoje
    assert p["Lucas"].get(f"{base}/today").json()["my_next"]["date"] == "2026-10-03"


def test_anyone_of_the_turn_checks_items_and_both_score(republica):
    base, p = republica["base"], republica["people"]
    rule = setup(republica)
    clock.set_now(datetime(2026, 10, 3, 13, 0, tzinfo=timezone.utc))
    detail = day(p["Lucas"], base, rule["id"], "2026-10-03")
    assert detail["can_check"] and not day(p["Bob"], base, rule["id"], "2026-10-03")["can_check"]
    items = detail["items"]
    assert items
    for it in items:
        r = p["Lucas"].put(f"{base}/duties/{rule['id']}/2026-10-03/items/{it['id']}", json={"checked": True})
        assert r.status_code == 200, r.text
    assert p["Bob"].put(f"{base}/duties/{rule['id']}/2026-10-03/items/{items[0]['id']}", json={"checked": False}).status_code == 403
    clock.set_now(datetime(2026, 10, 4, 13, 0, tzinfo=timezone.utc))
    board = {s["name"]: s for s in p["Aline"].get(f"{base}/scoreboard").json()["scores"]}
    assert (board["Aline"]["done"], board["Lucas"]["done"], board["Bob"]["done"]) == (1, 1, 0)


def test_only_the_first_person_asks_for_a_swap(republica):
    base, p = republica["base"], republica["people"]
    rule = setup(republica)
    body = {"kind": "cover", "rule_id": rule["id"], "date": "2026-10-03"}
    r = p["Lucas"].post(f"{base}/swaps", json=body)
    assert r.status_code == 400 and "primeira pessoa" in r.json()["detail"]
    assert p["Aline"].post(f"{base}/swaps", json=body).status_code == 201


def test_who_is_next_moves_the_whole_turn(republica):
    base, p = republica["base"], republica["people"]
    rule = setup(republica)
    r = p["Aline"].post(f"{base}/rules/{rule['id']}/current-person", json={"membership_id": mid(p["Aline"], base, "Bob")})
    assert r.status_code == 200, r.text
    assert r.json()["next_person"] == "Bob e Carla"


def test_partner_is_told_about_feedback_and_can_reply(republica):
    base, p = republica["base"], republica["people"]
    rule = setup(republica)
    p["Aline"].patch(base, json={"feedback_anonymous": False})  # com nome: publica na hora
    clock.set_now(datetime(2026, 10, 4, 13, 0, tzinfo=timezone.utc))
    r = p["Bob"].post(f"{base}/feedback", json={"rule_id": rule["id"], "date": "2026-10-03", "text": "Faltou o box"})
    assert r.status_code == 201, r.text
    assert p["Lucas"].get(f"{base}/today").json()["new_feedback"] == 1
    fid = p["Lucas"].get(f"{base}/feedback").json()[0]["id"]
    assert p["Lucas"].post(f"{base}/feedback/{fid}/reply", json={"text": "Fiz sim"}).status_code == 200
    assert p["Carla"].post(f"{base}/feedback/{fid}/reply", json={"text": "?"}).status_code == 403


def test_team_size_only_in_rotation(republica):
    base, p = republica["base"], republica["people"]
    tpl = p["Aline"].get(f"{base}/rules").json()[0]["template_ids"]
    r = p["Aline"].post(f"{base}/rules", json={"name": "F", "template_ids": tpl, "mode": "fixed", "team_size": 3})
    assert r.status_code == 201 and r.json()["team_size"] == 1
    r = p["Aline"].post(f"{base}/rules", json={"name": "G", "template_ids": tpl, "mode": "rotation",
                                               "days_of_week": [0], "team_size": 5})
    assert r.status_code == 422
