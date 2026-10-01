"""Motor de escala: calcula quem limpa em cada dia a partir das regras.

Funções puras (sem banco) na primeira parte, para serem fáceis de testar.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import and_, func, or_, select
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
    # Mudança de dia só naquela semana: a ocorrência original aparece cancelada,
    # com moved_to; a nova tem moved_from apontando para a data original
    moved_to: date | None = None
    moved_from: date | None = None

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

    # Inclui as mudanças de dia que caem no período, mesmo vindas de fora dele
    found = list(
        db.scalars(
            select(DutyOverride)
            .join(ScheduleRule, ScheduleRule.id == DutyOverride.rule_id)
            .where(
                ScheduleRule.apartment_id == apartment_id,
                or_(
                    and_(DutyOverride.date >= start, DutyOverride.date <= end),
                    and_(DutyOverride.moved_to >= start, DutyOverride.moved_to <= end),
                ),
            )
        )
    )
    overrides = {(o.rule_id, o.date): o for o in found}
    moves = [o for o in found if o.moved_to is not None and start <= o.moved_to <= end]
    rules_by_id = {r.id: r for r in rules}
    missing = {o.rule_id for o in moves} - rules_by_id.keys()
    if missing:
        # A regra pode ter virado outra versão entre a data original e a nova
        for r in db.scalars(
            select(ScheduleRule)
            .where(ScheduleRule.id.in_(missing))
            .options(selectinload(ScheduleRule.slots), selectinload(ScheduleRule.template))
        ):
            rules_by_id[r.id] = r
    rule_ids = list(rules_by_id)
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
                ChecklistItem.template_id.in_({r.template_id for r in rules_by_id.values()}),
                ChecklistItem.active.is_(True),
            )
            .group_by(ChecklistItem.template_id)
        )
    }

    def make(rule: ScheduleRule, d: date, original: int | None, ov: DutyOverride | None, **extra) -> Duty:
        assigned, cancelled, note = original, False, None
        if ov is not None:
            cancelled = ov.cancelled or ov.moved_to is not None
            note = ov.note
            if ov.membership_id is not None:
                assigned = ov.membership_id
        return Duty(
            rule=rule,
            date=d,
            membership_id=assigned,
            original_membership_id=original,
            cancelled=cancelled,
            override_note=note,
            checked=checks.get((rule.id, d), 0),
            total=totals.get(rule.template_id, 0),
            moved_to=ov.moved_to if ov is not None else None,
            **extra,
        )

    duties: list[Duty] = []
    for rule in rules:
        for d in occurrence_dates(rule, start, end):
            duties.append(make(rule, d, base_assignee(rule, d), overrides.get((rule.id, d))))

    # Ocorrências mudadas de dia: mesma pessoa no dia novo
    taken = {(x.rule.id, x.date) for x in duties}
    for mv in moves:
        rule = rules_by_id[mv.rule_id]
        if (rule.id, mv.moved_to) in taken:  # a regra passou a ter ocorrência nesse dia
            continue
        original = base_assignee(rule, mv.date)
        who = mv.membership_id if mv.membership_id is not None else original
        here = overrides.get((rule.id, mv.moved_to))  # troca feita já no dia novo
        duty = make(rule, mv.moved_to, who, here, moved_from=mv.date)
        duty.original_membership_id = original
        duties.append(duty)

    duties.sort(key=lambda x: (x.date, x.rule.name))
    return duties


def get_duty(db: Session, rule: ScheduleRule, d: date) -> Duty | None:
    """Uma ocorrência específica, ou None se a regra não gera nada nessa data."""
    regular = rule_active_on(rule, d) and d.weekday() in rule_weekdays(rule)
    if not regular and not db.scalar(
        select(DutyOverride.id).where(DutyOverride.rule_id == rule.id, DutyOverride.moved_to == d)
    ):
        return None
    for duty in compute_schedule(db, rule.apartment_id, d, d):
        if duty.rule.id == rule.id and duty.date == d:
            return duty
    return None


def move_options(db: Session, duty: Duty, today: date) -> list[date]:
    """Dias livres da mesma semana para onde a ocorrência pode mudar.

    Livre = nenhuma outra ocorrência da mesma regra ocupando o dia (considerando
    a duração, ex.: fim de semana = 2 dias). Só de hoje em diante.
    """
    origin = duty.moved_from or duty.date
    monday = monday_of(origin)
    span = max(duty.rule.duration_days, 1)
    window = compute_schedule(db, duty.rule.apartment_id, monday - timedelta(days=7), monday + timedelta(days=13))
    busy: set[date] = set()
    for other in window:
        if other.rule.id != duty.rule.id or other.cancelled or other.date in (duty.date, origin):
            continue
        busy.update(other.date + timedelta(days=i) for i in range(max(other.rule.duration_days, 1)))
    options = []
    for i in range(7):
        d = monday + timedelta(days=i)
        if d < today or d == origin or d == duty.date:
            continue
        if any(d + timedelta(days=k) in busy for k in range(span)):
            continue
        options.append(d)
    return options
