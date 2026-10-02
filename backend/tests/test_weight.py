"""Peso das tarefas e placar dos últimos 30 dias."""

from datetime import datetime, timezone

from app import clock


def rid(client, base, name):
    return next(r["id"] for r in client.get(f"{base}/rules").json() if r["name"] == name)


def complete(client, base, rule_id, day):
    for item in client.get(f"{base}/duties/{rule_id}/{day}").json()["items"]:
        client.put(f"{base}/duties/{rule_id}/{day}/items/{item['id']}", json={"checked": True})


def test_weight_is_saved_and_versioned(republica):
    base, p = republica["base"], republica["people"]
    bath = rid(p["Aline"], base, "Banheiro")
    r = p["Aline"].patch(f"{base}/rules/{bath}", json={"weight": 3})
    assert r.status_code == 200 and r.json()["weight"] == 3
    assert p["Aline"].patch(f"{base}/rules/{bath}", json={"weight": 9}).status_code == 422


def test_scoreboard_counts_completed_duties_by_weight(republica):
    base, p = republica["base"], republica["people"]
    bath = rid(p["Aline"], base, "Banheiro")
    p["Aline"].patch(f"{base}/rules/{bath}", json={"weight": 3})
    weekly = rid(p["Bob"], base, "Limpeza da semana")
    # Quarta 30/09: banheiro do Lucas (peso 3), feito
    complete(p["Lucas"], base, bath, "2026-09-30")
    # Quinta 01/10: limpeza do Bob (peso 1), feita; sexta 02/10: da Carla, não feita
    clock.set_now(datetime(2026, 10, 1, 13, 0, tzinfo=timezone.utc))
    complete(p["Bob"], base, weekly, "2026-10-01")
    clock.set_now(datetime(2026, 10, 3, 13, 0, tzinfo=timezone.utc))  # sábado
    board = {s["name"]: s for s in p["Aline"].get(f"{base}/scoreboard").json()["scores"]}
    assert (board["Lucas"]["points"], board["Lucas"]["done"]) == (3, 1)
    assert (board["Bob"]["points"], board["Bob"]["done"]) == (1, 1)
    assert (board["Carla"]["points"], board["Carla"]["missed"]) == (0, 1)
    order = [s["name"] for s in p["Aline"].get(f"{base}/scoreboard").json()["scores"]]
    assert order[0] == "Lucas"
