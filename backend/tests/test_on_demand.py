"""Tarefas sem dia marcado ("quando precisar"): quem fizer registra "eu fiz"."""

from datetime import datetime, timedelta, timezone

from app import clock
from tests.conftest import DEFAULT_NOW


def mid(client, base, name):
    return next(m["id"] for m in client.get(base).json()["members"] if m["name"] == name)


def create(republica, people=("Lucas", "Bob", "Carla"), **extra):
    base, p = republica["base"], republica["people"]
    body = {
        "name": "Lixo", "mode": "on_demand", "weight": 2,
        "slots": [{"membership_id": mid(p["Aline"], base, n)} for n in people],
        **extra,
    }
    r = p["Aline"].post(f"{base}/rules", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def at(minutes=0, hours=0, days=0):
    clock.set_now(DEFAULT_NOW + timedelta(minutes=minutes, hours=hours, days=days))


def test_on_demand_has_no_schedule_and_ignores_schedule_fields(republica):
    base, p = republica["base"], republica["people"]
    tpl = p["Aline"].get(f"{base}/rules").json()[0]["template_ids"][:1]
    rule = create(republica, days_of_week=[2], recurrence="monthly_day", month_day=10, every=3, template_ids=tpl)
    assert (rule["days_of_week"], rule["recurrence"], rule["every"], rule["month_day"]) == ([], "weekly", 1, None)
    assert rule["template_ids"] == []  # sem checklist
    # As outras tarefas continuam exigindo pelo menos uma checklist
    r = p["Aline"].post(f"{base}/rules", json={"name": "Y", "mode": "rotation", "days_of_week": [0]})
    assert r.status_code == 400 and "checklist" in r.json()["detail"]
    assert rule["next_date"] is None
    info = rule["on_demand"]
    assert info["suggested"]["name"] == "Lucas"  # ninguém fez ainda: o primeiro da lista
    assert info["last_name"] is None and [c["count"] for c in info["counts"]] == [0, 0, 0]
    # Não aparece na escala
    duties = p["Lucas"].get(f"{base}/schedule?start=2026-09-28&end=2026-11-28").json()
    assert duties and all(d["rule_id"] != rule["id"] for d in duties)
    # As outras tarefas não ganham o campo
    assert all(r["on_demand"] is None for r in p["Lucas"].get(f"{base}/rules").json() if r["id"] != rule["id"])


def test_done_moves_the_suggestion_and_blocks_double_taps(republica):
    base, p = republica["base"], republica["people"]
    rule = create(republica)
    r = p["Lucas"].post(f"{base}/rules/{rule['id']}/done")
    assert r.status_code == 201, r.text
    info = r.json()["on_demand"]
    assert info["suggested"]["name"] == "Bob"
    assert info["last_name"] == "Lucas" and info["my_recent_log_id"] is not None
    # Bob vê o registro do Lucas, mas não pode desfazê-lo
    seen = next(x for x in p["Bob"].get(f"{base}/rules").json() if x["id"] == rule["id"])["on_demand"]
    assert seen["my_recent_log_id"] is None
    # Dois toques seguidos (mesmo de pessoas diferentes) não viram dois registros
    r = p["Bob"].post(f"{base}/rules/{rule['id']}/done")
    assert r.status_code == 400 and "Lucas registrou" in r.json()["detail"]
    at(minutes=11)
    assert p["Bob"].post(f"{base}/rules/{rule['id']}/done").json()["on_demand"]["suggested"]["name"] == "Carla"


def test_suggestion_tie_goes_to_who_did_it_longest_ago(republica):
    base, p = republica["base"], republica["people"]
    rule = create(republica)
    for i, name in enumerate(("Carla", "Bob", "Lucas")):
        at(hours=i)
        assert p[name].post(f"{base}/rules/{rule['id']}/done").status_code == 201
    # Todos com 1: a vez é de quem fez há mais tempo
    info = p["Bob"].get(f"{base}/rules").json()
    assert next(x for x in info if x["id"] == rule["id"])["on_demand"]["suggested"]["name"] == "Carla"


def test_suggestion_skips_who_is_away(republica):
    base, p = republica["base"], republica["people"]
    rule = create(republica)
    lucas = mid(p["Lucas"], base, "Lucas")
    p["Lucas"].post(f"{base}/members/{lucas}/absences", json={"start": "2026-09-30", "end": "2026-10-10"})
    info = next(x for x in p["Bob"].get(f"{base}/rules").json() if x["id"] == rule["id"])["on_demand"]
    assert info["suggested"]["name"] == "Bob"


def test_only_participants_and_only_on_demand_rules(republica):
    base, p = republica["base"], republica["people"]
    rule = create(republica)
    r = p["Aline"].post(f"{base}/rules/{rule['id']}/done")
    assert r.status_code == 400 and "não participa" in r.json()["detail"]
    weekly = next(x["id"] for x in p["Aline"].get(f"{base}/rules").json() if x["name"] == "Limpeza da semana")
    assert p["Aline"].post(f"{base}/rules/{weekly}/done").status_code == 400
    # Participantes repetidos
    r = p["Aline"].post(f"{base}/rules", json={
        "name": "X", "template_ids": rule["template_ids"], "mode": "on_demand",
        "slots": [{"membership_id": rule["slots"][0]["membership_id"]}] * 2,
    })
    assert r.status_code == 400


def test_undo_own_within_24h_or_admin(republica):
    base, p = republica["base"], republica["people"]
    rule = create(republica)
    log = p["Lucas"].post(f"{base}/rules/{rule['id']}/done").json()["on_demand"]["my_recent_log_id"]
    assert p["Bob"].delete(f"{base}/rules/{rule['id']}/done/{log}").status_code == 403
    r = p["Lucas"].delete(f"{base}/rules/{rule['id']}/done/{log}")
    assert r.status_code == 200 and r.json()["on_demand"]["last_name"] is None
    assert p["Lucas"].delete(f"{base}/rules/{rule['id']}/done/{log}").status_code == 404
    # Depois de 24 h só o admin desfaz
    log = p["Lucas"].post(f"{base}/rules/{rule['id']}/done").json()["on_demand"]["my_recent_log_id"]
    at(hours=25)
    assert p["Lucas"].delete(f"{base}/rules/{rule['id']}/done/{log}").status_code == 403
    assert p["Aline"].delete(f"{base}/rules/{rule['id']}/done/{log}").status_code == 200


def test_history_follows_new_versions_and_counts_on_scoreboard(republica):
    base, p = republica["base"], republica["people"]
    rule = create(republica)
    p["Lucas"].post(f"{base}/rules/{rule['id']}/done")
    at(days=2)  # sexta: mudar a tarefa cria uma versão nova
    new = p["Aline"].patch(f"{base}/rules/{rule['id']}", json={"name": "Tirar o lixo", "every": 4})
    assert new.status_code == 200, new.text
    new = new.json()
    assert new["id"] != rule["id"] and new["every"] == 1
    assert new["on_demand"]["last_name"] == "Lucas"
    assert {c["name"]: c["count"] for c in new["on_demand"]["counts"]}["Lucas"] == 1
    # A versão antiga não aceita mais registros
    assert p["Bob"].post(f"{base}/rules/{rule['id']}/done").status_code == 400
    assert p["Bob"].post(f"{base}/rules/{new['id']}/done").status_code == 201
    board = {s["name"]: s for s in p["Aline"].get(f"{base}/scoreboard").json()["scores"]}
    assert (board["Lucas"]["points"], board["Lucas"]["done"]) >= (2, 1)
    assert (board["Bob"]["points"], board["Bob"]["done"]) >= (2, 1)
    # Depois de 30 dias o registro sai da contagem da vez
    clock.set_now(datetime(2026, 11, 3, 13, 0, tzinfo=timezone.utc))
    info = next(x for x in p["Bob"].get(f"{base}/rules").json() if x["id"] == new["id"])["on_demand"]
    assert {c["name"]: c["count"] for c in info["counts"]} == {"Lucas": 0, "Bob": 0, "Carla": 0}
    assert info["last_name"] == "Bob"
