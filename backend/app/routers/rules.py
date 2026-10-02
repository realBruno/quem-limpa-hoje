from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from ..db import get_db
from ..deps import admin_membership, apartment_today, current_membership
from ..models import ChecklistTemplate, Membership, RuleMode, RuleSlot, ScheduleRule
from ..scheduling import Away, base_assignee, load_away, monday_of, never_away, occurrence_dates
from ..schemas import CurrentPersonIn, MyDayIn, RuleIn, RuleOut, RuleUpdate, SlotIn, SlotOut, TemplateRef
from ..services import SlotSpec, current_rules, fixed_slots, set_current_person, update_rule
from ..views import active_member, bad_request, get_rule, member_names

router = APIRouter(prefix="/api/apartments/{apartment_id}/rules", tags=["regras"])


def _template_refs(rule: ScheduleRule) -> list[TemplateRef]:
    db = object_session(rule)
    found = {t.id: t.name for t in db.scalars(select(ChecklistTemplate).where(ChecklistTemplate.id.in_(rule.template_ids)))}
    return [TemplateRef(id=t, name=found[t]) for t in rule.template_ids if t in found]


def _out(rule: ScheduleRule, names: dict[int, str], today, away: Away = never_away) -> RuleOut:
    # Próxima ocorrência que acontece (pula dias de quem está fora)
    nxt, who = None, None
    for d in occurrence_dates(rule, today, today + timedelta(days=120)):
        who = base_assignee(rule, d, away)
        if who is not None or not rule.slots:
            nxt = d
            break
    return RuleOut(
        id=rule.id,
        name=rule.name,
        template_ids=rule.template_ids,
        templates=_template_refs(rule),
        mode=rule.mode,
        days_of_week=sorted(rule.days_of_week or []),
        duration_days=rule.duration_days,
        rotation_unit=rule.rotation_unit,
        period=rule.period,
        offset=rule.offset,
        anchor_date=rule.anchor_date,
        valid_from=rule.valid_from,
        self_pick=rule.self_pick,
        auto_include_new=rule.auto_include_new,
        slots=[
            SlotOut(membership_id=s.membership_id, name=names.get(s.membership_id, "?"), weekday=s.weekday)
            for s in sorted(rule.slots, key=lambda s: s.position)
        ],
        next_date=nxt,
        next_person=names.get(who) if who else None,
    )


def _check_overlap(mode: RuleMode, days: list[int], duration: int) -> None:
    """Num revezamento, uma vez não pode começar antes da anterior terminar."""
    if mode != RuleMode.rotation or not days:
        return
    starts = sorted(set(days))
    gaps = [b - a for a, b in zip(starts, starts[1:])] + [starts[0] + 7 - starts[-1]]
    if min(gaps) < duration:
        raise bad_request("As vezes se sobrepõem: uma começa antes da anterior terminar. Diminua a duração ou os dias.")


def _validate(db: Session, apartment_id: int, mode: RuleMode, template_ids: list[int] | None,
              days: list[int] | None, slots: list[SlotIn] | None) -> None:
    if template_ids is not None:
        if len(template_ids) != len(set(template_ids)):
            raise bad_request("A mesma checklist aparece duas vezes.")
        for tid in template_ids:
            t = db.get(ChecklistTemplate, tid)
            if t is None or t.apartment_id != apartment_id or not t.active:
                raise bad_request("Checklist inválida.")
    if slots is not None:
        ids = [s.membership_id for s in slots]
        # Revezamento: cada pessoa uma vez na ordem. Dia fixo: pode ter vários dias
        if mode == RuleMode.rotation and len(ids) != len(set(ids)):
            raise bad_request("Uma pessoa aparece duas vezes no revezamento.")
        for mid in set(ids):
            active_member(db, apartment_id, mid)
        if mode == RuleMode.fixed:
            owner: dict[int, int] = {}
            for s in slots:
                if s.weekday is not None and owner.setdefault(s.weekday, s.membership_id) != s.membership_id:
                    raise bad_request("Duas pessoas no mesmo dia da semana.")
    if mode == RuleMode.rotation and days is not None and not days:
        raise bad_request("Escolha pelo menos um dia da semana para o revezamento.")


@router.get("", response_model=list[RuleOut])
def list_rules(me: Membership = Depends(current_membership), db: Session = Depends(get_db)):
    today = apartment_today(me.apartment)
    names = member_names(db, me.apartment_id)
    return [_out(r, names, today, load_away(db, me.apartment_id)) for r in current_rules(db, me.apartment_id, today)]


@router.post("", response_model=RuleOut, status_code=status.HTTP_201_CREATED)
def create_rule(data: RuleIn, me: Membership = Depends(admin_membership), db: Session = Depends(get_db)):
    _validate(db, me.apartment_id, data.mode, data.template_ids, data.days_of_week, data.slots)
    _check_overlap(data.mode, data.days_of_week, data.duration_days)
    today = apartment_today(me.apartment)
    rule = ScheduleRule(
        apartment_id=me.apartment_id,
        name=data.name,
        template_ids=list(data.template_ids),
        mode=data.mode,
        days_of_week=sorted(set(data.days_of_week)) if data.mode == RuleMode.rotation else [],
        duration_days=data.duration_days,
        rotation_unit=data.rotation_unit,
        period=data.period,
        offset=data.offset,
        anchor_date=data.anchor_date or monday_of(today),
        valid_from=today,
        self_pick=data.self_pick,
        auto_include_new=data.auto_include_new,
    )
    specs = [SlotSpec(s.membership_id, s.weekday if data.mode == RuleMode.fixed else None) for s in data.slots]
    if data.mode == RuleMode.fixed:
        specs = fixed_slots(specs)
    rule.slots = [RuleSlot(membership_id=s.membership_id, position=i, weekday=s.weekday) for i, s in enumerate(specs)]
    db.add(rule)
    db.commit()
    return _out(rule, member_names(db, me.apartment_id), today, load_away(db, me.apartment_id))


@router.patch("/{rule_id}", response_model=RuleOut)
def patch_rule(
    rule_id: int,
    data: RuleUpdate,
    me: Membership = Depends(admin_membership),
    db: Session = Depends(get_db),
):
    today = apartment_today(me.apartment)
    rule = get_rule(db, me.apartment_id, rule_id)
    if rule.valid_until is not None and rule.valid_until < today:
        raise bad_request("Essa versão da regra já foi encerrada.")
    changes = data.model_dump(exclude_unset=True, exclude={"slots"})
    changes = {k: v for k, v in changes.items() if v is not None}
    if "days_of_week" in changes:
        changes["days_of_week"] = sorted(set(changes["days_of_week"]))
    _validate(db, me.apartment_id, rule.mode, changes.get("template_ids"), changes.get("days_of_week"), data.slots)
    _check_overlap(rule.mode, changes.get("days_of_week", rule.days_of_week), changes.get("duration_days", rule.duration_days))
    slots = None
    if data.slots is not None:
        slots = [
            SlotSpec(s.membership_id, s.weekday if rule.mode == RuleMode.fixed else None) for s in data.slots
        ]
        if rule.mode == RuleMode.fixed:
            slots = fixed_slots(slots)
    new = update_rule(db, rule, today, changes=changes, slots=slots)
    db.commit()
    return _out(new, member_names(db, me.apartment_id), today, load_away(db, me.apartment_id))


@router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(rule_id: int, me: Membership = Depends(admin_membership), db: Session = Depends(get_db)):
    """Encerra a regra a partir de hoje (o histórico continua visível)."""
    rule = get_rule(db, me.apartment_id, rule_id)
    rule.valid_until = apartment_today(me.apartment) - timedelta(days=1)
    db.commit()


@router.put("/{rule_id}/my-day", response_model=RuleOut)
def pick_my_day(
    rule_id: int,
    data: MyDayIn,
    me: Membership = Depends(current_membership),
    db: Session = Depends(get_db),
):
    """Numa regra de dia fixo, cada pessoa escolhe os próprios dias (um ou mais)."""
    today = apartment_today(me.apartment)
    rule = get_rule(db, me.apartment_id, rule_id)
    if rule.mode != RuleMode.fixed:
        raise bad_request("Só dá para escolher o dia em regras de dia fixo.")
    if not rule.self_pick and me.role.value != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Nesta regra, quem define os dias é o admin.")
    if data.weekdays is not None:
        wanted = set(data.weekdays)
    else:  # formato antigo: um dia só
        wanted = {data.weekday} if data.weekday is not None else set()
    if any(s.weekday in wanted and s.membership_id != me.id for s in rule.slots):
        raise bad_request("Esse dia já é de outra pessoa.")
    # Mantém a posição de cada um; os dias de quem escolhe são trocados pelos novos
    mine = [SlotSpec(me.id, wd) for wd in sorted(wanted)] or [SlotSpec(me.id, None)]
    slots: list[SlotSpec] = []
    placed = False
    for s in rule.slots:
        if s.membership_id != me.id:
            slots.append(SlotSpec(s.membership_id, s.weekday))
        elif not placed:
            slots.extend(mine)
            placed = True
    if not placed:
        slots.extend(mine)
    new = update_rule(db, rule, today, slots=fixed_slots(slots))
    db.commit()
    return _out(new, member_names(db, me.apartment_id), today, load_away(db, me.apartment_id))


@router.post("/{rule_id}/current-person", response_model=RuleOut)
def current_person(
    rule_id: int,
    data: CurrentPersonIn,
    me: Membership = Depends(admin_membership),
    db: Session = Depends(get_db),
):
    """Define de quem é a próxima vez no rodízio (e ajusta regras ligadas junto)."""
    today = apartment_today(me.apartment)
    rule = get_rule(db, me.apartment_id, rule_id)
    linked = [get_rule(db, me.apartment_id, rid) for rid in data.linked_rule_ids if rid != rule_id]
    try:
        new = set_current_person(db, rule, data.membership_id, today, linked, load_away(db, me.apartment_id))
    except ValueError as e:
        raise bad_request(str(e)) from e
    db.commit()
    return _out(new, member_names(db, me.apartment_id), today, load_away(db, me.apartment_id))
