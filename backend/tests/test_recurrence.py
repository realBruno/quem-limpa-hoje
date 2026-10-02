"""Frequência livre: a cada N semanas e mensal (dia do mês ou N-ésimo dia da semana)."""

from datetime import date

from app.models import Recurrence, RotationUnit, RuleMode, RuleSlot, ScheduleRule
from app.scheduling import base_assignee, occurrence_dates


def rule(days=(), recurrence=Recurrence.weekly, every=1, month_day=None, month_week=None,
         people=(1,), unit=RotationUnit.occurrence):
    r = ScheduleRule(
        id=1, apartment_id=1, name="r", template_ids=[1], mode=RuleMode.rotation, days_of_week=list(days),
        duration_days=1, recurrence=recurrence, every=every, month_day=month_day, month_week=month_week,
        rotation_unit=unit, period=1, offset=0,
        anchor_date=date(2026, 9, 28), valid_from=date(2026, 9, 28), valid_until=None,
    )
    r.slots = [RuleSlot(membership_id=m, position=i, weekday=None) for i, m in enumerate(people)]
    return r


def dates(r, start="2026-09-28", end="2027-03-31"):
    return [d.isoformat() for d in occurrence_dates(r, date.fromisoformat(start), date.fromisoformat(end))]


def test_every_two_weeks():
    r = rule(days=[2], every=2, people=(1, 2))  # quarta, a cada 2 semanas
    assert dates(r, end="2026-11-01") == ["2026-09-30", "2026-10-14", "2026-10-28"]
    # Passa para a próxima pessoa a cada vez que acontece
    assert [base_assignee(r, date.fromisoformat(d)) for d in dates(r, end="2026-11-01")] == [1, 2, 1]


def test_every_two_weeks_same_person_all_week():
    r = rule(days=[0, 3], every=2, people=(1, 2), unit=RotationUnit.week)  # seg e qui, quinzenal
    got = [(d, base_assignee(r, date.fromisoformat(d))) for d in dates(r, end="2026-10-25")]
    assert got == [("2026-09-28", 1), ("2026-10-01", 1), ("2026-10-12", 2), ("2026-10-15", 2)]


def test_monthly_day_31_falls_on_last_day_of_short_months():
    r = rule(recurrence=Recurrence.monthly_day, month_day=31)
    assert dates(r) == ["2026-09-30", "2026-10-31", "2026-11-30", "2026-12-31", "2027-01-31", "2027-02-28", "2027-03-31"]


def test_every_three_months():
    r = rule(recurrence=Recurrence.monthly_day, month_day=5, every=3, people=(1, 2))
    got = dates(r, end="2027-06-30")
    assert got == ["2026-12-05", "2027-03-05", "2027-06-05"]  # a âncora é setembro: set, dez, mar, jun
    assert [base_assignee(r, date.fromisoformat(d)) for d in got] == [2, 1, 2]


def test_first_saturday_and_last_friday():
    first_sat = rule(days=[5], recurrence=Recurrence.monthly_weekday, month_week=1)
    assert dates(first_sat, end="2026-12-31") == ["2026-10-03", "2026-11-07", "2026-12-05"]
    last_fri = rule(days=[4], recurrence=Recurrence.monthly_weekday, month_week=-1)
    assert dates(last_fri, end="2026-12-31") == ["2026-10-30", "2026-11-27", "2026-12-25"]


def test_monthly_rotation_one_person_per_month():
    r = rule(recurrence=Recurrence.monthly_day, month_day=10, people=(1, 2, 3))
    assert [base_assignee(r, date.fromisoformat(d)) for d in dates(r, end="2027-01-31")] == [2, 3, 1, 2]


# ---------- API ----------


def api_setup(make_user):
    ana = make_user("Ana")
    apt = ana.post("/api/apartments", json={"name": "Casa", "preset": "vazio"}).json()
    base = f"/api/apartments/{apt['id']}"
    tpl = ana.post(f"{base}/checklists", json={"name": "Geladeira", "items": [{"text": "Jogar fora o vencido"}]}).json()
    return ana, base, {"name": "Geladeira", "template_ids": [tpl["id"]], "mode": "rotation",
                       "slots": [{"membership_id": apt["me"]["id"]}]}


def test_api_monthly_rule(make_user):
    ana, base, body = api_setup(make_user)
    r = ana.post(f"{base}/rules", json={**body, "recurrence": "monthly_weekday", "month_week": 1, "days_of_week": [5]})
    assert r.status_code == 201, r.text
    assert r.json()["next_date"] == "2026-10-03"
    s = ana.get(f"{base}/schedule", params={"start": "2026-10-01", "end": "2026-11-30"}).json()
    assert [d["date"] for d in s] == ["2026-10-03", "2026-11-07"]
    far = ana.post(f"{base}/rules", json={**body, "name": "Cortinas", "recurrence": "monthly_day", "month_day": 15, "every": 6})
    assert far.json()["next_date"] == "2026-10-15"


def test_api_recurrence_validation(make_user):
    ana, base, body = api_setup(make_user)
    assert ana.post(f"{base}/rules", json={**body, "recurrence": "monthly_day"}).status_code == 400  # sem dia
    two_days = {**body, "recurrence": "monthly_weekday", "month_week": 1, "days_of_week": [5, 6]}
    assert ana.post(f"{base}/rules", json=two_days).status_code == 400
    fixed = {**body, "mode": "fixed", "recurrence": "monthly_day", "month_day": 1}
    assert ana.post(f"{base}/rules", json=fixed).status_code == 400
