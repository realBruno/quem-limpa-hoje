"""Regras de negócio que mexem em várias tabelas de uma vez."""

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from .models import (
    Apartment,
    Role,
    ChecklistItem,
    ChecklistTemplate,
    DutyCheck,
    DutyOverride,
    Feedback,
    Membership,
    RotationUnit,
    RuleMode,
    RuleSlot,
    ScheduleRule,
    SwapRequest,
    SwapStatus,
    TaskLog,
)
from .scheduling import Away, base_assignee, never_away, occurrence_dates
from .security import generate_invite_code

RULE_FIELDS = (
    "name",
    "template_ids",
    "mode",
    "days_of_week",
    "duration_days",
    "recurrence",
    "every",
    "month_day",
    "month_week",
    "rotation_unit",
    "period",
    "offset",
    "anchor_date",
    "self_pick",
    "auto_include_new",
    "weight",
    "team_size",
)


@dataclass
class SlotSpec:
    membership_id: int
    weekday: int | None = None


def fixed_slots(slots: list[SlotSpec]) -> list[SlotSpec]:
    """Dia fixo: uma linha por (pessoa, dia), na ordem em que as pessoas aparecem.

    Quem não tem nenhum dia fica com uma linha "sem dia" (weekday None), para
    continuar participando da tarefa e poder escolher depois.
    """
    days: dict[int, list[int]] = {}
    for s in slots:
        wds = days.setdefault(s.membership_id, [])
        if s.weekday is not None and s.weekday not in wds:
            wds.append(s.weekday)
    out: list[SlotSpec] = []
    for mid, wds in days.items():
        out.extend([SlotSpec(mid, wd) for wd in sorted(wds)] or [SlotSpec(mid, None)])
    return out


def _next_turn(rule: ScheduleRule, today: date, away: Away = never_away) -> tuple[date, int] | None:
    """Data e pessoa da próxima vez a partir de hoje (pula dias de quem está fora)."""
    for d in occurrence_dates(rule, today, today + timedelta(days=400)):
        who = base_assignee(rule, d, away)
        if who is not None:
            return d, who
    return None


def update_rule(
    db: Session,
    rule: ScheduleRule,
    today: date,
    changes: dict | None = None,
    slots: list[SlotSpec] | None = None,
) -> ScheduleRule:
    """Altera uma regra sem reescrever o passado.

    Se a regra já estava em vigor antes de hoje, ela é encerrada ontem e uma
    nova versão começa hoje. Trocas, marcações e apontamentos de hoje em diante
    migram para a nova versão.

    Rodízios usam aritmética a partir da data-âncora; mudar os participantes pode
    mudar de quem é a vez. Para corrigir, use `set_current_person`, que ajusta o
    offset (e pode aplicar o mesmo ajuste a regras ligadas, como fim de semana e
    banheiro, mantendo a relação entre elas).
    """
    changes = dict(changes or {})

    if rule.valid_from >= today:
        target = rule
    else:
        target = ScheduleRule(
            apartment_id=rule.apartment_id,
            valid_from=today,
            valid_until=rule.valid_until,
            **{f: getattr(rule, f) for f in RULE_FIELDS},
        )
        db.add(target)
        if slots is None:
            slots = [SlotSpec(s.membership_id, s.weekday) for s in rule.slots]
        rule.valid_until = today - timedelta(days=1)
        db.flush()
        _migrate_future(db, rule.id, target.id, today)

    for field, value in changes.items():
        setattr(target, field, value)

    if slots is not None:
        target.slots.clear()
        db.flush()
        for pos, spec in enumerate(slots):
            target.slots.append(
                RuleSlot(membership_id=spec.membership_id, position=pos, weekday=spec.weekday)
            )
    db.flush()
    return target


def set_current_person(
    db: Session,
    rule: ScheduleRule,
    membership_id: int,
    today: date,
    linked: list[ScheduleRule] | None = None,
    away: Away = never_away,
) -> ScheduleRule:
    """Faz `membership_id` ser a pessoa da próxima ocorrência do rodízio.

    O mesmo deslocamento é aplicado às regras em `linked`, preservando relações
    como "o banheiro de quarta é de quem pega o fim de semana seguinte".

    Considera quem está fora (away): o deslocamento é contado na ordem de quem
    está em casa na data da próxima vez. O offset não é reduzido módulo o
    tamanho da ordem, porque a ordem efetiva muda de tamanho com as ausências.
    """
    ordered = [s.membership_id for s in sorted(rule.slots, key=lambda s: s.position)]
    if rule.mode != RuleMode.rotation or membership_id not in ordered:
        raise ValueError("A pessoa precisa participar deste revezamento.")
    nxt = _next_turn(rule, today, away)
    if nxt is None:
        raise ValueError("Esta tarefa não tem ocorrências nos próximos meses.")
    when, current = nxt
    present = [m for m in ordered if not away(m, when)]
    if membership_id not in present:
        raise ValueError("Essa pessoa está fora na próxima vez. Escolha alguém que esteja em casa.")
    delta = (present.index(membership_id) - present.index(current)) % len(present)
    result = rule
    for r in [rule, *(linked or [])]:
        if r.mode != RuleMode.rotation or not r.slots:
            continue
        new = update_rule(db, r, today, changes={"offset": (r.offset or 0) + delta})
        if r is rule:
            result = new
    return result


def _migrate_future(db: Session, old_id: int, new_id: int, today: date) -> None:
    # Dia que veio de uma data já passada (mudança de dia no meio da semana):
    # continua na versão antiga, junto com a data original
    stay = list(
        db.scalars(
            select(DutyOverride.moved_to).where(
                DutyOverride.rule_id == old_id, DutyOverride.date < today, DutyOverride.moved_to >= today
            )
        )
    )
    # "Eu fiz" não é histórico da escala: é a conta corrente da tarefa, vai inteira junto
    db.execute(update(TaskLog).where(TaskLog.rule_id == old_id).values(rule_id=new_id))
    for model in (DutyOverride, DutyCheck, Feedback):
        db.execute(
            update(model)
            .where(model.rule_id == old_id, model.date >= today, model.date.notin_(stay))
            .values(rule_id=new_id)
        )
    db.execute(
        update(SwapRequest)
        .where(
            SwapRequest.rule_id == old_id,
            SwapRequest.date >= today,
            SwapRequest.status == SwapStatus.pending,
        )
        .values(rule_id=new_id)
    )
    db.execute(
        update(SwapRequest)
        .where(
            SwapRequest.counter_rule_id == old_id,
            SwapRequest.counter_date >= today,
            SwapRequest.status == SwapStatus.pending,
        )
        .values(counter_rule_id=new_id)
    )


def current_rules(db: Session, apartment_id: int, today: date) -> list[ScheduleRule]:
    """Regras vigentes hoje ou que começam no futuro."""
    return list(
        db.scalars(
            select(ScheduleRule)
            .where(
                ScheduleRule.apartment_id == apartment_id,
                or_(ScheduleRule.valid_until.is_(None), ScheduleRule.valid_until >= today),
            )
            .order_by(ScheduleRule.id)
        )
    )


def add_member_to_rules(db: Session, membership: Membership, today: date) -> None:
    for rule in current_rules(db, membership.apartment_id, today):
        if not rule.auto_include_new:
            continue
        if any(s.membership_id == membership.id for s in rule.slots):
            continue
        slots = [SlotSpec(s.membership_id, s.weekday) for s in rule.slots]
        slots.append(SlotSpec(membership.id, None))
        update_rule(db, rule, today, slots=slots)


def unique_invite_code(db: Session) -> str:
    while True:
        code = generate_invite_code()
        if not db.scalar(select(Apartment.id).where(Apartment.invite_code == code)):
            return code


def admit(db: Session, apartment: Apartment, user_id: int, today: date) -> Membership:
    """Coloca a pessoa no apartamento (nova ou de volta) e nas escalas."""
    m = db.scalar(
        select(Membership).where(Membership.apartment_id == apartment.id, Membership.user_id == user_id)
    )
    if m is None:
        m = Membership(user_id=user_id, apartment_id=apartment.id, role=Role.member)
        db.add(m)
    else:
        m.active = True
        m.role = Role.member
    db.flush()
    add_member_to_rules(db, m, today)
    return m


def remove_member(db: Session, membership: Membership, today: date) -> None:
    """Desativa o membro, tira das escalas daqui para frente e cancela pendências.

    Também troca o código de convite: quem saiu (por conta própria, removido ou
    excluindo a conta) conhece o código e, sem trocar, entraria de novo na hora.
    """
    membership.active = False
    membership.apartment.invite_code = unique_invite_code(db)
    for rule in current_rules(db, membership.apartment_id, today):
        if any(s.membership_id == membership.id for s in rule.slots):
            slots = [
                SlotSpec(s.membership_id, s.weekday)
                for s in rule.slots
                if s.membership_id != membership.id
            ]
            update_rule(db, rule, today, slots=slots)
    # Dias futuros que ele tinha assumido por troca voltam para a regra
    for ov in db.scalars(
        select(DutyOverride).where(
            DutyOverride.membership_id == membership.id, DutyOverride.date >= today
        )
    ):
        db.delete(ov)
    db.execute(
        update(SwapRequest)
        .where(
            SwapRequest.status == SwapStatus.pending,
            or_(
                SwapRequest.requester_id == membership.id,
                SwapRequest.target_id == membership.id,
            ),
        )
        .values(status=SwapStatus.cancelled)
    )
    db.flush()


def replace_items(db: Session, template: ChecklistTemplate, items: list[dict]) -> None:
    """Sincroniza os itens de um checklist. Itens removidos ficam inativos (histórico)."""
    existing = {i.id: i for i in template.items}
    keep: set[int] = set()
    for pos, data in enumerate(items):
        item_id = data.get("id")
        if item_id is not None and item_id in existing:
            item = existing[item_id]
            item.text = data["text"]
            item.position = pos
            item.active = True
            keep.add(item_id)
        else:
            db.add(ChecklistItem(template=template, text=data["text"], position=pos))
    for item_id, item in existing.items():
        if item_id not in keep:
            item.active = False
    db.flush()
