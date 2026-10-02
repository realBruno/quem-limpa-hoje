"""Testes puros do motor de escala (sem banco)."""

from datetime import date

from app.models import RotationUnit, RuleMode, RuleSlot, ScheduleRule
from app.scheduling import base_assignee, count_weekdays_between, occurrence_dates


def make_rule(mode, slots, days=(), offset=0, unit=RotationUnit.week, period=1, duration=1):
    r = ScheduleRule(
        id=1,
        apartment_id=1,
        name="r",
        template_ids=[1],
        mode=mode,
        days_of_week=list(days),
        duration_days=duration,
        rotation_unit=unit,
        period=period,
        offset=offset,
        anchor_date=date(2026, 9, 28),  # segunda
        valid_from=date(2026, 9, 28),
        valid_until=None,
    )
    r.slots = [RuleSlot(membership_id=m, position=i, weekday=w) for i, (m, w) in enumerate(slots)]
    return r


def test_count_weekdays_between():
    mon = date(2026, 9, 28)
    assert count_weekdays_between(mon, date(2026, 10, 5), [5, 6]) == 2
    assert count_weekdays_between(mon, date(2026, 10, 12), [0]) == 2
    assert count_weekdays_between(date(2026, 10, 12), mon, [0]) == -2
    assert count_weekdays_between(mon, mon, [0, 1, 2]) == 0


def test_fixed_mode_uses_each_persons_weekday():
    r = make_rule(RuleMode.fixed, [(10, 0), (11, 1), (12, 3), (13, 4)])
    days = occurrence_dates(r, date(2026, 9, 28), date(2026, 10, 4))
    assert [d.weekday() for d in days] == [0, 1, 3, 4]
    assert [base_assignee(r, d) for d in days] == [10, 11, 12, 13]


def test_weekend_and_bathroom_rotation_match_the_pdf():
    """O banheiro de quarta é de quem pega o fim de semana SEGUINTE."""
    people = [(1, None), (2, None), (3, None), (4, None)]
    weekend = make_rule(RuleMode.rotation, people, days=[5], duration=2)
    bath = make_rule(RuleMode.rotation, people, days=[2], offset=1)
    sats = occurrence_dates(weekend, date(2026, 9, 28), date(2026, 11, 30))
    weds = occurrence_dates(bath, date(2026, 9, 28), date(2026, 11, 30))
    weekend_people = [base_assignee(weekend, d) for d in sats]
    bath_people = [base_assignee(bath, d) for d in weds]
    assert weekend_people[:5] == [1, 2, 3, 4, 1]
    for k in range(len(bath_people) - 1):
        assert bath_people[k] == weekend_people[k + 1]


def test_rotation_every_two_weeks():
    r = make_rule(RuleMode.rotation, [(1, None), (2, None)], days=[5], period=2)
    sats = occurrence_dates(r, date(2026, 9, 28), date(2026, 10, 31))
    assert [base_assignee(r, d) for d in sats] == [1, 1, 2, 2, 1]


def test_rotation_by_occurrence():
    """Lixo seg/qua/sex passando a cada ocorrência."""
    r = make_rule(RuleMode.rotation, [(1, None), (2, None), (3, None)], days=[0, 2, 4], unit=RotationUnit.occurrence)
    days = occurrence_dates(r, date(2026, 9, 28), date(2026, 10, 9))
    assert [base_assignee(r, d) for d in days] == [1, 2, 3, 1, 2, 3]


def test_dates_before_anchor_still_rotate_consistently():
    r = make_rule(RuleMode.rotation, [(1, None), (2, None), (3, None)], days=[5])
    r.valid_from = date(2026, 1, 1)
    assert base_assignee(r, date(2026, 9, 26)) == 3  # sábado da semana anterior à âncora
