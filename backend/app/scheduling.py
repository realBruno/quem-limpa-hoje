"""Motor de escala: calcula quem limpa em cada dia a partir das regras.

Funções puras (sem banco) na primeira parte, para serem fáceis de testar.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .models import (
    ChecklistItem,
    DutyCheck,
    DutyOverride,
    RotationUnit,
    RuleMode,
    ScheduleRule,
)

WEEKDAYS_PT = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]


def monday_of(d: date) -> date:
    return d - timedelta(days=d.weekday())


def count_weekdays_between(a: date, b: date, days: Iterable[int]) -> int:
    """Quantas datas x com a <= x < b caem num dos dias da semana. Negativo se b < a."""
    if b < a:
        return -count_weekdays_between(b, a, days)
    days = set(days)
    total = (b - a).days
    full_weeks, rest = divmod(total, 7)
    count = full_weeks * len(days)
    count += sum(1 for i in range(rest) if (a.weekday() + i) % 7 in days)
    return count


def rule_weekdays(rule: ScheduleRule) -> set[int]:
    if rule.mode == RuleMode.fixed:
        return {s.weekday for s in rule.slots if s.weekday is not None}
    return set(rule.days_of_week or [])


def rule_active_on(rule: ScheduleRule, d: date) -> bool:
    return rule.valid_from <= d and (rule.valid_until is None or d <= rule.valid_until)


def occurrence_dates(rule: ScheduleRule, start: date, end: date) -> list[date]:
    """Datas (de início) das ocorrências da regra entre start e end, inclusive."""
    lo = max(start, rule.valid_from)
    hi = end if rule.valid_until is None else min(end, rule.valid_until)
    days = rule_weekdays(rule)
    out: list[date] = []
    d = lo
    while d <= hi:
        if d.weekday() in days:
            out.append(d)
        d += timedelta(days=1)
    return out


def rotation_step(rule: ScheduleRule, d: date) -> int:
    """Quantos passos o rodízio andou desde a data-âncora até d."""
    period = max(rule.period or 1, 1)
    if rule.rotation_unit == RotationUnit.week:
        weeks = (monday_of(d) - monday_of(rule.anchor_date)).days // 7
        return weeks // period
    occurrences = count_weekdays_between(rule.anchor_date, d, rule_weekdays(rule))
    return occurrences // period


def base_assignee(rule: ScheduleRule, d: date) -> int | None:
    """membership_id de quem a regra designa para a data d (sem considerar trocas)."""
    if rule.mode == RuleMode.fixed:
        for slot in rule.slots:
            if slot.weekday == d.weekday():
                return slot.membership_id
        return None
    ordered: Sequence = sorted(rule.slots, key=lambda s: s.position)
    if not ordered:
        return None
    idx = (rotation_step(rule, d) + (rule.offset or 0)) % len(ordered)
    return ordered[idx].membership_id


@dataclass
class Duty:
    rule: ScheduleRule
    date: date
    membership_id: int | None
    original_membership_id: int | None
    cancelled: bool
    override_note: str | None
    checked: int
    total: int

    @property
    def end_date(self) -> date:
        return self.date + timedelta(days=max(self.rule.duration_days, 1) - 1)

    @property
    def reassigned(self) -> bool:
        return self.membership_id != self.original_membership_id


def load_rules(db: Session, apartment_id: int, start: date, end: date) -> list[ScheduleRule]:
    stmt = (
        select(ScheduleRule)
        .where(
            ScheduleRule.apartment_id == apartment_id,
            ScheduleRule.valid_from <= end,
            (ScheduleRule.valid_until.is_(None)) | (ScheduleRule.valid_until >= start),
        )
        .options(selectinload(ScheduleRule.slots), selectinload(ScheduleRule.template))
    )
    return list(db.scalars(stmt))


def compute_schedule(db: Session, apartment_id: int, start: date, end: date) -> list[Duty]:
    rules = load_rules(db, apartment_id, start, end)
    if not rules:
        return []
    rule_ids = [r.id for r in rules]

    overrides = {
        (o.rule_id, o.date): o
        for o in db.scalars(
            select(DutyOverride).where(
                DutyOverride.rule_id.in_(rule_ids),
                DutyOverride.date >= start,
                DutyOverride.date <= end,
            )
        )
    }
    checks = {
        (rid, d): n
        for rid, d, n in db.execute(
            select(DutyCheck.rule_id, DutyCheck.date, func.count())
            .join(ChecklistItem, ChecklistItem.id == DutyCheck.item_id)
            .where(
                DutyCheck.rule_id.in_(rule_ids),
                DutyCheck.date >= start,
                DutyCheck.date <= end,
                ChecklistItem.active.is_(True),
            )
            .group_by(DutyCheck.rule_id, DutyCheck.date)
        )
    }
    totals = {
        tid: n
        for tid, n in db.execute(
            select(ChecklistItem.template_id, func.count())
            .where(
                ChecklistItem.template_id.in_({r.template_id for r in rules}),
                ChecklistItem.active.is_(True),
            )
            .group_by(ChecklistItem.template_id)
        )
    }

    duties: list[Duty] = []
    for rule in rules:
        for d in occurrence_dates(rule, start, end):
            original = base_assignee(rule, d)
            ov = overrides.get((rule.id, d))
            assigned = original
            cancelled = False
            note = None
            if ov is not None:
                cancelled = ov.cancelled
                note = ov.note
                if ov.membership_id is not None:
                    assigned = ov.membership_id
            duties.append(
                Duty(
                    rule=rule,
                    date=d,
                    membership_id=assigned,
                    original_membership_id=original,
                    cancelled=cancelled,
                    override_note=note,
                    checked=checks.get((rule.id, d), 0),
                    total=totals.get(rule.template_id, 0),
                )
            )
    duties.sort(key=lambda x: (x.date, x.rule.name))
    return duties


def get_duty(db: Session, rule: ScheduleRule, d: date) -> Duty | None:
    """Uma ocorrência específica, ou None se a regra não gera nada nessa data."""
    if not rule_active_on(rule, d) or d.weekday() not in rule_weekdays(rule):
        return None
    for duty in compute_schedule(db, rule.apartment_id, d, d):
        if duty.rule.id == rule.id:
            return duty
    return None
