"""Suspender os dias de alguém (viagem): sai dos ciclos sem sair do apartamento.

Modelo república, hoje quarta 30/09/2026. Ordem dos rodízios: Aline, Lucas,
Bob, Carla. Fim de semana: 03/10 Aline, 10/10 Lucas, 17/10 Bob, 24/10 Carla.
Banheiro (quarta, quem pega o fim de semana seguinte): 07/10 Bob, 14/10 Carla.
Limpeza da semana: Aline seg, Lucas ter, Bob qui, Carla sex.
"""

from datetime import datetime, timezone

from app import clock


def member_id(client, base, name):
    return next(m["id"] for m in client.get(base).json()["members"] if m["name"] == name)


def who(client, base, start, end):
    s = client.get(f"{base}/schedule", params={"start": start, "end": end}).json()
    return {(d["rule_name"], d["date"]): d["assignee"]["name"] if d["assignee"] else None for d in s if not d["cancelled"]}


def test_cycles_recalculate_without_the_absent_person(republica):
    base, p = republica["base"], republica["people"]
    lucas = member_id(p["Lucas"], base, "Lucas")
    r = p["Lucas"].post(f"{base}/members/{lucas}/absences", json={"start": "2026-10-05", "end": "2026-10-18"})
    assert r.status_code == 200
    me = next(m for m in r.json()["members"] if m["name"] == "Lucas")
    assert me["absences"][0]["start"] == "2026-10-05" and me["absences"][0]["end"] == "2026-10-18"

    s = who(p["Aline"], base, "2026-10-05", "2026-10-25")
    # Durante a viagem, os rodízios giram só entre Aline, Bob e Carla...
    assert s[("Fim de semana", "2026-10-10")] == "Bob"
    assert s[("Fim de semana", "2026-10-17")] == "Carla"
    assert s[("Banheiro", "2026-10-07")] == "Carla"
    assert s[("Banheiro", "2026-10-14")] == "Aline"
    # ...e a terça do Lucas não acontece
    assert ("Limpeza da semana", "2026-10-06") not in s
    assert ("Limpeza da semana", "2026-10-13") not in s
    assert "Lucas" not in {v for (_, d), v in s.items() if d <= "2026-10-18"}
    # Quando ele volta, tudo segue a ordem normal
    assert s[("Limpeza da semana", "2026-10-20")] == "Lucas"
    assert s[("Fim de semana", "2026-10-24")] == "Carla"
    # O passado não muda
    assert who(p["Aline"], base, "2026-10-03", "2026-10-03")[("Fim de semana", "2026-10-03")] == "Aline"


def test_absence_until_further_notice_and_coming_back_early(republica):
    base, p = republica["base"], republica["people"]
    lucas = member_id(p["Lucas"], base, "Lucas")
    r = p["Lucas"].post(f"{base}/members/{lucas}/absences", json={"start": "2026-10-05"})
    absence = next(m for m in r.json()["members"] if m["name"] == "Lucas")["absences"][0]
    assert absence["end"] is None
    assert ("Limpeza da semana", "2026-11-03") not in who(p["Aline"], base, "2026-11-02", "2026-11-08")

    # Voltou na segunda 12/10: a ausência termina ontem e ele reaparece
    clock.set_now(datetime(2026, 10, 12, 13, 0, tzinfo=timezone.utc))
    r = p["Lucas"].delete(f"{base}/members/{lucas}/absences/{absence['id']}")
    assert r.status_code == 200
    assert who(p["Aline"], base, "2026-10-13", "2026-10-13")[("Limpeza da semana", "2026-10-13")] == "Lucas"
    # Os dias em que esteve fora continuam como foram
    assert ("Limpeza da semana", "2026-10-06") not in who(p["Aline"], base, "2026-10-06", "2026-10-06")


def test_future_absence_can_be_cancelled(republica):
    base, p = republica["base"], republica["people"]
    bob = member_id(p["Bob"], base, "Bob")
    r = p["Bob"].post(f"{base}/members/{bob}/absences", json={"start": "2026-11-01", "end": "2026-11-10"})
    aid = next(m for m in r.json()["members"] if m["name"] == "Bob")["absences"][0]["id"]
    r = p["Bob"].delete(f"{base}/members/{bob}/absences/{aid}")
    assert next(m for m in r.json()["members"] if m["name"] == "Bob")["absences"] == []


def test_who_can_suspend(republica):
    base, p = republica["base"], republica["people"]
    bob = member_id(p["Bob"], base, "Bob")
    body = {"start": "2026-10-05", "end": "2026-10-10"}
    assert p["Carla"].post(f"{base}/members/{bob}/absences", json=body).status_code == 403
    assert p["Aline"].post(f"{base}/members/{bob}/absences", json=body).status_code == 200  # admin


def test_invalid_periods(republica):
    base, p = republica["base"], republica["people"]
    bob = member_id(p["Bob"], base, "Bob")
    url = f"{base}/members/{bob}/absences"
    assert p["Bob"].post(url, json={"start": "2026-09-29"}).status_code == 400  # passado
    assert p["Bob"].post(url, json={"start": "2026-10-10", "end": "2026-10-05"}).status_code == 400
    assert p["Bob"].post(url, json={"start": "2026-10-05", "end": "2026-10-10"}).status_code == 200
    assert p["Bob"].post(url, json={"start": "2026-10-08", "end": "2026-10-20"}).status_code == 400  # sobrepõe


def test_absence_drops_commitments_in_the_period(republica):
    base, p = republica["base"], republica["people"]
    rid = next(r["id"] for r in p["Bob"].get(f"{base}/rules").json() if r["name"] == "Limpeza da semana")
    # Carla pede cobertura da sexta 09/10 e o Bob aceita
    sw = p["Carla"].post(f"{base}/swaps", json={"kind": "cover", "rule_id": rid, "date": "2026-10-09"}).json()
    assert p["Bob"].post(f"{base}/swaps/{sw['id']}/accept").status_code == 200
    # Depois o Bob viaja: a sexta volta para a Carla
    bob = member_id(p["Bob"], base, "Bob")
    p["Bob"].post(f"{base}/members/{bob}/absences", json={"start": "2026-10-05", "end": "2026-10-11"})
    assert who(p["Carla"], base, "2026-10-09", "2026-10-09")[("Limpeza da semana", "2026-10-09")] == "Carla"


def test_who_is_next_counts_only_who_is_home(republica):
    base, p = republica["base"], republica["people"]
    lucas = member_id(p["Lucas"], base, "Lucas")
    carla = member_id(p["Aline"], base, "Carla")
    p["Lucas"].post(f"{base}/members/{lucas}/absences", json={"start": "2026-10-05", "end": "2026-10-18"})
    clock.set_now(datetime(2026, 10, 6, 13, 0, tzinfo=timezone.utc))  # terça, Lucas fora
    rules = {r["name"]: r for r in p["Aline"].get(f"{base}/rules").json()}
    weekend, bath = rules["Fim de semana"], rules["Banheiro"]
    assert weekend["next_person"] == "Bob"  # sem o Lucas: Aline, Bob, Carla

    # Quem está fora não pode ser o próximo
    r = p["Aline"].post(f"{base}/rules/{weekend['id']}/current-person", json={"membership_id": lucas})
    assert r.status_code == 400 and "fora" in r.json()["detail"]

    r = p["Aline"].post(
        f"{base}/rules/{weekend['id']}/current-person",
        json={"membership_id": carla, "linked_rule_ids": [bath["id"]]},
    )
    assert r.status_code == 200 and r.json()["next_person"] == "Carla"
    s = who(p["Aline"], base, "2026-10-07", "2026-10-25")
    assert s[("Fim de semana", "2026-10-10")] == "Carla"
    assert s[("Fim de semana", "2026-10-17")] == "Aline"
    # O banheiro continua com quem pega o fim de semana seguinte
    assert s[("Banheiro", "2026-10-07")] == s[("Fim de semana", "2026-10-17")]
    # Na volta do Lucas, o revezamento segue (com o mesmo ajuste)
    assert s[("Fim de semana", "2026-10-24")] in {"Aline", "Lucas", "Bob", "Carla"}
