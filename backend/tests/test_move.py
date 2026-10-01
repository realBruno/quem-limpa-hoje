"""Mudar a limpeza para outro dia livre da mesma semana, só naquela semana.

No modelo república, a "Limpeza da semana" tem Aline (seg), Lucas (ter),
Bob (qui) e Carla (sex): quarta, sábado e domingo ficam livres. Hoje é
quarta, 30/09/2026.
"""

from datetime import datetime, timezone

from app import clock


def rid(client, base, name="Limpeza da semana"):
    return next(r["id"] for r in client.get(f"{base}/rules").json() if r["name"] == name)


def day(client, base, rule, date):
    return client.get(f"{base}/duties/{rule}/{date}").json()


def week(client, base, start, end, rule_name="Limpeza da semana"):
    s = client.get(f"{base}/schedule", params={"start": start, "end": end}).json()
    return [d for d in s if d["rule_name"] == rule_name]


def test_move_to_a_free_day_of_the_same_week(republica):
    base, p = republica["base"], republica["people"]
    r = rid(p["Bob"], base)
    # Quinta 08/10 é do Bob; livres naquela semana: qua 07, sáb 10, dom 11
    assert day(p["Bob"], base, r, "2026-10-08")["move_options"] == ["2026-10-07", "2026-10-10", "2026-10-11"]

    moved = p["Bob"].put(f"{base}/duties/{r}/2026-10-08/move", json={"to": "2026-10-07"})
    assert moved.status_code == 200
    assert moved.json()["date"] == "2026-10-07"
    assert moved.json()["moved_from"] == "2026-10-08"
    assert moved.json()["assignee"]["name"] == "Bob"

    s = {d["date"]: d for d in week(p["Aline"], base, "2026-10-05", "2026-10-11")}
    assert s["2026-10-07"]["assignee"]["name"] == "Bob"
    assert s["2026-10-08"]["cancelled"] is True
    assert s["2026-10-08"]["moved_to"] == "2026-10-07"
    # Só naquela semana: na seguinte o Bob volta para quinta
    nxt = {d["date"]: d["assignee"]["name"] for d in week(p["Aline"], base, "2026-10-12", "2026-10-18")}
    assert nxt["2026-10-15"] == "Bob"
    assert "2026-10-14" not in nxt


def test_undo_and_move_again(republica):
    base, p = republica["base"], republica["people"]
    r = rid(p["Bob"], base)
    p["Bob"].put(f"{base}/duties/{r}/2026-10-08/move", json={"to": "2026-10-07"})
    # A partir do dia novo dá para mudar de novo...
    again = p["Bob"].put(f"{base}/duties/{r}/2026-10-07/move", json={"to": "2026-10-10"})
    assert again.status_code == 200 and again.json()["date"] == "2026-10-10"
    dates = {d["date"] for d in week(p["Bob"], base, "2026-10-05", "2026-10-11") if not d["cancelled"]}
    assert "2026-10-07" not in dates and "2026-10-10" in dates
    # ...ou voltar para a data original
    back = p["Bob"].put(f"{base}/duties/{r}/2026-10-10/move", json={"to": "2026-10-08"})
    assert back.status_code == 200
    s = {d["date"]: d for d in week(p["Bob"], base, "2026-10-05", "2026-10-11")}
    assert s["2026-10-08"]["cancelled"] is False and s["2026-10-08"]["moved_to"] is None
    assert "2026-10-10" not in s


def test_cannot_move_to_someone_elses_day_or_move_other_peoples_day(republica):
    base, p = republica["base"], republica["people"]
    r = rid(p["Bob"], base)
    taken = p["Bob"].put(f"{base}/duties/{r}/2026-10-08/move", json={"to": "2026-10-06"})  # terça do Lucas
    assert taken.status_code == 400
    other_week = p["Bob"].put(f"{base}/duties/{r}/2026-10-08/move", json={"to": "2026-10-14"})
    assert other_week.status_code == 400
    assert p["Carla"].put(f"{base}/duties/{r}/2026-10-08/move", json={"to": "2026-10-07"}).status_code == 400
    assert day(p["Carla"], base, r, "2026-10-08")["move_options"] == []
    # O admin pode mudar por alguém
    assert p["Aline"].put(f"{base}/duties/{r}/2026-10-08/move", json={"to": "2026-10-07"}).status_code == 200


def test_moved_day_works_like_any_other(republica):
    base, p = republica["base"], republica["people"]
    r = rid(p["Bob"], base)
    p["Bob"].put(f"{base}/duties/{r}/2026-10-08/move", json={"to": "2026-10-07"})
    clock.set_now(datetime(2026, 10, 7, 13, 0, tzinfo=timezone.utc))
    detail = day(p["Bob"], base, r, "2026-10-07")
    assert detail["can_check"] is True
    item = detail["items"][0]["id"]
    assert p["Bob"].put(f"{base}/duties/{r}/2026-10-07/items/{item}", json={"checked": True}).status_code == 200
    assert any(d["is_mine"] for d in p["Bob"].get(f"{base}/today").json()["duties"])
    # Depois de começar a limpeza, não muda mais
    assert day(p["Bob"], base, r, "2026-10-07")["move_options"] == []
    # Os outros podem apontar algo sobre o dia novo
    fb = p["Carla"].post(f"{base}/feedback", json={"rule_id": r, "date": "2026-10-07", "text": "Faltou o fogão"})
    assert fb.status_code == 201


def test_cannot_move_past_days(republica):
    base, p = republica["base"], republica["people"]
    r = rid(p["Bob"], base)
    clock.set_now(datetime(2026, 10, 9, 13, 0, tzinfo=timezone.utc))  # sexta
    assert p["Bob"].put(f"{base}/duties/{r}/2026-10-08/move", json={"to": "2026-10-10"}).status_code == 400


def test_rule_edit_in_the_middle_keeps_the_move(republica):
    base, p = republica["base"], republica["people"]
    r = rid(p["Aline"], base)
    # Segunda 05/10 da Aline vai para sábado 10/10
    assert p["Aline"].put(f"{base}/duties/{r}/2026-10-05/move", json={"to": "2026-10-10"}).status_code == 200
    # Na quarta, a regra é editada (vira uma versão nova a partir de hoje)
    clock.set_now(datetime(2026, 10, 7, 13, 0, tzinfo=timezone.utc))
    assert p["Aline"].patch(f"{base}/rules/{r}", json={"name": "Limpeza geral"}).status_code == 200
    s = p["Aline"].get(f"{base}/schedule", params={"start": "2026-10-05", "end": "2026-10-11"}).json()
    by_date = {(d["date"], d["rule_name"]): d for d in s}
    assert by_date[("2026-10-05", "Limpeza da semana")]["moved_to"] == "2026-10-10"
    sat = by_date[("2026-10-10", "Limpeza da semana")]
    assert sat["assignee"]["name"] == "Aline" and sat["moved_from"] == "2026-10-05"
    assert ("2026-10-12", "Limpeza geral") in {(d["date"], d["rule_name"]) for d in p["Aline"].get(
        f"{base}/schedule", params={"start": "2026-10-12", "end": "2026-10-12"}).json()}


def test_admin_override_blocked_on_moved_days(republica):
    base, p = republica["base"], republica["people"]
    r = rid(p["Bob"], base)
    p["Bob"].put(f"{base}/duties/{r}/2026-10-08/move", json={"to": "2026-10-07"})
    assert p["Aline"].put(f"{base}/duties/{r}/2026-10-07/override", json={"cancelled": True}).status_code == 400
